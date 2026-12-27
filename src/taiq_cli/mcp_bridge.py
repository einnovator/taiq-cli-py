"""Small stdio MCP server that exposes only selected TaIQ REST operations.

The bridge reads the CLI profile when a tool is called. Harness config files
therefore contain no credentials, and browser logins and token changes apply
without rewriting each harness configuration.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

from .client import TaiqClient, resolve_file_tree_path
from .config import ConfigStore
from .mcp_tools import Tool, select


def _reply(identifier, *, result=None, error=None) -> dict:
    response = {"jsonrpc": "2.0", "id": identifier}
    response["error" if error is not None else "result"] = error if error is not None else result
    return response


async def _call(service: str, profile_name: str, tool: Tool, arguments: dict):
    profile = ConfigStore().profile(profile_name)
    query = dict(arguments.get("query") or {})
    data = arguments.get("data")
    async with TaiqClient(profile, service) as client:
        if tool.name.startswith("fs."):
            for name in ("path", "kind", "source", "revision"):
                if name in arguments:
                    query[name] = arguments[name]
            if tool.name == "fs.list" and query.get("path") and not query.get("kind") and not query.get("source"):
                source, kind, path = resolve_file_tree_path(query["path"],
                                                             await client.request("GET", "/api/files/tree"))
                query.update(path=path, kind=kind, source=source)
            if tool.name == "fs.update" and "content" in arguments:
                data = {"content": arguments["content"], "revision": arguments.get("revision")}
                query.pop("revision", None)
            if tool.name == "fs.upload":
                file = Path(arguments["file"]).expanduser()
                with file.open("rb") as stream:
                    response = await client.raw_request("POST", "/api/files/upload",
                        form={"source": arguments.get("source", "store"),
                              "kind": arguments["kind"], "folder": arguments.get("folder", "")},
                        files={"file": (file.name, stream)})
                return response.json()
        return await client.request(tool.method, tool.route(arguments), params=query, data=data)


def serve(service: str, profile: str, selectors: list[str]) -> None:
    tools = select(service, selectors)
    for line in sys.stdin:
        try:
            message = json.loads(line)
            identifier = message.get("id")
            method = message.get("method")
            if identifier is None:
                continue
            if method == "initialize":
                response = _reply(identifier, result={
                    "protocolVersion": message.get("params", {}).get("protocolVersion", "2025-03-26"),
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": f"taiq-{service}", "version": "0.1.0"},
                })
            elif method == "tools/list":
                response = _reply(identifier, result={"tools": [
                    {"name": tool.name, "description": tool.description, "inputSchema": tool.schema()}
                    for tool in sorted(tools.values(), key=lambda item: item.name)]})
            elif method == "tools/call":
                params = message.get("params") or {}
                tool = tools.get(params.get("name"))
                if tool is None:
                    response = _reply(identifier, error={"code": -32602, "message": "Tool is not enabled"})
                else:
                    try:
                        value = asyncio.run(_call(service, profile, tool, params.get("arguments") or {}))
                        response = _reply(identifier, result={"content": [
                            {"type": "text", "text": json.dumps(value, ensure_ascii=False, default=str)}]})
                    except Exception as exc:
                        response = _reply(identifier, result={"content": [
                            {"type": "text", "text": str(exc) or repr(exc)}], "isError": True})
            elif method in {"ping", "resources/list", "prompts/list"}:
                response = _reply(identifier, result={"resources": []} if method == "resources/list" else
                                  {"prompts": []} if method == "prompts/list" else {})
            else:
                response = _reply(identifier, error={"code": -32601, "message": "Method not found"})
        except Exception as exc:
            response = _reply(None, error={"code": -32700, "message": str(exc)})
        sys.stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
        sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="TaIQ selected-tools MCP stdio bridge")
    parser.add_argument("--service", choices=("taiq", "gw", "datalab"), required=True)
    parser.add_argument("--profile", default=None)
    parser.add_argument("--toolset", required=True)
    args = parser.parse_args()
    try:
        serve(args.service, args.profile or ConfigStore().read()["default_profile"],
              [value for value in args.toolset.split(",") if value])
    except (ValueError, KeyError) as exc:
        print(f"TaIQ MCP: {exc}", file=sys.stderr)
        raise SystemExit(2) from exc


if __name__ == "__main__":
    main()
