from concurrent.futures import ThreadPoolExecutor
import pytest
from app.services.attendance import DomainError
from conftest import enroll

def test_snapshot_partition_and_same_day_sessions(service):
    first = enroll(service)
    second = service.add_student("S002", "Second")["id"]
    session = service.start("Morning")
    later = service.add_student("S003", "Later")["id"]
    assert service.mark(session["id"], first)
    assert not service.mark(session["id"], first)
    service.remove_student(second)
    result = service.close(session["id"])
    assert (result["expected"], result["present"], result["absent"]) == (2, 1, 1)
    assert {s["student_id"] for s in result["students"]} == {first,second}
    assert all(s["student_id"] != later for s in result["students"])
    again = service.start("Afternoon")
    assert service.mark(again["id"], first)
    assert service.result(again["id"])["present"] == 1

def test_empty_roster_and_only_one_open_session(service):
    session = service.start("Empty class")
    assert session["expected"] == session["present"] == session["absent"] == 0
    with pytest.raises(DomainError, match="Finish"):
        service.start("Second class")
    service.close(session["id"])
    assert service.start("Allowed")["status"] == "open"

def test_closed_session_rejects_changes(service):
    student = enroll(service)
    session = service.start("Closed")
    service.close(session["id"])
    for action in (lambda: service.mark(session["id"],student),
                   lambda: service.mark(session["id"],student,"manual"),
                   lambda: service.undo(session["id"],student),
                   lambda: service.close(session["id"])):
        with pytest.raises(DomainError, match="finalized"):
            action()

def test_manual_override_blocks_ai_and_keeps_audit(service):
    student = enroll(service)
    session = service.start("Review")
    service.mark(session["id"],student)
    service.undo(session["id"],student)
    assert not service.mark(session["id"],student)
    result = service.result(session["id"])
    assert result["present"] == 0 and result["corrected"] == 1
    service.mark(session["id"],student,"manual")
    result = service.result(session["id"])
    assert result["present"] == 1 and result["students"][0]["source"] == "manual"
    assert {"ai_match","manual_add","manual_remove"}.issubset({e["event_type"] for e in result["events"]})

def test_roster_exclusion_and_removed_student(service):
    student = enroll(service)
    session = service.start("Class")
    outsider = enroll(service,"Other","OTHER")
    with pytest.raises(DomainError, match="outside"):
        service.mark(session["id"],outsider)
    service.remove_student(student)
    assert not service.mark(session["id"],student)
    assert service.templates(session["id"]) == []
    assert service.mark(session["id"],student,"manual")
    assert service.result(session["id"])["students"][0]["display_name"] == "Student"

def test_concurrent_checkins_are_idempotent(service):
    student = enroll(service)
    session = service.start("Concurrent")
    with ThreadPoolExecutor(max_workers=8) as pool:
        added = list(pool.map(lambda _: service.mark(session["id"],student), range(24)))
    assert sum(added) == 1
    assert service.result(session["id"])["present"] == 1

def test_duplicate_ids_consent_and_template_withdrawal(service):
    student = service.add_student("S1","Person")["id"]
    with pytest.raises(DomainError, match="already"):
        service.add_student("S1","Other")
    from conftest import vector
    with pytest.raises(DomainError, match="permission"):
        service.save_templates(student,[vector()]*3,False)
    service.save_templates(student,[vector()]*3,True)
    session = service.start("Consent")
    assert len(service.templates(session["id"])) == 3
    service.delete_templates(student)
    assert service.templates(session["id"]) == []
    assert not service.mark(session["id"],student)
    assert service.mark(session["id"],student,"manual")

def test_reset_rejects_open_session_and_clears_all_tables(service):
    enroll(service)
    session = service.start("Class")
    with pytest.raises(ValueError, match="Finalize"):
        service.database.reset()
    service.close(session["id"])
    service.database.reset()
    assert service.students() == service.sessions() == []
    with service.database.connect() as db:
        if service.database.persistent:
            assert db.execute("SELECT COUNT(*) AS total FROM face_templates").fetchone()["total"] == 0
        else:
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []

def test_identifiers_not_reused_after_reset(service):
    student = enroll(service)
    first = service.start("First")
    service.close(first["id"])
    service.database.reset()
    new_student = enroll(service)
    second = service.start("Second")
    assert second["id"] > first["id"]
    assert new_student > student

def test_database_survives_service_restart(service):
    student = enroll(service)
    session = service.start("Persistent")
    service.mark(session["id"],student)
    service.close(session["id"])
    from app.db import Database
    from app.services.attendance import Attendance
    database = Database(service.database.path, service.database.database_url, service.database.schema)
    database.initialize()
    restarted = Attendance(database)
    result = restarted.result(session["id"])
    assert (result["expected"],result["present"],result["absent"]) == (1,1,0)
    assert restarted.students()[0]["samples"] == 3
