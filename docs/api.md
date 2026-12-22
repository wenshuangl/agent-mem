# Storage and API

[Home](../README.md) · [中文参考](reference.md) · [Client setup](clients.md) · [Migration](migration.md)

## Run a local example

From the checkout, `uv run python examples/quick_start.py` runs [this lifecycle](../examples/quick_start.py) in a temporary directory. For an application, create a store in a named scope.

```python
from agent_mem.store import Scope, Store
from agent_mem.memory.memory_recall import MemoryRecall

store = Store(scope=Scope(user="me", project="demo", agent="reviewer"))
mid = store.add("The demo is on Tuesday", importance=8, channel="python")
store.correct(mid, "The demo is on Wednesday", revision=1)
assert MemoryRecall(store).search("demo")[0]["revision"] == 2
print(store.history(mid))
store.delete(mid, revision=2)
```

## Scope and persistence

The default root is `~/.agent-mem`. Set `AGENT_MEM_HOME` before generating client settings to change it. CLI flags `--user`, `--project` and `--agent` come **before** the subcommand. The default is `default / default / main`. The MCP configuration generator records the absolute data directory and interpreter. Each HTTP or stdio process has a fixed identity.

A user and project select a SQLite database. Agents in the same database have separate owners and explicit grants. This boundary assumes a trusted OS account. A local user with direct filesystem access can read the unencrypted files. See [security and deletion](../SECURITY.md).

| Record | Default behavior |
| --- | --- |
| Importance 1–6 | Working for 2 hours, short term until 24 hours, long term until day 30, archived until day 90 |
| Importance 7–10 | Core memory with no default expiry |
| Explicit TTL | `--ttl-days` overrides both defaults. Expired items disappear immediately. Run `daily` for physical cleanup of this owner. |
| Archived | Include with `search QUERY --archive`. Ordinary searches omit them. |

Type is independent of retention. Choose `working`, `episodic`, `semantic`, `procedural` or `experience`. Stored dates use UTC. A correction creates a revision on the same ID. Edits and deletes through MCP, HTTP and CLI require the current revision. A stale write is rejected. Two independently saved facts are separate records, even if their contents disagree.

## Sharing

Only the owner can edit, delete, inspect history or grant access. Sharing requires both a grant to a named recipient and an allowed category. Private, person and preference categories cannot be shared. Classification uses keywords, so review the text yourself. For a technical entry, the built-in policy allows tech-expert and code-architect.

```sh
uv run agent-mem write "API v2 uses JSON" --importance 8
uv run agent-mem share ID tech-expert
uv run agent-mem --agent tech-expert search API
uv run agent-mem share ID tech-expert --revoke
```

Replace ID with the identifier returned by write. Corrections revoke existing grants. The owner must share the new revision explicitly. A client that has already received the old content keeps its own copy.

## Retrieval

The default pipeline selects authorized FTS5 candidates and ranks them with BM25, exact matches, entity links, recency, importance and access signals. The graph endpoint reports entity links and rule-based causal hints. Review these hints before relying on them.

Optional vector retrieval needs extra dependencies and a model download on first use. Set the environment variable for the process doing the search. These are POSIX shell examples.

```sh
uv run --extra vector python scripts/check_vector.py
AGENT_MEM_VECTOR=1 uv run --extra vector agent-mem search "release schedule"
```

Chroma stores embeddings keyed by memory ID and revision. The index is reconciled on vector search or `vector-sync`. Search rechecks the SQLite revision and visibility after inference. Use one process to manage a shared local Chroma index. A plain `uv run` can remove extras, so include `--extra vector` when using them.

## HTTP

Start `uv run agent-mem serve`. The terminal prints a token file path. Set TOKEN_FILE to that path in your application environment. Keep the token out of URLs, repositories and bug reports. The server listens on 127.0.0.1 and serves a REST API. MCP clients use stdio separately.

```python
import os
from pathlib import Path
import httpx

token = Path(os.environ["TOKEN_FILE"]).read_text().strip()
with httpx.Client(base_url="http://127.0.0.1:8765/api/",
                  headers={"Authorization": "Bearer " + token}) as client:
    created = client.post("memories", json={"text": "Demo on Friday", "importance": 8})
    created.raise_for_status()
    mid = created.json()["id"]
    changed = client.patch(f"memories/{mid}", json={"text": "Demo on Monday", "revision": 1})
    changed.raise_for_status()
    print(client.get("memories", params={"q": "Demo"}).json())
    client.delete(f"memories/{mid}", params={"revision": 2}).raise_for_status()
```

| Method | Path under /api | Inputs |
| --- | --- | --- |
| GET | /status, /graph | Current scope and counts, or visible graph |
| GET | /memories | q, archive, offset, limit (1–200) |
| POST | /memories | text, optional importance, channel, kind, ttl_days |
| PATCH | /memories/{id} | text, revision |
| DELETE | /memories/{id} | revision as query parameter |
| GET | /memories/{id}/history | All revisions for the owner |
| POST | /memories/{id}/share | recipient, enabled |
| GET | /context | topic and character budget (1–10000) |
| GET | /jobs | Last 100 completed tasks |
| POST | /jobs | task, channel |
| POST | /jobs/{task_id} | success, optional notes, duration, quality, trace |

A 401 means the token was rejected. A 404 can mean the record is outside the scope. For a 409, re-read the current revision and inspect the response before retrying. A 422 indicates malformed input.

## Task routing

The optional dispatcher maps intent keywords to candidate names, then uses historical quality within that intent. A failure scores zero. A successful task defaults to one unless the caller supplies quality in [0, 1]. The ranking score is (sum of quality + 1) / (completed tasks + 2).

```python
from agent_mem.core.dispatch import Dispatcher
from agent_mem.store import Scope, Store

dispatcher = Dispatcher(store=Store(scope=Scope(project="demo")))
job = dispatcher.check("Review the Python code")
print(job["agent"], job["task_id"])
# After your application observes the actual outcome, call
# dispatcher.report(task_id=job["task_id"], success=True, notes="What worked")
```

The host chooses whether and how to execute a task. The first report for an ID determines the result. Repeating it does not double-count. Notes become a separate experience memory. The job log survives deletion of the experience. Override the candidate mapping with a routes.json file in the database directory. Adapt [the sample](../examples/routes.json) to the agents your host actually provides.
