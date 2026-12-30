"""Local configuration: where the private firmware archive lives.

Resolution order (highest first): explicit --archive flag > OPENVELOCITY_ARCHIVE
env var > config.local.toml (cwd or repo root, gitignored) > built-in default.
The default only exists to make this workstation usable; other machines must
set their own path. No archive content is ever copied into this repository.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # pragma: no cover - py<3.11
    tomllib = None  # type: ignore[assignment]

DEFAULT_ARCHIVE = "D:/Projects/velocityone-firmware"
CONFIG_FILENAME = "config.local.toml"


def _load_toml(path: Path) -> dict:
    if tomllib is None:
        # Python 3.10 has no tomllib. Say so rather than silently ignoring the file.
        print(
            f"openvelocity: {path} ignored: reading it needs Python 3.11 or newer; "
            "use --archive or OPENVELOCITY_ARCHIVE instead",
            file=sys.stderr,
        )
        return {}
    try:
        with open(path, "rb") as fh:
            return tomllib.load(fh)
    except (OSError, ValueError):
        return {}


def resolve_archive(flag_value: str | None = None, cwd: str | None = None) -> str:
    """Return the archive path per resolution order. Never requires the path to exist."""
    if flag_value:
        return flag_value
    env = os.environ.get("OPENVELOCITY_ARCHIVE")
    if env:
        return env
    base = Path(cwd or os.getcwd())
    for candidate in (base, *base.parents):
        cfg = candidate / CONFIG_FILENAME
        if cfg.exists():
            data = _load_toml(cfg)
            value = data.get("archive_path")
            if value:
                return str(value)
    # repo-root fallback relative to this source file (src/openvelocity/config.py)
    repo_root = Path(__file__).resolve().parents[2]
    cfg = repo_root / CONFIG_FILENAME
    if cfg.exists():
        value = _load_toml(cfg).get("archive_path")
        if value:
            return str(value)
    return DEFAULT_ARCHIVE


def archive_error(path: str) -> str | None:
    """Human-readable problem with an archive path, or None if it looks usable."""
    p = Path(path)
    if not p.exists():
        return f"archive not found: {p}"
    if not (p / "MANIFEST.txt").exists():
        return f"archive has no MANIFEST.txt: {p}"
    if not (p / "firmware").exists():
        return f"archive has no firmware/ directory: {p}"
    return None
