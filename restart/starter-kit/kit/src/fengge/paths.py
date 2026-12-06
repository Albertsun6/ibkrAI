from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
DEFAULT_YAML = CONFIG_DIR / "default.yaml"
SRC_DIR = ROOT / "src"
DATA_DIR = ROOT / "data"
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"


def ensure_runtime_dirs(data_dir: Path | None = None) -> Path:
    base = data_dir or DATA_DIR
    (base / "logs").mkdir(parents=True, exist_ok=True)
    (base / "runtime").mkdir(parents=True, exist_ok=True)
    return base
