# Selected MCP tools in agent harnesses

`taiq mcp` installs a local stdio MCP bridge in Codex, Claude Code, Pi, OpenCode, or Antigravity (`agy`). The bridge advertises only the toolsets and individual tools you select. It calls the same REST routes as the CLI and reads the selected profile from `~/.taiq/config.json` when a tool runs. Harness configuration files contain no TaIQ credential.

```shell
taiq -P local mcp add -a codex -w . -s datalab -t fs,job,ep
taiq -P local mcp update -a codex -w . -s datalab -t +registry,-job,+fs.get
taiq mcp ls -a codex -w .
taiq mcp rm -a codex -w . -s datalab -t fs.get
taiq mcp rm -a codex -w . -s datalab
```

Omit `-w` to edit the harness user configuration. A project workdir must already exist. `mcp add` requires a new entry; `mcp update` changes an existing entry. Prefix selectors with `+` or `-` for updates (use `--toolset=-job` when a shell interprets a leading minus as an option). Removing the last selector removes the server entry. `mcp list` without `-a` shows TaIQ entries in all supported harnesses.

Groups are `fs`, `agent`, `chat`, `cluster`, and `members` on all services; Gateway adds `routers`, `gateways`, and `keys`; DataLab adds `registry`, `job`, and `endpoint` (`ep`). A selector such as `fs.list` advertises only one operation. Each selected group can still contain many tools; inspect the number returned by `mcp add`.

Use `taiq auth login -s SERVICE` for a browser session. Then run `taiq auth issue -s SERVICE` to exchange it for a seven day bearer token in the CLI profile. You can also save an app-issued token with `taiq auth add -s SERVICE --token TOKEN`. Both credentials work with the REST-backed MCP bridge. Browser sessions and app-issued tokens also authenticate to the service's `/mcp/` endpoint. The installation administrator token remains available for direct MCP clients.
