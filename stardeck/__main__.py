"""Command-line interface: python -m stardeck <command>"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import config, db, server, services
from .services import sync_repos


def _print_result(res: dict) -> None:
    for name in res.get("added", []):
        print(f"  + {name}")
    if "skipped" in res:
        print(f"  already in the registry: {res['skipped']}")
    for line in res.get("invalid", []):
        print(f"  ! not recognized: {line}")
    if "remaining" in res:
        print(f"  unimported stars left: {res['remaining']}")
    for err in res.get("errors", []):
        print(f"  ! {err}")


def cmd_import_file(conn, cfg, args) -> None:
    text = Path(args.path).read_text(encoding="utf-8-sig")
    _print_result(services.import_urls(conn, text))


def cmd_import_starred(conn, cfg, args) -> None:
    count = args.count or cfg["triage_batch_size"]
    print(f"Taking up to {count} new stars...")
    _print_result(services.import_starred(conn, count))


def cmd_sync(conn, cfg, args) -> None:
    names = [r["full_name"] for r in conn.execute("SELECT full_name FROM repos ORDER BY full_name")]
    print(f"Syncing {len(names)} repositories...")
    errors = sync_repos(conn, names)
    print(f"Done. Errors: {len(errors)}")
    for err in errors:
        print(f"  ! {err}")


def cmd_list(conn, cfg, args) -> None:
    from datetime import datetime, timedelta, timezone

    cutoff = datetime.now(timezone.utc) - timedelta(days=30 * cfg["stale_months"])
    query = "SELECT * FROM repos"
    params: tuple = ()
    if args.decision:
        query += " WHERE decision = ?"
        params = (args.decision,)
    query += " ORDER BY decision, full_name COLLATE NOCASE"
    for r in conn.execute(query, params):
        flags = []
        if r["is_archived"]:
            flags.append("ARCHIVED")
        pushed = r["pushed_at"]
        if pushed and datetime.fromisoformat(pushed.replace("Z", "+00:00")) < cutoff:
            flags.append("stale")
        print(f"{r['decision']:8} {r['stars']:>7}  {r['full_name']:45} {pushed[:10]:10} {' '.join(flags)}")


def cmd_build(conn, cfg, args) -> None:
    print(f"Generated: {server.build_site()}")


def cmd_serve(conn, cfg, args) -> None:
    server.serve(open_browser=args.open)


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass

    parser = argparse.ArgumentParser(prog="stardeck", description="Nebula StarDeck: a local registry for GitHub stars")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="create the database and the data folder")

    p = sub.add_parser("import-file", help="import URLs from a text file (one per line)")
    p.add_argument("path")

    p = sub.add_parser("import-starred", help="take the next batch of GitHub stars")
    p.add_argument("--count", type=int, help="batch size (default: from config)")

    sub.add_parser("sync", help="refresh metadata for all repositories from GitHub")

    p = sub.add_parser("list", help="show the registry in the terminal")
    p.add_argument("--decision", choices=list(services.VALID_DECISIONS))

    sub.add_parser("build", help="generate the local HTML page")

    p = sub.add_parser("serve", help="start the local web UI")
    p.add_argument("--open", action="store_true", help="open the browser")

    args = parser.parse_args(argv)
    cfg = config.load()
    conn = db.connect(config.DB_PATH)
    handlers = {
        "init": lambda c, g, a: print(f"Database ready: {config.DB_PATH}"
                                      + ("" if os.environ.get("STARDECK_DATA_DIR")
                                         else "\n! STARDECK_DATA_DIR is not set, using the default data folder")),
        "import-file": cmd_import_file,
        "import-starred": cmd_import_starred,
        "sync": cmd_sync,
        "list": cmd_list,
        "build": cmd_build,
        "serve": cmd_serve,
    }
    try:
        handlers[args.cmd](conn, cfg, args)
    except Exception as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
