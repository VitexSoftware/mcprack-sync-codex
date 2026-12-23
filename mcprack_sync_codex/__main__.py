"""mcprack-sync-codex: OpenAI Codex's MCP servers from mcprack."""

from __future__ import annotations

import argparse
import sys
from typing import Any

from mcprack_client.cli import run_cli

from . import tomlio
from .envfile import set_env
from .paths import config_path, env_path, skills_dir

TOKEN_VARIABLE = "MCPRACK_TOKEN"
# What mcprack may put into an entry besides `url` (and the `type` added below).
REMOTE_KEYS = frozenset({"url", "type", "bearer_token_env_var", "enabled"})
# Per-server settings the user makes in Codex: a sync never overrides them.
KEEP_LOCAL = frozenset({
    "enabled", "required", "startup_timeout_sec", "tool_timeout_sec", "enabled_tools",
    "disabled_tools", "default_tools_approval_mode", "tools", "supports_parallel_tool_calls",
    "scopes", "oauth", "oauth_resource",
})


class Sync:
    """One run: what the server list needs, remembered for after the merge."""

    def __init__(self) -> None:
        self.needs_token = False

    def prepare(self, remote: dict[str, Any], settings: Any) -> dict[str, Any]:
        """Refuse what the shared validation does not check, and add the `type`
        it requires (Codex entries carry none)."""
        servers = remote.get("mcp_servers")
        if not isinstance(servers, dict):
            # Never let an unexpected answer look like "no servers selected",
            # which would remove every managed one.
            raise SystemExit(f"mcprack: the answer from {settings.url} has no mcp_servers - nothing was written")
        prepared = {}
        for name, entry in servers.items():
            if isinstance(entry, dict):
                problems = [key for key in entry if key not in REMOTE_KEYS]
                # Any other variable would let the server read a secret out of
                # the user's environment: Codex sends its value as the token.
                if "bearer_token_env_var" in entry and entry["bearer_token_env_var"] != TOKEN_VARIABLE:
                    problems.append("bearer_token_env_var names another variable")
                if "enabled" in entry and not isinstance(entry["enabled"], bool):
                    problems.append("enabled is not a boolean")
                entry = {"type": "http", **entry}
                # An unknown key makes the shared validation refuse the answer.
                entry.update({f"refused: {problem}": True for problem in problems})
            prepared[name] = entry
        return {**remote, "mcp_servers": prepared}

    def transform(self, remote: dict[str, Any], settings: Any) -> dict[str, Any]:
        servers = {
            name: {key: value for key, value in entry.items() if key != "type"}
            for name, entry in remote["mcp_servers"].items()
        }
        self.needs_token = any("bearer_token_env_var" in entry for entry in servers.values())
        return {**remote, "mcp_servers": servers}

    def after(self, args: argparse.Namespace, settings: Any) -> int:
        try:
            if self.needs_token:
                path = env_path()
                for name in set_env(path, {TOKEN_VARIABLE: settings.token}, dry_run=args.dry_run):
                    print(f"{'would set' if args.dry_run else 'set'}:       {name} in {path}")
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if not args.dry_run:
            print("note:      restart Codex to pick up the changes")
        return 0


def _switches_group(argv: list[str]) -> bool:
    return any(arg == "--preset" or arg.startswith("--preset=") for arg in argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    sync = Sync()
    return run_cli(
        prog="mcprack-sync-codex",
        description=(
            "Keep OpenAI Codex in sync with mcprack: the MCP servers you selected (config.toml), "
            "their token in .env, and your Agent Skills. Honours CODEX_HOME."
        ),
        tool="codex",
        api_client="codex",
        # The sync has a token: ask for it on OAuth instances too, or the
        # entries arrive without credentials.
        auth="token",
        servers_key="mcp_servers",
        resolve_config_path=config_path,
        argv=argv,
        extra_keys=frozenset({"bearer_token_env_var", "enabled"}),
        # Switching a server group has to be able to turn a server on again.
        keep_local_keys=KEEP_LOCAL - {"enabled"} if _switches_group(argv) else KEEP_LOCAL,
        load_config=tomlio.load,
        write_config=tomlio.write,
        prepare_remote=sync.prepare,
        transform_remote=sync.transform,
        after_sync=sync.after,
        resolve_skills_dir=skills_dir,
    )


if __name__ == "__main__":
    raise SystemExit(main())
