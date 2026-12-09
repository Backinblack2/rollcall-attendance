import base64
import os
import uuid
import numpy as np
import pytest
from fastapi.testclient import TestClient
from app.config import Settings
from app.db import Database
from app.main import create_app
from app.services.attendance import Attendance, DomainError

@pytest.fixture(autouse=True)
def isolate_database_configuration(monkeypatch):
    # A developer's production DATABASE_URL must never receive test data.
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)

def vector(index=0):
    v = np.zeros(512)
    v[index] = 1
    return v.tolist()

class FakeRecognizer:
    status = "ready"
    callback = None
    def warmup(self):
        self.status = "ready"
    def embed(self, data):
        if self.callback:
            self.callback()
        if data == b"no-face":
            raise DomainError("No face detected.")
        if data == b"two-faces":
            raise DomainError("Exactly one face is required.")
        return vector(1 if data == b"unknown" else 0)

@pytest.fixture(params=["sqlite"] + (["postgres"] if os.getenv("TEST_DATABASE_URL") else []))
def service(tmp_path, request):
    url = os.environ["TEST_DATABASE_URL"] if request.param == "postgres" else ""
    db = Database(tmp_path / "test.sqlite3", url, schema="rollcall_test_" + uuid.uuid4().hex)
    db.initialize()
    try:
        yield Attendance(db)
    finally:
        if db.persistent:
            assert db.schema.startswith("rollcall_test_")
            with db.connect(write=True) as connection:
                connection.execute(f"DROP SCHEMA {db._schema_identifier()} CASCADE")

@pytest.fixture
def client(tmp_path):
    model = FakeRecognizer()
    app = create_app(Settings(db_path=tmp_path / "test.sqlite3", pin="123456", autoload=False), model)
    with TestClient(app) as client:
        assert client.post("/api/login", json={"pin":"123456"}).status_code == 200
        yield client

def enroll(service, name="Student", code="S001"):
    student_id = service.add_student(code, name)["id"]
    service.save_templates(student_id, [vector()] * 3, True)
    return student_id

def encoded(value):
    return base64.b64encode(value).decode()
