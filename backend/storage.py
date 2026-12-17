"""SQLite for attempts and interaction events. Audio is never stored."""
import json
import sqlite3
import threading
import time
from pathlib import Path


class Store:
    def __init__(self, path):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS attempts (id TEXT PRIMARY KEY, learner TEXT, exercise TEXT, created REAL, data TEXT);
            CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY, learner TEXT, attempt TEXT, type TEXT, created REAL, data TEXT);
        """)

    def _run(self, sql, args=()):
        with self.lock, self.db:
            return self.db.execute(sql, args).fetchall()

    def save_attempt(self, attempt_id, learner, exercise, data, created=None):
        self._run("INSERT OR REPLACE INTO attempts VALUES (?,?,?,?,?)",
                  (attempt_id, learner, exercise, created or time.time(), json.dumps(data, ensure_ascii=False)))

    def attempt(self, attempt_id, learner):
        rows = self._run("SELECT exercise, created, data FROM attempts WHERE id=? AND learner=?", (attempt_id, learner))
        return {"id": attempt_id, "exercise": rows[0][0], "created": rows[0][1], **json.loads(rows[0][2])} if rows else None

    def history(self, learner, exclude=None):
        rows = self._run("SELECT id, exercise, created, data FROM attempts WHERE learner=? ORDER BY created", (learner,))
        return [{"id": r[0], "exercise": r[1], "created": r[2], **json.loads(r[3])} for r in rows if r[0] != exclude]

    def add_event(self, learner, attempt, kind, data):
        self._run("INSERT INTO events (learner, attempt, type, created, data) VALUES (?,?,?,?,?)",
                  (learner, attempt, kind, time.time(), json.dumps(data, ensure_ascii=False)))

    def events(self, learner):
        rows = self._run("SELECT attempt, type, created, data FROM events WHERE learner=? ORDER BY id", (learner,))
        return [{"attempt": r[0], "type": r[1], "created": r[2], "data": json.loads(r[3])} for r in rows]

    def delete_attempt(self, attempt_id, learner):
        if not self.attempt(attempt_id, learner):
            return False
        self._run("DELETE FROM attempts WHERE id=? AND learner=?", (attempt_id, learner))
        self._run("DELETE FROM events WHERE attempt=? AND learner=?", (attempt_id, learner))
        return True
