# Selected MCP tools in agent harnesses

`taiq mcp` configures Codex, Claude Code, Pi, OpenCode, or Antigravity (`agy`) to connect directly to the selected REST-backed MCP tools over HTTP by default. The URL points to the chosen service's `/api/mcp-selected` endpoint and advertises only the toolsets or individual tools you select. Use `--proto stdio` for the local bridge instead.

```shell
taiq -P local mcp add -a codex -w . -s datalab -t fs,job,ep
taiq -P local mcp add -a codex -s taiq -t fs --proto stdio
taiq -P local mcp add -a codex -s taiq -t fs -W
taiq -P local mcp update -a codex -w . -s datalab -t +registry,-job,+fs.get
taiq mcp ls -a codex -w .
taiq mcp tools ls -a codex -w . -s datalab
taiq mcp rm -a codex -w . -s datalab -t fs.get
taiq mcp rm -a codex -w . -s datalab
```

Omit `-w` to edit the harness user configuration. A project workdir must already exist. `mcp add` requires a new entry; `mcp update` changes an existing entry. Prefix selectors with `+` or `-` for updates (use `--toolset=-job` when a shell interprets a leading minus as an option). Removing the last selector removes the server entry. `mcp list` without `-a` shows TaIQ entries in all supported harnesses.

Use `mcp add -W` to replace an existing TaIQ server entry with exactly the specified selection. It preserves unrelated harness settings and MCP servers. Without `-w`, the CLI honors `CODEX_HOME`, `CLAUDE_CONFIG_DIR`, `PI_CODING_AGENT_DIR`, and `OPENCODE_CONFIG_DIR` when set for the respective harness.

Groups are `fs`, `agent`, `chat`, `cluster`, and `members` on all services; Gateway adds `routers`, `gateways`, and `keys`; DataLab adds `registry`, `job`, and `endpoint` (`ep`). A selector such as `fs.list` advertises only one operation. Each selected group can still contain many tools; inspect the number returned by `mcp add`.

`mcp tools ls` lists every supported group and tool across all three services. Use `-s` to show one service. With `-a`, an asterisk marks each tool enabled in that harness and each group selected as a whole. Use `-w` to inspect a project configuration instead of the harness user configuration.

Use `taiq auth login -s SERVICE` for a browser session. Then run `taiq auth issue -s SERVICE` to exchange it for a seven day bearer token in the CLI profile. You can also save an app-issued token with `taiq auth add -s SERVICE --token TOKEN`. Both credentials work with the REST-backed MCP bridge. Browser sessions and app-issued tokens also authenticate to the service's `/mcp/` endpoint. The installation administrator token remains available for direct MCP clients.

HTTP setup requires a credential in the selected profile and writes its bearer token or session cookie into the harness configuration. Protect that file. After changing or renewing a credential, run `mcp add -W` or `mcp update` to refresh the HTTP header. The stdio bridge reads the profile at run time and does not copy credentials into harness configuration.

For Codex, TaIQ configures read operations to run automatically and prompts for write operations. With Codex's global `approval_policy = "never"`, writes remain blocked; read operations such as `fs.list` still work. Restart Codex after changing its MCP configuration.
