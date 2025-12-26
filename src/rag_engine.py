import glob
import hashlib
import os
from typing import Any, Dict, List

import chromadb
from chromadb.utils import embedding_functions


def _chunk_text(text: str, chunk_size: int = 800, overlap: int = 150) -> List[str]:
    text = text.strip()
    if not text:
        return []
    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + chunk_size)
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        if end >= len(text):
            break
        start = max(0, end - overlap)
    return chunks


def _extract_topic(content: str) -> str:
    for line in content.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return ""


def _infer_client(rel_path: str) -> str:
    parts = rel_path.replace("\\", "/").split("/")
    if "clients" not in parts:
        return ""
    filename = os.path.basename(rel_path)
    name, _ = os.path.splitext(filename)
    if name.startswith("_"):
        return ""
    return name


class WarehouseRAGEngine:
    def __init__(self, db_path: str = "./warehouse_db"):
        self.client = chromadb.PersistentClient(path=db_path)
        self.embedding_fn = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2"
        )
        self.collection = self.client.get_or_create_collection(
            name="warehouse_knowledge",
            embedding_function=self.embedding_fn,
        )

    def collection_count(self) -> int:
        return self.collection.count()

    def load_documents(self, data_dir: str, rebuild: bool = False) -> None:
        files = glob.glob(os.path.join(data_dir, "**/*.md"), recursive=True)
        if rebuild:
            self.client.delete_collection("warehouse_knowledge")
            self.collection = self.client.create_collection(
                name="warehouse_knowledge",
                embedding_function=self.embedding_fn,
            )

        existing_ids = set()
        can_upsert = hasattr(self.collection, "upsert")
        if not rebuild and not can_upsert and self.collection.count() > 0:
            existing_ids = set(self.collection.get(include=["metadatas"])["ids"])

        for file_path in files:
            with open(file_path, "r", encoding="utf-8") as f:
                content = f.read()

            chunks = _chunk_text(content)
            if not chunks:
                continue

            rel_path = os.path.relpath(file_path, data_dir)
            category = os.path.basename(os.path.dirname(file_path))
            filename = os.path.basename(file_path)
            topic = _extract_topic(content)
            client_name = _infer_client(rel_path)

            ids: List[str] = []
            documents: List[str] = []
            metadatas: List[Dict[str, Any]] = []

            for idx, chunk in enumerate(chunks):
                chunk_hash = hashlib.md5(chunk.encode("utf-8")).hexdigest()[:8]
                chunk_id = f"{rel_path}::{idx}::{chunk_hash}"
                if chunk_id in existing_ids:
                    continue
                ids.append(chunk_id)
                documents.append(chunk)
                metadatas.append(
                    {
                        "category": category,
                        "source": filename,
                        "topic": topic,
                        "client": client_name,
                        "path": rel_path,
                    }
                )

            if documents:
                if can_upsert:
                    self.collection.upsert(
                        documents=documents,
                        metadatas=metadatas,
                        ids=ids,
                    )
                else:
                    self.collection.add(
                        documents=documents,
                        metadatas=metadatas,
                        ids=ids,
                    )
                print(f"Loaded {len(documents)} chunks from {filename} ({category})")

    def query(self, query_text: str, n_results: int = 3) -> List[str]:
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
        )
        return results["documents"][0] if results["documents"] else []

    def query_with_sources(self, query_text: str, n_results: int = 3) -> List[Dict[str, Any]]:
        results = self.collection.query(
            query_texts=[query_text],
            n_results=n_results,
            include=["documents", "metadatas"],
        )
        documents = results["documents"][0] if results["documents"] else []
        metadatas = results["metadatas"][0] if results["metadatas"] else []
        combined: List[Dict[str, Any]] = []
        for doc, meta in zip(documents, metadatas):
            combined.append({"text": doc, "metadata": meta or {}})
        return combined


if __name__ == "__main__":
    engine = WarehouseRAGEngine()
    data_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
    engine.load_documents(data_path, rebuild=True)
    print("Warehouse RAG Knowledge Base ready!")
