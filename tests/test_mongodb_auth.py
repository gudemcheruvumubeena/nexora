from __future__ import annotations

from typing import Any

import pytest
from pymongo.errors import DuplicateKeyError

from nexora_career_navigator.auth import db


class FakeCollection:
    def __init__(self) -> None:
        self.documents: list[dict[str, Any]] = []
        self.sequence = 0

    def create_index(self, *args, **kwargs) -> None:
        del args, kwargs

    def find_one_and_update(self, query, update, *, upsert, return_document):
        del query, upsert, return_document
        self.sequence += update["$inc"]["sequence"]
        return {"sequence": self.sequence}

    def find_one(self, query, projection=None):
        document = next(
            (item for item in self.documents if all(item.get(k) == v for k, v in query.items())),
            None,
        )
        if document is None:
            return None
        if projection and projection.get("_id") == 0:
            return {key: value for key, value in document.items() if key != "_id"}
        return document.copy()

    def insert_one(self, document) -> None:
        if any(item.get("username_key") == document.get("username_key") for item in self.documents):
            raise DuplicateKeyError("duplicate username")
        self.documents.append(document.copy())

    def update_one(self, query, update, *, upsert=False):
        document = next(
            (item for item in self.documents if all(item.get(k) == v for k, v in query.items())),
            None,
        )
        if document is None and upsert:
            document = query.copy()
            self.documents.append(document)
        if document is not None:
            document.update(update.get("$set", {}))


class FakeMongoDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())

    def command(self, name: str) -> dict[str, int]:
        assert name == "ping"
        return {"ok": 1}


def test_mongodb_can_be_required_for_deployment(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("REQUIRE_MONGODB", "true")
    with pytest.raises(RuntimeError, match="MONGODB_URI is required"):
        db._mongo_configured()


def test_mongodb_persists_unique_accounts_and_isolated_user_data(monkeypatch):
    mongo = FakeMongoDatabase()
    monkeypatch.setenv("MONGODB_URI", "mongodb://test-host")
    monkeypatch.setenv("MONGODB_DATABASE", "nexora-test")
    monkeypatch.setattr(db, "_mongo_database", lambda: mongo)

    db.init_db()
    account = db.signup("mongo-student", "secure-password")
    assert db.authenticate("MONGO-STUDENT", "secure-password") == account
    with pytest.raises(db.AuthError, match="already exists"):
        db.signup("MONGO-STUDENT", "different-password")

    second_account = db.signup("other-student", "other-password")
    db.save_user_data(account["id"], "profile", '{"skills":["Python"]}')
    assert db.load_user_data(account["id"], "profile") == '{"skills":["Python"]}'
    assert db.load_user_data(second_account["id"], "profile") is None

    stored = mongo["users"].find_one({"_id": account["id"]})
    assert stored["password_hash"] != "secure-password"
