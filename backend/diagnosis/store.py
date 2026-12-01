"""Local SQLite storage for experiments; the database is git-ignored."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path


DEFAULT_DB = Path(__file__).resolve().parents[2] / "data/experiments/role4.sqlite3"


class ExperimentStore:
    def __init__(self, path: Path = DEFAULT_DB) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS experiments "
                "(experiment_id TEXT PRIMARY KEY, session_id TEXT NOT NULL, method TEXT NOT NULL, "
                "created_at TEXT NOT NULL, payload TEXT NOT NULL)"
            )

    def save(self, record: dict) -> None:
        with sqlite3.connect(self.path) as db:
            db.execute(
                "INSERT INTO experiments (experiment_id, session_id, method, created_at, payload) "
                "VALUES (?, ?, ?, ?, ?)",
                (record["experiment_id"], record["session_id"], record["method"],
                 record["created_at"], json.dumps(record, ensure_ascii=False)),
            )

    def list(self, session_id: str | None = None) -> list[dict]:
        with sqlite3.connect(self.path) as db:
            if session_id:
                rows = db.execute("SELECT payload FROM experiments WHERE session_id=? ORDER BY created_at, rowid",
                                  (session_id,)).fetchall()
            else:
                rows = db.execute("SELECT payload FROM experiments ORDER BY created_at, rowid").fetchall()
        return [json.loads(row[0]) for row in rows]
