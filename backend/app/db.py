"""SQLite persistence. Deliberately boring: one connection, a lock, JSON columns.

Tables
- runs:        one row per prospect run (status, input, working state, final result)
- run_events:  append-only event log per run (drives the live view + audit trail)
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id            TEXT PRIMARY KEY,
    created_at    TEXT NOT NULL,
    updated_at    TEXT NOT NULL,
    status        TEXT NOT NULL,
    mode          TEXT NOT NULL,
    prospect_json TEXT NOT NULL,
    state_json    TEXT NOT NULL DEFAULT '{}',
    current_stage TEXT,
    resume_index  INTEGER,
    error         TEXT,
    duration_ms   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at DESC);

CREATE TABLE IF NOT EXISTS run_events (
    run_id    TEXT NOT NULL,
    seq       INTEGER NOT NULL,
    ts        TEXT NOT NULL,
    type      TEXT NOT NULL,
    stage     TEXT,
    message   TEXT,
    data_json TEXT,
    PRIMARY KEY (run_id, seq)
);
"""


# Every run has this shape from the moment it's created, so the UI can render a queued run (one waiting
# for a free slot behind other runs) without special cases. Live finding: `{}` crashed the run page.
INITIAL_STATE: dict = {"flags": [], "stages": {}, "sources": []}


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


class DB:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.executescript(SCHEMA)
        self._migrate()
        self._lock = threading.Lock()

    def _migrate(self) -> None:
        """Additive, idempotent schema changes for databases created by earlier versions."""
        cols = {r["name"] for r in self._conn.execute("PRAGMA table_info(runs)")}
        if "batch_id" not in cols:
            self._conn.execute("ALTER TABLE runs ADD COLUMN batch_id TEXT")
        self._conn.executescript(
            """
            CREATE INDEX IF NOT EXISTS idx_runs_batch ON runs(batch_id);
            CREATE TABLE IF NOT EXISTS batches (
                id         TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                label      TEXT NOT NULL,
                source     TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    # ---------------------------------------------------------------- runs
    def create_run(self, prospect: dict, mode: str, batch_id: str | None = None) -> str:
        run_id = uuid.uuid4().hex[:12]
        ts = now_iso()
        with self._lock:
            self._conn.execute(
                "INSERT INTO runs (id, created_at, updated_at, status, mode, prospect_json, state_json, batch_id)"
                " VALUES (?,?,?,?,?,?,?,?)",
                (run_id, ts, ts, "queued", mode, json.dumps(prospect), json.dumps(INITIAL_STATE), batch_id),
            )
            self._conn.commit()
        return run_id

    def update_run(self, run_id: str, **fields: Any) -> None:
        if "state" in fields:
            fields["state_json"] = json.dumps(fields.pop("state"), default=str)
        fields["updated_at"] = now_iso()
        cols = ", ".join(f"{k} = ?" for k in fields)
        with self._lock:
            self._conn.execute(f"UPDATE runs SET {cols} WHERE id = ?", (*fields.values(), run_id))
            self._conn.commit()

    def get_run(self, run_id: str) -> dict | None:
        with self._lock:
            row = self._conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return _row_to_run(row) if row else None

    def create_batch(self, label: str, source: str) -> str:
        batch_id = uuid.uuid4().hex[:10]
        with self._lock:
            self._conn.execute(
                "INSERT INTO batches (id, created_at, label, source) VALUES (?,?,?,?)",
                (batch_id, now_iso(), label, source),
            )
            self._conn.commit()
        return batch_id

    def list_batches(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT b.id, b.created_at, b.label, b.source, r.status, COUNT(r.id) AS n "
                "FROM batches b LEFT JOIN runs r ON r.batch_id = b.id "
                "GROUP BY b.id, r.status ORDER BY b.created_at DESC"
            ).fetchall()
        out: dict[str, dict] = {}
        for r in rows:
            b = out.setdefault(
                r["id"],
                {"id": r["id"], "created_at": r["created_at"], "label": r["label"], "source": r["source"],
                 "total": 0, "by_status": {}},
            )  # fmt: skip
            if r["status"]:
                b["by_status"][r["status"]] = r["n"]
                b["total"] += r["n"]
        return list(out.values())

    def list_runs(
        self, status: str | None = None, q: str | None = None, limit: int = 200, batch: str | None = None
    ) -> list[dict]:
        sql, args = "SELECT * FROM runs WHERE 1=1", []
        if batch:
            sql += " AND batch_id = ?"
            args.append(batch)
        if status:
            sql += " AND status = ?"
            args.append(status)
        if q:
            sql += " AND prospect_json LIKE ?"
            args.append(f"%{q}%")
        sql += " ORDER BY created_at DESC LIMIT ?"
        args.append(limit)
        with self._lock:
            rows = self._conn.execute(sql, args).fetchall()
        return [_row_to_run(r) for r in rows]

    def mark_interrupted_runs(self) -> int:
        """On boot, anything still 'running' was killed by a restart."""
        with self._lock:
            cur = self._conn.execute(
                "UPDATE runs SET status='failed', error='Interrupted by server restart', updated_at=? "
                "WHERE status IN ('running','queued')",
                (now_iso(),),
            )
            self._conn.commit()
            return cur.rowcount

    # -------------------------------------------------------------- events
    def append_event(
        self, run_id: str, type_: str, stage: str | None, message: str | None, data: Any
    ) -> dict:
        ts = now_iso()
        with self._lock:
            (seq,) = self._conn.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM run_events WHERE run_id = ?", (run_id,)
            ).fetchone()
            self._conn.execute(
                "INSERT INTO run_events (run_id, seq, ts, type, stage, message, data_json) VALUES (?,?,?,?,?,?,?)",
                (
                    run_id,
                    seq,
                    ts,
                    type_,
                    stage,
                    message,
                    json.dumps(data, default=str) if data is not None else None,
                ),
            )
            self._conn.commit()
        return {
            "run_id": run_id,
            "seq": seq,
            "ts": ts,
            "type": type_,
            "stage": stage,
            "message": message,
            "data": data,
        }

    def list_events(self, run_id: str, after: int = 0) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM run_events WHERE run_id = ? AND seq > ? ORDER BY seq", (run_id, after)
            ).fetchall()
        return [
            {
                "run_id": r["run_id"],
                "seq": r["seq"],
                "ts": r["ts"],
                "type": r["type"],
                "stage": r["stage"],
                "message": r["message"],
                "data": json.loads(r["data_json"]) if r["data_json"] else None,
            }
            for r in rows
        ]


def _row_to_run(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "status": row["status"],
        "mode": row["mode"],
        "prospect": json.loads(row["prospect_json"]),
        "state": json.loads(row["state_json"] or "{}"),
        "current_stage": row["current_stage"],
        "resume_index": row["resume_index"],
        "error": row["error"],
        "duration_ms": row["duration_ms"],
        "batch_id": row["batch_id"],  # column guaranteed by _migrate()
    }
