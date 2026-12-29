"""Manage selected TaIQ MCP tools in supported agent harnesses."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

import tomlkit

from .mcp_tools import canonical, select
from .config import ConfigStore


HARNESSES = ("codex", "claude", "pi", "opencode", "agy")
ALIASES = {"claude-code": "claude", "antigravity": "agy"}


def harness_name(name: str) -> str:
    result = ALIASES.get(name, name)
    if result not in HARNESSES:
        raise ValueError(f"Unsupported harness: {name}. Choose {', '.join(HARNESSES)}")
    return result


def config_path(harness: str, workdir: Path | None, home: Path | None = None) -> Path:
    harness = harness_name(harness)
    if workdir is not None:
        root = workdir.expanduser().resolve()
        if not root.is_dir():
            raise ValueError(f"Workdir does not exist: {root}")
        return root / {"codex": ".codex/config.toml", "claude": ".mcp.json",
                       "pi": ".pi/mcp.json", "opencode": "opencode.json",
                       "agy": ".agents/mcp_config.json"}[harness]
    if home is None:
        override = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR",
                    "pi": "PI_CODING_AGENT_DIR", "opencode": "OPENCODE_CONFIG_DIR"}.get(harness)
        configured = os.environ.get(override, "") if override else ""
        if configured:
            return Path(configured).expanduser() / {"codex": "config.toml",
                "claude": ".claude.json", "pi": "mcp.json", "opencode": "opencode.json"}[harness]
    root = home or Path.home()
    return root / {"codex": ".codex/config.toml", "claude": ".claude.json",
                   "pi": ".pi/agent/mcp.json", "opencode": ".config/opencode/opencode.json",
                   "agy": ".gemini/config/mcp_config.json"}[harness]


def _read(path: Path):
    if not path.exists():
        return tomlkit.document() if path.suffix == ".toml" else {}
    content = path.read_text(encoding="utf-8")
    return tomlkit.parse(content) if path.suffix == ".toml" else json.loads(content)


def _servers(document, harness: str, *, create: bool):
    keys = ("mcp", "servers") if harness == "opencode" else (
        ("mcp_servers",) if harness == "codex" else ("mcpServers",))
    node = document
    for key in keys:
        if key not in node:
            if not create:
                return {}
            node[key] = tomlkit.table() if harness == "codex" else {}
        node = node[key]
        if not isinstance(node, dict):
            raise ValueError(f"Unexpected MCP configuration shape at {key}")
    return node


def _write(path: Path, document) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = tomlkit.dumps(document) if path.suffix == ".toml" else json.dumps(document, indent=2, ensure_ascii=False) + "\n"
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(content, encoding="utf-8")
    if os.name != "nt":
        temp.chmod(0o600)
    temp.replace(path)


def _entry(harness: str, service: str, profile: str, selectors: list[str], proto: str) -> dict:
    if proto == "http":
        settings = ConfigStore().profile(profile)
        prefix = "" if service == "taiq" else service + "_"
        token = getattr(settings, prefix + "token") or settings.token
        cookie = getattr(settings, prefix + "cookie") or (settings.cookie if service == "taiq" else None)
        if not token and not cookie:
            raise ValueError(f"No {service} credential in profile {profile}; run 'taiq auth login -s {service}' "
                             "or use --proto stdio")
        headers = {"Authorization": f"Bearer {token}"} if token else {"Cookie": cookie}
        url = settings.service_url(service) + "/api/mcp-selected?" + urlencode(
            {"service": service, "toolset": ",".join(selectors)})
        if harness == "codex":
            reads = {name: {"approval_mode": "approve"} for name, tool in select(service, selectors).items()
                     if tool.method == "GET"}
            return {"url": url, "default_tools_approval_mode": "writes", "http_headers": headers,
                    "tools": reads}
        if harness == "opencode":
            return {"type": "remote", "url": url, "headers": headers,
                    "oauth": False, "disabled": False, "codemode": False}
        if harness == "agy":
            return {"serverUrl": url, "headers": headers}
        return {"type": "http", "url": url, "headers": headers}
    args = ["-m", "taiq_cli.mcp_bridge", "--service", service, "--profile", profile,
            "--toolset", ",".join(selectors)]
    if harness == "opencode":
        return {"type": "local", "command": [sys.executable, *args],
                "disabled": False, "codemode": False}
    entry = {"command": sys.executable, "args": args}
    if harness == "codex":
        entry["default_tools_approval_mode"] = "writes"
        entry["tools"] = {name: {"approval_mode": "approve"} for name, tool in select(service, selectors).items()
                          if tool.method == "GET"}
    return entry


def _selectors(entry: dict) -> list[str]:
    url = entry.get("url") or entry.get("serverUrl")
    if url:
        return [value for value in parse_qs(urlsplit(str(url)).query).get("toolset", [""])[0].split(",") if value]
    args = list(entry.get("args") or entry.get("command") or [])
    if isinstance(args, str):
        args = list(entry.get("args") or [])
    try:
        return [value for value in args[args.index("--toolset") + 1].split(",") if value]
    except (ValueError, IndexError):
        return []


def _proto(entry: dict) -> str:
    return "http" if entry.get("url") or entry.get("serverUrl") else "stdio"


def _normalise(service: str, value: str, *, signed: bool) -> tuple[str, str]:
    sign = value[0] if value.startswith(("+", "-")) else ""
    name = value.lstrip("+-").strip()
    if not name or sign and not signed:
        raise ValueError(f"Invalid toolset selector: {value}")
    key, dot, operation = name.partition(".")
    result = canonical(key) + ("." + operation if dot else "")
    select(service, [result])
    return sign, result


def parse_selectors(service: str, text: str, *, signed: bool = False) -> list[tuple[str, str]]:
    values = [value.strip() for value in text.split(",") if value.strip()]
    if not values:
        raise ValueError("Select at least one toolset or tool with --toolset")
    return [_normalise(service, value, signed=signed) for value in values]


def manage(action: str, harness: str, workdir: Path | None, service: str,
           toolset: str | None, profile: str, *, overwrite: bool = False,
           proto: str | None = None) -> dict:
    harness = harness_name(harness)
    path = config_path(harness, workdir)
    document = _read(path)
    servers = _servers(document, harness, create=action == "add")
    name = f"taiq-{service}"
    current = servers.get(name)
    chosen_proto = proto or (_proto(current) if current is not None and action != "add" else "http")
    if action == "add":
        if current is not None and not overwrite:
            raise ValueError(f"{name} already exists in {path}; use 'mcp update' or 'mcp add -W'")
        selectors = [value for _, value in parse_selectors(service, toolset or "")]
    elif action == "update":
        if current is None:
            raise ValueError(f"{name} is not configured in {path}; use 'mcp add'")
        selectors = _selectors(current)
        for sign, value in parse_selectors(service, toolset or "", signed=True):
            if sign == "-":
                selectors = [item for item in selectors if item != value and not item.startswith(value + ".")]
            elif value not in selectors:
                selectors.append(value)
    elif action == "rm":
        if current is None:
            raise ValueError(f"{name} is not configured in {path}")
        if not toolset:
            del servers[name]
            _write(path, document)
            return {"harness": harness, "service": service, "path": str(path), "toolsets": []}
        selectors = _selectors(current)
        for _, value in parse_selectors(service, toolset):
            selectors = [item for item in selectors if item != value and not item.startswith(value + ".")]
    else:
        raise ValueError(f"Unknown MCP action: {action}")
    if not selectors:
        servers.pop(name, None)
    else:
        select(service, selectors)
        servers[name] = _entry(harness, service, profile, selectors, chosen_proto)
    _write(path, document)
    return {"harness": harness, "service": service, "path": str(path),
            "toolsets": selectors, "tools": len(select(service, selectors)) if selectors else 0,
            "proto": chosen_proto}


def list_config(harness: str, workdir: Path | None) -> list[dict]:
    harness = harness_name(harness)
    path = config_path(harness, workdir)
    servers = _servers(_read(path), harness, create=False)
    return [{"harness": harness, "server": name, "path": str(path),
             "toolsets": _selectors(entry), "proto": _proto(entry)}
            for name, entry in servers.items() if name.startswith("taiq-")]
