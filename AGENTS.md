# mcprack-sync-codex

Sync of MCP servers and Agent Skills from mcprack into OpenAI Codex. Shared
behaviour (API, validation, merge, skills) lives in `../mcprack-client`; keep
only Codex specifics here.

- Codex refuses unknown keys in `[mcp_servers.*]`; never write one.
- `config.toml` belongs to the user: `tomlio.py` changes only managed entries.
- The shared validation does not check values of extra keys: `Sync.prepare` does.
- Tests: `python3 -m pytest` with `mcprack-client` installed; never touch the
  real `~/.codex` or `~/.agents`.
