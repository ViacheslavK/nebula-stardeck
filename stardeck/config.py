"""Шляхи та налаштування.

Код (stardeck/defaults.json) комітиться разом з кодом.
Дані (база, згенерований HTML, settings.json з порядком вкладок і персональними налаштуваннями)
живуть у папці даних. Її задає змінна середовища STARDECK_DATA_DIR. За замовчуванням це <repo>/data.
Папка даних має власний git-репозиторій (приватний) і створюється при першому запуску.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

PKG_DIR = Path(__file__).resolve().parent
REPO_DIR = PKG_DIR.parent
DATA_DIR = Path(os.environ.get("STARDECK_DATA_DIR") or REPO_DIR / "data").expanduser().resolve()
DB_PATH = DATA_DIR / "stardeck.db"
SITE_DIR = DATA_DIR / "site"
SETTINGS_PATH = DATA_DIR / "settings.json"
DEFAULTS_PATH = PKG_DIR / "defaults.json"


def load() -> dict:
    cfg = json.loads(DEFAULTS_PATH.read_text(encoding="utf-8"))
    if SETTINGS_PATH.exists():
        cfg.update(json.loads(SETTINGS_PATH.read_text(encoding="utf-8")))
    cfg.setdefault("category_order", [])
    return cfg


def save_settings(updates: dict) -> None:
    settings: dict = {}
    if SETTINGS_PATH.exists():
        settings = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    settings.update(updates)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    SETTINGS_PATH.write_text(json.dumps(settings, indent=2, ensure_ascii=False), encoding="utf-8")
