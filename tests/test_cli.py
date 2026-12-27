import json

import httpx
import yaml
from click.testing import CliRunner

from taiq_cli.cli import main
from taiq_cli.config import ConfigStore


def test_profiles_are_initialized_and_private(tmp_path):
    store = ConfigStore(tmp_path)
    assert store.profile("local").gw_url == "http://127.0.0.1:8281"
    assert store.read()["default_profile"] == "cloud"
    assert store.profile("cloud").url == "https://taiq.einnovator.org"
    store.set_profile("local", token="secret")
    assert store.profile("local").token == "secret"
    assert "secret" not in CliRunner().invoke(main, ["config", "show"],
                                               env={"TAIQ_CONFIG_DIR": str(tmp_path)}).output
    result = CliRunner().invoke(main, ["config", "set", "-P", "cloud", "-u", "https://example.test"],
                                env={"TAIQ_CONFIG_DIR": str(tmp_path)})
    assert result.exit_code == 0
    assert store.profile("cloud").url == "https://example.test"


def test_config_show_formats_and_redacts_credentials(tmp_path):
    store = ConfigStore(tmp_path)
    store.init()
    store.set_profile("local", token="secret-token", cookie="session=secret-cookie")
    runner = CliRunner()
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}

    plain = runner.invoke(main, ["config", "show"], env=env)
    assert plain.exit_code == 0
    assert "Default profile: cloud" in plain.output
    assert "  gw_url: http://127.0.0.1:8281" in plain.output
    assert "secret" not in plain.output

    for fmt in ("yaml", "yml", "json"):
        result = runner.invoke(main, ["config", "show", "-o", fmt], env=env)
        assert result.exit_code == 0
        data = json.loads(result.output) if fmt == "json" else yaml.safe_load(result.output)
        assert data["profiles"]["local"]["url"] == "http://127.0.0.1:8280"
        assert "token" not in data["profiles"]["local"]
        assert "cookie" not in data["profiles"]["local"]
    for fmt in ("table", "md"):
        result = runner.invoke(main, ["config", "show", "-o", fmt], env=env)
        assert result.exit_code == 0
        assert "Profile" in result.output and "cloud" in result.output
        assert "secret" not in result.output


def test_fs_list_has_directory_output_and_structured_formats(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    nodes = {"nodes": [
        {"text": "Reports", "type": "folder", "data": {"path": "Data/Reports"}},
        {"text": "summary.csv", "type": "file", "data": {"path": "Data/summary.csv", "size_bytes": 42}},
    ]}
    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(
                            lambda request: httpx.Response(200, json=nodes)), **kwargs))
    runner = CliRunner()
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}
    command = ["-P", "local", "fs", "ls", "Data", "-s", "store", "-k", "local"]
    plain = runner.invoke(main, command, env=env)
    assert plain.exit_code == 0
    assert "Name" in plain.output and "Type" in plain.output
    assert "Reports/" in plain.output and "summary.csv  file  42" in plain.output
    assert "nodes" not in plain.output and "{" not in plain.output
    for fmt in ("table", "md", "yaml", "yml", "json"):
        result = runner.invoke(main, command + ["-o", fmt], env=env)
        assert result.exit_code == 0
        if fmt in {"json", "yaml", "yml"}:
            data = json.loads(result.output) if fmt == "json" else yaml.safe_load(result.output)
            assert data == nodes
        else:
            assert "Reports/" in result.output and "summary.csv" in result.output
    assert "--output" in runner.invoke(main, ["agent", "ls", "--help"]).output
    assert "--output" in runner.invoke(main, ["api", "--help"]).output


def test_help_shows_aliases_on_one_row_and_describes_actions():
    runner = CliRunner()
    fs_help = runner.invoke(main, ["fs", "--help"]).output
    assert fs_help.count("List a file tree.") == 1
    assert "List a file tree. [aliases: ls]" in fs_help
    assert "Move a file to another location." in fs_help
    assert "Call POST" not in fs_help
    assert "Call GET" not in fs_help
    assert "List agents." in runner.invoke(main, ["agent", "--help"]).output
    assert "Get an agent by ID." in runner.invoke(main, ["agent", "--help"]).output
    assert "--registry" not in runner.invoke(main, ["agent", "--help"]).output
    assert "[aliases: gw]" in runner.invoke(main, ["--help"]).output
    assert "[aliases: jobs]" in runner.invoke(main, ["ml", "--help"]).output


def test_service_actions_use_the_right_rest_route(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    seen = []

    def transport(request):
        seen.append((request.method, request.url.path, json.loads(request.content or b"{}")))
        return httpx.Response(200, json={"ok": True})

    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(transport), **kwargs))
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}
    runner = CliRunner()
    assert runner.invoke(main, ["-P", "local", "ml", "endpoint", "deploy", "abc"], env=env).exit_code == 0
    assert runner.invoke(main, ["-P", "local", "gw", "routers", "tier-add", "abc",
                                "-d", '{"key":"fast","name":"Fast"}'], env=env).exit_code == 0
    assert runner.invoke(main, ["-P", "local", "ml", "job", "ls"], env=env).exit_code == 0
    assert seen == [
        ("POST", "/api/endpoints/abc/deploy", {}),
        ("POST", "/api/gw/routers/abc/tiers", {"key": "fast", "name": "Fast"}),
        ("GET", "/api/jobs/native/jobs", {}),
    ]


def test_job_registry_defaults_to_native_and_can_be_selected(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    seen = []
    real_client = httpx.AsyncClient
    def transport(request):
        seen.append(request.url.path)
        return httpx.Response(200, json={"jobs": []})
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(transport), **kwargs))
    runner = CliRunner()
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}
    assert runner.invoke(main, ["ml", "job", "ls"], env=env).exit_code == 0
    assert runner.invoke(main, ["ml", "job", "-r", "airflow", "ls"], env=env).exit_code == 0
    assert seen == ["/api/jobs/native/jobs", "/api/jobs/airflow/jobs"]


def test_auth_add_can_store_service_session_without_echoing_it(tmp_path):
    store = ConfigStore(tmp_path)
    store.init()
    result = CliRunner().invoke(main, ["-P", "local", "auth", "add", "-s", "gw", "-t", "session=secret"],
                                env={"TAIQ_CONFIG_DIR": str(tmp_path)})
    assert result.exit_code == 0
    assert "secret" not in result.output
    assert store.profile("local").gw_cookie == "session=secret"


def test_auth_login_uses_cloud_origin_and_saves_verified_session(tmp_path, monkeypatch):
    store = ConfigStore(tmp_path)
    store.init()
    seen = []

    def login(url, timeout, browser):
        seen.append((url, timeout, browser))
        return "session=verified"

    monkeypatch.setattr("taiq_cli.login.browser_login", login)
    result = CliRunner().invoke(main, ["auth", "login", "-b", "chrome"],
                                env={"TAIQ_CONFIG_DIR": str(tmp_path)})
    assert result.exit_code == 0
    assert seen == [("https://taiq.einnovator.org", 180, "chrome")]
    assert store.profile("cloud").cookie == "session=verified"
    assert "verified" not in result.output


def test_generic_api_handles_binary_download_and_multipart_upload(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    seen = []

    def transport(request):
        seen.append((request.method, request.url.path, request.headers.get("content-type", "")))
        if request.method == "GET":
            return httpx.Response(200, content=b"\x00\xff", headers={"content-type": "application/octet-stream"})
        return httpx.Response(200, json={"uploaded": True})

    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(transport), **kwargs))
    source = tmp_path / "source.bin"
    target = tmp_path / "target.bin"
    source.write_bytes(b"abc")
    env = {"TAIQ_CONFIG_DIR": str(tmp_path)}
    runner = CliRunner()
    assert runner.invoke(main, ["-P", "local", "api", "get", "/api/files/download", "-S", str(target)],
                         env=env).exit_code == 0
    assert target.read_bytes() == b"\x00\xff"
    assert runner.invoke(main, ["-P", "local", "ml", "api", "post", "/api/files/upload",
                                "-U", str(source), "-m", "kind=aws"], env=env).exit_code == 0
    assert seen[0][:2] == ("GET", "/api/files/download")
    assert seen[1][0:2] == ("POST", "/api/files/upload")
    assert "multipart/form-data" in seen[1][2]


def test_chat_send_streams_events(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(
                            lambda request: httpx.Response(200, content=b"data: first\n\ndata: second\n\n",
                                                           headers={"content-type": "text/event-stream"})), **kwargs))
    result = CliRunner().invoke(main, ["-P", "local", "chat", "send", "-d", '{"message":"hi"}'],
                                env={"TAIQ_CONFIG_DIR": str(tmp_path)})
    assert result.exit_code == 0
    assert "data: first\n\ndata: second" in result.output
