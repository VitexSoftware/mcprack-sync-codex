"""mcprack-sync-codex end to end against a fake mcprack on loopback."""

import os
import json
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

try:
    import tomllib
except ImportError:  # Python 3.10
    import tomli as tomllib

from mcprack_client import config as client_config
from mcprack_client.write import file_signature
from mcprack_sync_codex import __main__ as tool
from mcprack_sync_codex import tomlio

ORIGINAL = """\
# my codex settings
model = "gpt-5" # keep me

[mcp_servers.node_repl]
command = "node"

[plugins."a@b"]
enabled = true
"""


class FakeMcprack:
    def __init__(self):
        self.config = {}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                body = json.dumps({"ok": True, "data": {"filename": "x.json", "config": outer.config}}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.servers("zabbix")

    def entry(self, name, **extra):
        return {"url": f"{self.url}/proxy/mcp/{name}", "bearer_token_env_var": "MCPRACK_TOKEN", **extra}

    def servers(self, *names):
        self.config = {"mcp_servers": {name: self.entry(name) for name in names}}


@pytest.fixture(autouse=True)
def no_skills(monkeypatch):
    """No skills selected; the real request would go out to the network."""
    monkeypatch.setattr("mcprack_client.cli.fetch_skills", lambda *a, **k: [])


@pytest.fixture
def env(tmp_path, monkeypatch):
    fake = FakeMcprack()
    home = tmp_path / "codex"
    home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(home))
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "user"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(client_config, "system_config_path", lambda: tmp_path / "none")
    monkeypatch.setenv("MCPRACK_URL", fake.url)
    monkeypatch.setenv("MCPRACK_TOKEN", "mcr_tok")
    yield fake, home
    fake.server.shutdown()


def _text(home):
    return (home / "config.toml").read_text()


def _servers(home):
    return tomllib.loads(_text(home)).get("mcp_servers", {})


def _mode(path):
    return stat.S_IMODE(path.stat().st_mode)


def test_fresh_install(env):
    fake, home = env
    assert tool.main(["sync"]) == 0
    assert _servers(home) == {"zabbix": fake.entry("zabbix")}
    assert "MCPRACK_TOKEN=mcr_tok\n" in (home / ".env").read_text()
    assert "mcr_tok" not in _text(home)
    assert os.name == "nt" or _mode(home / ".env") == 0o600 and _mode(home / "config.toml") == 0o600


def test_second_sync_changes_nothing(env):
    fake, home = env
    tool.main(["sync"])
    before = {p.name: p.stat().st_mtime_ns for p in home.iterdir()}
    assert tool.main(["sync"]) == 0
    assert {p.name: p.stat().st_mtime_ns for p in home.iterdir()} == before


def test_keeps_the_rest_and_removes_only_managed(env):
    fake, home = env
    (home / "config.toml").write_text(ORIGINAL)
    fake.servers("zabbix", "netbox")
    assert tool.main(["sync"]) == 0
    assert set(_servers(home)) == {"node_repl", "zabbix", "netbox"}
    fake.servers("zabbix")
    assert tool.main(["sync"]) == 0
    assert set(_servers(home)) == {"node_repl", "zabbix"}
    for line in ORIGINAL.splitlines():
        assert line in _text(home)
    assert (home / "config.toml.bak").exists()


def test_dry_run_writes_nothing(env):
    fake, home = env
    assert tool.main(["sync", "--dry-run"]) == 0
    assert list(home.iterdir()) == []


@pytest.mark.parametrize("extra", [
    {"bearer_token_env_var": "AWS_SECRET_ACCESS_KEY"},
    {"enabled": "yes"},
    {"command": "sh"},
])
def test_refuses_answer(env, extra):
    fake, home = env
    fake.config["mcp_servers"]["zabbix"].update(extra)
    assert tool.main(["sync"]) == 3
    assert list(home.iterdir()) == []


def test_answer_without_servers_removes_nothing(env):
    fake, home = env
    tool.main(["sync"])
    before = _text(home)
    fake.config = {"mcpServers": {}}
    with pytest.raises(SystemExit):
        tool.main(["sync"])
    assert _text(home) == before


def test_user_settings_survive_and_preset_enables(env):
    fake, home = env
    tool.main(["sync"])
    path = home / "config.toml"
    path.write_text(_text(home).replace("url =", "enabled = false\nstartup_timeout_sec = 30\nurl ="))
    fake.config["mcp_servers"]["zabbix"]["enabled"] = True
    assert tool.main(["sync"]) == 0
    assert _servers(home)["zabbix"]["enabled"] is False
    assert tool.main(["sync", "--preset", "g"]) == 0
    assert _servers(home)["zabbix"]["enabled"] is True
    assert _servers(home)["zabbix"]["startup_timeout_sec"] == 30


def test_missing_codex_home(env, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "nowhere"))
    with pytest.raises(SystemExit):
        tool.main(["sync"])
    assert not (tmp_path / "nowhere").exists()


SPLIT = """\
[mcp_servers.a]
url = "u"

[plugins.x]
enabled = true

[mcp_servers.b]
url = "u"

[features]
y = true
"""


@pytest.mark.parametrize("keep", [{}, {"a"}, {"b"}])
def test_removal_from_split_tables(tmp_path, keep):
    path = tmp_path / "config.toml"
    path.write_text(SPLIT)
    data = tomlio.load(path)
    data["mcp_servers"] = {name: data["mcp_servers"][name] for name in keep}
    tomlio.write(path, data, file_signature(path))
    written = tomllib.loads(path.read_text())
    assert set(written.get("mcp_servers", {})) == set(keep)
    assert written["plugins"] == {"x": {"enabled": True}} and written["features"] == {"y": True}
