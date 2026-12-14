"""SQLite persistence, schema initialization, and simple parameterized helpers."""
import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path(os.environ.get("QA_DATA_DIR", "./data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True)
DATABASE = DATA_DIR / "qa.sqlite3"
LOCK = threading.RLock()


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def ident():
    return str(uuid.uuid4())


@contextmanager
def connection():
    db = sqlite3.connect(str(DATABASE), timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA busy_timeout=30000")
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def one(sql, args=()):
    with connection() as db:
        row = db.execute(sql, args).fetchone()
        return dict(row) if row else None


def many(sql, args=()):
    with connection() as db:
        return [dict(x) for x in db.execute(sql, args).fetchall()]


def execute(sql, args=()):
    with LOCK, connection() as db:
        return db.execute(sql, args).rowcount


def insert(table, values):
    keys = list(values)
    marks = ",".join("?" for _ in keys)
    execute("INSERT INTO " + table + " (" + ",".join(keys) + ") VALUES (" + marks + ")", tuple(values[k] for k in keys))
    return values


def dumps(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=str)


def loads(value, default=None):
    try:
        return json.loads(value) if value else default
    except (ValueError, TypeError):
        return default


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
 id TEXT PRIMARY KEY, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
 role TEXT NOT NULL CHECK(role IN ('viewer','analyst','operator','admin')),
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
 token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id),
 expires_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, base_url TEXT NOT NULL,
 description TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS discoveries (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 status TEXT NOT NULL, started_at TEXT NOT NULL, finished_at TEXT,
 pages_json TEXT NOT NULL DEFAULT '[]', error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS test_cases (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 discovery_id TEXT REFERENCES discoveries(id), page_url TEXT NOT NULL,
 title TEXT NOT NULL, feature TEXT NOT NULL, steps_json TEXT NOT NULL,
 expected TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'draft',
 created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 build_label TEXT NOT NULL, scope TEXT NOT NULL, status TEXT NOT NULL,
 started_at TEXT NOT NULL, finished_at TEXT, summary_json TEXT NOT NULL DEFAULT '{}',
 baseline_id TEXT, error TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS case_results (
 id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
 case_id TEXT NOT NULL REFERENCES test_cases(id), status TEXT NOT NULL,
 duration_ms INTEGER NOT NULL, actual_json TEXT NOT NULL,
 evidence_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS defects (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 fingerprint TEXT NOT NULL, title TEXT NOT NULL, severity TEXT NOT NULL DEFAULT 'medium',
 state TEXT NOT NULL DEFAULT 'open', first_seen TEXT NOT NULL,
 last_seen TEXT NOT NULL, run_id TEXT NOT NULL, details_json TEXT NOT NULL,
 UNIQUE(application_id,fingerprint)
);
CREATE TABLE IF NOT EXISTS environments (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 name TEXT NOT NULL, base_url TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS test_data (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 name TEXT NOT NULL, content_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
 id TEXT PRIMARY KEY, application_id TEXT NOT NULL REFERENCES applications(id),
 name TEXT NOT NULL, interval_minutes INTEGER NOT NULL,
 build_prefix TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 1,
 next_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_logs (
 id TEXT PRIMARY KEY, at TEXT NOT NULL, actor TEXT NOT NULL,
 action TEXT NOT NULL, details_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ai_reports (run_id TEXT PRIMARY KEY REFERENCES runs(id), content_json TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_runs_app ON runs(application_id,started_at);
CREATE INDEX IF NOT EXISTS ix_cases_app ON test_cases(application_id);
CREATE INDEX IF NOT EXISTS ix_results_run ON case_results(run_id);
"""


def initialize():
    with LOCK, connection() as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)


def audit(actor, action, details=None):
    insert("audit_logs", {
        "id": ident(), "at": now(), "actor": actor,
        "action": action, "details_json": dumps(details or {})
    })
