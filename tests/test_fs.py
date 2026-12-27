"""File CLI contracts against the service's REST routes."""
import json

import httpx
import pytest
from click.testing import CliRunner

from taiq_cli.cli import main
from taiq_cli.config import ConfigStore


@pytest.fixture
def fs_client(tmp_path, monkeypatch):
    ConfigStore(tmp_path).init()
    requests = []
    roots = {"nodes": [
        {"text": "Documents", "data": {"source": "artifact", "kind": "aws", "path": "",
                                         "workdir_path": "Documents"}},
        {"text": "Data", "data": {"source": "store", "kind": "aws", "path": "Data"}},
        {"text": "Sandbox", "data": {"source": "store", "kind": "sandbox", "path": "",
                                       "workdir_path": "Sandbox"}},
    ]}

    def transport(request):
        requests.append(request)
        if request.url.path == "/api/files/tree":
            query = request.url.params
            if not query.get("source"):
                return httpx.Response(200, json=roots)
            return httpx.Response(200, json={"nodes": [
                {"text": "child.txt", "type": "file", "data": {"path": "Documents/child.txt"}}
            ]})
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(200, json={"ok": True})

    real_client = httpx.AsyncClient
    monkeypatch.setattr("taiq_cli.client.httpx.AsyncClient",
                        lambda **kwargs: real_client(transport=httpx.MockTransport(transport), **kwargs))
    return CliRunner(), {"TAIQ_CONFIG_DIR": str(tmp_path)}, requests


@pytest.mark.parametrize(("path", "expected"), [
    ("Documents/", ("artifact", "aws", "")),
    ("Documents/papers/", ("artifact", "aws", "Documents/papers")),
    ("Data/reports", ("store", "aws", "Data/reports")),
    ("Sandbox/work", ("store", "sandbox", "work")),
])
def test_ls_resolves_visible_roots(fs_client, path, expected):
    runner, env, requests = fs_client
    result = runner.invoke(main, ["fs", "ls", path], env=env)
    assert result.exit_code == 0, result.output
    assert "child.txt" in result.output
    assert len(requests) == 2
    assert (requests[1].url.params["source"], requests[1].url.params["kind"],
            requests[1].url.params["path"]) == expected


def test_ls_root_explicit_source_and_bad_root(fs_client):
    runner, env, requests = fs_client
    assert runner.invoke(main, ["fs", "ls"], env=env).exit_code == 0
    assert len(requests) == 1 and not requests[0].url.params.get("source")
    requests.clear()
    assert runner.invoke(main, ["fs", "ls", "Documents", "-s", "artifact"], env=env).exit_code == 0
    assert len(requests) == 1 and requests[0].url.params["path"] == "Documents"
    requests.clear()
    assert runner.invoke(main, ["fs", "ls", "Data/reports", "-k", "aws"], env=env).exit_code == 0
    assert len(requests) == 1 and requests[0].url.params["source"] == "store"
    requests.clear()
    result = runner.invoke(main, ["fs", "ls", "Missing/file"], env=env)
    assert result.exit_code == 2 and "Unknown Files root" in result.output
    assert len(requests) == 1


@pytest.mark.parametrize(("command", "method", "route", "query", "body"), [
    (["get", "Data/note.txt", "-k", "aws"], "GET", "/api/files/store-file",
     {"kind": "aws", "path": "Data/note.txt"}, None),
    (["update", "Data/note.txt", "-k", "aws", "-r", "rev1", "-c", "updated"],
     "PUT", "/api/files/store-file", {"kind": "aws", "path": "Data/note.txt"},
     {"content": "updated", "revision": "rev1"}),
    (["mkdir", "notes", "-k", "aws", "-p", "Documents/research"],
     "POST", "/api/files/folders", {},
     {"kind": "aws", "path": "notes", "parent_path": "Documents/research"}),
    (["rm", "Data/note.txt", "-k", "aws"], "DELETE", "/api/files/entry",
     {"kind": "aws", "path": "Data/note.txt"}, None),
    (["rmdir", "Data/notes", "-k", "aws"], "DELETE", "/api/files/folder",
     {"source": "store", "kind": "aws", "path": "Data/notes"}, None),
])
def test_file_crud_routes(fs_client, command, method, route, query, body):
    runner, env, requests = fs_client
    result = runner.invoke(main, ["fs", *command], env=env)
    assert result.exit_code == 0, result.output
    assert len(requests) == 1
    request = requests[0]
    assert (request.method, request.url.path) == (method, route)
    assert dict(request.url.params) == query
    if body is not None:
        assert json.loads(request.content) == body


def test_upload_uses_multipart_endpoint(fs_client, tmp_path):
    runner, env, requests = fs_client
    file = tmp_path / "sample.txt"
    file.write_text("sample content", encoding="utf-8")
    result = runner.invoke(main, ["fs", "upload", str(file), "-k", "aws", "-d", "Data"], env=env)
    assert result.exit_code == 0, result.output
    assert len(requests) == 1
    request = requests[0]
    assert (request.method, request.url.path) == ("POST", "/api/files/upload")
    assert "multipart/form-data" in request.headers["content-type"]
    assert b"sample content" in request.content and b"Data" in request.content


@pytest.mark.parametrize(("command", "method", "route"), [
    ("search", "GET", "/api/files/search"),
    ("trash", "POST", "/api/files/trash"),
    ("move", "POST", "/api/files/move"),
    ("copy", "POST", "/api/files/duplicate"),
    ("rename", "POST", "/api/files/rename"),
    ("move-folder", "POST", "/api/files/move-folder"),
    ("copy-folder", "POST", "/api/files/copy-folder"),
    ("rename-folder", "POST", "/api/files/rename-folder"),
    ("table-query", "POST", "/api/files/table/query"),
    ("table-export", "POST", "/api/files/table/export"),
    ("table-validate", "POST", "/api/files/table/validate-query"),
    ("table-generate", "POST", "/api/files/table/generate-query"),
    ("repository-clone", "POST", "/api/files/repository-clone"),
    ("repository-create", "POST", "/api/files/repository-create"),
])
def test_file_action_routes(fs_client, command, method, route):
    runner, env, requests = fs_client
    args = ["fs", command, "-q", "page=2"]
    if method == "POST":
        args += ["-d", '{"kind":"aws","path":"Data/example"}']
    result = runner.invoke(main, args, env=env)
    assert result.exit_code == 0, result.output
    assert len(requests) == 1
    request = requests[0]
    assert (request.method, request.url.path, request.url.params["page"]) == (method, route, "2")
    if method == "POST":
        assert json.loads(request.content) == {"kind": "aws", "path": "Data/example"}
