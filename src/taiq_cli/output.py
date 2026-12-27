"""Readable CLI renderers for REST responses."""
from __future__ import annotations

import json
from typing import Any

import yaml

FORMATS = ("text", "table", "yaml", "yml", "json", "md")

LIST_FIELDS = {
    "agent": ("id", "name", "runtime_id", "status", "description"),
    "chat": ("id", "title", "name", "status", "updated_at"),
    "members": ("email", "name", "role", "status"),
    "routers": ("id", "name", "strategy", "enabled", "description"),
    "gateways": ("id", "name", "provider", "enabled", "status"),
    "keys": ("id", "name", "gateway_id", "enabled", "created_at"),
    "registry": ("id", "name", "provider", "catalog", "status"),
    "job": ("id", "name", "category", "cluster_id", "modified_at"),
    "endpoint": ("id", "name", "engine", "cluster", "status", "modified_at"),
    "clouds": ("id", "name", "type", "enabled", "status"),
}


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


def _cluster_rows(value: Any, wide: bool) -> list[dict[str, str]]:
    runtimes = value.get("runtimes", []) if isinstance(value, dict) else []
    rows = []
    for runtime in runtimes:
        status = runtime.get("status") or {}
        row = {
            "ID": _cell(runtime.get("id")),
            "Name": _cell(runtime.get("name")),
            "Type": _cell(runtime.get("type")),
            "Enabled": "enabled" if runtime.get("enabled") else "disabled",
            "Status": _cell(status.get("status") if isinstance(status, dict) else status),
        }
        if wide:
            row["Description"] = _cell(runtime.get("description"))
        rows.append(row)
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


def _list_rows(value: Any, resource: str) -> tuple[list[dict[str, str]], list[str]]:
    items = _rows(value)
    fields = LIST_FIELDS.get(resource, ("id", "name", "title", "type", "status"))
    selected = [field for field in fields if any(field in row for row in items)] or list(fields[:2])
    labels = [field.replace("_id", "").replace("_at", "").replace("_", " ").title()
              for field in selected]
    result = []
    for item in items:
        row = {}
        for field, label in zip(selected, labels):
            cell = item.get(field)
            if field == "status" and isinstance(cell, dict):
                cell = cell.get("status")
            elif field == "engine" and isinstance(cell, dict):
                cell = cell.get("engine") or cell.get("name") or cell.get("type")
            row[label] = _cell(cell)
        result.append(row)
    return result, labels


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


def _table(rows: list[dict[str, Any]], columns: list[str], markdown: bool, wide: bool = False) -> str:
    values = [[_cell(row.get(key)) for key in columns] for row in rows]
    if markdown:
        escape = lambda text: text.replace("|", "\\|")
        header = "| " + " | ".join(map(escape, columns)) + " |"
        divider = "| " + " | ".join("---" for _ in columns) + " |"
        return "\n".join([header, divider] + [
            "| " + " | ".join(map(escape, row)) + " |" for row in values])
    widths = [min(1000 if wide and column == "Description" else 48,
                  max([len(column), *(len(row[index]) for row in values)]))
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
    if kind in {"cluster-list", "cluster-list-wide"}:
        rows = _cluster_rows(value, kind == "cluster-list-wide")
        return _table(rows, list(rows[0]) if rows else ["ID", "Name", "Type", "Enabled", "Status"],
                      output_format == "md", wide=kind == "cluster-list-wide")
    if kind == "cluster-get" and output_format != "text" and isinstance(value, dict):
        columns = ["id", "uuid", "name", "type", "description", "enabled", "status"]
        row = {**value, "status": (value.get("status") or {}).get("status")
               if isinstance(value.get("status"), dict) else value.get("status")}
        return _table([row], columns, output_format == "md")
    if kind and kind.endswith("-list"):
        rows, columns = _list_rows(value, kind.removesuffix("-list"))
        return _table(rows, columns, output_format == "md")
    fs_rows = _fs_rows(value) if kind == "fs" else None
    if fs_rows is not None:
        if output_format == "text":
            return _table(fs_rows, ["Name", "Type", "Size", "Path"], False)
        rows = fs_rows
    else:
        rows = _rows(value)
        if output_format == "text":
            return _text(value)
    return _table(rows, _columns(rows, fs_rows is not None), output_format == "md")
