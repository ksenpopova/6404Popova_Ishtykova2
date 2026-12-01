"""Постоянный inbox: Rabbit ACK после commit, клиентский ACK после отображения."""

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path


class Inbox:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self.connection() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS inbox (
                sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT UNIQUE NOT NULL, recipient TEXT NOT NULL,
                payload TEXT NOT NULL, acknowledged INTEGER NOT NULL DEFAULT 0
            )""")
            db.execute("CREATE INDEX IF NOT EXISTS pending_recipient ON inbox(recipient, acknowledged)")

    @contextmanager
    def connection(self):
        connection = sqlite3.connect(self.path, timeout=10)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def save(self, event):
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO inbox(event_id,recipient,payload) VALUES(?,?,?)",
                       (event["event_id"], event["recipient"], json.dumps(event, ensure_ascii=False)))

    def pending(self, recipient):
        with self.connection() as db:
            row = db.execute("""SELECT payload FROM inbox WHERE recipient=? AND acknowledged=0
                                ORDER BY sequence LIMIT 1""", (recipient,)).fetchone()
        return json.loads(row[0]) if row else None

    def acknowledge(self, recipient, event_id):
        with self.connection() as db:
            db.execute("UPDATE inbox SET acknowledged=1 WHERE event_id=? AND recipient=?",
                       (event_id, recipient))
