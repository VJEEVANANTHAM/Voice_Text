import sqlite3
from contextlib import closing, contextmanager
from threading import Lock

import chromadb
from fastapi import HTTPException


class Store:
    def __init__(self, root):
        root.mkdir(parents=True, exist_ok=True)
        self.path = root / "history.sqlite3"
        self.locks = [Lock() for _ in range(64)]
        self.client = chromadb.PersistentClient(path=str(root / "chroma"))
        self.index = self.client.get_or_create_collection(
            name="resumes_minilm_v1", embedding_function=None
        )
        with self.connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session TEXT PRIMARY KEY, chunks INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                    salt BLOB NOT NULL, password_hash BLOB NOT NULL,
                    session TEXT UNIQUE REFERENCES sessions ON DELETE SET NULL
                );
                CREATE TABLE IF NOT EXISTS logins (
                    token TEXT PRIMARY KEY, user_id INTEGER REFERENCES users ON DELETE CASCADE,
                    expires REAL NOT NULL
                );
                CREATE TABLE IF NOT EXISTS daily_usage (
                    user_id INTEGER REFERENCES users ON DELETE CASCADE, day TEXT NOT NULL,
                    input_token INTEGER NOT NULL, output_token INTEGER NOT NULL,
                    cache_token INTEGER NOT NULL, cost_usd REAL NOT NULL,
                    unpriced INTEGER NOT NULL, missing INTEGER NOT NULL,
                    PRIMARY KEY(user_id,day)
                );
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY, session TEXT REFERENCES sessions ON DELETE CASCADE,
                    mode TEXT NOT NULL, input TEXT NOT NULL, response TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS recent ON turns(session, mode, id);
            """)

    @contextmanager
    def connection(self):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.execute("PRAGMA foreign_keys = ON")
            db.row_factory = sqlite3.Row
            yield db

    @contextmanager
    def active(self, session):
        # Serialize generation and deletion without holding a SQL transaction over HTTP.
        with self.locks[int(session[:2], 16) % len(self.locks)]:
            with self.connection() as db:
                row = db.execute("SELECT chunks FROM sessions WHERE session=?", (session,)).fetchone()
            if not row:
                raise HTTPException(401, "Unknown or deleted session.")
            yield row["chunks"]

    def register(self, session, count, user_id):
        with self.connection() as db:
            db.execute("INSERT INTO sessions VALUES (?, ?)", (session, count))

            if not db.execute("UPDATE users SET session=? WHERE id=? AND session IS NULL",
                              (session, user_id)).rowcount:
                raise HTTPException(409, "Delete your current resume first.")

    def recent(self, session, mode):
        with self.connection() as db:
            rows = db.execute(
                "SELECT input, response FROM turns WHERE session=? AND mode=? ORDER BY id DESC LIMIT 6",
                (session, mode),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def append(self, session, mode, message, response):
        with self.connection() as db:
            db.execute(
                "INSERT INTO turns(session, mode, input, response) VALUES (?, ?, ?, ?)",
                (session, mode, message, response),
            )
            db.execute(
                """DELETE FROM turns WHERE session=? AND mode=? AND id NOT IN
                (SELECT id FROM turns WHERE session=? AND mode=? ORDER BY id DESC LIMIT 6)""",
                (session, mode, session, mode),
            )

    def delete(self, session):
        self.index.delete(where={"session": session})
        with self.connection() as db:
            db.execute("DELETE FROM sessions WHERE session=?", (session,))
