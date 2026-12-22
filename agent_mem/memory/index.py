"""可选的 Chroma 投影。只持久化向量与版本标识，正文始终从授权快照读取。"""

import hashlib


class VectorIndex:
    def __init__(self, store, embed=None):
        import chromadb
        from chromadb.config import Settings

        self.store = store
        self.client = chromadb.PersistentClient(
            path=str(store.base / "vectors"), settings=Settings(anonymized_telemetry=False)
        )
        name = "visible-" + hashlib.sha256(store.agent.encode()).hexdigest()[:24]
        self.collection = self.client.get_or_create_collection(
            name, metadata={"hnsw:space": "cosine"}
        )
        self.embed = embed or chromadb.utils.embedding_functions.DefaultEmbeddingFunction()

    @staticmethod
    def key(row):
        return f"{row['id']}-{row['revision']}"

    def sync(self, rows=None):
        if rows is None:
            rows = self.store.rows()
        live = {self.key(r): r for r in rows}
        previous = set(self.collection.get(include=[])["ids"])
        outdated = list(previous - live.keys())
        for start in range(0, len(outdated), 256):
            self.collection.delete(ids=outdated[start : start + 256])
        missing = list(live.keys() - previous)
        for start in range(0, len(missing), 64):
            group = missing[start : start + 64]
            self.collection.upsert(
                ids=group, embeddings=self.embed([live[key]["text"] for key in group])
            )
        return len(missing)

    def search(self, query, n=10, *, rows=None):
        rows = self.store.rows() if rows is None else rows
        self.sync(rows)
        live = {self.key(r): r for r in rows}
        if not live or n <= 0:
            return []
        result = self.collection.query(
            query_embeddings=self.embed([query]), n_results=min(n, len(live)), include=["distances"]
        )
        return [
            {**live[key], "distance": dist}
            for key, dist in zip(result["ids"][0], result["distances"][0])
            if key in live and dist < 0.85
        ]
