"""Environment, keys and config files. Keys never leave the server."""
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(__file__).resolve().parent / "config"


def load_env(path=ROOT / ".env"):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, sep, value = line.partition("=")
        if sep and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def config(name):
    """Read on every call, so edits apply without a restart."""
    return json.loads((CONFIG / f"{name}.json").read_text(encoding="utf-8"))
