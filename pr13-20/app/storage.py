from contextlib import contextmanager, closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import time

class Storage:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, expires REAL, value TEXT);
                CREATE TABLE IF NOT EXISTS budget (day TEXT PRIMARY KEY, calls INTEGER NOT NULL);
            """)

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            yield db

    def healthy(self):
        try:
            with self.connect() as db:
                db.execute("SELECT calls FROM budget LIMIT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def reserve(self, limit):
        day = datetime.now(timezone.utc).date().isoformat()
        with self.connect() as db:
            cursor = db.execute("""
                INSERT INTO budget VALUES (?, 1)
                ON CONFLICT(day) DO UPDATE SET calls=calls+1 WHERE calls < ?
            """, (day, limit))
            return cursor.rowcount == 1

    def get(self, key):
        with self.connect() as db:
            row = db.execute("SELECT value FROM cache WHERE key=? AND expires>?", (key, time.time())).fetchone()
            return row[0] if row else None

    def put(self, key, value, ttl):
        with self.connect() as db:
            db.execute("DELETE FROM cache WHERE expires<=?", (time.time(),))
            db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?)", (key, time.time()+ttl, value))
