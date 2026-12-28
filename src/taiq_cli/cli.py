"""Click frontend for the headless TaIQ client."""
from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

import click
import httpx
import yaml

from .client import TaiqClient, TaiqError, resolve_file_tree_path
from .config import ConfigStore
from .output import FORMATS, render
from .resources import Action, GW, ML, SHARED, Resource


class AliasGroup(click.Group):
    """Resolve command aliases while showing each command once in help."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.aliases: dict[str, str] = {}

    def add_alias(self, alias: str, canonical: str) -> None:
        if canonical not in self.commands or alias in self.commands or alias in self.aliases:
            raise ValueError(f"Invalid command alias: {alias} -> {canonical}")
        self.aliases[alias] = canonical

    def get_command(self, ctx: click.Context, cmd_name: str) -> click.Command | None:
        return super().get_command(ctx, self.aliases.get(cmd_name, cmd_name))

    def format_commands(self, ctx: click.Context, formatter: click.HelpFormatter) -> None:
        rows = []
        for name in self.list_commands(ctx):
            command = self.get_command(ctx, name)
            if command is None or command.hidden:
                continue
            aliases = [alias for alias, canonical in self.aliases.items() if canonical == name]
            description = command.get_short_help_str(formatter.width - 6 - len(name))
            if aliases:
                description += f" [aliases: {', '.join(aliases)}]"
            rows.append((name, description))
        if rows:
            with formatter.section("Commands"):
                formatter.write_dl(rows)


def _show(value: Any, *, kind: str | None = None, output_format: str | None = None) -> None:
    ctx = click.get_current_context(silent=True)
    output_format = output_format or ((ctx.obj or {}).get("output_format", "text") if ctx else "text")
    rendered = render(value, output_format, kind=kind)
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    click.echo(rendered.encode(encoding, errors="backslashreplace").decode(encoding))


def _call(ctx: click.Context, method: str, path: str, *, data: Any = None,
          params: dict | None = None) -> Any:
    async def perform() -> Any:
        profile = ConfigStore().profile(ctx.find_root().obj["profile"])
        async with TaiqClient(profile, ctx.obj["service"], timeout=ctx.find_root().obj["timeout"]) as client:
            return await client.request(method, path, data=data, params=params)
    try:
        return asyncio.run(perform())
    except (TaiqError, httpx.HTTPError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


def _run(ctx: click.Context, method: str, path: str, *, data: Any = None,
          params: dict | None = None, kind: str | None = None) -> None:
    _show(_call(ctx, method, path, data=data, params=params), kind=kind)


def _body(data: str | None, file: Path | None, fields: tuple[str, ...]) -> dict | None:
    if data and file:
        raise click.UsageError("Use either --data or --file")
    raw = file.read_text(encoding="utf-8") if file else data
    try:
        result = json.loads(raw) if raw else {}
    except json.JSONDecodeError as exc:
        raise click.UsageError(f"Invalid JSON body: {exc.msg}") from exc
    if not isinstance(result, dict):
        raise click.UsageError("JSON body must be an object")
    for pair in fields:
        if "=" not in pair:
            raise click.UsageError("--field expects KEY=JSON_VALUE")
        key, value = pair.split("=", 1)
        try:
            result[key] = json.loads(value)
        except ValueError:
            result[key] = value
    return result if raw or fields else None


def _params(pairs: tuple[str, ...]) -> dict:
    result = {}
    for pair in pairs:
        if "=" not in pair:
            raise click.UsageError("--query expects KEY=VALUE")
        key, value = pair.split("=", 1)
        result[key] = value
    return result


def body_options(function):
    function = click.option("--field", "-F", multiple=True, help="Set a JSON field as KEY=VALUE; repeatable.")(function)
    function = click.option("--file", "-f", type=click.Path(path_type=Path, exists=True), help="Read JSON body from a file.")(function)
    return click.option("--data", "-d", help="JSON request body.")(function)


def query_options(function):
    return click.option("--query", "-q", multiple=True, help="Query parameter KEY=VALUE; repeatable.")(function)


@click.group(cls=AliasGroup, context_settings={"help_option_names": ["--help", "-h"]})
@click.option("--profile", "-P", help="Configuration profile (default: cloud).")
@click.option("--timeout", "-t", type=float, default=60, show_default=True, help="HTTP timeout in seconds.")
@click.pass_context
def main(ctx: click.Context, profile: str | None, timeout: float) -> None:
    """Manage TaIQ services through their REST APIs."""
    ctx.ensure_object(dict)
    ctx.obj.update(profile=profile, service="taiq", timeout=timeout)


@main.group(cls=AliasGroup)
@click.option("--profile", "-P", help="Profile to inspect or edit.")
@click.pass_context
def config(ctx: click.Context, profile: str | None) -> None:
    """Manage connection profiles in ~/.taiq/config.json."""
    if profile:
        ctx.find_root().obj["profile"] = profile


@config.command("init")
def config_init() -> None:
    """Create cloud and local profiles if no config exists."""
    store = ConfigStore()
    data = store.init()
    _show({"path": str(store.path), "default_profile": data["default_profile"],
           "profiles": list(data["profiles"])})


@config.command("show")
@click.option("--output", "-o", "output_format", type=click.Choice(FORMATS,
              case_sensitive=False), default="text", show_default=True, help="Output format.")
@click.pass_context
def config_show(ctx: click.Context, output_format: str) -> None:
    """Show URLs and profile names, omitting credentials."""
    data = ConfigStore().read()
    for item in data["profiles"].values():
        for key in list(item):
            if key.endswith(("token", "cookie")):
                item.pop(key)
    if output_format == "json":
        _show(data, output_format="json")
    elif output_format in {"yaml", "yml"}:
        click.echo(yaml.safe_dump(data, sort_keys=False, allow_unicode=True).rstrip())
    elif output_format in {"table", "md"}:
        _show(data, kind="config", output_format=output_format)
    else:
        click.echo(f"Default profile: {data['default_profile']}")
        for name, profile in data["profiles"].items():
            click.echo(f"\n{name}:")
            for key, value in profile.items():
                click.echo(f"  {key}: {value}")


@config.command("set")
@click.option("--profile", "-P", help="Profile to update.")
@click.option("--url", "-u", help="TaIQ server URL.")
@click.option("--gw-url", "-g", help="Gateway URL.")
@click.option("--datalab-url", "-d", help="Datalab URL.")
@click.option("--default", "-D", is_flag=True, help="Make this profile the default.")
@click.pass_context
def config_set(ctx: click.Context, profile: str | None, url: str | None, gw_url: str | None,
               datalab_url: str | None, default: bool) -> None:
    """Set service URLs for a profile."""
    store = ConfigStore()
    name = profile or ctx.find_root().obj["profile"] or store.read()["default_profile"]
    selected = store.set_profile(name, url=url, gw_url=gw_url, datalab_url=datalab_url)
    if default:
        store.set_default(name)
    _show({"profile": name, "url": selected.url, "gw_url": selected.gw_url,
           "datalab_url": selected.datalab_url, "default": default})


@main.group(cls=AliasGroup)
def auth() -> None:
    """Store a browser session or API token for a profile."""


@auth.command("add")
@click.option("--token", "-t", help="API bearer token.")
@click.option("--file", "-f", type=click.Path(path_type=Path, exists=True), help="File containing a token.")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]), default="taiq", help="Service credential to save.")
@click.pass_context
def auth_add(ctx: click.Context, token: str | None, file: Path | None, service: str) -> None:
    """Save a bearer token in the selected profile."""
    if bool(token) == bool(file):
        raise click.UsageError("Supply exactly one of --token or --file")
    value = token or file.read_text(encoding="utf-8").strip()
    if not value:
        raise click.UsageError("Token is empty")
    store = ConfigStore()
    name = ctx.find_root().obj["profile"] or store.read()["default_profile"]
    prefix = "" if service == "taiq" else service + "_"
    if value.startswith("session="):
        store.set_profile(name, **{prefix + "token": "", prefix + "cookie": value})
        click.echo(f"Saved {service} session for {name}")
    else:
        store.set_profile(name, **{prefix + "token": value.removeprefix("Bearer "), prefix + "cookie": ""})
        click.echo(f"Saved {service} token for {name}")


@auth.command("login")
@click.option("--timeout", "-t", type=int, default=180, show_default=True, help="Seconds to wait for browser sign-in.")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]), default="taiq", help="Service to sign in to.")
@click.option("--browser", "-b", help="Chrome, Edge, or Chromium executable for sign-in.")
@click.pass_context
def auth_login(ctx: click.Context, timeout: int, service: str, browser: str | None) -> None:
    """Sign in at the service URL and save its verified browser session."""
    from .login import browser_login
    store = ConfigStore()
    name = ctx.find_root().obj["profile"] or store.read()["default_profile"]
    try:
        cookie = browser_login(store.profile(name).service_url(service), timeout, browser)
    except (TimeoutError, ValueError, RuntimeError, httpx.HTTPError) as exc:
        raise click.ClickException(str(exc)) from exc
    prefix = "" if service == "taiq" else service + "_"
    store.set_profile(name, **{prefix + "cookie": cookie, prefix + "token": ""})
    click.echo(f"Signed in to {service} ({name})")


@auth.command("status")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]), default="taiq", help="Service to check.")
@click.pass_context
def auth_status(ctx: click.Context, service: str) -> None:
    """Show the credential type without revealing it."""
    p = ConfigStore().profile(ctx.find_root().obj["profile"])
    prefix = "" if service == "taiq" else service + "_"
    _show({"service": service, "credential": "session" if getattr(p, prefix + "cookie") else
           "token" if getattr(p, prefix + "token") else "none"})


@auth.command("issue")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]),
              default="taiq", help="Service from which to issue a bearer token.")
@click.pass_context
def auth_issue(ctx: click.Context, service: str) -> None:
    """Exchange a signed-in browser session for a seven-day API token."""
    store = ConfigStore()
    name = ctx.find_root().obj["profile"] or store.read()["default_profile"]

    async def perform() -> dict:
        async with TaiqClient(store.profile(name), service) as client:
            return await client.request("POST", "/api/auth/tokens")

    try:
        issued = asyncio.run(perform())
    except (TaiqError, httpx.HTTPError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
    prefix = "" if service == "taiq" else service + "_"
    store.set_profile(name, **{prefix + "token": issued["token"], prefix + "cookie": ""})
    click.echo(f"Saved seven-day {service} API token for {name}")


@main.group(cls=AliasGroup)
def mcp() -> None:
    """Configure a small, selected TaIQ tool catalog in an agent harness."""


def mcp_options(*, require_toolset: bool = False, include_proto: bool = True):
    def decorate(function):
        if include_proto:
            function = click.option("--proto", "-p", type=click.Choice(["http", "stdio"]),
                                    help="MCP transport; add defaults to direct HTTP, update keeps the current transport.")(function)
        function = click.option("--toolset", "-t", required=require_toolset,
                                help="Comma-separated groups or tools, for example fs,job,ep or fs.list.")(function)
        function = click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]),
                                default="taiq", show_default=True, help="TaIQ service to configure.")(function)
        function = click.option("--workdir", "-w", type=click.Path(path_type=Path, file_okay=False),
                                help="Project directory; omit for the harness user configuration.")(function)
        return click.option("--app", "-a", required=True,
                            help="Harness: codex, claude, pi, opencode, or agy.")(function)
    return decorate


@mcp.command("add")
@mcp_options(require_toolset=True)
@click.option("--overwrite", "-W", is_flag=True,
              help="Replace an existing TaIQ entry with exactly these selected tools.")
@click.pass_context
def mcp_add(ctx: click.Context, app: str, workdir: Path | None, service: str,
            toolset: str, overwrite: bool, proto: str | None) -> None:
    """Add selected TaIQ MCP tools to a harness configuration."""
    from .mcp_harness import manage
    name = ctx.find_root().obj["profile"] or ConfigStore().read()["default_profile"]
    try:
        _show(manage("add", app, workdir, service, toolset, name, overwrite=overwrite, proto=proto))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@mcp.command("update")
@mcp_options(require_toolset=True)
@click.pass_context
def mcp_update(ctx: click.Context, app: str, workdir: Path | None, service: str,
               toolset: str, proto: str | None) -> None:
    """Add or remove selected groups and tools with + and - prefixes."""
    from .mcp_harness import manage
    name = ctx.find_root().obj["profile"] or ConfigStore().read()["default_profile"]
    try:
        _show(manage("update", app, workdir, service, toolset, name, proto=proto))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@mcp.command("rm")
@mcp_options(include_proto=False)
@click.pass_context
def mcp_rm(ctx: click.Context, app: str, workdir: Path | None, service: str,
           toolset: str | None) -> None:
    """Remove selected tools, or remove the entire TaIQ server entry."""
    from .mcp_harness import manage
    name = ctx.find_root().obj["profile"] or ConfigStore().read()["default_profile"]
    try:
        _show(manage("rm", app, workdir, service, toolset, name))
    except ValueError as exc:
        raise click.ClickException(str(exc)) from exc


@mcp.command("list")
@click.option("--app", "-a", help="Harness to inspect; omit to inspect all supported harnesses.")
@click.option("--workdir", "-w", type=click.Path(path_type=Path, file_okay=False),
              help="Project directory; omit for user configuration.")
def mcp_list(app: str | None, workdir: Path | None) -> None:
    """List configured TaIQ MCP entries and their selected toolsets."""
    from .mcp_harness import HARNESSES, list_config
    try:
        _show([item for harness in ((app,) if app else HARNESSES)
               for item in list_config(harness, workdir)])
    except (ValueError, json.JSONDecodeError) as exc:
        raise click.ClickException(str(exc)) from exc


mcp.add_alias("delete", "rm")
mcp.add_alias("ls", "list")


@mcp.group("tools", cls=AliasGroup)
def mcp_tools_group() -> None:
    """Browse MCP toolsets and the REST-backed tools they contain."""


@mcp_tools_group.command("list")
@click.option("--app", "-a", help="Mark tools installed in this harness.")
@click.option("--workdir", "-w", type=click.Path(path_type=Path, file_okay=False),
              help="Project directory; omit for the harness user configuration.")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]),
              help="Show only this service; omit to show all services.")
def mcp_tools_list(app: str | None, workdir: Path | None, service: str | None) -> None:
    """List available toolsets and tools; * marks installed selections."""
    from .mcp_harness import list_config
    from .mcp_tools import catalog

    try:
        entries = {item["server"].removeprefix("taiq-"): item["toolsets"]
                   for item in list_config(app, workdir)} if app else {}
        rows = []
        for current in ((service,) if service else ("taiq", "gw", "datalab")):
            tools = catalog(current)
            configured = entries.get(current, [])
            for group in sorted({name.split(".", 1)[0] for name in tools}):
                rows.append({"service": current, "toolset": group, "tool": "",
                             "installed": group in configured, "description": ""})
                for name in sorted(name for name in tools if name.startswith(group + ".")):
                    installed = group in configured or name in configured
                    rows.append({"service": current, "toolset": group, "tool": name,
                                 "installed": installed, "description": tools[name].description})
        ctx = click.get_current_context()
        if ctx.find_root().obj.get("output_format", "text") == "text":
            previous_service = None
            for row in rows:
                if row["service"] != previous_service:
                    click.echo(f"{row['service']}:")
                    previous_service = row["service"]
                if row["tool"]:
                    click.echo(f"    {'*' if row['installed'] else ' '} {row['tool']}  {row['description']}")
                else:
                    click.echo(f"  {'*' if row['installed'] else ' '} {row['toolset']}")
        else:
            _show(rows)
    except (ValueError, json.JSONDecodeError) as exc:
        raise click.ClickException(str(exc)) from exc


mcp_tools_group.add_alias("ls", "list")


def _make_resource(name: str, spec: Resource) -> click.Group:
    singular = {"members": "workspace member", "routers": "router", "gateways": "gateway",
                "keys": "API key", "registry": "ML registry", "job": "job",
                "endpoint": "endpoint"}.get(name, name)
    article = "an" if singular[0].lower() in "aeiou" or singular.startswith("ML ") else "a"
    plural = {"registry": "ML registries", "members": "workspace members",
              "keys": "API keys"}.get(name, singular + "s")
    @click.pass_context
    def resource_group(ctx: click.Context, **scope: str) -> None:
        ctx.obj = {**ctx.parent.obj, "registry_id": scope.get("registry"),
                   "workspace_id": scope.get("workspace")}

    if name == "job":
        resource_group = click.option("--registry", "-r", default="native", show_default=True,
                                      help="Job registry ID (Workspace Jobs uses native).")(resource_group)
    elif name == "members":
        resource_group = click.option("--workspace", "-w", help="Workspace ID for members.")(resource_group)
    group = click.group(cls=AliasGroup, name=name, help=spec.description)(resource_group)

    def path(ctx: click.Context, suffix: str = "") -> str:
        value = spec.path
        for key in ("registry_id", "workspace_id"):
            if "{" + key + "}" in value:
                supplied = ctx.obj.get(key)
                if not supplied:
                    raise click.UsageError(f"--{key.split('_')[0]} is required")
                value = value.replace("{" + key + "}", quote(supplied, safe=""))
        return value + suffix

    @group.command("list", help=f"List {plural}.")
    @query_options
    @click.pass_context
    def list_items(ctx: click.Context, query: tuple[str, ...]) -> None:
        kind = "cluster-list-wide" if name == "cluster" and ctx.obj.get("wide") else f"{name}-list"
        _run(ctx, "GET", path(ctx), params=_params(query), kind=kind)
    if name == "cluster":
        list_items.params.append(click.Option(
            ["--wide", "-w"], is_flag=True, expose_value=False,
            callback=lambda ctx, _param, value: ctx.ensure_object(dict).__setitem__("wide", value),
            help="Show cluster descriptions.",
        ))
    group.add_alias("ls", "list")

    @group.command("get", help=f"Get {article} {singular} by ID.")
    @click.argument(spec.id_name)
    @query_options
    @click.pass_context
    def get_item(ctx: click.Context, query: tuple[str, ...], **ids: str) -> None:
        if spec.can_get:
            _run(ctx, "GET", path(ctx, "/" + quote(ids[spec.id_name], safe="")), params=_params(query))
        else:
            data = _call(ctx, "GET", path(ctx), params=_params(query))
            rows = data.get("runtimes" if name == "cluster" else "members", [])
            key = "id" if name == "cluster" else "email"
            row = next((item for item in rows if str(item.get(key)) == ids[spec.id_name]), None)
            if row is None:
                raise click.ClickException(f"{name} {ids[spec.id_name]} was not found")
            _show(row, kind="cluster-get" if name == "cluster" else None)

    if spec.can_create:
        @group.command("create", help=f"Create {article} {singular} from JSON.")
        @body_options
        @click.pass_context
        def create_item(ctx: click.Context, data: str | None, file: Path | None, field: tuple[str, ...]) -> None:
            payload = _body(data, file, field)
            if payload is None:
                raise click.UsageError("Supply --data, --file, or --field")
            _run(ctx, "POST", path(ctx), data=payload)

    if spec.can_update:
        @group.command("update", help=f"Update {article} {singular} from JSON.")
        @click.argument(spec.id_name)
        @body_options
        @click.pass_context
        def update_item(ctx: click.Context, data: str | None, file: Path | None,
                        field: tuple[str, ...], **ids: str) -> None:
            payload = _body(data, file, field)
            if payload is None:
                raise click.UsageError("Supply --data, --file, or --field")
            _run(ctx, spec.update_method, path(ctx, "/" + quote(ids[spec.id_name], safe="")), data=payload)
        group.add_alias("set", "update")

    if spec.can_delete:
        @group.command("rm", help=f"Delete {article} {singular} by ID.")
        @click.argument(spec.id_name)
        @click.pass_context
        def remove_item(ctx: click.Context, **ids: str) -> None:
            _run(ctx, "DELETE", path(ctx, "/" + quote(ids[spec.id_name], safe="")))
        group.add_alias("delete", "rm")

    for action_name, action in spec.actions.items():
        names = re.findall(r"\{(\w+)\}", action.path)
        args = [key for key in names if key not in ("registry_id", "workspace_id")]

        def make_action(a: Action, arguments: list[str]):
            @click.pass_context
            def callback(ctx: click.Context, data: str | None, file: Path | None,
                         field: tuple[str, ...], query: tuple[str, ...], **values: str) -> None:
                route = a.path
                for key in names_from_path(a.path):
                    value = ctx.obj.get(key) if key in ("registry_id", "workspace_id") else values.get(key)
                    if not value:
                        raise click.UsageError(f"{key} is required")
                    route = route.replace("{" + key + "}", quote(value, safe=""))
                _run(ctx, a.method, route, data=_body(data, file, field), params=_params(query))
            callback = query_options(body_options(callback))
            for argument in reversed(arguments):
                callback = click.argument(argument)(callback)
            return callback

        group.add_command(click.command(action_name, help=action.description)(make_action(action, args)))
    return group


def names_from_path(path: str) -> list[str]:
    return re.findall(r"\{(\w+)\}", path)


def _service_group(name: str, service: str, description: str) -> click.Group:
    @click.group(cls=AliasGroup, name=name, help=description)
    @click.pass_context
    def group(ctx: click.Context) -> None:
        ctx.obj = {**ctx.parent.obj, "service": service}
    return group


for resource_name, resource_spec in SHARED.items():
    main.add_command(_make_resource(resource_name, resource_spec))

gateway = _service_group("gateway", "gw", "Gateway service resources.")
main.add_command(gateway)
main.add_alias("gw", "gateway")
for resource_name, resource_spec in {**SHARED, **GW}.items():
    gateway.add_command(_make_resource(resource_name, resource_spec))

datalab = _service_group("datalab", "datalab", "Datalab service resources.")
main.add_command(datalab)
main.add_alias("ml", "datalab")
for resource_name, resource_spec in {**SHARED, **ML}.items():
    datalab.add_command(_make_resource(resource_name, resource_spec))
for alias, canonical in {"mlregistry": "registry", "jobs": "job", "endpoints": "endpoint", "ep": "endpoint"}.items():
    datalab.add_alias(alias, canonical)


@main.group(cls=AliasGroup)
def fs() -> None:
    """Browse and edit files in the selected service."""


@fs.command("list")
@click.argument("path", default="")
@click.option("--kind", "-k", default="", help="File store kind.")
@click.option("--source", "-s", default="", help="Source name.")
@query_options
@click.pass_context
def fs_list(ctx: click.Context, path: str, kind: str, source: str, query: tuple[str, ...]) -> None:
    """List a file tree."""
    if kind and not source:
        source = "store"
    elif path and not source:
        try:
            source, kind, path = resolve_file_tree_path(path, _call(ctx, "GET", "/api/files/tree"))
        except ValueError as exc:
            raise click.UsageError(str(exc)) from exc
    _run(ctx, "GET", "/api/files/tree", params={**_params(query), "path": path, "kind": kind, "source": source},
         kind="fs")
fs.add_alias("ls", "list")


@fs.command("get")
@click.argument("path")
@click.option("--kind", "-k", required=True, help="File store kind.")
@click.pass_context
def fs_get(ctx: click.Context, path: str, kind: str) -> None:
    """Read a stored file."""
    _run(ctx, "GET", "/api/files/store-file", params={"kind": kind, "path": path})


@fs.command("update")
@click.argument("path")
@click.option("--kind", "-k", required=True, help="File store kind.")
@click.option("--content", "-c", help="New text content.")
@click.option("--file", "-f", type=click.Path(path_type=Path, exists=True), help="Read new content from file.")
@click.option("--revision", "-r", required=True, help="Current file revision for safe update.")
@click.pass_context
def fs_update(ctx: click.Context, path: str, kind: str, content: str | None,
              file: Path | None, revision: str) -> None:
    """Update a stored file."""
    if (content is None) == (file is None):
        raise click.UsageError("Supply exactly one of --content or --file")
    _run(ctx, "PUT", "/api/files/store-file", params={"kind": kind, "path": path},
         data={"content": content if content is not None else file.read_text(encoding="utf-8"), "revision": revision})
fs.add_alias("set", "update")


@fs.command("mkdir")
@click.argument("path")
@click.option("--kind", "-k", required=True, help="File store kind.")
@click.option("--parent", "-p", default="", help="Parent path.")
@click.pass_context
def fs_mkdir(ctx: click.Context, path: str, kind: str, parent: str) -> None:
    """Create a folder."""
    _run(ctx, "POST", "/api/files/folders", data={"kind": kind, "path": path, "parent_path": parent})


@fs.command("rm")
@click.argument("path")
@click.option("--kind", "-k", required=True, help="File store kind.")
@click.pass_context
def fs_rm(ctx: click.Context, path: str, kind: str) -> None:
    """Remove a file entry."""
    _run(ctx, "DELETE", "/api/files/entry", params={"kind": kind, "path": path})
fs.add_alias("delete", "rm")


@fs.command("rmdir")
@click.argument("path")
@click.option("--kind", "-k", required=True, help="File store kind.")
@click.pass_context
def fs_rmdir(ctx: click.Context, path: str, kind: str) -> None:
    """Remove an empty folder."""
    _run(ctx, "DELETE", "/api/files/folder", params={"source": "store", "kind": kind, "path": path})


@fs.command("upload")
@click.argument("file", type=click.Path(path_type=Path, exists=True, dir_okay=False))
@click.option("--kind", "-k", required=True, help="Destination file store kind.")
@click.option("--folder", "-d", default="", help="Destination folder.")
@click.option("--source", "-s", default="store", help="Upload source.")
@click.pass_context
def fs_upload(ctx: click.Context, file: Path, kind: str, folder: str, source: str) -> None:
    """Upload a local file."""
    async def perform() -> Any:
        profile = ConfigStore().profile(ctx.find_root().obj["profile"])
        async with TaiqClient(profile, ctx.obj["service"], timeout=ctx.find_root().obj["timeout"]) as client:
            with file.open("rb") as stream:
                response = await client.http.post("/api/files/upload", data={"source": source,
                    "kind": kind, "folder": folder}, files={"file": (file.name, stream)})
            if response.status_code >= 400:
                raise TaiqError(response.status_code, response.text[:500])
            return response.json()
    try:
        _show(asyncio.run(perform()))
    except (TaiqError, httpx.HTTPError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc
fs.add_alias("create", "upload")


for action_name, route in {
    "search": ("GET", "/api/files/search", "Search stored files and folders."),
    "trash": ("POST", "/api/files/trash", "Move a file to the trash."),
    "move": ("POST", "/api/files/move", "Move a file to another location."),
    "copy": ("POST", "/api/files/duplicate", "Duplicate a file."),
    "rename": ("POST", "/api/files/rename", "Rename a file."),
    "table-query": ("POST", "/api/files/table/query", "Run a query against a data table."),
    "repository-clone": ("POST", "/api/files/repository-clone", "Clone a Git repository into file storage."),
    "move-folder": ("POST", "/api/files/move-folder", "Move a folder to another location."),
    "copy-folder": ("POST", "/api/files/copy-folder", "Copy a folder and its contents."),
    "rename-folder": ("POST", "/api/files/rename-folder", "Rename a folder."),
    "table-export": ("POST", "/api/files/table/export", "Export data from a table."),
    "table-validate": ("POST", "/api/files/table/validate-query", "Validate a data table query."),
    "table-generate": ("POST", "/api/files/table/generate-query", "Generate a data table query."),
    "repository-create": ("POST", "/api/files/repository-create", "Create a Git repository in file storage."),
}.items():
    def make_fs_action(method: str, path: str):
        @click.pass_context
        @query_options
        @body_options
        def callback(ctx: click.Context, data: str | None, file: Path | None,
                     field: tuple[str, ...], query: tuple[str, ...]) -> None:
            _run(ctx, method, path, data=_body(data, file, field), params=_params(query))
        return callback
    fs.add_command(click.command(action_name, help=route[2])(make_fs_action(*route[:2])))


for service_group in (gateway, datalab):
    service_group.add_command(fs)


@main.command("api")
@click.argument("method", type=click.Choice(["get", "post", "put", "patch", "delete"], case_sensitive=False))
@click.argument("path")
@click.option("--service", "-s", type=click.Choice(["taiq", "gw", "datalab"]), help="Override service.")
@click.option("--save", "-S", type=click.Path(path_type=Path), help="Write response bytes to a file.")
@click.option("--upload", "-U", type=click.Path(path_type=Path, exists=True, dir_okay=False), help="Attach a file as multipart form data.")
@click.option("--upload-field", "-n", default="file", help="Multipart field name for --upload.")
@click.option("--form", "-m", multiple=True, help="Multipart form field KEY=VALUE; repeatable.")
@body_options
@query_options
@click.pass_context
def api(ctx: click.Context, method: str, path: str, service: str | None,
        save: Path | None, upload: Path | None, upload_field: str, form: tuple[str, ...],
        data: str | None, file: Path | None, field: tuple[str, ...], query: tuple[str, ...]) -> None:
    """Call any REST route, including multipart and binary operations."""
    if service:
        ctx.obj["service"] = service
    payload = _body(data, file, field)
    params = _params(query)
    if upload and payload is not None:
        raise click.UsageError("Use either JSON body options or --upload")
    if form and not upload:
        raise click.UsageError("--form requires --upload")
    if not save and not upload:
        _run(ctx, method.upper(), path, data=payload, params=params)
        return

    async def perform() -> Any:
        profile = ConfigStore().profile(ctx.find_root().obj["profile"])
        async with TaiqClient(profile, ctx.obj["service"], timeout=ctx.find_root().obj["timeout"]) as client:
            if upload:
                with upload.open("rb") as stream:
                    response = await client.raw_request(method.upper(), path, params=params,
                        form=_params(form), files={upload_field: (upload.name, stream)})
            else:
                response = await client.raw_request(method.upper(), path, params=params, data=payload)
            if save:
                save.write_bytes(response.content)
                return {"output": str(save), "bytes": len(response.content)}
            if "json" in response.headers.get("content-type", ""):
                return response.json()
            return response.text
    try:
        _show(asyncio.run(perform()))
    except (TaiqError, httpx.HTTPError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


gateway.add_command(api)
datalab.add_command(api)


@click.group(cls=AliasGroup)
def clouds() -> None:
    """Cloud providers, definitions, credentials and resources."""


@clouds.command("list")
@click.pass_context
def clouds_list(ctx: click.Context) -> None:
    """List configured cloud providers."""
    _run(ctx, "GET", "/api/admin/clouds", kind="clouds-list")
clouds.add_alias("ls", "list")


_CLOUD_ACTIONS = {
    "resources": Action("GET", "/api/admin/clouds/{name}/{kind}", "List provider resources"),
    "schema": Action("GET", "/api/admin/clouds/{name}/{kind}/schema", "Get resource schema"),
    "capabilities": Action("GET", "/api/admin/clouds/{name}/{kind}/capabilities", "Get resource capabilities"),
    "get": Action("GET", "/api/admin/clouds/{name}/{kind}/{resource_id}", "Get a cloud provider resource"),
    "create": Action("POST", "/api/admin/clouds/{name}/{kind}", "Create a provider resource"),
    "set": Action("PATCH", "/api/admin/clouds/{name}/{kind}/{resource_id}", "Update a resource"),
    "rm": Action("DELETE", "/api/admin/clouds/{name}/{kind}/{resource_id}", "Delete a resource"),
    "action": Action("POST", "/api/admin/clouds/{name}/{kind}/{resource_id}/actions/{action}", "Run a resource action"),
    "definition-create": Action("POST", "/api/admin/clouds/definitions", "Create a cloud definition"),
    "definition-set": Action("PUT", "/api/admin/clouds/definitions/{name}", "Update a cloud definition"),
    "definition-rm": Action("DELETE", "/api/admin/clouds/definitions/{name}", "Delete a cloud definition"),
    "credential": Action("PUT", "/api/admin/clouds/{name}/credential", "Set a cloud credential"),
}

for action_name, action in _CLOUD_ACTIONS.items():
    def make_cloud_action(a: Action):
        @click.pass_context
        def callback(ctx: click.Context, data: str | None, file: Path | None,
                     field: tuple[str, ...], query: tuple[str, ...], **values: str) -> None:
            path = a.path
            for key, value in values.items():
                path = path.replace("{" + key + "}", quote(value, safe=""))
            _run(ctx, a.method, path, data=_body(data, file, field), params=_params(query))
        callback = query_options(body_options(callback))
        for argument in reversed(names_from_path(a.path)):
            callback = click.argument(argument)(callback)
        return callback
    clouds.add_command(click.command(action_name, help=action.description)(make_cloud_action(action)))

clouds.add_alias("update", "set")
clouds.add_alias("delete", "rm")
gateway.add_command(clouds)
gateway.add_alias("cloud", "clouds")


@gateway.group(cls=AliasGroup)
def inference() -> None:
    """Inspect and synchronize gateway inference."""


@inference.command("status")
@click.pass_context
def inference_status(ctx: click.Context) -> None:
    """Show inference status."""
    _run(ctx, "GET", "/api/gw/inference")


@inference.command("sync")
@click.argument("workspace_uuid")
@click.pass_context
def inference_sync(ctx: click.Context, workspace_uuid: str) -> None:
    """Synchronize inference for a workspace."""
    _run(ctx, "POST", "/api/gw/inference/" + quote(workspace_uuid, safe="") + "/sync")


@click.command("send", help="Stream a chat request as server-sent events.")
@body_options
@click.pass_context
def chat_send(ctx: click.Context, data: str | None, file: Path | None,
              field: tuple[str, ...]) -> None:
    payload = _body(data, file, field)
    if payload is None:
        raise click.UsageError("Supply --data, --file, or --field")

    async def perform() -> None:
        profile = ConfigStore().profile(ctx.find_root().obj["profile"])
        collected = []
        async with TaiqClient(profile, ctx.obj["service"], timeout=ctx.find_root().obj["timeout"]) as client:
            async with client.http.stream("POST", "/api/chat/stream", json=payload) as response:
                if response.status_code >= 400:
                    raise TaiqError(response.status_code, (await response.aread()).decode(errors="replace")[:500])
                async for line in response.aiter_lines():
                    if ctx.obj.get("output_format", "text") == "text":
                        _show(line)
                    else:
                        collected.append(line)
        if ctx.obj.get("output_format", "text") != "text":
            _show(collected)
    try:
        asyncio.run(perform())
    except (TaiqError, httpx.HTTPError, ValueError) as exc:
        raise click.ClickException(str(exc)) from exc


for _group in (main.commands["chat"], gateway.commands["chat"], datalab.commands["chat"]):
    _group.add_command(chat_send)


def _choose_output_format(ctx: click.Context, _param: click.Parameter, value: str | None) -> None:
    if value is not None:
        ctx.ensure_object(dict)["output_format"] = value


def _add_output_options(group: click.Group, seen: set[int] | None = None) -> None:
    seen = set() if seen is None else seen
    for command in group.commands.values():
        if id(command) in seen:
            continue
        seen.add(id(command))
        if isinstance(command, click.Group):
            _add_output_options(command, seen)
        elif command not in (auth.commands["add"], auth.commands["login"]) and not any(
            "-o" in param.opts for param in command.params
        ):
            command.params.append(click.Option(
                ["--output", "-o"], type=click.Choice(FORMATS), default=None,
                callback=_choose_output_format, expose_value=False,
                help="Output format (default: text).",
            ))


_add_output_options(main)


if __name__ == "__main__":
    main()
