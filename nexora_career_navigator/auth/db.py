"""Persistence for accounts and user-scoped application data."""

from __future__ import annotations

import os
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from pymongo import ASCENDING, MongoClient, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from nexora_career_navigator.auth.security import hash_password, verify_password

MAX_FAILED_ATTEMPTS = 5
LOCKOUT_SECONDS = 30

_mongo_client: MongoClient | None = None
_mongo_key: tuple[str, str] | None = None


def database_path() -> Path:
    configured = os.getenv("DATABASE_PATH", "data/users.db")
    path = Path(configured)
    return path if path.is_absolute() else Path(__file__).parents[1] / path


def _mongo_configured() -> bool:
    configured = bool(os.getenv("MONGODB_URI", "").strip())
    required = os.getenv("REQUIRE_MONGODB", "").strip().casefold() in {
        "1",
        "true",
        "yes",
    }
    if required and not configured:
        raise RuntimeError("MONGODB_URI is required when REQUIRE_MONGODB is enabled.")
    return configured


def _mongo_database():
    global _mongo_client, _mongo_key

    uri = os.getenv("MONGODB_URI", "").strip()
    database_name = os.getenv("MONGODB_DATABASE", "nexora_career_navigator").strip()
    if not uri:
        raise RuntimeError("MONGODB_URI is not configured.")
    if not database_name:
        raise RuntimeError("MONGODB_DATABASE must not be empty.")
    key = (uri, database_name)
    if _mongo_client is None or _mongo_key != key:
        if _mongo_client is not None:
            _mongo_client.close()
        _mongo_client = MongoClient(
            uri,
            serverSelectionTimeoutMS=10000,
            connectTimeoutMS=10000,
        )
        _mongo_key = key
    return _mongo_client[database_name]


def _mongo_collection(name: str) -> Collection:
    return _mongo_database()[name]


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    """Open a SQLite connection for local/test use when MongoDB is not configured."""
    if _mongo_configured():
        raise RuntimeError("SQLite connection requested while MongoDB is configured.")
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Initialize MongoDB when configured, otherwise initialize local SQLite."""
    if _mongo_configured():
        database = _mongo_database()
        database.command("ping")
        database["users"].create_index(
            [("username_key", ASCENDING)],
            unique=True,
            name="unique_username_key",
        )
        database["user_data"].create_index(
            [("user_id", ASCENDING), ("data_key", ASCENDING)],
            unique=True,
            name="unique_user_data_key",
        )
        return

    with connection() as conn:
        conn.execute(
            """CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL COLLATE NOCASE UNIQUE,
                password_hash TEXT NOT NULL,
                failed_attempts INTEGER NOT NULL DEFAULT 0,
                locked_until REAL NOT NULL DEFAULT 0,
                created_at REAL NOT NULL
            )"""
        )
        conn.execute(
            """CREATE TABLE IF NOT EXISTS user_data (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                data_key TEXT NOT NULL,
                data_json TEXT NOT NULL,
                updated_at REAL NOT NULL,
                PRIMARY KEY (user_id, data_key)
            )"""
        )


def check_database_connection() -> None:
    """Verify that the configured persistent database is reachable."""
    if _mongo_configured():
        _mongo_database().command("ping")
        return
    with connection() as conn:
        conn.execute("SELECT 1")


class AuthError(ValueError):
    """Expected authentication or account-creation failure."""


def signup(username: str, password: str) -> dict[str, object]:
    """Create a unique username and bcrypt password hash."""
    init_db()
    clean_username = username.strip()
    if not clean_username or not password:
        raise AuthError("Username and password are required.")
    if len(clean_username) > 80:
        raise AuthError("Username must be 80 characters or fewer.")
    if len(password.encode("utf-8")) > 72:
        raise AuthError("Password must be 72 UTF-8 bytes or fewer.")

    if _mongo_configured():
        database = _mongo_database()
        counter = database["counters"].find_one_and_update(
            {"_id": "users"},
            {"$inc": {"sequence": 1}},
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
        user_id = int(counter["sequence"])
        try:
            _mongo_collection("users").insert_one(
                {
                    "_id": user_id,
                    "username": clean_username,
                    "username_key": clean_username.casefold(),
                    "password_hash": hash_password(password),
                    "failed_attempts": 0,
                    "locked_until": 0.0,
                    "created_at": time.time(),
                }
            )
        except DuplicateKeyError as exc:
            raise AuthError("That username already exists.") from exc
        return {"id": user_id, "username": clean_username}

    with connection() as conn:
        try:
            cursor = conn.execute(
                "INSERT INTO users (username, password_hash, created_at) VALUES (?, ?, ?)",
                (clean_username, hash_password(password), time.time()),
            )
        except sqlite3.IntegrityError as exc:
            raise AuthError("That username already exists.") from exc
        return {"id": cursor.lastrowid, "username": clean_username}


def authenticate(username: str, password: str) -> dict[str, object]:
    """Authenticate and enforce a 30-second lock after repeated failures."""
    init_db()
    now = time.time()
    error_message: str | None = None
    account: dict[str, object] | None = None

    if _mongo_configured():
        users = _mongo_collection("users")
        user = users.find_one({"username_key": username.strip().casefold()})
        if user is None:
            error_message = "Incorrect username or password."
        elif user["locked_until"] > now:
            remaining = max(1, int(user["locked_until"] - now + 0.999))
            error_message = f"Too many failed attempts. Try again in {remaining} seconds."
        elif not verify_password(password, user["password_hash"]):
            attempts = user["failed_attempts"] + 1
            locked_until = now + LOCKOUT_SECONDS if attempts >= MAX_FAILED_ATTEMPTS else 0
            users.update_one(
                {"_id": user["_id"]},
                {
                    "$set": {
                        "failed_attempts": 0 if locked_until else attempts,
                        "locked_until": locked_until,
                    }
                },
            )
            if locked_until:
                error_message = "Too many failed attempts. Login is locked for 30 seconds."
            else:
                error_message = "Incorrect username or password."
        else:
            users.update_one(
                {"_id": user["_id"]},
                {"$set": {"failed_attempts": 0, "locked_until": 0.0}},
            )
            account = {"id": user["_id"], "username": user["username"]}
    else:
        with connection() as conn:
            user = conn.execute(
                "SELECT id, username, password_hash, failed_attempts, locked_until "
                "FROM users WHERE username = ? COLLATE NOCASE",
                (username.strip(),),
            ).fetchone()
            if user is None:
                error_message = "Incorrect username or password."
            elif user["locked_until"] > now:
                remaining = max(1, int(user["locked_until"] - now + 0.999))
                error_message = f"Too many failed attempts. Try again in {remaining} seconds."
            elif not verify_password(password, user["password_hash"]):
                attempts = user["failed_attempts"] + 1
                locked_until = now + LOCKOUT_SECONDS if attempts >= MAX_FAILED_ATTEMPTS else 0
                conn.execute(
                    "UPDATE users SET failed_attempts = ?, locked_until = ? WHERE id = ?",
                    (0 if locked_until else attempts, locked_until, user["id"]),
                )
                if locked_until:
                    error_message = "Too many failed attempts. Login is locked for 30 seconds."
                else:
                    error_message = "Incorrect username or password."
            else:
                conn.execute(
                    "UPDATE users SET failed_attempts = 0, locked_until = 0 WHERE id = ?",
                    (user["id"],),
                )
                account = {"id": user["id"], "username": user["username"]}

    if error_message:
        raise AuthError(error_message)
    if account is None:
        raise AuthError("Login failed unexpectedly.")
    return account


def save_user_data(user_id: int, key: str, value: str) -> None:
    """Upsert one JSON document owned by the authenticated user's ID."""
    if _mongo_configured():
        users = _mongo_collection("users")
        if users.find_one({"_id": user_id}, {"_id": 1}) is None:
            raise AuthError("Authenticated account no longer exists.")
        _mongo_collection("user_data").update_one(
            {"user_id": user_id, "data_key": key},
            {
                "$set": {
                    "user_id": user_id,
                    "data_key": key,
                    "data_json": value,
                    "updated_at": time.time(),
                }
            },
            upsert=True,
        )
        return

    with connection() as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone()
        if exists is None:
            raise AuthError("Authenticated account no longer exists.")
        conn.execute(
            """INSERT INTO user_data (user_id, data_key, data_json, updated_at)
               VALUES (?, ?, ?, ?)
               ON CONFLICT(user_id, data_key) DO UPDATE SET
               data_json = excluded.data_json, updated_at = excluded.updated_at""",
            (user_id, key, value, time.time()),
        )


def load_user_data(user_id: int, key: str) -> str | None:
    """Read data only for the explicitly authenticated user's ID."""
    if _mongo_configured():
        row = _mongo_collection("user_data").find_one(
            {"user_id": user_id, "data_key": key},
            {"data_json": 1, "_id": 0},
        )
        return row["data_json"] if row else None

    with connection() as conn:
        row = conn.execute(
            "SELECT data_json FROM user_data WHERE user_id = ? AND data_key = ?",
            (user_id, key),
        ).fetchone()
        return row["data_json"] if row else None
