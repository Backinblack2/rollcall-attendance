"""Smoke check production API and real model using synthetic, non-face input."""
import base64
import json
from pathlib import Path
import tempfile
import time
import cv2
import numpy as np
from fastapi.testclient import TestClient
from app.config import Settings
from app.main import create_app

def main():
    with tempfile.TemporaryDirectory(prefix="rollcall-real-api-") as directory:
        app=create_app(Settings(db_path=Path(directory)/"attendance.sqlite3", database_url="", database_url_unpooled="",
                                pin="temporary-smoke-pin",autoload=True))
        with TestClient(app) as client:
            assert client.post("/api/login",json={"pin":"temporary-smoke-pin"}).status_code==200
            for _ in range(240):
                status=client.get("/api/status").json()["model"]
                if status!="loading":
                    break
                time.sleep(.25)
            assert status=="ready",f"Actual production model is {status}"
            _,jpeg=cv2.imencode(".jpg",np.full((480,640,3),128,np.uint8))
            sample=base64.b64encode(jpeg).decode()
            negative=client.post("/api/enrollment/sample",json={"image":sample})
            assert negative.status_code==400 and "No face" in negative.json()["detail"]
            student=client.post("/api/students",json={"student_code":"SMOKE","display_name":"Synthetic manual record"}).json()["id"]
            session=client.post("/api/sessions",json={"title":"Production smoke"}).json()
            sid=session["id"]
            with client.websocket_connect(f"/ws/sessions/{sid}",headers={"origin":"http://testserver"}) as ws:
                ws.send_bytes(jpeg.tobytes())
                event=ws.receive_json()
                assert event["status"]=="quality" and "No face" in event["message"]
            assert client.get(f"/api/sessions/{sid}").json()["present"]==0
            assert client.post(f"/api/sessions/{sid}/students/{student}").json()["present"]==1
            assert client.post(f"/api/sessions/{sid}/close").json()["absent"]==0
            assert client.get(f"/api/sessions/{sid}/export").status_code==200
        output={"status":"passed","real_model":"ready","blank_enrollment":"rejected",
                "blank_camera_frame":"quality; no attendance","manual_session_and_export":"passed",
                "real_face_and_physical_camera":"not tested"}
        Path("reports/PRODUCTION_SMOKE_RESULT.json").write_text(json.dumps(output,indent=2),encoding="utf-8")
        print(json.dumps(output,indent=2))

if __name__=="__main__":
    main()
