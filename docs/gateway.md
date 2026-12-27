# Gateway

`gw` and `gateway` select the Gateway service URL. Shared `fs`, `chat`, `agent`, `cluster` and `members` commands work there too.

```bash
taiq -P local gw routers ls
taiq -P local gw routers create -d '{"id":"test_cli","name":"test-cli"}'
taiq -P local gw routers available-models
taiq -P local gw routers tier-add ROUTER_ID -f tier.json
taiq -P local gw routers model-move ROUTER_ID -d '{"model":"provider/model"}'
taiq -P local gw gateways ls
taiq -P local gw gateways create -d '{"name":"test-cli","enabled":false}'
taiq -P local gw gateways clone GATEWAY_ID
taiq -P local gw keys ls
taiq -P local gw keys create -d '{"name":"test-cli","enabled":false}'
taiq -P local gw keys regenerate KEY_ID
taiq -P local gw clouds ls
taiq -P local gw clouds resources PROVIDER KIND
taiq -P local gw clouds schema PROVIDER KIND
taiq -P local gw clouds action PROVIDER KIND RESOURCE_ID ACTION -f action.json
taiq -P local gw inference status
taiq -P local gw inference sync WORKSPACE_UUID
```

Routers expose tier add/set/remove and model movement. Gateways expose picker options and clone. Keys expose token retrieval and regeneration. Clouds expose provider definitions, credentials, resource schemas, resource create/update/delete and provider actions. Inference exposes status and workspace sync. `create`, `set` and `rm` map to the service's REST create/update/delete routes. The key token is sensitive and is printed only if you explicitly request it.
