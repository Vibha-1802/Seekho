"""SQLite for attempts, interaction events and progress comparisons. Audio is never stored here."""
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
            CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, learner TEXT, attempt TEXT, game TEXT, status TEXT,
                                              rank INTEGER, created REAL, offered_at REAL, session TEXT, level TEXT,
                                              finding TEXT, content TEXT, rounds TEXT);
            CREATE TABLE IF NOT EXISTS comparisons (id INTEGER PRIMARY KEY, learner TEXT, attempt TEXT, other TEXT,
                                                    kind TEXT, created REAL, data TEXT);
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

    def save_comparison(self, learner, attempt, other, kind, data):
        """kind: "previous" or "first". Linked to both attempt IDs."""
        self._run("DELETE FROM comparisons WHERE learner=? AND attempt=? AND kind=?", (learner, attempt, kind))
        self._run("INSERT INTO comparisons (learner, attempt, other, kind, created, data) VALUES (?,?,?,?,?,?)",
                  (learner, attempt, other, kind, time.time(), json.dumps(data, ensure_ascii=False)))

    def comparisons(self, learner, attempt=None):
        rows = self._run("SELECT attempt, other, kind, created, data FROM comparisons WHERE learner=?"
                         + (" AND attempt=?" if attempt else "") + " ORDER BY id", (learner, attempt) if attempt else (learner,))
        return [{"attempt": r[0], "other": r[1], "kind": r[2], "created": r[3], **json.loads(r[4])} for r in rows]

    # Games live in their own table, never in attempts, so history() and comparisons never see them.
    # status: pending | offered | later | playing | done | skipped | dropped
    GAME_FIELDS = ("id", "learner", "attempt", "game", "status", "rank", "created", "offered_at", "session", "level",
                   "finding", "content", "rounds")

    def _game(self, row):
        g = dict(zip(self.GAME_FIELDS, row))
        for k in ("finding", "content", "rounds"):
            g[k] = json.loads(g[k]) if g[k] else None
        g["source"] = (g["finding"] or {}).get("source", {})
        return g

    def add_game(self, game_id, learner, attempt, game, rank, level, finding):
        self._run("INSERT INTO games (id, learner, attempt, game, status, rank, created, level, finding, rounds) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", (game_id, learner, attempt, game, "pending", rank, time.time(), level,
                                                   json.dumps(finding, ensure_ascii=False), "[]"))

    def games(self, learner, statuses=None):
        rows = self._run(f"SELECT {', '.join(self.GAME_FIELDS)} FROM games WHERE learner=? ORDER BY created", (learner,))
        out = [self._game(r) for r in rows]
        return [g for g in out if not statuses or g["status"] in statuses]

    def game(self, game_id, learner):
        rows = self._run(f"SELECT {', '.join(self.GAME_FIELDS)} FROM games WHERE id=? AND learner=?", (game_id, learner))
        return self._game(rows[0]) if rows else None

    def update_game(self, game_id, learner, **fields):
        for k in ("finding", "content", "rounds"):
            if k in fields:
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._run(f"UPDATE games SET {sets} WHERE id=? AND learner=?", (*fields.values(), game_id, learner))

    def delete_attempt(self, attempt_id, learner):
        if not self.attempt(attempt_id, learner):
            return False
        self._run("DELETE FROM attempts WHERE id=? AND learner=?", (attempt_id, learner))
        self._run("DELETE FROM events WHERE attempt=? AND learner=?", (attempt_id, learner))
        self._run("DELETE FROM comparisons WHERE learner=? AND (attempt=? OR other=?)", (learner, attempt_id, attempt_id))
        self._run("DELETE FROM games WHERE learner=? AND attempt=?", (learner, attempt_id))
        return True

    def delete_learner(self, learner):
        """Everything for one learner: attempts, events and comparisons."""
        count = len(self._run("SELECT id FROM attempts WHERE learner=?", (learner,)))
        for table in ("attempts", "events", "comparisons", "games"):
            self._run(f"DELETE FROM {table} WHERE learner=?", (learner,))
        return count
