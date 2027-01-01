"""Read and update Codex' config.toml. Only the `mcp_servers` entries that
differ are rewritten; comments, order and every other table stay as they are."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import tomlkit
from mcprack_client.write import atomic_write_text
from tomlkit.exceptions import TOMLKitError
from tomlkit.items import InlineTable

SERVERS = "mcp_servers"


def _parse(path: Path):
    text = path.read_text(encoding="utf-8-sig") if path.is_file() else ""
    try:
        return tomlkit.parse(text)
    except TOMLKitError as exc:
        raise ValueError(f"invalid TOML in {path}: {exc}") from exc


def load(path: Path) -> dict[str, Any]:
    return _parse(path).unwrap()


def _without_empty_servers(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if not (key == SERVERS and value == {})}


def _remove(document, servers: dict[str, Any]):
    """The document without the servers that are not in `servers`."""
    for name in [name for name in document.get(SERVERS, {}) if name not in servers]:
        del document[SERVERS][name]
        # tomlkit loses track of a table split by other tables after a removal;
        # parsing again keeps the next one from failing.
        document = tomlkit.parse(tomlkit.dumps(document))
    return document


def _apply(document, servers: dict[str, Any]) -> None:
    if SERVERS not in document:
        if not servers:
            return
        document[SERVERS] = tomlkit.table(is_super_table=True)
    table = document[SERVERS]
    for name, entry in servers.items():
        if name not in table:
            new = tomlkit.inline_table() if isinstance(table, InlineTable) else tomlkit.table()
            new.update(entry)
            if not isinstance(new, InlineTable):
                new.add(tomlkit.nl())  # keep the next table apart
            table[name] = new
            continue
        current = table[name]
        old = current.unwrap()
        if old == entry:
            continue
        for key in [key for key in old if key not in entry]:
            del current[key]
        for key, value in entry.items():
            if key not in old or old[key] != value:
                current[key] = value


def write(path: Path, data: dict[str, Any], signature: Any) -> None:
    document = _parse(path)
    servers = data.get(SERVERS, {})
    # Never replace the file with something that does not read back as intended,
    # whatever tomlkit makes of an unusual layout.
    try:
        document = _remove(document, servers)
        _apply(document, servers)
        text = tomlkit.dumps(document)
        written = tomlkit.parse(text).unwrap()
    except Exception:
        written = None
    if written is None or _without_empty_servers(written) != _without_empty_servers(data):
        raise SystemExit(
            f"{path} could not be updated safely (unusual TOML layout of {SERVERS}) - nothing was written"
        )
    atomic_write_text(path, text, backup=True, expect_signature=signature)
