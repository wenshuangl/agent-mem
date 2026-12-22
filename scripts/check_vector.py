"""可选在线冒烟测试。首次运行会下载 Chroma 默认 ONNX 模型。"""

import tempfile

from agent_mem.memory.index import VectorIndex
from agent_mem.memory.memory_recall import MemoryRecall
from agent_mem.store import Store


def main():
    with tempfile.TemporaryDirectory() as directory:
        store = Store(directory)
        mid = store.add("The team chose PostgreSQL for the database.")
        store.add("The new logo uses a coral color palette.")
        index = VectorIndex(store)
        results = MemoryRecall(store, index).search("Which storage engine did we decide on?")
        assert results[0]["id"] == mid and results[0]["vector"] > 0
        store.delete(mid)
        index.sync()
        assert index.collection.count() == 1
        print("Chroma ONNX retrieval and deletion passed")


if __name__ == "__main__":
    main()
