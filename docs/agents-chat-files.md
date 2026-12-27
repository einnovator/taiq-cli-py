# Agents, chat and files

The shared TaIQ resource APIs exist on all three services. Without a service prefix, commands use the TaIQ URL. Prefix with `gw` or `ml` to use another server.

```bash
taiq -P local agent ls -q include_runtime_status=false
taiq -P local agent get AGENT_ID
taiq -P local agent create -f agent.json
taiq -P local agent clone AGENT_ID
taiq -P local agent models AGENT_ID
taiq -P local agent ping AGENT_ID
taiq -P local agent run AGENT_ID -d '{}'
taiq -P local agent schedule-run AGENT_ID 0
taiq -P local agent channels AGENT_ID
```

Agent creation requires `id`, `name`, `instructions`, and `runtime`; `/api/agents/template` supplies a complete starting payload. Agent actions cover runtime start, recreate, sync, sandbox test, worktree and sandbox type, properties, schedules, runs, and channels.

```bash
taiq -P local chat ls
taiq -P local chat get SESSION_ID
taiq -P local chat create -d '{}'
taiq -P local chat send -f request.json
taiq -P local chat queue SESSION_ID
taiq -P local chat state SESSION_ID
taiq -P local chat feedback SESSION_ID -d '{"rating":"positive"}'
```

Chat commands cover sessions, stream requests, questions, queued messages, state, memory, usage, diffs, comments and organization. `chat send` passes the JSON request to `/api/chat/stream` and prints event lines as they arrive. Increase the root `-t` timeout for long sessions.

```bash
taiq -P local fs ls
taiq -P local fs ls Documents/
taiq -P local fs ls Documents/papers/
taiq -P local fs ls Data -s store -k aws
taiq -P local fs ls Data -s store -k aws -o table
taiq -P local fs get Data/example.txt -k aws
taiq -P local fs mkdir test-cli -p Data -k aws
taiq -P local fs upload ./test-cli.txt -d Data/test-cli -k aws
taiq -P local fs rm Data/test-cli/test-cli.txt -k aws
taiq -P local fs rmdir Data/test-cli -k aws
```

`fs upload` (`fs create`) uses multipart upload. `fs update` (`fs set`) edits an existing text file and requires the `revision` returned by `fs get`. `fs rm` deletes a file, while `fs rmdir` deletes a folder. Search, move, duplicate, rename, table query/export, and repository actions accept API JSON bodies. Use `api` for other file routes such as dashboards, calendar connectors, history and downloads.

File listings default to a table with selected columns and `/` after folder names. All resource `ls` commands show selected columns with a header in text mode. Use `-o md` for Markdown, or `-o json|yaml|yml` for the full API response.

`fs ls` without a path shows the visible Files roots. A path beginning with a root name, such as `Documents/` or `Data/reports/`, resolves that root's source, store kind, and API path. Use `-s` and `-k` to address a service source and store kind explicitly.

`cluster ls` shows one row per cluster with a column header. Add `-w` to show descriptions. UUIDs appear in `-o json|yaml|yml` output and in `cluster get`, but are omitted from cluster listings.

`ml job ls` lists jobs in the `native` Workspace Jobs registry by default. Select another registry with `taiq ml job -r REGISTRY_ID ls`; the same default applies to other job commands.
