from __future__ import annotations

import json
import subprocess
import sys

import pytest

from taiq_cli.mcp_harness import config_path, list_config, manage
from taiq_cli.mcp_tools import select


@pytest.mark.parametrize("harness", ["codex", "claude", "pi", "opencode", "agy"])
def test_harness_add_update_remove_selected_tools(tmp_path, harness):
    result = manage("add", harness, tmp_path, "datalab", "fs.list,job,ep.get", "local")
    assert result["tools"] > 3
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


def test_click_mcp_example(tmp_path, monkeypatch):
    from click.testing import CliRunner
    from taiq_cli.cli import main

    monkeypatch.setenv("TAIQ_CONFIG_DIR", str(tmp_path / "taiq"))
    workdir = tmp_path / "project"
    workdir.mkdir()
    result = CliRunner().invoke(main, ["-P", "local", "mcp", "add", "-a", "codex",
                                       "-w", str(workdir), "-s", "datalab", "-t", "fs,job,ep"])
    assert result.exit_code == 0, result.output
    assert list_config("codex", workdir)[0]["toolsets"] == ["fs", "job", "endpoint"]
