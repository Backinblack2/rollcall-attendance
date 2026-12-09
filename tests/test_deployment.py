"""Exercise the trust and authentication boundaries used by split hosting."""
import time

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from app.config import Settings
from app.main import allowed_hosts, create_app
from conftest import FakeRecognizer, enroll


FRONTEND = "https://rollcall-test.vercel.app"
BACKEND = "https://rollcall-test.onrender.com"


@pytest.fixture
def cloud(tmp_path, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "rollcall-test.onrender.com")
    application = create_app(Settings(
        db_path=tmp_path / "cloud.sqlite3", pin="test-private-pin", autoload=False,
        frontend_origins=(FRONTEND,), public_backend_url=BACKEND,
    ), FakeRecognizer())
    with TestClient(application, base_url=BACKEND) as client:
        yield client


def cloud_login(client):
    response = client.post("/api/login", json={"pin": "test-private-pin"}, headers={"origin": FRONTEND})
    assert response.status_code == 200
    assert all(flag in response.headers["set-cookie"] for flag in ("HttpOnly", "Secure", "SameSite=strict"))


def ticket(client, sid):
    response = client.post(f"/api/sessions/{sid}/camera-connection", headers={"origin": FRONTEND})
    assert response.status_code == 200
    connection = response.json()
    assert connection["url"] == f"wss://rollcall-test.onrender.com/ws/sessions/{sid}"
    return ["rollcall", connection["ticket"]]


def test_cloud_health_host_origin_and_auth(cloud):
    assert "rollcall-test.onrender.com" in allowed_hosts()
    assert cloud.get("/healthz").json() == {"status": "ok", "model": "ready"}
    assert cloud.get("/healthz", headers={"host": "evil.example"}).status_code == 400
    assert cloud.get("/api/status", headers={"origin": FRONTEND}).status_code == 401
    cloud_login(cloud)
    assert cloud.get("/api/status", headers={"origin": FRONTEND}).status_code == 200
    for origin in ("https://evil.vercel.app", FRONTEND + ".evil.example", "http://rollcall-test.vercel.app"):
        assert cloud.post("/api/students", json={"student_code": "X", "display_name": "X"},
                          headers={"origin": origin}).status_code == 403
    assert cloud.get("/api/students").json() == []


def test_camera_ticket_works_without_backend_cookie_and_cannot_replay(cloud):
    cloud_login(cloud)
    service = cloud.app.state.service
    enroll(service)
    sid = service.start("Cloud camera")["id"]
    protocols = ticket(cloud, sid)
    # Vercel's operator cookie is never sent to the Render WebSocket origin.
    cloud.cookies.clear()
    with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND},
                                 subprotocols=protocols) as socket:
        assert socket.accepted_subprotocol == "rollcall"
        socket.send_bytes(b"known")
        assert socket.receive_json()["status"] == "confirming"
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND}, subprotocols=protocols):
            pass
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND}):
            pass


def test_camera_ticket_rejects_expiry_wrong_session_and_untrusted_origin(cloud, monkeypatch):
    cloud_login(cloud)
    sid = cloud.app.state.service.start("Camera")["id"]
    protocols = ticket(cloud, sid)
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": "https://evil.vercel.app"},
                                     subprotocols=protocols):
            pass
    protocols = ticket(cloud, sid)
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid + 1}", headers={"origin": FRONTEND}, subprotocols=protocols):
            pass
    protocols = ticket(cloud, sid)
    original = time.monotonic
    monkeypatch.setattr("app.main.time.monotonic", lambda: original() + 31)
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND}, subprotocols=protocols):
            pass


def test_camera_ticket_and_open_stream_are_revoked_by_logout(cloud):
    cloud_login(cloud)
    sid = cloud.app.state.service.start("Camera")["id"]
    protocols = ticket(cloud, sid)
    with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND}, subprotocols=protocols) as socket:
        assert cloud.post("/api/logout", headers={"origin": FRONTEND}).status_code == 200
        socket.send_bytes(b"known")
        with pytest.raises(WebSocketDisconnect):
            socket.receive_json()
    cloud_login(cloud)
    protocols = ticket(cloud, sid)
    cloud.post("/api/logout", headers={"origin": FRONTEND})
    with pytest.raises(WebSocketDisconnect):
        with cloud.websocket_connect(f"/ws/sessions/{sid}", headers={"origin": FRONTEND}, subprotocols=protocols):
            pass
    assert cloud.post(f"/api/sessions/{sid}/camera-connection", headers={"origin": FRONTEND}).status_code == 401


@pytest.mark.parametrize("origin", ["https://example.com/", "http://example.com", "https://example.com/path",
                                   "https://user@example.com", "https://example.com?x=1"])
def test_deployment_origin_validation(origin):
    with pytest.raises(ValueError):
        Settings(frontend_origins=(origin,))
