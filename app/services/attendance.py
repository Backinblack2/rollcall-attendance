import json
import sqlite3
from datetime import datetime, timezone

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

class DomainError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status

class Attendance:
    def __init__(self, database):
        self.database = database

    def students(self):
        with self.database.connect() as db:
            return [dict(row) for row in db.execute("""
                SELECT s.id,s.student_code,s.display_name,s.created_at,s.consent_at,
                COUNT(f.id) AS samples FROM students s
                LEFT JOIN face_templates f ON f.student_id=s.id
                WHERE s.active=1 GROUP BY s.id ORDER BY s.display_name
            """)]

    def add_student(self, code, name):
        try:
            with self.database.connect(write=True) as db:
                cur = db.execute("INSERT INTO students(student_code,display_name,created_at) VALUES(?,?,?) RETURNING id",
                                 (code.strip(), name.strip(), now()))
                return {"id": cur.fetchone()["id"]}
        except sqlite3.IntegrityError:
            raise DomainError("This student ID already exists.", 409)

    def remove_student(self, student_id):
        with self.database.connect(write=True) as db:
            self._student(db, student_id)
            db.execute("DELETE FROM face_templates WHERE student_id=?", (student_id,))
            db.execute("UPDATE students SET active=0,consent_at=NULL WHERE id=?", (student_id,))
        # Old reports retain their original roster identity.

    def delete_templates(self, student_id):
        with self.database.connect(write=True) as db:
            self._student(db, student_id)
            db.execute("DELETE FROM face_templates WHERE student_id=?", (student_id,))
            db.execute("UPDATE students SET consent_at=NULL WHERE id=?", (student_id,))

    def save_templates(self, student_id, embeddings, consent):
        if not consent:
            raise DomainError("Informed permission is required for biometric enrollment.")
        if not 3 <= len(embeddings) <= 5:
            raise DomainError("Capture 3 to 5 valid samples.")
        with self.database.connect(write=True) as db:
            self._student(db, student_id)
            db.execute("DELETE FROM face_templates WHERE student_id=?", (student_id,))
            timestamp = now()
            db.executemany("INSERT INTO face_templates(student_id,embedding_json,created_at) VALUES(?,?,?)",
                           [(student_id, json.dumps(e), timestamp) for e in embeddings])
            db.execute("UPDATE students SET consent_at=? WHERE id=?", (timestamp, student_id))

    def templates(self, session_id):
        with self.database.connect() as db:
            self._session(db, session_id, open_only=True)
            rows = db.execute("""
              SELECT f.student_id,f.embedding_json FROM face_templates f
              JOIN students s ON s.id=f.student_id
              JOIN session_roster r ON r.student_id=f.student_id AND r.session_id=?
              WHERE s.active=1 AND s.consent_at IS NOT NULL
            """, (session_id,)).fetchall()
            return [(r["student_id"], json.loads(r["embedding_json"])) for r in rows]

    def start(self, title):
        try:
            with self.database.connect(write=True) as db:
                cur = db.execute("INSERT INTO sessions(title,status,started_at) VALUES(?,'open',?) RETURNING id",
                                 (title.strip(), now()))
                sid = cur.fetchone()["id"]
                db.execute("""
                  INSERT INTO session_roster(session_id,student_id,student_code,display_name)
                  SELECT ?,id,student_code,display_name FROM students WHERE active=1
                """, (sid,))
                self._event(db, sid, None, "session_started")
            return self.result(sid)
        except sqlite3.IntegrityError:
            raise DomainError("Finish the current session before starting another.", 409)

    def mark(self, session_id, student_id, source="ai"):
        if source not in ("ai", "manual"):
            raise DomainError("Invalid attendance source.")
        with self.database.connect(write=True) as db:
            self._session(db, session_id, open_only=True)
            roster = db.execute("SELECT * FROM session_roster WHERE session_id=? AND student_id=?",
                                (session_id, student_id)).fetchone()
            if not roster:
                raise DomainError("Student is outside this session roster.", 404)
            if source == "ai":
                student = db.execute("SELECT active,consent_at FROM students WHERE id=?", (student_id,)).fetchone()
                if not student or not student["active"] or not student["consent_at"]:
                    return False
                if roster["manual_override"] is not None:
                    return False
            existing = db.execute("SELECT 1 FROM attendance WHERE session_id=? AND student_id=?",
                                  (session_id, student_id)).fetchone()
            if source == "manual":
                db.execute("UPDATE session_roster SET manual_override='present' WHERE session_id=? AND student_id=?",
                           (session_id, student_id))
                db.execute("""
                    INSERT INTO attendance(session_id,student_id,first_seen_at,source) VALUES(?,?,?,'manual')
                    ON CONFLICT(session_id,student_id) DO UPDATE SET source='manual'
                """, (session_id, student_id, now()))
                self._event(db, session_id, student_id, "manual_add")
            elif not existing:
                db.execute("INSERT INTO attendance(session_id,student_id,first_seen_at,source) VALUES(?,?,?,?)",
                           (session_id, student_id, now(), source))
                self._event(db, session_id, student_id, "ai_match")
            return not bool(existing)

    def undo(self, session_id, student_id):
        with self.database.connect(write=True) as db:
            self._session(db, session_id, open_only=True)
            if not db.execute("SELECT 1 FROM session_roster WHERE session_id=? AND student_id=?",
                              (session_id, student_id)).fetchone():
                raise DomainError("Student is outside this session roster.", 404)
            db.execute("DELETE FROM attendance WHERE session_id=? AND student_id=?", (session_id, student_id))
            db.execute("UPDATE session_roster SET manual_override='absent' WHERE session_id=? AND student_id=?",
                       (session_id, student_id))
            self._event(db, session_id, student_id, "manual_remove",
                        "Automatic recognition blocked for this student for this session.")

    def close(self, session_id):
        with self.database.connect(write=True) as db:
            self._session(db, session_id, open_only=True)
            db.execute("UPDATE sessions SET status='closed',ended_at=? WHERE id=?", (now(), session_id))
            self._event(db, session_id, None, "finalized")
        return self.result(session_id)

    def sessions(self):
        with self.database.connect() as db:
            return [dict(r) for r in db.execute("""
                SELECT s.*, (SELECT COUNT(*) FROM session_roster r WHERE r.session_id=s.id) AS expected,
                (SELECT COUNT(*) FROM attendance a WHERE a.session_id=s.id) AS present
                FROM sessions s ORDER BY s.id DESC
            """)]

    def result(self, session_id):
        with self.database.connect() as db:
            result = dict(self._session(db, session_id))
            rows = [dict(r) for r in db.execute("""
                SELECT r.student_id,r.student_code,r.display_name,r.manual_override,
                  a.first_seen_at,a.source,
                  CASE WHEN a.id IS NULL THEN 'absent' ELSE 'present' END AS status
                FROM session_roster r LEFT JOIN attendance a
                  ON a.session_id=r.session_id AND a.student_id=r.student_id
                WHERE r.session_id=? ORDER BY r.display_name
            """, (session_id,))]
            events = [dict(r) for r in db.execute("""
                SELECT id,student_id,event_type,created_at,note FROM attendance_events
                WHERE session_id=? ORDER BY id DESC
            """, (session_id,))]
        present = sum(r["status"] == "present" for r in rows)
        corrected = len({e["student_id"] for e in events if e["event_type"].startswith("manual_")})
        result.update(expected=len(rows), present=present, absent=len(rows)-present,
                      corrected=corrected, students=rows, events=events)
        return result

    @staticmethod
    def _student(db, student_id):
        r = db.execute("SELECT * FROM students WHERE id=? AND active=1", (student_id,)).fetchone()
        if not r:
            raise DomainError("Student not found.", 404)
        return r

    @staticmethod
    def _session(db, session_id, open_only=False):
        r = db.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        if not r:
            raise DomainError("Session not found.", 404)
        if open_only and r["status"] != "open":
            raise DomainError("This session is finalized.", 409)
        return r

    @staticmethod
    def _event(db, session_id, student_id, event_type, note=""):
        db.execute("INSERT INTO attendance_events(session_id,student_id,event_type,created_at,note) VALUES(?,?,?,?,?)",
                   (session_id, student_id, event_type, now(), note))
