"""OpenAI Codex paths. Codex keeps its state under ~/.codex, or under
$CODEX_HOME when that is set; like Codex, an empty value counts as unset and a
set one has to be an existing directory. User skills live in ~/.agents/skills."""

from __future__ import annotations

import os
from pathlib import Path


def codex_home() -> Path:
    value = os.environ.get("CODEX_HOME", "")
    if not value:
        return Path.home() / ".codex"
    path = Path(value)
    if not path.is_dir():
        raise SystemExit(f"CODEX_HOME={value} is not an existing directory (Codex refuses it too) - nothing was written")
    return path


def config_path() -> Path:
    return codex_home() / "config.toml"


def env_path() -> Path:
    return codex_home() / ".env"


def skills_dir() -> Path:
    return Path.home() / ".agents" / "skills"
