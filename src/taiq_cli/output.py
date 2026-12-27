"""Readable CLI renderers for REST responses."""
from __future__ import annotations

import json
from typing import Any

import yaml

FORMATS = ("text", "table", "yaml", "yml", "json", "md")


def _scalar(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _text(value: Any, indent: int = 0) -> str:
    pad = " " * indent
    if isinstance(value, dict):
        lines = []
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}{key}:")
                lines.append(_text(item, indent + 2))
            else:
                lines.append(f"{pad}{key}: {_scalar(item)}")
        return "\n".join(lines)
    if isinstance(value, list):
        lines = []
        for item in value:
            if isinstance(item, (dict, list)):
                lines.append(f"{pad}-")
                lines.append(_text(item, indent + 2))
            else:
                lines.append(f"{pad}- {_scalar(item)}")
        return "\n".join(lines)
    return pad + _scalar(value)


def _fs_rows(value: Any) -> list[dict[str, Any]] | None:
    if not isinstance(value, dict) or not isinstance(value.get("nodes"), list):
        return None
    rows = []
    for node in value["nodes"]:
        if not isinstance(node, dict):
            continue
        data = node.get("data") or {}
        folder = node.get("type") == "folder" or data.get("folder") is True
        name = str(node.get("text") or data.get("path") or node.get("id") or "")
        rows.append({
            "Name": name.rstrip("/") + ("/" if folder else ""),
            "Type": "dir" if folder else str(node.get("type") or "file"),
            "Size": data.get("size_bytes") or data.get("size") or "",
            "Path": data.get("path") or "",
        })
    return rows


def _rows(value: Any) -> list[dict[str, Any]]:
    if isinstance(value, dict):
        for key in ("items", "agents", "sessions", "runtimes", "members", "registries",
                    "jobs", "endpoints", "routers", "gateways", "keys", "clouds", "nodes"):
            if isinstance(value.get(key), list):
                value = value[key]
                break
        else:
            value = [value]
    if not isinstance(value, list):
        value = [value]
    return [row if isinstance(row, dict) else {"Value": row} for row in value]


def _columns(rows: list[dict[str, Any]], fs: bool) -> list[str]:
    if fs:
        return ["Name", "Type", "Size", "Path"]
    keys = list(dict.fromkeys(key for row in rows for key, item in row.items()
                              if not isinstance(item, (dict, list))))
    preferred = ("id", "name", "title", "text", "type", "status", "state", "email",
                 "path", "updated_at")
    ordered = [key for key in preferred if key in keys]
    return (ordered + [key for key in keys if key not in ordered])[:8] or ["Value"]


def _cell(value: Any) -> str:
    if isinstance(value, (dict, list)):
        return f"{len(value)} items"
    return _scalar(value).replace("\r", " ").replace("\n", " ")


def _table(rows: list[dict[str, Any]], columns: list[str], markdown: bool) -> str:
    values = [[_cell(row.get(key)) for key in columns] for row in rows]
    if markdown:
        escape = lambda text: text.replace("|", "\\|")
        header = "| " + " | ".join(map(escape, columns)) + " |"
        divider = "| " + " | ".join("---" for _ in columns) + " |"
        return "\n".join([header, divider] + [
            "| " + " | ".join(map(escape, row)) + " |" for row in values])
    widths = [min(48, max(len(column), *(len(row[index]) for row in values)))
              for index, column in enumerate(columns)]
    def line(items: list[str]) -> str:
        return "  ".join(item[:width].ljust(width) for item, width in zip(items, widths)).rstrip()
    return "\n".join([line(columns), line(["-" * width for width in widths])]
                     + [line(row) for row in values])


def render(value: Any, output_format: str = "text", *, kind: str | None = None) -> str:
    if output_format == "json":
        return json.dumps(value, indent=2, ensure_ascii=True)
    if output_format in {"yaml", "yml"}:
        return yaml.safe_dump(value, sort_keys=False, allow_unicode=True).rstrip()
    if kind == "config" and isinstance(value, dict):
        rows = [{"Profile": name, "Default": "*" if name == value.get("default_profile") else "",
                 **profile} for name, profile in value.get("profiles", {}).items()]
        return _table(rows, ["Profile", "Default", "url", "gw_url", "datalab_url"],
                      output_format == "md")
    fs_rows = _fs_rows(value) if kind == "fs" else None
    if fs_rows is not None:
        if output_format == "text":
            return "\n".join(row["Name"] + (f"  {row['Size']}" if row["Size"] else "")
                          for row in fs_rows) or "(empty directory)"
        rows = fs_rows
    else:
        rows = _rows(value)
        if output_format == "text":
            return _text(value)
    return _table(rows, _columns(rows, fs_rows is not None), output_format == "md")
