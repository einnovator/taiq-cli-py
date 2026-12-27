"""Routes checked against TaIQ, Gateway and Datalab OpenAPI documents."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Action:
    method: str
    path: str
    description: str


@dataclass(frozen=True)
class Resource:
    path: str
    description: str
    id_name: str = "id"
    update_method: str = "PUT"
    can_get: bool = True
    can_create: bool = True
    can_update: bool = True
    can_delete: bool = True
    actions: dict[str, Action] = field(default_factory=dict)


SHARED = {
    "agent": Resource("/api/agents", "Agents and their runtimes", "agent_id", actions={
        "clone": Action("POST", "/api/agents/{agent_id}/clone", "Clone an agent"),
        "models": Action("GET", "/api/agents/{agent_id}/driver/models", "List driver models"),
        "ping": Action("POST", "/api/agents/{agent_id}/runtime/ping", "Ping the runtime"),
        "start": Action("POST", "/api/agents/{agent_id}/runtime/start", "Start the runtime"),
        "recreate": Action("POST", "/api/agents/{agent_id}/runtime/recreate", "Recreate the runtime"),
        "sync": Action("POST", "/api/agents/{agent_id}/runtime/sync", "Sync runtime settings"),
        "sandbox": Action("GET", "/api/agents/{agent_id}/runtime/sandbox", "Show runtime sandbox"),
        "sandbox-test": Action("POST", "/api/agents/{agent_id}/sandbox/test", "Test sandbox"),
        "worktree-set": Action("PUT", "/api/agents/{agent_id}/worktree", "Set worktree"),
        "worktree-rm": Action("DELETE", "/api/agents/{agent_id}/worktree", "Remove worktree"),
        "sandbox-type": Action("PUT", "/api/agents/{agent_id}/sandbox-type", "Set sandbox type"),
        "property": Action("PATCH", "/api/agents/{agent_id}/properties/{property_name}", "Update an agent property"),
        "schedule-set": Action("PUT", "/api/agents/{agent_id}/schedules/{schedule_id}", "Set schedule"),
        "schedule-rm": Action("DELETE", "/api/agents/{agent_id}/schedules/{schedule_id}", "Remove schedule"),
        "schedule-run": Action("POST", "/api/agents/{agent_id}/schedules/{schedule_index}/run", "Run schedule"),
        "run": Action("POST", "/api/agents/{agent_id}/runs", "Start an agent run"),
        "runs": Action("GET", "/api/agents/{agent_id}/runs", "List agent runs"),
        "run-get": Action("GET", "/api/agents/{agent_id}/runs/{run_id}", "Get an agent run"),
        "channels": Action("GET", "/api/agents/{agent_id}/channels", "List channels"),
        "channel-add": Action("POST", "/api/agents/{agent_id}/channels", "Add a channel"),
        "channel-set": Action("PUT", "/api/agents/{agent_id}/channels/{channel_id}", "Update a channel"),
        "channel-rm": Action("DELETE", "/api/agents/{agent_id}/channels/{channel_id}", "Remove a channel"),
    }),
    "chat": Resource("/api/sessions", "Chat sessions and messages", "session_id", update_method="PATCH", actions={
        "send": Action("POST", "/api/chat/stream", "Send a chat request; supply the API JSON body"),
        "answer": Action("POST", "/api/chat/questions/{question_id}/answer", "Answer a pending question"),
        "queue": Action("GET", "/api/sessions/{session_id}/queue", "Show queued messages"),
        "enqueue": Action("POST", "/api/sessions/{session_id}/queue", "Queue a message"),
        "state": Action("GET", "/api/sessions/{session_id}/state", "Get session state"),
        "state-set": Action("PATCH", "/api/sessions/{session_id}/state", "Update session state"),
        "memory": Action("GET", "/api/sessions/{session_id}/memory", "Get session memory"),
        "memory-set": Action("PUT", "/api/sessions/{session_id}/memory", "Update session memory"),
        "usage": Action("GET", "/api/sessions/{session_id}/usage", "Get usage"),
        "diffs": Action("GET", "/api/sessions/{session_id}/diffs", "List changes"),
        "feedback": Action("POST", "/api/sessions/{session_id}/feedback", "Send feedback"),
        "comment": Action("POST", "/api/sessions/{session_id}/comments", "Add a comment"),
        "organize": Action("PATCH", "/api/sessions/{session_id}/organize", "Organize session"),
        "rename": Action("POST", "/api/sessions/{session_id}/auto-rename", "Generate session title"),
    }),
    "cluster": Resource("/api/admin/clusters", "Runtime clusters", "runtime_id", can_get=False, actions={
        "test": Action("POST", "/api/admin/clusters/{runtime_id}/test", "Test a cluster"),
        "flags": Action("PATCH", "/api/admin/clusters/{runtime_id}/flags", "Set cluster flags"),
        "monitor": Action("GET", "/api/admin/clusters/{runtime_id}/monitor", "Get monitoring data"),
        "monitor-status": Action("GET", "/api/admin/clusters/{runtime_id}/monitor/status", "Get monitor status"),
        "monitor-setup": Action("POST", "/api/admin/clusters/{runtime_id}/monitor/setup", "Set up monitoring"),
    }),
    "members": Resource("/api/workspaces/{workspace_id}/members", "Workspace members", "email", update_method="PATCH", can_get=False, actions={
        "permissions": Action("PUT", "/api/workspaces/{workspace_id}/members/permissions", "Set member permissions"),
    }),
}

GW = {
    "routers": Resource("/api/gw/routers", "Model routing policies", "router_id", actions={
        "available-models": Action("GET", "/api/gw/routers/available-models", "List available models"),
        "tier-add": Action("POST", "/api/gw/routers/{router_id}/tiers", "Add a routing tier"),
        "tier-set": Action("PUT", "/api/gw/routers/{router_id}/tiers/{tier_key}", "Update a tier"),
        "tier-rm": Action("DELETE", "/api/gw/routers/{router_id}/tiers/{tier_key}", "Remove a tier"),
        "model-move": Action("POST", "/api/gw/routers/{router_id}/models/move", "Move a model"),
    }),
    "gateways": Resource("/api/gw/gateways", "Workspace inference gateways", "gateway_id", actions={
        "options": Action("GET", "/api/gw/gateways/options", "List gateway options"),
        "clone": Action("POST", "/api/gw/gateways/{gateway_id}/clone", "Clone a gateway"),
    }),
    "keys": Resource("/api/gw/keys", "Gateway API keys", "key_id", actions={
        "token": Action("GET", "/api/gw/keys/{key_id}/token", "Show a key token"),
        "regenerate": Action("POST", "/api/gw/keys/{key_id}/regenerate", "Regenerate a key"),
    }),
}

ML = {
    "registry": Resource("/api/admin/mlregistries", "ML registries", "registry_id", actions={
        "models": Action("GET", "/api/admin/mlregistries/{registry_id}/models", "List registered models"),
        "model-types": Action("GET", "/api/admin/mlregistries/{registry_id}/model-types", "List model types"),
        "model-add": Action("POST", "/api/admin/mlregistries/{registry_id}/models", "Register a model"),
        "model-get": Action("GET", "/api/admin/mlregistries/{registry_id}/models/{name}", "Get a model"),
        "model-rm": Action("DELETE", "/api/admin/mlregistries/{registry_id}/models/{name}", "Remove a model"),
        "model-clone": Action("POST", "/api/admin/mlregistries/{registry_id}/models/{name}/clone", "Clone a model"),
        "model-versions": Action("GET", "/api/admin/mlregistries/{registry_id}/model-versions", "List model versions"),
        "datasets": Action("GET", "/api/admin/mlregistries/{registry_id}/datasets", "List datasets"),
        "dataset-add": Action("POST", "/api/admin/mlregistries/{registry_id}/datasets", "Add a dataset"),
        "dataset-get": Action("GET", "/api/admin/mlregistries/{registry_id}/datasets/{resource_id}", "Get a dataset"),
        "experiments": Action("GET", "/api/admin/mlregistries/{registry_id}/experiments", "List experiments"),
        "experiment-get": Action("GET", "/api/admin/mlregistries/{registry_id}/experiments/{experiment_id}", "Get an experiment"),
        "experiment-runs": Action("GET", "/api/admin/mlregistries/{registry_id}/experiments/{experiment_id}/runs", "List experiment runs"),
        "run-get": Action("GET", "/api/admin/mlregistries/{registry_id}/runs/{run_id}", "Get a run"),
        "spaces": Action("GET", "/api/admin/mlregistries/{registry_id}/spaces", "List spaces"),
        "space-get": Action("GET", "/api/admin/mlregistries/{registry_id}/spaces/{resource_id}", "Get a space"),
        "collections": Action("GET", "/api/admin/mlregistries/{registry_id}/collections", "List collections"),
        "collection-get": Action("GET", "/api/admin/mlregistries/{registry_id}/collections/{resource_id}", "Get a collection"),
        "buckets": Action("GET", "/api/admin/mlregistries/{registry_id}/buckets", "List buckets"),
        "bucket-get": Action("GET", "/api/admin/mlregistries/{registry_id}/buckets/{resource_id}", "Get a bucket"),
        "tasks": Action("GET", "/api/admin/mlregistries/{registry_id}/tasks", "List tasks"),
        "task-add": Action("POST", "/api/admin/mlregistries/{registry_id}/tasks", "Create a task"),
        "task-get": Action("GET", "/api/admin/mlregistries/{registry_id}/tasks/{task_id}", "Get a task"),
        "task-events": Action("GET", "/api/admin/mlregistries/{registry_id}/tasks/{task_id}/events", "List task events"),
        "wandb-runs": Action("GET", "/api/admin/mlregistries/{registry_id}/wandb_runs", "List W&B runs"),
        "wandb-artifacts": Action("GET", "/api/admin/mlregistries/{registry_id}/wandb_artifacts", "List W&B artifacts"),
        "wandb-sweeps": Action("GET", "/api/admin/mlregistries/{registry_id}/wandb_sweeps", "List W&B sweeps"),
        "auth": Action("GET", "/api/admin/mlregistries/{registry_id}/auth", "Show registry authentication"),
        "auth-revoke": Action("POST", "/api/admin/mlregistries/{registry_id}/auth/revoke", "Revoke registry authentication"),
        "auth-regenerate": Action("POST", "/api/admin/mlregistries/{registry_id}/auth/regenerate", "Regenerate registry authentication"),
    }),
    "job": Resource("/api/jobs/{registry_id}/jobs", "Datalab jobs", "job_id", actions={
        "run": Action("POST", "/api/jobs/{registry_id}/jobs/{job_id}/runs", "Start a job run"),
        "runs": Action("GET", "/api/jobs/{registry_id}/jobs/{job_id}/runs", "List job runs"),
        "run-get": Action("GET", "/api/jobs/{registry_id}/jobs/{job_id}/runs/{run_id}", "Get a job run"),
        "source": Action("GET", "/api/jobs/{registry_id}/jobs/{job_id}/source", "Get job source"),
        "catalog": Action("GET", "/api/jobs/{registry_id}/catalog", "Get job catalog"),
        "sandbox-options": Action("GET", "/api/jobs/sandbox-options", "List sandbox options"),
        "sandbox-cluster-options": Action("GET", "/api/jobs/sandbox-options/{cluster_id}", "List options for a cluster"),
        "git-connectors": Action("GET", "/api/jobs/git-connectors", "List Git connectors"),
    }),
    "endpoint": Resource("/api/endpoints", "Model endpoints", "endpoint_id", actions={
        "catalog": Action("GET", "/api/endpoints/catalog", "Show endpoint catalog"),
        "clusters": Action("GET", "/api/endpoints/clusters", "List eligible clusters"),
        "git-connectors": Action("GET", "/api/endpoints/git-connectors", "List Git connectors"),
        "test": Action("POST", "/api/endpoints/{endpoint_id}/test", "Test an endpoint"),
        "clone": Action("POST", "/api/endpoints/{endpoint_id}/clone", "Clone an endpoint"),
        "deploy": Action("POST", "/api/endpoints/{endpoint_id}/deploy", "Deploy an endpoint"),
        "stop": Action("POST", "/api/endpoints/{endpoint_id}/stop", "Stop an endpoint"),
        "restart": Action("POST", "/api/endpoints/{endpoint_id}/restart", "Restart an endpoint"),
        "cleanup": Action("POST", "/api/endpoints/{endpoint_id}/cleanup", "Clean up an endpoint"),
        "tokens": Action("GET", "/api/endpoints/{endpoint_id}/tokens", "List endpoint tokens"),
        "token-add": Action("POST", "/api/endpoints/{endpoint_id}/tokens", "Create endpoint token"),
        "token-rotate": Action("POST", "/api/endpoints/{endpoint_id}/tokens/{token_id}/rotate", "Rotate endpoint token"),
        "token-rm": Action("DELETE", "/api/endpoints/{endpoint_id}/tokens/{token_id}", "Remove endpoint token"),
        "infer": Action("POST", "/api/endpoints/{endpoint_id}/infer", "Run inference"),
    }),
}
