# TaIQ Python CLI

Click commands and an async, headless Python client for the TaIQ, Gateway and Datalab REST services.

## Install

```bash
pip install -e .
taiq --help
```

The command is `taiq`. The Python library is `taiq_cli`; its HTTP client can be used without importing Click.

Configure selected tools in coding harnesses with `taiq mcp add`. See [the MCP guide](docs/mcp.md).

## First use

```bash
taiq config init
taiq config show
taiq config show -o yaml
taiq -P local auth login
taiq -P local auth login -s gw
taiq -P local auth login -s datalab
taiq -P local agent ls -q include_runtime_status=false
taiq -P local fs ls Data -s store -k local
taiq -P local fs ls Data -s store -k local -o md
taiq -P local gw gateways ls
taiq -P local ml endpoint ls
```

`cloud` is the default profile and uses the deployment hosts under `einnovator.org`. `local` points to `127.0.0.1:8280` for TaIQ, `:8281` for Gateway and `:8282` for Datalab. Configuration and credentials live in `~/.taiq/config.json`; the file is created automatically on first use. Set `TAIQ_CONFIG_DIR` to use another directory.

The browser login command opens the selected service's actual login URL in a fresh Chrome, Edge, or Chromium window. It verifies and saves that service's session cookie after sign-in. Use `auth login -b PATH` or `TAIQ_BROWSER` to choose a browser. The service receives `?headless=1` and shows a CLI sign-in success page after authentication. On a machine without a browser, use `auth add --token` or `auth add --file`. Token use depends on the selected server accepting bearer authentication for the requested route; current local web APIs commonly use a browser session.

Commands that print service data accept `-o text|table|yaml|yml|json|md`. Text is the default. File listings show names with `/` for directories; `api -S FILE` saves response bytes.

## Commands

| Scope | Resources |
| --- | --- |
| `taiq` | `config`, `auth`, `agent`, `chat`, `fs`, `cluster`, `members` |
| `taiq gw` or `taiq gateway` | `fs`, `chat`, `agent`, `cluster`, `members`, `routers`, `gateways`, `keys`, `clouds`, `inference` |
| `taiq ml` or `taiq datalab` | `fs`, `chat`, `agent`, `registry`, `job`, `endpoint`, `cluster`, `members` |

`mlregistry` aliases `registry`; `jobs` aliases `job`; `endpoints` and `ep` alias `endpoint`. Resource commands offer `list|ls`, `get`, `create`, `update|set`, and `rm|delete`. Cluster and member `get` filter the list response because those APIs have no detail route. Additional actions appear in each resource's `--help`. Options have short forms, including `--profile|-P`, `--data|-d`, `--file|-f`, `--field|-F`, and `--query|-q`.

Resource `ls` commands show selected columns with headers in text mode. `ml job ls` uses the `native` Workspace Jobs registry by default; pass `ml job -r REGISTRY_ID ls` for another registry. `cluster ls -w` also shows descriptions.

```bash
taiq -P local ml endpoint get ENDPOINT_ID
taiq -P local ml endpoint deploy ENDPOINT_ID
taiq -P local ml job -r native ls
taiq -P local ml job -r native create -f job.json
taiq -P local gw routers tier-add ROUTER_ID -d '{"key":"fast","name":"Fast"}'
taiq -P local fs ls
```

`create`, `update`, and most actions accept a JSON body through `--data`, `--file`, or repeated `--field key=value`. Some service schemas require fields beyond a name. Inspect `GET /openapi.json` or an existing resource before creating one. `taiq api METHOD PATH` exposes REST routes, including routes that have no named command yet:

```bash
taiq -P local api get /api/agents/template
taiq -P local api get /api/endpoints/catalog -s datalab
```

## Python library

```python
import asyncio
from taiq_cli import ConfigStore, TaiqClient

async def main():
    profile = ConfigStore().profile("local")
    async with TaiqClient(profile, "datalab") as client:
        endpoints = await client.list("/api/endpoints")
        print(endpoints)

asyncio.run(main())
```

## Guides

- [Configuration and authentication](docs/config-auth.md)
- [Agents, chat and files](docs/agents-chat-files.md)
- [Gateway](docs/gateway.md)
- [Datalab](docs/datalab.md)
- [REST coverage and development](docs/api.md)
