"""Run against an isolated schema when TEST_DATABASE_URL is explicitly provided."""
import os

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from conftest import FakeRecognizer


def test_cloud_requires_durable_database(monkeypatch):
    monkeypatch.setenv("RENDER", "true")
    with pytest.raises(ValueError, match="DATABASE_URL"):
        Settings(pin="private-test-pin", database_url="")


def test_database_credential_not_in_settings_repr():
    settings = Settings(database_url="postgresql://operator:private-test-password@localhost/db")
    assert "private-test-password" not in repr(settings)


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="Explicit isolated PostgreSQL target required")
def test_postgres_api_persists_after_application_restart(service):
    if not service.database.persistent:
        pytest.skip("PostgreSQL fixture required")
    settings = Settings(db_path=service.database.path, database_url=service.database.database_url,
                        database_schema=service.database.schema, pin="postgres-test-pin", autoload=False,
                        ephemeral_storage=True)
    application = create_app(settings, FakeRecognizer())
    with TestClient(application) as client:
        assert client.post("/api/login", json={"pin": "postgres-test-pin"}).status_code == 200
        assert client.get("/api/status").json()["ephemeral_storage"] is False
        student = client.post("/api/students", json={"student_code": "CLOUD-TEST", "display_name": "Synthetic test student"}).json()["id"]
        session = client.post("/api/sessions", json={"title": "Persistence verification"}).json()["id"]
        assert client.post(f"/api/sessions/{session}/students/{student}").json()["present"] == 1
        assert client.post(f"/api/sessions/{session}/close").status_code == 200
        assert client.get(f"/api/sessions/{session}/export").status_code == 200
    restarted = create_app(settings, FakeRecognizer())
    with TestClient(restarted) as client:
        assert client.get("/api/status").status_code == 401
        client.post("/api/login", json={"pin": "postgres-test-pin"})
        result = client.get(f"/api/sessions/{session}").json()
        assert result["present"] == 1
        assert result["students"][0]["display_name"] == "Synthetic test student"
