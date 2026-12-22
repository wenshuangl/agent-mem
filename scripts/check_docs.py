"""Check local Markdown links, Python examples and documented CLI subcommands offline."""

import ast
import re
import shlex
import subprocess
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\]\(([^)\s]+)\)")
FENCE = re.compile(r"^```(\w+)\n(.*?)^```", re.MULTILINE | re.DOTALL)
CLI = re.compile(r"uv run (?:--locked )?agent-mem (.*)")


def anchors(text):
    for title in re.findall(r"^#+ (.+)$", text, re.MULTILINE):
        yield re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")


def check():
    files = sorted(ROOT.glob("*.md")) + sorted((ROOT / "docs").rglob("*.md"))
    commands = set()
    count = 0
    for path in files:
        text = path.read_text(encoding="utf8")
        for url in LINK.findall(text):
            parts = urlsplit(url)
            if parts.scheme or parts.netloc:
                continue
            dest = (path.parent / unquote(parts.path)).resolve() if parts.path else path
            if not dest.is_relative_to(ROOT) or not dest.is_file():
                raise ValueError(f"{path.name} contains a missing file link: {url}")
            if parts.fragment and unquote(parts.fragment) not in anchors(
                dest.read_text(encoding="utf8")
            ):
                raise ValueError(f"{path.name} contains a missing heading: {url}")
            count += 1
        for language, block in FENCE.findall(text):
            if language == "python":
                ast.parse(block, filename=str(path))
            if language != "sh":
                continue
            for line in block.splitlines():
                if match := CLI.fullmatch(line):
                    args = shlex.split(match[1])
                    while args and args[0] in ("--agent", "--project", "--user"):
                        args = args[2:]
                    commands.add(args[0])
    for name in sorted(commands):
        if not re.fullmatch("[a-z-]+", name):
            raise ValueError(f"Unknown command {name}")
        subprocess.run(
            [sys.executable, "-m", "agent_mem.cli", name, "--help"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    print(f"Checked {len(files)} documents, {count} local links and {len(commands)} CLI commands")


if __name__ == "__main__":
    check()
