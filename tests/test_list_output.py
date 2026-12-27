import httpx
import pytest
from click.testing import CliRunner

from taiq_cli.cli import main
from taiq_cli.config import ConfigStore


@pytest.mark.parametrize(("command", "response", "headings", "value"), [
    (["agent", "ls"], {"agents": [{"id": "agent-1", "name": "Writer", "token": "private"}]},
     ("Id", "Name"), "Writer"),
    (["chat", "ls"], {"sessions": [{"id": "chat-1", "title": "Discussion", "status": "open"}]},
     ("Id", "Title", "Status"), "Discussion"),
    (["members", "-w", "workspace-1", "ls"],
     {"members": [{"email": "member@example.test", "role": "editor"}]},
     ("Email", "Role"), "member@example.test"),
    (["gw", "routers", "ls"], {"routers": [{"id": "router-1", "name": "Primary"}]},
     ("Id", "Name"), "Primary"),
    (["ml", "job", "ls"], {"jobs": [{"id": "job-1", "name": "Train", "category": "Research"}]},
     ("Id", "Name", "Category"), "Train"),
    (["ml", "endpoint", "ls"], {"endpoints": [{"id": "ep-1", "name": "Predict",
         "engine": {"engine": "vllm", "options": {}}, "cluster": "k8s-inference"}]},
     ("Id", "Name", "Engine", "Cluster"), "vllm"),
    (["gw", "clouds", "ls"], {"clouds": [{"id": "cloud-1", "name": "Primary"}]},
     ("Id", "Name"), "Primary"),
])
def test_resource_lists_use_selected_columns_with_headers(tmp_path, monkeypatch,
                                                         command, response, headings, value):
    ConfigStore(tmp_path).init()
    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(
                            lambda request: httpx.Response(200, json=response)), **kwargs))
    result = CliRunner().invoke(main, command, env={"TAIQ_CONFIG_DIR": str(tmp_path)})
    assert result.exit_code == 0, result.output
    lines = result.output.splitlines()
    assert len(lines) == 3
    assert all(heading in lines[0] for heading in headings)
    assert value in lines[2]
    if command[:2] == ["ml", "endpoint"]:
        assert "k8s-inference" in lines[2]
    assert "private" not in result.output and "token" not in result.output
