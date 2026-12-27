# Datalab

`ml` and `datalab` select the Datalab URL. `registry|mlregistry`, `job|jobs`, and `endpoint|endpoints|ep` are aliases.

```bash
taiq -P local ml registry ls
taiq -P local ml registry create -d '{"name":"test-cli","provider":"mlflow","url":"http://localhost:5000"}'
taiq -P local ml registry models REGISTRY_ID
taiq -P local ml registry experiments REGISTRY_ID
taiq -P local ml job ls
taiq -P local ml job -r native ls
taiq -P local ml job -r native create -f job.json
taiq -P local ml job -r native run JOB_ID
taiq -P local ml endpoint ls
taiq -P local ml endpoint create -f endpoint.json
taiq -P local ml endpoint deploy ENDPOINT_ID
taiq -P local ml endpoint tokens ENDPOINT_ID
taiq -P local ml cluster ls
taiq -P local ml members -w WORKSPACE_ID ls
taiq -P local ml members -w WORKSPACE_ID update EMAIL -d '{"enabled":false,"notify_user":false,"send_email":false}'
taiq -P local ml members -w WORKSPACE_ID rm EMAIL
```

`job ls` without a registry lists job registries; `job -r ID ls` lists that registry's jobs. Job creation requires a `source` object. Endpoint creation requires a valid `engine` object, and the engine's fields depend on the selected type. `endpoint catalog` shows available types. Endpoint actions cover test, clone, deploy, stop, restart, cleanup, inference and token management. Registry actions cover models, datasets, experiments, tasks, spaces, collections, buckets and authentication. Cluster actions include test, flags and monitoring. `members` can invite, update and remove workspace members; use `-w` to select the workspace. The service requires disabling a member before removal.
