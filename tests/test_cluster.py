import json

import httpx
import yaml
from click.testing import CliRunner

from taiq_cli.cli import main
from taiq_cli.config import ConfigStore


def test_cluster_list_is_compact_and_wide_adds_descriptions(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    response = {"runtimes": [
        {"id": "local", "uuid": "1111-secret-uuid", "name": "Local", "type": "proc",
         "enabled": True, "status": {"status": "Ready"}, "description": "Local process"},
        {"id": "remote", "uuid": "2222-secret-uuid", "name": "Remote", "type": "vm",
         "enabled": False, "status": {"status": "Offline"}, "description": "Remote host"},
    ]}
    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(
                            lambda request: httpx.Response(200, json=response)), **kwargs))
    runner = CliRunner()
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}

    compact = runner.invoke(main, ["cluster", "ls"], env=env)
    assert compact.exit_code == 0, compact.output
    assert len(compact.output.splitlines()) == 4
    assert "local" in compact.output and "Ready" in compact.output
    assert compact.output.startswith("ID") and "Status" in compact.output
    assert "uuid" not in compact.output
    assert "Local process" not in compact.output

    wide = runner.invoke(main, ["cluster", "ls", "-w"], env=env)
    assert wide.exit_code == 0, wide.output
    assert len(wide.output.splitlines()) == 4
    assert "Local process" in wide.output and "Remote host" in wide.output
    assert "uuid" not in wide.output

    for fmt in ("table", "md"):
        result = runner.invoke(main, ["cluster", "ls", "-o", fmt], env=env)
        assert result.exit_code == 0
        assert "ID" in result.output and "Status" in result.output
        assert "uuid" not in result.output and "Local process" not in result.output

    for fmt in ("json", "yaml", "yml"):
        result = runner.invoke(main, ["cluster", "ls", "-o", fmt], env=env)
        data = json.loads(result.output) if fmt == "json" else yaml.safe_load(result.output)
        assert data["runtimes"][0]["uuid"] == "1111-secret-uuid"

    detail = runner.invoke(main, ["cluster", "get", "local"], env=env)
    assert detail.exit_code == 0 and "1111-secret-uuid" in detail.output
    for fmt in ("table", "md"):
        detail = runner.invoke(main, ["cluster", "get", "local", "-o", fmt], env=env)
        assert detail.exit_code == 0 and "1111-secret-uuid" in detail.output
    assert "--wide" in runner.invoke(main, ["cluster", "ls", "--help"]).output
