from __future__ import annotations

import json
import subprocess
import sys

import pytest
import tomlkit

from taiq_cli.mcp_harness import config_path, list_config, manage
from taiq_cli.mcp_tools import select


@pytest.fixture
def auth_profile(tmp_path, monkeypatch):
    from taiq_cli.config import ConfigStore

    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path / "taiq"))
    ConfigStore().set_profile("local", token="test-token", datalab_token="test-datalab-token")


@pytest.mark.parametrize("harness", ["codex", "claude", "pi", "opencode", "agy"])
def test_harness_add_update_remove_selected_tools(tmp_path, harness, auth_profile):
    result = manage("add", harness, tmp_path, "datalab", "fs.list,job,ep.get", "local")
    assert result["tools"] > 3
    assert result["proto"] == "http"
    path = config_path(harness, tmp_path)
    assert path.is_file()
    assert list_config(harness, tmp_path)[0]["toolsets"] == ["fs.list", "job", "endpoint.get"]

    manage("update", harness, tmp_path, "datalab", "+registry,-job,+fs.get", "local")
    assert list_config(harness, tmp_path)[0]["toolsets"] == ["fs.list", "endpoint.get", "registry", "fs.get"]
    manage("rm", harness, tmp_path, "datalab", "fs.list", "local")
    assert "fs.list" not in list_config(harness, tmp_path)[0]["toolsets"]
    manage("rm", harness, tmp_path, "datalab", None, "local")
    assert list_config(harness, tmp_path) == []


def test_toolset_rejects_other_service_and_unknown_tool():
    with pytest.raises(ValueError):
        select("taiq", ["job"])
    with pytest.raises(ValueError):
        select("datalab", ["fs.no-such-tool"])
    job = select("datalab", ["job.list"])["job.list"]
    assert job.schema()["properties"]["registry_id"]["default"] == "native"
    assert job.route({}) == "/api/jobs/native/jobs"


def test_fs_group_exposes_file_folder_and_table_operations():
    tools = select("taiq", ["fs"])
    assert {"fs.list", "fs.get", "fs.upload", "fs.mkdir", "fs.rmdir",
            "fs.table-query", "fs.table-export", "fs.repository-clone"} <= set(tools)
    assert tools["fs.upload"].schema()["required"] == ["file", "kind"]


def test_stdio_bridge_lists_only_selected_tools():
    process = subprocess.Popen(
        [sys.executable, "-m", "taiq_cli.mcp_bridge", "--service", "datalab",
         "--profile", "local", "--toolset", "fs.list,job.get,ep.get"],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        text=True,
    )
    assert process.stdin and process.stdout
    process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                                    "params": {"protocolVersion": "2025-03-26"}}) + "\n")
    process.stdin.write(json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}) + "\n")
    process.stdin.flush()
    assert json.loads(process.stdout.readline())["result"]["serverInfo"]["name"] == "taiq-datalab"
    names = {tool["name"] for tool in json.loads(process.stdout.readline())["result"]["tools"]}
    assert names == {"fs.list", "job.get", "endpoint.get"}
    process.stdin.close()
    assert process.wait(timeout=5) == 0


def test_bridge_calls_selected_rest_route(monkeypatch, tmp_path):
    import asyncio
    from taiq_cli import mcp_bridge

    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path))
    calls = []

    class Client:
        def __init__(self, profile, service):
            assert service == "datalab"

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            pass

        async def request(self, method, path, *, params=None, data=None):
            calls.append((method, path, params, data))
            return {"ok": True}

    monkeypatch.setattr(mcp_bridge, "TaiqClient", Client)
    tool = select("datalab", ["ep.get"])["endpoint.get"]
    assert asyncio.run(mcp_bridge._call("datalab", "local", tool, {"endpoint_id": "a/b"})) == {"ok": True}
    assert calls == [("GET", "/api/endpoints/a%2Fb", {}, None)]


def test_click_mcp_example(tmp_path, monkeypatch, auth_profile):
    from click.testing import CliRunner
    from taiq_cli.cli import main

    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path / "taiq"))
    workdir = tmp_path / "project"
    workdir.mkdir()
    result = CliRunner().invoke(main, ["-P", "local", "mcp", "add", "-a", "codex",
                                       "-w", str(workdir), "-s", "datalab", "-t", "fs,job,ep"])
    assert result.exit_code == 0, result.output
    assert list_config("codex", workdir)[0]["toolsets"] == ["fs", "job", "endpoint"]
    switched = CliRunner().invoke(main, ["-P", "local", "mcp", "update", "-a", "codex",
                                         "-w", str(workdir), "-s", "datalab", "-t", "+fs.get",
                                         "-p", "stdio"])
    assert switched.exit_code == 0, switched.output
    assert list_config("codex", workdir)[0]["proto"] == "stdio"


def test_mcp_tools_list_marks_installed_group_and_individual_tool(tmp_path, monkeypatch, auth_profile):
    from click.testing import CliRunner
    from taiq_cli.cli import main

    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path / "taiq"))
    manage("add", "codex", tmp_path, "datalab", "job,fs.list", "local")
    result = CliRunner().invoke(main, ["mcp", "tools", "ls", "-a", "codex",
                                       "-w", str(tmp_path), "-s", "datalab"])
    assert result.exit_code == 0, result.output
    assert "  * job\n" in result.output
    assert "    * job.list" in result.output
    assert "    * fs.list" in result.output
    assert "  * fs\n" not in result.output
    assert "    * fs.get" not in result.output
    assert "taiq:" not in result.output
    structured = CliRunner().invoke(main, ["mcp", "tools", "ls", "-a", "codex",
                                           "-w", str(tmp_path), "-s", "datalab", "-o", "json"])
    assert structured.exit_code == 0, structured.output
    rows = json.loads(structured.output)
    assert next(row for row in rows if row["tool"] == "fs.list")["installed"] is True
    assert next(row for row in rows if row["tool"] == "fs.get")["installed"] is False


@pytest.mark.parametrize("harness", ["codex", "claude", "pi", "opencode", "agy"])
def test_mcp_add_and_update_preserve_unrelated_harness_config(tmp_path, harness, auth_profile):
    path = config_path(harness, tmp_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if harness == "codex":
        path.write_text('model = "existing-model"\n\n[mcp_servers.other]\ncommand = "other-program"\n',
                        encoding="utf-8")
    else:
        config = {"theme": "existing-theme"}
        if harness == "opencode":
            config["mcp"] = {"servers": {"other": {"type": "local", "command": ["other-program"]}}}
        else:
            config["mcpServers"] = {"other": {"command": "other-program"}}
        path.write_text(json.dumps(config), encoding="utf-8")

    manage("add", harness, tmp_path, "datalab", "fs.list", "local")
    manage("update", harness, tmp_path, "datalab", "+job.list", "local")
    if harness == "codex":
        config = tomlkit.parse(path.read_text(encoding="utf-8"))
        assert config["model"] == "existing-model"
        assert config["mcp_servers"]["other"]["command"] == "other-program"
    else:
        config = json.loads(path.read_text(encoding="utf-8"))
        assert config["theme"] == "existing-theme"
        servers = config["mcp"]["servers"] if harness == "opencode" else config["mcpServers"]
        assert servers["other"]["command"] == (["other-program"] if harness == "opencode" else "other-program")


def test_codex_home_and_add_overwrite_replace_only_taiq_entry(tmp_path, monkeypatch, auth_profile):
    from click.testing import CliRunner
    from taiq_cli.cli import main

    codex_home = tmp_path / "CodexHome"
    codex_home.mkdir()
    monkeypatch.setenv("CODEX_HOME", str(codex_home))
    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path / "taiq"))
    config = codex_home / "config.toml"
    config.write_text('model = "existing-model"\n\n[mcp_servers.other]\ncommand = "other-program"\n',
                      encoding="utf-8")
    assert config_path("codex", None) == config
    runner = CliRunner()
    add = lambda *extra: runner.invoke(main, ["-P", "local", "mcp", "add", "-a", "codex", "-t", "fs", *extra])
    assert add().exit_code == 0
    assert add().exit_code != 0
    overwrite = runner.invoke(main, ["-P", "local", "mcp", "add", "-a", "codex", "-t", "chat", "-W"])
    assert overwrite.exit_code == 0, overwrite.output
    assert list_config("codex", None)[0]["toolsets"] == ["chat"]
    content = tomlkit.parse(config.read_text(encoding="utf-8"))
    assert content["model"] == "existing-model"
    assert content["mcp_servers"]["other"]["command"] == "other-program"
    assert content["mcp_servers"]["taiq-taiq"]["default_tools_approval_mode"] == "writes"
    assert content["mcp_servers"]["taiq-taiq"]["tools"]["chat.list"]["approval_mode"] == "approve"


@pytest.mark.parametrize("harness", ["codex", "claude", "pi", "opencode", "agy"])
def test_http_default_and_stdio_override(tmp_path, harness, auth_profile):
    manage("add", harness, tmp_path, "datalab", "fs.list,job,ep.get", "local")
    path = config_path(harness, tmp_path)
    document = tomlkit.parse(path.read_text(encoding="utf-8")) if harness == "codex" else json.loads(path.read_text(encoding="utf-8"))
    entries = document["mcp_servers"] if harness == "codex" else (
        document["mcp"]["servers"] if harness == "opencode" else document["mcpServers"])
    entry = entries["taiq-datalab"]
    url = entry.get("serverUrl") or entry.get("url")
    assert str(url).startswith("http://127.0.0.1:8282/api/mcp-selected?")
    assert "toolset=fs.list%2Cjob%2Cendpoint.get" in url
    headers = entry["http_headers"] if harness == "codex" else entry["headers"]
    assert headers["Authorization"] == "Bearer test-datalab-token"
    if harness == "codex":
        assert entry["default_tools_approval_mode"] == "writes"
        assert entry["tools"]["fs.list"]["approval_mode"] == "approve"
        assert "fs.rm" not in entry["tools"]
    assert list_config(harness, tmp_path)[0]["proto"] == "http"

    manage("update", harness, tmp_path, "datalab", "+fs.get", "local")
    assert list_config(harness, tmp_path)[0]["proto"] == "http"
    manage("update", harness, tmp_path, "datalab", "-fs.get", "local", proto="stdio")
    assert list_config(harness, tmp_path)[0]["proto"] == "stdio"
    if harness == "codex":
        stdio = tomlkit.parse(path.read_text(encoding="utf-8"))["mcp_servers"]["taiq-datalab"]
        assert stdio["default_tools_approval_mode"] == "writes"
        assert stdio["tools"]["fs.list"]["approval_mode"] == "approve"
