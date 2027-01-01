# mcprack-sync-codex

Set up [OpenAI Codex](https://github.com/openai/codex) from a
[mcprack](https://github.com/VitexSoftware/mcprack) catalog in one step:

- the MCP servers you selected in mcprack → `[mcp_servers.*]` in `~/.codex/config.toml`
- the token they refer to → `MCPRACK_TOKEN` in `~/.codex/.env`
- the Agent Skills you selected → `~/.agents/skills`

`$CODEX_HOME` is honoured, as Codex does. The CLI, the IDE extension and the
ChatGPT desktop app share this configuration.

The mcprack LLM gateway is not set up: Codex talks to model providers only over
the Responses API, which the gateway does not offer.

## Install and set up

Codex itself is installed separately, see its documentation.

```bash
sudo apt install mcprack-sync-codex
# a personal API token from mcprack (Account → API tokens) with the scopes
# config:read and proxy:access
mcprack-sync-codex configure --url https://mcprack.example.com   # asks for the token
mcprack-sync-codex sync
codex mcp list
```

`proxy:access` is needed because Codex reaches the MCP servers through
mcprack's relay with this token. The "Client sync tool" preset does not include
it; use "Client sync tool on an OAuth instance" or pick the scopes by hand.

Settings live in `~/.config/mcprack/client.env` (shared with the other
`mcprack-sync-*` tools). On a trusted private network with plain `http://` use
`configure --allow-insecure`.

## Sync

```bash
mcprack-sync-codex sync
mcprack-sync-codex sync --group NAME    # register this server group
mcprack-sync-codex sync --dry-run
mcprack-sync-codex status
```

Restart Codex after a sync.

- Only the `mcp_servers` entries mcprack manages are touched; your own servers
  stay. On a managed entry, what *you* set - `enabled`, `required`, timeouts,
  `enabled_tools`, `disabled_tools`, approval modes, `tools`, `scopes`,
  `oauth` - is kept. `--group` decides `enabled` again.
- Comments, order and all other tables in `config.toml` are preserved. Comment
  lines directly after a server that gets removed, before the next table, belong
  to it and go with it (the previous file stays in `config.toml.bak`).

## Security

- `config.toml` holds no secrets, only the name `MCPRACK_TOKEN`. The value is in
  `.env`, written with mode `0600`; so is the `.bak` copy made before a change.
- Everything mcprack sends is validated first: no `command`/`args`/`env`, same
  origin as `MCPRACK_URL`, and no token variable other than `MCPRACK_TOKEN`;
  otherwise nothing is written.

## Agent Skills

A skill directory you made yourself is never overwritten or removed. Skip skills
with `sync --no-skills`. Scripts inside skills are programs your agent may run,
so they are synced only after `mcprack-sync-codex configure --allow-skill-scripts`.

## Server groups

Only the mcprack server groups you choose are registered, one entry
`mcprack-<group>` per group (create groups at `<mcprack>/groups`).

```bash
mcprack-sync-codex sync                 # asks which groups, then for confirmation
mcprack-sync-codex sync --group NAME    # no questions; repeatable
```

The choice is remembered. Unattended runs use it and never add a group by
themselves; without a confirmed choice they change nothing. After a sync in a
terminal you are offered the hourly systemd user timer.

## Automatic updates

```bash
systemctl --user enable --now mcprack-sync-codex.timer
```

## Windows

In PowerShell:

```powershell
winget install --id astral-sh.uv -e
```

Then in a new PowerShell window, where `uv` is on `PATH`:

```powershell
uv tool install mcprack-sync-codex
uvx mcprack-sync-codex configure --url https://mcprack.example.com
uvx mcprack-sync-codex sync
```

`configure` asks for your personal API token; do not put it on the command line.
A `sync` in a terminal offers an hourly scheduled task. To remove it:

```powershell
schtasks /Delete /TN mcprack-sync-codex /F
```

- Synced configuration: `%USERPROFILE%\.codex\config.toml` (or `%CODEX_HOME%`)
- Tool settings, including the token: `%USERPROFILE%\.config\mcprack\client.env`

These files are protected by the permissions of your user profile; there are no
Unix file modes on Windows.

## License

MIT
