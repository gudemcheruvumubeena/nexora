import importlib

from fastapi.testclient import TestClient

def test_signup_token_protects_and_scopes_user_state(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "api-users.db"))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("JWT_SECRET", "test-only-random-secret-for-unit-tests")
    monkeypatch.setenv("CORS_ORIGINS", "https://nexora-frontend.onrender.com")
    monkeypatch.setenv("CORS_EXTRA_ORIGINS", "https://nexora-baw6.onrender.com")
    api = importlib.import_module("nexora_career_navigator.api.main")
    client = TestClient(api.app)

    assert client.get("/me").status_code == 401
    assert client.get("/openapi.json").status_code == 401
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "database": "connected"}
    preflight = client.options(
        "/auth/login",
        headers={
            "Origin": "https://nexora-frontend.onrender.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == (
        "https://nexora-frontend.onrender.com"
    )
    existing_site_preflight = client.options(
        "/auth/login",
        headers={
            "Origin": "https://nexora-baw6.onrender.com",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert existing_site_preflight.headers["access-control-allow-origin"] == (
        "https://nexora-baw6.onrender.com"
    )
    signup_response = client.post(
        "/auth/signup",
        json={"username": "api-student", "password": "secure-password"},
    )
    assert signup_response.status_code == 200
    token = signup_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    assert client.get("/me", headers=headers).json()["username"] == "api-student"
    assert client.get("/state", headers=headers).json()["user_id"] == signup_response.json()["user_id"]
    assert client.post(
        "/auth/signup",
        json={"username": "API-STUDENT", "password": "another-password"},
    ).status_code == 409
    assert client.put(
        "/profile",
        headers=headers,
        json={"skills": [{"name": "Python", "evidence": "Built a tool", "confidence": 0.8}]},
    ).status_code == 200

    other_signup = client.post(
        "/auth/signup",
        json={"username": "another-user", "password": "another-secure-password"},
    )
    second_token = other_signup.json()["access_token"]
    second = client.get("/profile", headers={"Authorization": f"Bearer {second_token}"})
    assert second.status_code == 200
    assert second.json()["skills"] == []
    assert client.put(
        "/state",
        headers=headers,
        json={"user_id": other_signup.json()["user_id"]},
    ).status_code == 403
