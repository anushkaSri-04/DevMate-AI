
"""Store hierarchical summary embeddings separately from code."""

from typing import Any

from devmate.services.embedding_service import EmbeddingService
from devmate.services.vector_store import VectorStore


class SummaryService:

    def __init__(
        self,
        embedding_service: EmbeddingService,
        persist_directory: str = "data/chroma_summaries",
    ):

        self.embedding_service = embedding_service

        self.vector_store = VectorStore(
            persist_directory=persist_directory
        )

    def index_summaries(
        self,
        repository: str,
        tree: dict[str, Any],
    ) -> dict[str, Any]:

        summary_chunks = []

        version = (
            f"{tree['fingerprint']}:"
            f"{tree['chunk_digest']}:"
            f"{tree['schema_version']}"
        )

        for node in tree["nodes"].values():

            # Original code vectors already exist.
            if node["level"] == 0:
                continue

            summary_chunks.append({
                "id": node["id"],
                "text": node["summary"],
                "code": node["summary"],
                "metadata": {
                    "repository": repository,
                    "node_id": node["id"],
                    "level": node["level"],
                    "type": node["type"],
                    "file": node.get("file", ""),
                    "module": node.get("module", ""),
                    "version": version,
                },
            })

        collection = self.vector_store.get_collection(repository)

        existing = collection.get(
            include=["metadatas"]
        )

        expected_ids = {
            chunk["id"]
            for chunk in summary_chunks
        }

        existing_ids = set(existing["ids"])

        if (
            expected_ids == existing_ids
            and all(
                metadata.get("version") == version
                for metadata in existing["metadatas"]
            )
        ):

            print("[SUMMARY] Embedding cache hit.")

            return {
                "status": "cached",
                "total_summaries": len(expected_ids),
            }

        print(
            f"[SUMMARY] Generating embeddings for "
            f"{len(summary_chunks)} summaries..."
        )

        embedded_summaries = (
            self.embedding_service.embed_chunks(
                summary_chunks
            )
        )

        stored_count = self.vector_store.add_chunks(
            repository=repository,
            chunks=embedded_summaries,
        )

        # Remove obsolete summary nodes after successful upsert.
        stale_ids = existing_ids - expected_ids

        if stale_ids:
            collection.delete(ids=list(stale_ids))

        print(
            f"[SUMMARY] Stored {stored_count} summaries."
        )

        return {
            "status": "success",
            "total_summaries": stored_count,
        }
