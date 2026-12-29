"""Generates the local HTML page and runs a small server (127.0.0.1 only) for the UI and its API."""

from __future__ import annotations

import json
import os
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config, db, services

TEMPLATE_PATH = config.PKG_DIR / "web" / "index.html"
STATE_MARKER = "/*__STATE__*/null"


def build_site() -> Path:
    """Writes <data>/site/index.html with the initial state embedded (also works via file://)."""
    cfg = config.load()
    conn = db.connect(config.DB_PATH)
    try:
        state = services.build_state(conn, cfg)
    finally:
        conn.close()
    payload = json.dumps(state, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE_PATH.read_text(encoding="utf-8").replace(STATE_MARKER, payload)
    config.SITE_DIR.mkdir(parents=True, exist_ok=True)
    out = config.SITE_DIR / "index.html"
    out.write_text(html, encoding="utf-8")
    return out


# ---- API ------------------------------------------------------------------

def _need_int(body: dict, key: str) -> int:
    value = body.get(key)
    if not isinstance(value, int):
        raise ValueError(f"field '{key}' must be an integer")
    return value


def api_import_urls(conn, body):
    return services.import_urls(conn, str(body.get("urls", "")))


def api_import_starred(conn, body):
    cfg = config.load()
    count = int(body.get("count") or cfg["triage_batch_size"])
    return services.import_starred(conn, count)


def api_decision(conn, body):
    services.set_decision(conn, _need_int(body, "repo_id"), str(body.get("decision", "")))
    return {"ok": True}


def api_categorize(conn, body):
    from_id = body.get("from_category_id")
    services.categorize(
        conn,
        _need_int(body, "repo_id"),
        _need_int(body, "category_id"),
        move=bool(body.get("move")),
        from_category_id=int(from_id) if from_id else None,
    )
    return {"ok": True}


def api_repo_categories_remove(conn, body):
    conn.execute(
        "DELETE FROM repo_categories WHERE repo_id = ? AND category_id = ?",
        (_need_int(body, "repo_id"), _need_int(body, "category_id")),
    )
    conn.commit()
    return {"ok": True}


def api_categories_create(conn, body):
    name = str(body.get("name", "")).strip()
    if not name:
        raise ValueError("category name is empty")
    conn.execute("INSERT OR IGNORE INTO categories (name) VALUES (?)", (name,))
    conn.commit()
    return {"ok": True}


def api_categories_delete(conn, body):
    cat_id = _need_int(body, "category_id")
    cfg = config.load()
    keys = services.tab_keys(conn, cfg)
    # Repositories that belonged only to this category and were already triaged as 'keep' move to 'review'.
    conn.execute(
        """UPDATE repos SET decision = 'review'
           WHERE decision = 'keep'
             AND id IN (SELECT repo_id FROM repo_categories WHERE category_id = ?)
             AND id NOT IN (SELECT repo_id FROM repo_categories WHERE category_id != ?)""",
        (cat_id, cat_id),
    )
    conn.execute("DELETE FROM categories WHERE id = ?", (cat_id,))
    conn.commit()
    config.save_settings({"tab_order": [k for k in keys if k != f"cat:{cat_id}"]})
    return {"ok": True}


def api_tab_order(conn, body):
    order = body.get("order")
    if not isinstance(order, list) or not all(isinstance(x, str) for x in order):
        raise ValueError("order must be a list of tab keys")
    known = set(services.tab_keys(conn, config.load()))
    clean: list[str] = []
    for key in order:
        if key in known and key not in clean:
            clean.append(key)
    config.save_settings({"tab_order": clean})
    return {"ok": True}


def api_config(conn, body):
    allowed = {"triage_batch_size": int, "stale_months": int}
    updates = {}
    for key, caster in allowed.items():
        if key in body:
            value = caster(body[key])
            if value < 1:
                raise ValueError(f"{key} must be greater than zero")
            updates[key] = value
    config.save_settings(updates)
    return {"ok": True}


ROUTES = {
    "/api/import-urls": api_import_urls,
    "/api/import-starred": api_import_starred,
    "/api/decision": api_decision,
    "/api/categorize": api_categorize,
    "/api/repo-categories/remove": api_repo_categories_remove,
    "/api/categories": api_categories_create,
    "/api/categories/delete": api_categories_delete,
    "/api/config/tab-order": api_tab_order,
    "/api/config": api_config,
}


class Handler(BaseHTTPRequestHandler):
    server_version = "NebulaStarDeck"

    def log_message(self, format, *args):  # noqa: A002 - signature of the base class
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                   "application/json; charset=utf-8")

    def do_GET(self):  # noqa: N802
        if self.path in ("/", "/index.html"):
            page = config.SITE_DIR / "index.html"
            if not page.exists():
                build_site()
            return self._send(200, page.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/state":
            cfg = config.load()
            conn = db.connect(config.DB_PATH)
            try:
                return self._json(200, services.build_state(conn, cfg))
            finally:
                conn.close()
        self._json(404, {"error": "not found"})

    def do_POST(self):  # noqa: N802
        handler = ROUTES.get(self.path)
        if handler is None:
            return self._json(404, {"error": "not found"})
        length = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
            if not isinstance(body, dict):
                raise ValueError("expected a JSON object")
        except (json.JSONDecodeError, ValueError) as exc:
            return self._json(400, {"error": f"invalid request: {exc}"})
        conn = db.connect(config.DB_PATH)
        try:
            result = handler(conn, body)
            return self._json(200, result if result is not None else {"ok": True})
        except Exception as exc:  # show the error in the UI instead of crashing
            return self._json(400, {"error": str(exc)})
        finally:
            conn.close()


def serve(open_browser: bool = False) -> None:
    cfg = config.load()
    build_site()
    port = int(cfg["serve_port"])
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print(f"Data folder: {config.DATA_DIR}")
    if not os.environ.get("STARDECK_DATA_DIR"):
        print("! STARDECK_DATA_DIR is not set, using the default data folder. "
              "Check that this is the folder you expect.")
    print(f"Nebula StarDeck: {url}  (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
