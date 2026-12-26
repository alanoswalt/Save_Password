"""Non-sensitive UI preferences persisted next to application data."""

from __future__ import annotations

import json
import os
from pathlib import Path

from app.paths import DATA_DIR


def _preferences_path(data_dir: os.PathLike[str] | str | None = None) -> Path:
    base = Path(data_dir) if data_dir is not None else DATA_DIR
    return base / "preferences.json"


def load_last_username(data_dir: os.PathLike[str] | str | None = None) -> str:
    """Return the last signed-in username, or an empty string if unavailable."""
    path = _preferences_path(data_dir)
    if not path.is_file():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    username = data.get("last_username")
    return username if isinstance(username, str) else ""


def save_last_username(
    username: str,
    data_dir: os.PathLike[str] | str | None = None,
) -> None:
    """Persist only the last signed-in username (never any password or key)."""
    path = _preferences_path(data_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        existing: dict = {}
        if path.is_file():
            try:
                parsed = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    existing = parsed
            except (OSError, ValueError):
                existing = {}
        existing["last_username"] = username
        path.write_text(json.dumps(existing, indent=2), encoding="utf-8")
    except OSError:
        pass
