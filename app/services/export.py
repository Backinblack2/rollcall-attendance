import csv
import io
from .attendance import DomainError

def safe_cell(value):
    text = str(value or "")
    # Prevent spreadsheet formula execution from untrusted IDs/names.
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else text

def export_csv(result):
    if result["status"] != "closed":
        raise DomainError("Finalize the session before exporting.", 409)
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["session_id","session_title","started_at","ended_at",
                     "student_id","name","status","first_seen_at","source","manual_override"])
    for student in result["students"]:
        writer.writerow([result["id"],safe_cell(result["title"]),result["started_at"],result["ended_at"],
                         safe_cell(student["student_code"]),safe_cell(student["display_name"]),
                         student["status"],student["first_seen_at"] or "",
                         student["source"] or ("manual" if student["manual_override"] else ""),
                         student["manual_override"] or ""])
    return "\ufeff" + out.getvalue()
