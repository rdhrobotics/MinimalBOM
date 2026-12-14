"""Persistent configuration and custom Package Size overrides."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import os
from pathlib import Path
from typing import Dict


def get_config_path() -> Path:
    """Return platform-appropriate config JSON path for the plugin."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        cfg_dir = Path(base) / "rdhrobotics_minimalbom"
    else:
        base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        cfg_dir = Path(base) / "rdhrobotics_minimalbom"
    return cfg_dir / "config.json"


@dataclass
class PluginConfig:
    """Saved UI preferences and custom footprint-to-size overrides."""

    exclude_from_bom: bool = True
    exclude_dnp: bool = True
    exclude_mechanical: bool = False
    tht_label: str = "Through Hole"
    smd_label: str = "SMD"
    ic_as_separate: bool = False
    sort_mode: str = "package_ref"
    open_after_export: bool = True
    size_overrides: Dict[str, str] = field(default_factory=dict)


def load_config(path: Path | None = None) -> PluginConfig:
    """Load configuration from disk, returning defaults if missing or invalid."""
    cfg_path = path or get_config_path()
    if not cfg_path.exists():
        return PluginConfig()
    try:
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return PluginConfig()
        defaults = asdict(PluginConfig())
        merged = {**defaults, **{k: v for k, v in data.items() if k in defaults}}
        if not isinstance(merged.get("size_overrides"), dict):
            merged["size_overrides"] = {}
        return PluginConfig(**merged)
    except Exception:
        return PluginConfig()


def save_config(cfg: PluginConfig, path: Path | None = None) -> None:
    """Persist configuration safely to disk."""
    cfg_path = path or get_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(
        json.dumps(asdict(cfg), indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
