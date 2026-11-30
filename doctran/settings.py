"""Persistent, user-scoped DocTran settings."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_SETTINGS: dict[str, Any] = {
    "tools": {
        "pandoc": "",
        "dwg2dxf": "",
        "dxf2dwg": "",
        "pdf_engine": "",
    },
    "conversion": {
        "default_output_directory": "",
        "markdown_encoding": "utf-8",
    },
    "gui": {
        "default_input_directory": "",
        "remember_last_input_directory": True,
    },
}


def settings_path() -> Path:
    override = os.environ.get("DOCTRAN_SETTINGS_FILE")
    if override:
        return Path(override).expanduser().resolve()
    base = os.environ.get("APPDATA")
    if base:
        return Path(base) / "DocTran" / "settings.json"
    return Path.home() / ".config" / "doctran" / "settings.json"


def _merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _merge(result[key], value)
        elif key in result:
            result[key] = copy.deepcopy(value)
    return result


def load_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.is_file():
        return copy.deepcopy(DEFAULT_SETTINGS)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"Unable to read settings '{path}': {error}") from error
    if not isinstance(payload, dict):
        raise ValueError(f"Settings '{path}' must contain a JSON object.")
    return _merge(DEFAULT_SETTINGS, payload)


def save_settings(settings: dict[str, Any]) -> Path:
    normalized = _merge(DEFAULT_SETTINGS, settings)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
    return path


def get_setting(settings: dict[str, Any], dotted_key: str) -> Any:
    value: Any = settings
    for part in dotted_key.split("."):
        if not isinstance(value, dict) or part not in value:
            raise KeyError(dotted_key)
        value = value[part]
    return value


def set_setting(settings: dict[str, Any], dotted_key: str, raw_value: str) -> None:
    parts = dotted_key.split(".")
    current: Any = settings
    for part in parts[:-1]:
        if not isinstance(current, dict) or part not in current:
            raise KeyError(dotted_key)
        current = current[part]
    key = parts[-1]
    if not isinstance(current, dict) or key not in current:
        raise KeyError(dotted_key)
    existing = current[key]
    if isinstance(existing, bool):
        lowered = raw_value.lower()
        if lowered not in {"true", "false", "1", "0"}:
            raise ValueError(f"'{dotted_key}' requires true/false.")
        current[key] = lowered in {"true", "1"}
    elif existing is None or isinstance(existing, str):
        current[key] = raw_value
    else:
        raise ValueError(f"Unsupported setting type for '{dotted_key}'.")


def reset_settings() -> Path:
    return save_settings(DEFAULT_SETTINGS)


def resolved_tool(name: str, settings: dict[str, Any] | None = None) -> str:
    current = settings if settings is not None else load_settings()
    configured = str(current["tools"].get(name, "")).strip()
    return configured or name
