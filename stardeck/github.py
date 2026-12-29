"""Thin wrappers around the GitHub CLI (`gh`).

Calls `gh` without a shell (shell=False), so it behaves the same on Windows, macOS and Linux.
"""

from __future__ import annotations

import json
import subprocess


class GhError(RuntimeError):
    pass


def _gh_json(args: list[str]):
    try:
        proc = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
    except FileNotFoundError as exc:
        raise GhError("GitHub CLI (gh) not found in PATH. Install it from https://cli.github.com") from exc
    if proc.returncode != 0:
        raise GhError(proc.stderr.strip() or f"gh {' '.join(args)} failed with exit code {proc.returncode}")
    return json.loads(proc.stdout)


_NO_LICENSE = {"", "NOASSERTION", "OTHER"}


def repo_meta(full_name: str) -> dict:
    d = _gh_json(["api", f"repos/{full_name}"])
    spdx = (d.get("license") or {}).get("spdx_id") or ""
    return {
        "full_name": d["full_name"],
        "url": d["html_url"],
        "description": d.get("description") or "",
        "language": d.get("language") or "",
        "license": "" if spdx in _NO_LICENSE else spdx,
        "stars": d.get("stargazers_count", 0),
        "is_archived": bool(d.get("archived")),
        "pushed_at": d.get("pushed_at") or "",
    }


def starred_repos() -> list[dict]:
    """All repositories the current user has starred, newest first. Requires `gh auth login`."""
    pages = _gh_json(
        [
            "api",
            "-H", "Accept: application/vnd.github.star+json",
            "--paginate", "--slurp",
            "user/starred",
        ]
    )
    result = []
    for page in pages:
        for item in page:
            repo = item["repo"]
            result.append({
                "full_name": repo["full_name"],
                "starred_at": item.get("starred_at"),
            })
    return result
