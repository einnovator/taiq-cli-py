"""Selected MCP tools backed by the same REST routes as the CLI."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from .resources import GW, ML, SHARED, Action, Resource


FS = Resource("/api/files/tree", "Workspace files", can_create=False, can_update=False,
              can_delete=False, actions={
                  "list": Action("GET", "/api/files/tree", "List file tree entries"),
                  "get": Action("GET", "/api/files/store-file", "Read a file; pass kind and path in query"),
                  "update": Action("PUT", "/api/files/store-file", "Update a text file; pass kind and path in query and content in data"),
                  "rm": Action("DELETE", "/api/files/entry", "Delete a file; pass kind and path in query"),
                  "mkdir": Action("POST", "/api/files/folders", "Create a folder"),
                  "rmdir": Action("DELETE", "/api/files/folder", "Delete a folder"),
                  "upload": Action("POST", "/api/files/upload", "Upload a local file"),
                  "search": Action("GET", "/api/files/search", "Search files"),
                  "trash": Action("POST", "/api/files/trash", "Move a file to trash"),
                  "move": Action("POST", "/api/files/move", "Move a file"),
                  "copy": Action("POST", "/api/files/duplicate", "Duplicate a file"),
                  "rename": Action("POST", "/api/files/rename", "Rename a file"),
                  "table-query": Action("POST", "/api/files/table/query", "Query a data table"),
                  "table-export": Action("POST", "/api/files/table/export", "Export table data"),
                  "table-validate": Action("POST", "/api/files/table/validate-query", "Validate a table query"),
                  "table-generate": Action("POST", "/api/files/table/generate-query", "Generate a table query"),
                  "repository-clone": Action("POST", "/api/files/repository-clone", "Clone a Git repository"),
                  "repository-create": Action("POST", "/api/files/repository-create", "Create a Git repository"),
                  "move-folder": Action("POST", "/api/files/move-folder", "Move a folder"),
                  "copy-folder": Action("POST", "/api/files/copy-folder", "Copy a folder"),
                  "rename-folder": Action("POST", "/api/files/rename-folder", "Rename a folder"),
              })

GROUPS: dict[str, tuple[str, Resource]] = {
    **{name: ("taiq", spec) for name, spec in SHARED.items()},
    **{name: ("gw", spec) for name, spec in GW.items()},
    **{name: ("datalab", spec) for name, spec in ML.items()},
    "fs": ("taiq", FS),
}
ALIASES = {"agents": "agent", "sessions": "chat", "jobs": "job",
           "ep": "endpoint", "endpoints": "endpoint", "mlregistry": "registry",
           "members": "members", "gateway": "gateways", "router": "routers",
           "key": "keys"}
SERVICE_GROUPS = {"taiq": {"agent", "chat", "cluster", "members", "fs"},
                  "gw": {"agent", "chat", "cluster", "members", "fs", "routers", "gateways", "keys"},
                  "datalab": {"agent", "chat", "cluster", "members", "fs", "registry", "job", "endpoint"}}


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    method: str
    path: str

    def schema(self) -> dict:
        placeholders = [part[1:-1] for part in self.path.split("/") if part.startswith("{") and part.endswith("}")]
        properties = {name: {"type": "string", "description": f"{name} path value"} for name in placeholders}
        properties["query"] = {"type": "object", "description": "REST query parameters", "additionalProperties": True}
        if self.method in {"POST", "PUT", "PATCH"}:
            properties["data"] = {"type": "object", "description": "JSON request body", "additionalProperties": True}
        if self.name.startswith("fs."):
            properties["path"] = {"type": "string", "description": "Workspace file or folder path"}
            properties["kind"] = {"type": "string", "description": "File store kind"}
            properties["source"] = {"type": "string", "description": "File source; list can resolve a visible root automatically"}
            if self.name == "fs.update":
                properties["content"] = {"type": "string", "description": "Replacement text"}
                properties["revision"] = {"type": "string", "description": "Current file revision"}
            if self.name == "fs.upload":
                properties["file"] = {"type": "string", "description": "Local file path to upload"}
                properties["folder"] = {"type": "string", "description": "Destination folder"}
        required = [name for name in placeholders if not (name == "registry_id" and self.name.startswith("job."))]
        if "registry_id" in placeholders and self.name.startswith("job."):
            properties["registry_id"]["description"] = "Job registry ID; defaults to native workspace registry"
            properties["registry_id"]["default"] = "native"
        if self.name in {"fs.get", "fs.update", "fs.rm"}:
            required += ["kind", "path"]
        if self.name == "fs.update":
            required += ["content", "revision"]
        if self.name == "fs.upload":
            required += ["file", "kind"]
        return {"type": "object", "properties": properties, "required": required}

    def route(self, arguments: dict) -> str:
        path = self.path
        for key in (part[1:-1] for part in self.path.split("/")
                    if part.startswith("{") and part.endswith("}")):
            value = arguments.get(key, "native" if key == "registry_id" and self.name.startswith("job.") else None)
            if value is None:
                raise ValueError(f"{key} is required")
            path = path.replace("{" + key + "}", quote(str(value), safe=""))
        return path


def canonical(name: str) -> str:
    return ALIASES.get(name, name)


def catalog(service: str) -> dict[str, Tool]:
    result = {}
    for group in SERVICE_GROUPS[service]:
        spec = GROUPS[group][1]
        if group != "fs":
            result[f"{group}.list"] = Tool(f"{group}.list", f"List {spec.description.lower()}", "GET", spec.path)
            if spec.can_get:
                result[f"{group}.get"] = Tool(f"{group}.get", f"Get {spec.description.lower()}", "GET", spec.path.rstrip("/") + "/{" + spec.id_name + "}")
            if spec.can_create:
                result[f"{group}.create"] = Tool(f"{group}.create", f"Create {spec.description.lower()}", "POST", spec.path)
            if spec.can_update:
                result[f"{group}.update"] = Tool(f"{group}.update", f"Update {spec.description.lower()}", spec.update_method, spec.path.rstrip("/") + "/{" + spec.id_name + "}")
            if spec.can_delete:
                result[f"{group}.rm"] = Tool(f"{group}.rm", f"Delete {spec.description.lower()}", "DELETE", spec.path.rstrip("/") + "/{" + spec.id_name + "}")
        for name, action in spec.actions.items():
            result[f"{group}.{name}"] = Tool(f"{group}.{name}", action.description, action.method, action.path)
    return result


def select(service: str, selectors: list[str]) -> dict[str, Tool]:
    available = catalog(service)
    chosen: dict[str, Tool] = {}
    for selector in selectors:
        group, dot, operation = selector.partition(".")
        key = canonical(group) + ("." + operation if dot else "")
        matches = {name: tool for name, tool in available.items() if name == key or not dot and name.startswith(key + ".")}
        if not matches:
            raise ValueError(f"Unknown MCP toolset or tool for {service}: {selector}")
        chosen.update(matches)
    return chosen
