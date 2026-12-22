import socket
import threading
import time
from pathlib import Path

from streamlit.testing.v1 import AppTest
import uvicorn

def test_student_profile_card_appears_only_after_signup(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "profile-ui.db"))
    monkeypatch.setenv("MONGODB_URI", "")
    monkeypatch.setenv("JWT_SECRET", "test-only-random-secret-for-ui-tests")
    with socket.socket() as available_port:
        available_port.bind(("127.0.0.1", 0))
        port = available_port.getsockname()[1]
    monkeypatch.setenv("NEXORA_API_URL", f"http://127.0.0.1:{port}")

    from nexora_career_navigator.api.main import app as api_app

    server = uvicorn.Server(
        uvicorn.Config(api_app, host="127.0.0.1", port=port, log_level="error")
    )
    server_thread = threading.Thread(target=server.run, daemon=True)
    server_thread.start()
    deadline = time.monotonic() + 10
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert server.started, "FastAPI did not start for the Streamlit integration test."

    try:
        _assert_student_profile_after_signup()
    finally:
        server.should_exit = True
        server_thread.join(timeout=10)
        assert not server_thread.is_alive(), "FastAPI test server did not stop."


def _assert_student_profile_after_signup():
    app = AppTest.from_file(
        Path(__file__).parents[1] / "app.py", default_timeout=45
    ).run()

    assert len(app.tabs) == 0
    app.button[1].click().run()
    app.text_input[0].set_value("profile-student")
    app.text_input[1].set_value("secure-test-password")
    next(button for button in app.button if button.label == "Create account").click().run()

    assert len(app.tabs) == 5
    assert any("STUDENT PROFILE" in item.value for item in app.markdown)
    assert any("profile-student" in item.value for item in app.markdown)
    assert any(button.label == "Logout" for button in app.button)
    next(button for button in app.button if button.label == "Try the sample resume").click().run()
    assert any("Data Analyst" in item.value for item in app.markdown)
    youtube_urls = [
        block.value for block in app.code
        if block.value.startswith("https://www.youtube.com/")
    ]
    assert youtube_urls
    assert not any(button.label == "Download roadmap (PDF)" for button in app.button)
