# AgentMem

[English](README.md) · [接入说明](docs/clients.md) · [接口与数据](docs/reference.md) · [MIT](LICENSE)

让不同 AI 客户端共享一份本地记忆。你可以在一个客户端保存项目决定，在另一个客户端查来源、改内容，或者让不同项目各自独立。默认使用 SQLite，基础检索不需要模型密钥。

## 第一次使用

先安装 [uv](https://docs.astral.sh/uv/) 和 Git。以下命令适用于包含 v1 的仓库版本。

```sh
git clone https://github.com/wenshuangl/agent-mem.git
cd agent-mem
uv run agent-mem doctor
```

第一次运行自动安装依赖。看到 `"ok": true` 表示本机已通过 MCP 进程的写入、修正、检索与删除自检。自检使用临时数据。

**已装 Codex CLI 或 Claude Code 的用户，按需选一条。**

```sh
uv run agent-mem connect codex
uv run agent-mem connect claude
```

这会调用对应客户端的 CLI 注册用户级 MCP 服务，已有同名配置会保留。重载客户端，在提示时启用工具。之后客户端会按需启动记忆进程，平时不用开网页或手动运行服务。请保留仓库及其虚拟环境。

**其他客户端**可以生成适合本机的配置，例如 `uv run agent-mem config cursor`。把配置合并进已有文件。[查看全部客户端和使用规则](docs/clients.md)。

默认所有客户端共用 `default / default / main`，不会根据当前文件夹自动切换记忆。要隔离项目或只允许读取，可以这样生成配置。

```sh
uv run agent-mem --user me --project demo --agent reviewer config cursor --read-only
```

## 验收跨会话记忆

1. 告诉 Agent「用 AgentMem 记住，演示项目每周二开会，重要度 8」。
2. 新建会话，问「用 AgentMem 查演示项目什么时候开会，给我来源」。
3. 告诉它「把这条记忆改成每周三」，再次查询应返回周三。旧版本可在管理台查看。

接入后由客户端决定何时调用工具。可把 [使用规则](SKILL.md) 加到客户端指令中。发送给模型的检索结果仍会进入该客户端的上下文，避免保存密钥和不必要的个人信息。

## 管理台

```sh
uv run agent-mem serve --open
```

网页和 HTTP API 仅监听本机。省略 `--open` 可查看令牌文件位置。按 Ctrl+C 退出。支持新增、搜索、编辑、版本回溯、删除和调度记录查询。

![本地记忆管理台](docs/console.png)

使用独立 Python 环境时也可执行 `python -m pip install .`，后续直接调用 `agent-mem`。需要 Python 3.10+ 和 SQLite FTS5。

[接口与数据说明](docs/reference.md) 包含迁移预览、共享权限、向量检索、调度反馈、HTTP 和 Python 示例。
