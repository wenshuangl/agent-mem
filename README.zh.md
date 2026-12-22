# AgentMem

[![Python CI](https://github.com/wenshuangl/agent-mem/actions/workflows/python-ci.yml/badge.svg?branch=main)](https://github.com/wenshuangl/agent-mem/actions/workflows/python-ci.yml)
[English](README.md) · [客户端接入](docs/clients.md) · [接口与存储](docs/reference.md) · [旧版迁移](docs/migration.md) · [MIT](LICENSE)

**让不同 Agent 共用一份可以核对、修正和删除的本地记忆。** 在一个会话里记录项目决定，换个客户端还能查到来源。修正后搜索只返回新内容，旧版本的共享授权自动撤销。

默认使用 SQLite FTS5 和 BM25 检索中英文内容。基础模式无需下载向量模型、申请模型密钥或手动启动后台服务。

## 先试一次，不用配置客户端

安装 [uv](https://docs.astral.sh/uv/) 和 Git。也可[下载源码 ZIP](https://github.com/wenshuangl/agent-mem/archive/refs/heads/main.zip)，解压后进入项目目录，只执行最后两条命令。

```sh
git clone https://github.com/wenshuangl/agent-mem.git
cd agent-mem
uv run agent-mem doctor
uv run python examples/quick_start.py
```

首次运行会安装依赖。自检结果应包含 `"ok": true` 和七个工具。示例会写入一条接口约定、共享给另一位 Agent、修改约定并验证旧授权失效。两条命令都使用临时数据库，不写入你的日常记忆库。

## 接到你正在使用的 Agent

装有对应客户端 CLI 时，**按需选择一条命令**。它会注册名为 `agent-mem` 的用户级服务，已有同名配置会保留。

| 使用场景 | 在项目目录执行 |
| --- | --- |
| Codex | `uv run agent-mem connect codex` |
| Claude Code | `uv run agent-mem connect claude` |
| Cursor、Gemini CLI、Claude Desktop、Copilot、VS Code、OpenCode | [生成并合并本机配置](docs/clients.md) |
| 自研 Agent | [Python 和 HTTP 示例](docs/reference.md) |

请保留仓库及虚拟环境。重载客户端并启用工具后，客户端会按需启动本地 MCP 进程。工具何时被调用取决于客户端，可把[推荐指令](docs/clients.md#client-rules)加入使用规则。

> [!IMPORTANT]
> 默认身份为 `default / default / main`。切换文件夹不会自动切换记忆库。数据目录和身份都相同的客户端可以读写同一批数据。建议在接入前决定哪些项目需要隔离。例如 `uv run agent-mem --project demo --agent reviewer config cursor --read-only` 只开放该身份的搜索和上下文查询。

### 用两次对话验收

1. 告诉 Agent「用 AgentMem 记住，演示项目每周二开会，重要度 8」。
2. 在相同身份下新建会话，问「查一下 AgentMem，演示项目什么时候开会？给我来源」。
3. 告诉它「把这条记忆改成每周三」。确认工具记录里调用的是原 ID 的 `correct`。再次搜索应返回周三，所有者仍可查看周二的历史版本。

## 打开本地管理台

```sh
uv run agent-mem serve --open
```

可搜索、新增、编辑、查看历史版本、删除记忆和查询已完成的调度。服务只监听本机。省略 `--open` 时，终端会显示访问令牌的文件路径。按 Ctrl+C 停止。

![本地记忆管理台，展示不同来源、层级和版本的记录](docs/console.png)

## 按需阅读

| 目标 | 文档 |
| --- | --- |
| 搬迁旧笔记和 HOT 缓存 | [预览、导入与恢复](docs/migration.md) |
| 了解分层、共享、向量检索和调度 | [接口与数据说明](docs/reference.md) |
| 排查工具缺失或记忆查不到 | [接入故障排查](docs/clients.md#troubleshooting) |
| 查看改动或参与贡献 | [变更记录](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [安全说明](SECURITY.md) |

需要 Python 3.10+ 以及支持 FTS5、JSON 的 SQLite。在独立 Python 环境中也可用 `python -m pip install .` 安装，之后直接执行 `agent-mem`。
