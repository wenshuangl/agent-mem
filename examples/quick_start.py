"""Run a complete memory lifecycle without touching the user's workspace."""

from tempfile import TemporaryDirectory

from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import Scope, Store


def main():
    with TemporaryDirectory(prefix="agentmem-demo-") as root:
        writer = Store(root, Scope(agent="main", project="demo"))
        peer = Store(root, Scope(agent="tech-expert", project="demo"))
        mid = writer.add("The API sends JSON", category="tech", importance=8)
        assert not MemoryRecall(peer).search("API")
        writer.share(mid, peer.agent)
        first = MemoryRecall(peer).search("API")[0]
        print(f"Shared v{first['revision']} · {first['text']}")

        writer.correct(mid, "The API sends JSON Lines", revision=1)
        assert not MemoryRecall(peer).search("API")
        print("The old share was revoked.")
        current = MemoryRecall(writer).search("API")[0]
        print(f"Owner v{current['revision']} · {current['text']}")
        assert len(writer.history(mid)) == 2
        writer.delete(mid, revision=2)
        assert not MemoryRecall(writer).search("API")
        print("Deleted both revisions. The temporary demo is complete.")


if __name__ == "__main__":
    main()
