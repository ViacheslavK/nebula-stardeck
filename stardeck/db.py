"""SQLite storage for the registry. A single file, standard library only, no dependencies."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    id           INTEGER PRIMARY KEY,
    full_name    TEXT NOT NULL UNIQUE COLLATE NOCASE,   -- owner/repo
    url          TEXT NOT NULL,
    description  TEXT NOT NULL DEFAULT '',
    language     TEXT NOT NULL DEFAULT '',
    license      TEXT NOT NULL DEFAULT '',
    stars        INTEGER NOT NULL DEFAULT 0,
    is_archived  INTEGER NOT NULL DEFAULT 0,
    pushed_at    TEXT NOT NULL DEFAULT '',              -- ISO 8601 from GitHub
    starred_at   TEXT,                                  -- when you starred it (if known)
    source       TEXT NOT NULL,                         -- list | starred
    decision     TEXT NOT NULL DEFAULT 'pending'
                 CHECK (decision IN ('pending', 'keep', 'review', 'drop')),
    notes        TEXT NOT NULL DEFAULT '',
    added_at     TEXT NOT NULL,
    synced_at    TEXT
);

CREATE TABLE IF NOT EXISTS categories (
    id    INTEGER PRIMARY KEY,
    name  TEXT NOT NULL UNIQUE COLLATE NOCASE
);

CREATE TABLE IF NOT EXISTS repo_categories (
    repo_id      INTEGER NOT NULL REFERENCES repos(id) ON DELETE CASCADE,
    category_id  INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE,
    PRIMARY KEY (repo_id, category_id)
);

CREATE TABLE IF NOT EXISTS meta (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()
    return conn


def slug_from_url(text: str) -> str | None:
    """Accepts 'https://github.com/owner/repo[/...]', 'github.com/owner/repo' or 'owner/repo'."""
    s = text.strip().removesuffix("/")
    if not s:
        return None
    for prefix in ("https://github.com/", "http://github.com/", "https://www.github.com/", "github.com/"):
        if s.lower().startswith(prefix):
            s = s[len(prefix):]
            break
    parts = s.removesuffix(".git").split("/")
    if len(parts) < 2 or not parts[0] or not parts[1]:
        return None
    return f"{parts[0]}/{parts[1]}"


def add_repo(conn: sqlite3.Connection, full_name: str, source: str, starred_at: str | None = None) -> bool:
    """Adds a repository. Returns True if it was new."""
    cur = conn.execute(
        "INSERT OR IGNORE INTO repos (full_name, url, source, starred_at, added_at) VALUES (?, ?, ?, ?, ?)",
        (full_name, f"https://github.com/{full_name}", source, starred_at, now_iso()),
    )
    return cur.rowcount == 1
