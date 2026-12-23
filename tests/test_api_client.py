import httpx

from nexora_career_navigator.api.client import APIClientError, CareerAPIClient


def test_client_sends_bearer_token_and_surfaces_backend_errors():
    observed = {}

    def respond(request):
        observed["path"] = request.url.path
        observed["authorization"] = request.headers.get("Authorization")
        return httpx.Response(409, json={"detail": "That username already exists."})

    client = CareerAPIClient(
        token="test-jwt",
        transport=httpx.MockTransport(respond),
    )
    try:
        try:
            client.load_state()
        except APIClientError as exc:
            assert str(exc) == "That username already exists."
        else:
            raise AssertionError("Expected the API error to be surfaced.")
    finally:
        client.close()

    assert observed == {
        "path": "/state",
        "authorization": "Bearer test-jwt",
    }


def test_client_reports_backend_unavailable():
    client = CareerAPIClient(base_url="http://127.0.0.1:1")
    try:
        try:
            client.login("student", "password")
        except APIClientError as exc:
            assert "Cannot reach the career API" in str(exc)
        else:
            raise AssertionError("Expected an unavailable-backend error.")
    finally:
        client.close()


def test_client_adds_https_for_render_service_hostname():
    client = CareerAPIClient(base_url="nexora-api.onrender.com")
    try:
        assert client.base_url == "https://nexora-api.onrender.com"
    finally:
        client.close()


def test_client_uses_local_default_when_api_url_is_empty(monkeypatch):
    monkeypatch.setenv("NEXORA_API_URL", "")
    monkeypatch.delenv("RENDER", raising=False)
    monkeypatch.delenv("RENDER_SERVICE_ID", raising=False)
    client = CareerAPIClient()
    try:
        assert client.base_url == "http://127.0.0.1:8000"
    finally:
        client.close()


def test_client_requires_api_url_on_render(monkeypatch):
    monkeypatch.delenv("NEXORA_API_URL", raising=False)
    monkeypatch.setenv("RENDER", "true")
    client = CareerAPIClient()
    try:
        assert client.base_url is None
        try:
            client.login("student", "password")
        except APIClientError as exc:
            assert "NEXORA_API_URL is not configured on Render" in str(exc)
        else:
            raise AssertionError("Expected missing Render API configuration to fail.")
    finally:
        client.close()
