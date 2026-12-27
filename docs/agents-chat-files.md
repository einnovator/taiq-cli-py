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
taiq -P local fs ls Data -s store -k aws
taiq -P local fs ls Data -s store -k aws -o table
taiq -P local fs get Data/example.txt -k aws
taiq -P local fs mkdir test-cli -p Data -k aws
taiq -P local fs upload ./test-cli.txt -d Data/test-cli -k aws
taiq -P local fs rm Data/test-cli/test-cli.txt -k aws
taiq -P local fs rmdir Data/test-cli -k aws
```

`fs upload` (`fs create`) uses multipart upload. `fs update` (`fs set`) edits an existing text file and requires the `revision` returned by `fs get`. `fs rm` deletes a file, while `fs rmdir` deletes a folder. Search, move, duplicate, rename, table query/export, and repository actions accept API JSON bodies. Use `api` for other file routes such as dashboards, calendar connectors, history and downloads.

File listings default to readable names with `/` after folders. Use `-o table` or `-o md` for a directory table, or `-o json|yaml|yml` for the full API response. Other resource commands accept the same output formats.
