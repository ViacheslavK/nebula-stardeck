"""Business logic: imports, metadata sync, and the state served to the UI."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta, timezone

from . import github
from .db import add_repo, now_iso, slug_from_url

VALID_DECISIONS = ("pending", "keep", "review", "drop")
SPECIAL_TABS = ("none", "review")  # built-in tabs: "Without category" and "Review"


def sync_repos(conn: sqlite3.Connection, names: list[str]) -> list[str]:
    """Refreshes metadata from GitHub. Archived repositories without a decision get 'review'.
    Returns a list of errors (not found, network problems, ...) and does not stop at the first one."""
    errors: list[str] = []
    for name in names:
        try:
            m = github.repo_meta(name)
        except github.GhError as exc:
            errors.append(f"{name}: {exc}")
            continue
        conn.execute(
            """UPDATE repos
               SET url = ?, description = ?, language = ?, license = ?, stars = ?,
                   is_archived = ?, pushed_at = ?, synced_at = ?
               WHERE full_name = ?""",
            (
                m["url"], m["description"], m["language"], m["license"], m["stars"],
                int(m["is_archived"]), m["pushed_at"], now_iso(), name,
            ),
        )
        if m["is_archived"]:
            conn.execute(
                "UPDATE repos SET decision = 'review' WHERE full_name = ? AND decision = 'pending'",
                (name,),
            )
        conn.commit()
    return errors


def import_urls(conn: sqlite3.Connection, text: str) -> dict:
    added, skipped, invalid = [], 0, []
    for line in text.splitlines():
        if not line.strip():
            continue
        slug = slug_from_url(line)
        if slug is None:
            invalid.append(line.strip())
            continue
        if add_repo(conn, slug, source="list"):
            added.append(slug)
        else:
            skipped += 1
    conn.commit()
    errors = sync_repos(conn, added)
    return {"added": added, "skipped": skipped, "invalid": invalid, "errors": errors}


def import_starred(conn: sqlite3.Connection, count: int) -> dict:
    """Takes the next `count` GitHub stars that are not in the registry yet (newest first)."""
    starred = github.starred_repos()
    known = {row["full_name"].lower() for row in conn.execute("SELECT full_name FROM repos")}
    fresh = [s for s in starred if s["full_name"].lower() not in known]
    batch = fresh[:count]
    added = []
    for s in batch:
        if add_repo(conn, s["full_name"], source="starred", starred_at=s["starred_at"]):
            added.append(s["full_name"])
    conn.commit()
    errors = sync_repos(conn, added)
    return {"added": added, "remaining": len(fresh) - len(batch), "errors": errors}


def set_decision(conn: sqlite3.Connection, repo_id: int, decision: str) -> None:
    if decision not in VALID_DECISIONS:
        raise ValueError(f"unknown decision: {decision}")
    conn.execute("UPDATE repos SET decision = ? WHERE id = ?", (decision, repo_id))
    conn.commit()


def categorize(conn: sqlite3.Connection, repo_id: int, category_id: int,
               move: bool = False, from_category_id: int | None = None) -> None:
    """Adds a category. A 'pending' or 'review' repository becomes 'keep' after categorization."""
    conn.execute(
        "INSERT OR IGNORE INTO repo_categories (repo_id, category_id) VALUES (?, ?)",
        (repo_id, category_id),
    )
    if move and from_category_id and from_category_id != category_id:
        conn.execute(
            "DELETE FROM repo_categories WHERE repo_id = ? AND category_id = ?",
            (repo_id, from_category_id),
        )
    conn.execute(
        "UPDATE repos SET decision = 'keep' WHERE id = ? AND decision IN ('pending', 'review')",
        (repo_id,),
    )
    conn.commit()


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def ordered_tab_keys(categories: list[dict], cfg: dict) -> list[str]:
    """Order of all tabs: 'cat:<id>' for categories, 'none' and 'review' for the built-in tabs.
    Stored in settings.json as tab_order. If it does not exist yet, the older category_order
    (category names) is used, and the built-in tabs go to the end."""
    default = [f"cat:{c['id']}" for c in sorted(categories, key=lambda c: c["name"].lower())]
    default += list(SPECIAL_TABS)
    saved = cfg.get("tab_order")
    if not saved:
        by_name = {c["name"]: c["id"] for c in categories}
        saved = [f"cat:{by_name[n]}" for n in cfg.get("category_order", []) if n in by_name]
    keys = [k for k in saved if k in default]
    keys += [k for k in default if k not in keys]
    return keys


def tab_keys(conn: sqlite3.Connection, cfg: dict) -> list[str]:
    cats = [dict(r) for r in conn.execute("SELECT id, name FROM categories")]
    return ordered_tab_keys(cats, cfg)


def build_state(conn: sqlite3.Connection, cfg: dict) -> dict:
    """Full state for the UI: repositories with flags, categories, tab order, and settings."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=30 * int(cfg["stale_months"]))

    links: dict[int, list[int]] = {}
    for row in conn.execute("SELECT repo_id, category_id FROM repo_categories"):
        links.setdefault(row["repo_id"], []).append(row["category_id"])

    repos = []
    for row in conn.execute("SELECT * FROM repos ORDER BY full_name COLLATE NOCASE"):
        d = dict(row)
        pushed = _parse_iso(d["pushed_at"])
        d["is_archived"] = bool(d["is_archived"])
        d["is_stale"] = bool(pushed and pushed < cutoff)
        d["category_ids"] = links.get(d["id"], [])
        repos.append(d)

    categories = [dict(r) for r in conn.execute("SELECT id, name FROM categories ORDER BY name COLLATE NOCASE")]
    order = ordered_tab_keys(categories, cfg)

    return {
        "repos": repos,
        "categories": categories,
        "tab_order": order,
        "config": {
            "triage_batch_size": cfg["triage_batch_size"],
            "stale_months": cfg["stale_months"],
        },
    }
