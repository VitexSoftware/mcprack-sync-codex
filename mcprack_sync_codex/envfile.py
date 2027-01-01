"""Set variables in Codex' .env, where it keeps its secrets. Only the given
names are touched; other lines and comments stay."""

from __future__ import annotations

import os
import re
from pathlib import Path

from mcprack_client.write import atomic_write_text, file_signature

# Nothing that dotenv would quote, expand or cut off: a value from the server
# must not be able to add another line or variable.
_SAFE_VALUE = re.compile(r"[A-Za-z0-9_.~+/=:-]+")
_LINE = re.compile(r"\s*(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=(.*)")


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def read_env(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    values = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = _LINE.fullmatch(line)
        if match:
            values[match.group(1)] = _unquote(match.group(2))
    return values


def set_env(path: Path, values: dict[str, str], *, dry_run: bool = False) -> list[str]:
    """Return the names that changed (or would change). The file ends up 0600."""
    for name, value in values.items():
        if not _SAFE_VALUE.fullmatch(value):
            raise ValueError(f"{name} contains characters that cannot be stored in {path}")
    signature = file_signature(path)
    current = read_env(path)
    changed = sorted(name for name, value in values.items() if current.get(name) != value)
    if not changed or dry_run:
        return changed
    lines, done = [], set()
    for line in path.read_text(encoding="utf-8-sig").splitlines() if path.is_file() else []:
        match = _LINE.fullmatch(line)
        name = match.group(1) if match else None
        if name in changed:
            if name in done:
                continue  # a repeated definition would override the new value
            line = f"{name}={values[name]}"
            done.add(name)
        lines.append(line)
    lines += [f"{name}={values[name]}" for name in changed if name not in done]
    atomic_write_text(path, "\n".join(lines) + "\n", backup=True, expect_signature=signature)
    os.chmod(os.path.realpath(path), 0o600)
    return changed
