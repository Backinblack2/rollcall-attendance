import csv
import io
import pytest
from app.services.attendance import DomainError
from app.services.export import export_csv
from conftest import enroll

def test_export_is_finalized_complete_and_formula_safe(service):
    first=enroll(service,"=HYPERLINK(1)","@ID")
    second=service.add_student("S2","Absent")["id"]
    session=service.start("=Test")
    service.mark(session["id"],first,"manual")
    with pytest.raises(DomainError,match="Finalize"):
        export_csv(service.result(session["id"]))
    rows=list(csv.DictReader(io.StringIO(export_csv(service.close(session["id"])).lstrip("\ufeff"))))
    assert len(rows)==2
    present=next(r for r in rows if r["status"]=="present")
    absent=next(r for r in rows if r["status"]=="absent")
    assert present["student_id"]=="'@ID"
    assert present["name"].startswith("'=")
    assert present["session_title"]=="'=Test"
    assert present["source"]=="manual" and present["first_seen_at"]
    assert absent["first_seen_at"]==absent["source"]==""
    assert all(r["started_at"] and r["ended_at"] for r in rows)
