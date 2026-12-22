# AgentMem 1.0 · 接口与数据

[中文首页](../README.zh.md) · [English](api.md) · [迁移与恢复](migration.md)

## 数据放在哪里

默认为 `~/.agent-mem`，可用环境变量 `AGENT_MEM_HOME` 指定独立目录。多客户端共享时，确保各进程使用同一目录和身份。使用 SQLite FTS5、JSON 函数和 WAL，建议本机磁盘。单个服务实例固定一个用户、项目和 Agent。不同用户或项目使用不同数据库。同一空间的 Agent 通过所有者和授权表隔离。项目名不会随当前目录自动变化。

这是本地可信用户模型。同一系统账号下能读数据库或启动任意命令的程序可以直接访问数据。数据库未加密，HTTP 仅监听 127.0.0.1，不适合直接暴露到公网。不要将访问令牌、数据库或生成的本机客户端配置提交到 Git。备份前请停止所有写入进程，保留数据目录中的附属文件。

## 生命周期与更新

- 写入立即持久化。HOT 是最近 2 小时内的查询视图，旧接口最多取 20 条。清空 HOT 不影响长期检索。
- 普通记忆在 2 小时后进入短期层，24 小时后进入长期层，30 天后转入归档。可加 `--archive` 搜索归档。默认满 90 天过期。
- 重要度 7–10 默认为核心记忆，长期保留。显式 `--ttl-days` 优先。到期立即不可见。`daily` 负责物理清理当前所有者的过期记录，只有运行时才执行。
- 类型可选 `working`、`episodic`、`semantic`、`procedural` 和 `experience`。类型与保留策略独立。
- 同一 ID 更正时递增版本。旧版本只有所有者能通过历史查看，更正撤销旧授权。两个写入使用同一旧版本时，后到的写入失败。分开写入的两条相互矛盾的事实不会自动合并。日期按 UTC 计算。
- 共享默认关闭。显式共享还要满足 `memory/.share-config.json` 的类别规则。个人信息、人物和偏好类别不可共享。分类使用关键词，不能替代人工判断。例子中的技术类允许共享给 tech-expert。
- 删除会清除当前 ID 的所有版本、授权、全文索引和实体关系。已导出的文件、原始笔记、独立调度日志、旧系统文件和客户端聊天记录不会被修改。向量索引在下次同步时清除失效 ID。检索始终按授权和当前版本检查结果。

```sh
uv run agent-mem write "API 接口使用 JSON" --importance 8 --kind semantic
uv run agent-mem search API
uv run agent-mem share ID tech-expert
uv run agent-mem --agent tech-expert search API
uv run agent-mem share ID tech-expert --revoke
uv run agent-mem correct ID "API 接口使用 JSON Lines" --revision 1
uv run agent-mem history ID
uv run agent-mem delete ID --revision 2
uv run agent-mem export ./notes.md
```

将 ID 换成写入返回的标识。导出只包含当前所有者的有效正文，包括未过期的归档，拒绝覆盖。Markdown 导出用于阅读，完整备份请保留数据库。

## 旧版和通用文件导入

```sh
uv run agent-mem migrate /path/to/workspace
uv run agent-mem migrate /path/to/workspace --apply
uv run agent-mem daily
uv run agent-mem status
uv run agent-mem graph
```

第一条执行校验和去重后回滚预览事务，可能创建空库。第二条在单次事务中写入默认空间。导入范围为指定目录下的 `MEMORY.md`、`memory/*.md`、`memory/hot_cache/<agent>.json`。HOT JSON 为包含 text、channel、timestamp 和可选 importance 的数组。旧系统广播产生的 internal 条目会跳过。旧调度统计、反馈规则和派生索引不会自动迁移。导入前先备份，预览不会修改原始文件。

`daily` 只同步当前空间自己的 Markdown，归属 main。文件名以 YYYY-MM-DD 开头时使用该日 UTC 零点，否则使用修改时间。逐行提取，跳过标题、引用和空行，同文件相同正文只计一次。MEMORY.md 内容至少为重要度 7。来源行消失时，未修正的导入记录会移除。手工修订过的记录及版本历史保留，计入 preserved_edits。独立新增的记忆不受影响。对其他目录再次运行 migrate --apply 才会重新同步该目录。某行被手动删除后，未改变的来源不会使它复活。

## MCP 工具和接入

[客户端设置](clients.md) · [可选使用规则](../SKILL.md)

| 工具 | 参数与结果 |
|---|---|
| remember | text、importance、kind、channel，返回 id |
| search | query、limit、archive，返回可见的当前版本、来源和得分 |
| context | topic、budget，按字符预算选择完整事实 |
| correct | memory_id、revision、text，返回新版本 |
| forget | memory_id、revision，删除所有版本 |
| dispatch | task、channel，返回 task_id、候选 Agent 和相关经验 |
| report | task_id、success、notes、quality，记录结果并提取经验 |

`agent-mem-mcp --read-only` 只提供 search、context。调度采用意图内的平滑质量均值，失败计零，未提供质量时成功计一。每个任务的首次结果生效，重试不会重复增加统计。将 [示例](../examples/routes.json) 放到对应空间的 routes.json 可以替换内置路由，配置的 Agent 名称需要由宿主系统映射到执行器。MCP 和 HTTP 调度均只做推荐和记录。旧版 Python 的 auto_dispatch 仅在明确提供完整 webhook 地址时才发送任务。

## HTTP 与 Python

运行 `uv run agent-mem serve`，按终端提示读取令牌文件。下面的 Python 示例从环境变量读取该文件的路径，不在代码里写入令牌。

```python
import os
from pathlib import Path
import httpx

token = Path(os.environ["TOKEN_FILE"]).read_text().strip()
with httpx.Client(base_url="http://127.0.0.1:8765/api/",
                  headers={"Authorization": "Bearer " + token}) as client:
    response = client.post("memories", json={"text": "Release on Friday", "importance": 8})
    response.raise_for_status()
    print(client.get("memories", params={"q": "Release"}).json())
```

| 资源 | 操作 |
|---|---|
| /api/status · /api/graph | GET 统计、当前实体关系和因果线索 |
| /api/memories | GET q、archive、limit、offset，POST 新增 |
| /api/memories/{id} | PATCH 传 text 和 revision，DELETE 查询参数 revision |
| /api/memories/{id}/history · /api/memories/{id}/share | GET 版本，POST 传 recipient 和 enabled |
| /api/context | GET topic 和 budget |
| /api/jobs · /api/jobs/{id} | GET 最近 100 条完成记录，POST 登记任务，向指定 ID POST 结果 |

直接使用 Python 无需启动服务。

```python
from agent_mem.store import Scope, Store
from agent_mem.memory.memory_recall import MemoryRecall

store = Store(scope=Scope(agent="reviewer", user="me", project="demo"))
mid = store.add("Release on Friday", importance=8)
store.correct(mid, "Release on Monday", revision=1)
print(MemoryRecall(store).get_context_for_topic("Release", budget=400))
```

## 检索和测试

默认离线检索先用 FTS5 选候选，结合 BM25、实体关联、时间、重要度和访问次数排序。可选向量检索首次需联网下载 Chroma 默认 ONNX 模型。多进程共享同一工作区时，建议只让一个 HTTP 服务进程维护 Chroma 本地索引。默认 MCP 配置使用无向量模式。

```sh
uv run --extra vector python scripts/check_vector.py
AGENT_MEM_VECTOR=1 uv run --extra vector agent-mem search "发布流程"
uv run --extra test --extra vector python -m pytest -q
uv run python -m agent_mem.memory.benchmark
```

基准测试为 12 条固定中英文检索样例，测首位命中、前三召回、倒数排名和隔离边界。它只适合版本回归，不能代表真实用户语料的准确率。旧版独立 JSON 工具保留用于兼容，v1 主路径使用 Store 和 MemoryRecall，旧工具不能代替 v1 授权接口。
