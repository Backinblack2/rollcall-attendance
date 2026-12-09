import time
import pytest
from conftest import encoded, enroll

ORIGIN={"origin":"http://testserver"}

def test_static_pages_and_auth(client):
    assert client.get("/").status_code==200
    assert client.get("/static/app.js").status_code==200
    assert "frame-ancestors 'none'" in client.get("/").headers["content-security-policy"]
    assert client.get("/static/styles.css").status_code==200
    assert client.get("/api/status",headers={"host":"evil.example"}).status_code==400
    assert client.post("/api/sessions",json={"title":"bad"},headers={"origin":"http://evil.example"}).status_code==403
    assert client.post("/api/logout").status_code==200
    assert client.get("/api/status").status_code==401
    assert client.post("/api/login",json={"pin":"wrong"}).status_code==401
    assert client.post("/api/login",json={"pin":"123456"}).status_code==200
    cookie=client.post("/api/login",json={"pin":"123456"}).headers["set-cookie"]
    assert "HttpOnly" in cookie and "SameSite=strict" in cookie

def test_pin_rate_limit(client):
    for _ in range(5):
        assert client.post("/api/login",json={"pin":"bad"}).status_code==401
    assert client.post("/api/login",json={"pin":"123456"}).status_code==429

def test_student_validation_and_atomic_enrollment(client):
    assert client.post("/api/students",json={"student_code":" ","display_name":"Name"}).status_code==422
    body={"student_code":"S1","display_name":"Name"}
    student=client.post("/api/students",json=body).json()["id"]
    assert client.post("/api/students",json=body).status_code==409
    endpoint=f"/api/students/{student}/enroll"
    assert client.post(endpoint,json={"consent":False,"samples":[encoded(b"ok")]*3}).status_code==400
    assert client.post(endpoint,json={"consent":True,"samples":[encoded(b"ok")]}).status_code==422
    for sample in (b"no-face",b"two-faces"):
        assert client.post(endpoint,json={"consent":True,"samples":[encoded(b"ok"),encoded(sample),encoded(b"ok")]}).status_code==400
    assert client.get("/api/students").json()[0]["samples"]==0
    assert client.post(endpoint,json={"consent":True,"samples":[encoded(b"ok")]*3}).status_code==200
    assert client.get("/api/students").json()[0]["samples"]==3
    assert client.post(endpoint,json={"consent":True,"samples":[encoded(b"ok"),encoded(b"no-face"),encoded(b"ok")]}).status_code==400
    assert client.get("/api/students").json()[0]["samples"]==3

def test_session_manual_results_export_and_reset(client):
    student=client.post("/api/students",json={"student_code":"S1","display_name":"Name"}).json()["id"]
    session=client.post("/api/sessions",json={"title":"Class"}).json()
    sid=session["id"]
    assert session["expected"]==1
    assert client.post("/api/sessions",json={"title":"Other"}).status_code==409
    assert client.get(f"/api/sessions/{sid}/export").status_code==409
    assert client.post(f"/api/sessions/{sid}/students/{student}").json()["present"]==1
    assert client.delete(f"/api/sessions/{sid}/students/{student}").json()["present"]==0
    assert client.post("/api/data/reset",json={"confirmation":"DELETE ALL DATA"}).status_code==409
    assert client.post(f"/api/sessions/{sid}/close").json()["absent"]==1
    assert client.post(f"/api/sessions/{sid}/students/{student}").status_code==409
    export=client.get(f"/api/sessions/{sid}/export")
    assert export.status_code==200 and "manual" in export.text
    assert client.post("/api/data/reset",json={"confirmation":"wrong"}).status_code==400
    assert client.post("/api/data/reset",json={"confirmation":"DELETE ALL DATA"}).status_code==200
    assert client.get("/api/students").json()==[]

def test_camera_unknown_quality_and_duplicate_checkin(client):
    service=client.app.state.service
    student=enroll(service)
    session=service.start("Camera")
    with client.websocket_connect(f"/ws/sessions/{session['id']}",headers=ORIGIN) as socket:
        for bad,status in [(b"unknown","unknown"),(b"no-face","quality"),(b"two-faces","quality")]:
            socket.send_bytes(bad)
            assert socket.receive_json()["status"]==status
            time.sleep(.85)
        assert service.result(session["id"])["present"]==0
        for index in range(4):
            socket.send_bytes(b"known")
            event=socket.receive_json()
            assert event["status"]==("confirming" if index<2 else "present")
            time.sleep(.85)
        service.undo(session["id"],student)
        socket.send_bytes(b"known")
        reviewed=socket.receive_json()
        assert reviewed["status"]=="review" and "manual review" in reviewed["message"]
        assert service.result(session["id"])["present"]==0
        service.mark(session["id"],student,"manual")
    assert service.result(session["id"])["present"]==1
    assert len([e for e in service.result(session["id"])["events"] if e["event_type"]=="ai_match"])==1

def test_camera_closed_during_inference_does_not_mark(client):
    service=client.app.state.service
    enroll(service)
    session=service.start("Race")
    client.app.state.model.callback=lambda: service.close(session["id"])
    with client.websocket_connect(f"/ws/sessions/{session['id']}",headers=ORIGIN) as socket:
        socket.send_bytes(b"known")
        assert "finalized" in socket.receive_json()["message"]
    assert service.result(session["id"])["present"]==0

def test_camera_requires_auth_origin_and_open_session(client):
    from starlette.websockets import WebSocketDisconnect
    service=client.app.state.service
    session=service.start("Camera")
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/sessions/{session['id']}",headers={"origin":"http://evil.example"}):
            pass
    service.close(session["id"])
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/ws/sessions/{session['id']}",headers=ORIGIN):
            pass
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect("/ws/sessions/9999",headers=ORIGIN):
            pass

def test_error_status_and_oversized_request(client):
    assert client.get("/api/sessions/9999").status_code==404
    assert client.post("/api/enrollment/sample",json={"image":"invalid"}).status_code==400
    assert client.post("/api/login",content="{}",headers={"content-length":"5000000"}).status_code==413
