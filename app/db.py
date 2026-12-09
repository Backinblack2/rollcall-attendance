from contextlib import contextmanager
from pathlib import Path
import sqlite3

SCHEMA = """
CREATE TABLE IF NOT EXISTS students (
 id INTEGER PRIMARY KEY AUTOINCREMENT, student_code TEXT NOT NULL UNIQUE,
 display_name TEXT NOT NULL, created_at TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
 consent_at TEXT
);
CREATE TABLE IF NOT EXISTS face_templates (
 id INTEGER PRIMARY KEY AUTOINCREMENT, student_id INTEGER NOT NULL REFERENCES students(id),
 embedding_json TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, status TEXT NOT NULL CHECK(status IN ('open','closed')),
 started_at TEXT NOT NULL, ended_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS one_open_session ON sessions(status) WHERE status='open';
CREATE TABLE IF NOT EXISTS session_roster (
 session_id INTEGER NOT NULL REFERENCES sessions(id),
 student_id INTEGER NOT NULL REFERENCES students(id),
 student_code TEXT NOT NULL, display_name TEXT NOT NULL,
 manual_override TEXT CHECK(manual_override IN ('present','absent')),
 PRIMARY KEY(session_id,student_id)
);
CREATE TABLE IF NOT EXISTS attendance (
 id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL REFERENCES sessions(id),
 student_id INTEGER NOT NULL REFERENCES students(id), first_seen_at TEXT NOT NULL,
 source TEXT NOT NULL CHECK(source IN ('ai','manual')),
 UNIQUE(session_id,student_id)
);
CREATE TABLE IF NOT EXISTS attendance_events (
 id INTEGER PRIMARY KEY AUTOINCREMENT, session_id INTEGER NOT NULL REFERENCES sessions(id),
 student_id INTEGER REFERENCES students(id), event_type TEXT NOT NULL,
 created_at TEXT NOT NULL, note TEXT NOT NULL DEFAULT ''
);
"""

class Database:
    def __init__(self, path: Path):
        self.path = Path(path)

    def initialize(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript(SCHEMA)
            db.execute("PRAGMA journal_mode=WAL")

    @contextmanager
    def connect(self, write=False):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def reset(self):
        with self.connect(write=True) as db:
            if db.execute("SELECT 1 FROM sessions WHERE status='open'").fetchone():
                raise ValueError("Finalize the open session before deleting data.")
            for table in ("attendance_events", "attendance", "session_roster",
                          "sessions", "face_templates", "students"):
                db.execute(f"DELETE FROM {table}")
        with self.connect() as db:
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            db.execute("VACUUM")
