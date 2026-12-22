"""生成本机 stdio 配置。只有显式 connect 才调用客户端的注册命令。"""

import json
import shutil
import subprocess
import sys

from agent_mem.store import home

CLIENTS = (
    "codex",
    "claude",
    "claude-desktop",
    "cursor",
    "gemini",
    "copilot",
    "vscode",
    "opencode",
    "generic",
)
NAME = "agent-mem"


def launch(scope, read_only=False, *, directory=None):
    args = [
        "-m",
        "agent_mem.mcp_server",
        "--home",
        str(home() if directory is None else directory),
        "--agent",
        scope.agent,
        "--user",
        scope.user,
        "--project",
        scope.project,
    ]
    if read_only:
        args.append("--read-only")
    # 虚拟环境的 python 可能是符号链接，不可 resolve 到系统解释器。
    return sys.executable, args


def config(client, scope, read_only=False):
    exe, args = launch(scope, read_only)
    if client == "codex":
        return f"[mcp_servers.{NAME}]\ncommand = {json.dumps(exe, ensure_ascii=False)}\nargs = {json.dumps(args, ensure_ascii=False)}"
    if client == "opencode":
        data = {"mcp": {NAME: {"type": "local", "command": [exe, *args], "enabled": True}}}
    else:
        entry = {"command": exe, "args": args}
        if client in ("vscode", "copilot", "claude"):
            entry["type"] = "stdio"
        data = {"servers" if client == "vscode" else "mcpServers": {NAME: entry}}
    return json.dumps(data, ensure_ascii=False, indent=2)


def connect(client, scope, read_only=False):
    binary = shutil.which(client)
    if not binary:
        raise SystemExit(f"未找到 {client} CLI，请改用 agent-mem config {client}")
    prefix = [binary, "mcp"]
    check = subprocess.run(
        [*prefix, "get", NAME], check=False, capture_output=True, text=True, timeout=30
    )
    if check.returncode == 0:
        raise SystemExit("已存在 agent-mem 配置，未覆盖。请用 config 查看所需配置。")
    if not any(
        s in (check.stdout + check.stderr).lower()
        for s in ("not found", "no mcp server", "no such", "could not find")
    ):
        raise SystemExit("无法确认旧配置，未写入。请用 config 查看所需配置。")
    exe, args = launch(scope, read_only)
    flags = ["--scope", "user"] if client == "claude" else []
    subprocess.run([*prefix, "add", *flags, NAME, "--", exe, *args], check=True, timeout=30)
