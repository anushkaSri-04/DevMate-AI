
"""Top-down hierarchical retrieval for DevMate AI."""

from pathlib import Path
from typing import Any

from devmate.services.hierarchical_index import HierarchicalIndex
from devmate.services.vector_store import VectorStore


class HierarchicalRetriever:

    def __init__(
        self,
        persist_directory: str = "data/chroma",
    ):

        base = Path(persist_directory)

        hierarchy_directory = base.with_name(
            base.name + "_hierarchy"
        )

        summary_directory = base.with_name(
            base.name + "_summaries"
        )

        self.hierarchy = HierarchicalIndex(
            persist_directory=str(hierarchy_directory)
        )

        self.summary_store = VectorStore(
            persist_directory=str(summary_directory)
        )

    def select_scope(
        self,
        repository: str,
        query_embedding: list[float],
        source_files: list[dict[str, Any]],
        top_modules: int = 2,
        top_files: int = 4,
    ) -> dict[str, Any] | None:

        tree = self.hierarchy.load(repository)

        if not tree:
            return None

        # Reject a hierarchy built from older source files.
        if tree["fingerprint"] != self.hierarchy._fingerprint(
            source_files
        ):
            print("[RAPTOR] Stale hierarchy detected.")
            return None

        nodes = tree["nodes"]

        version = (
            f"{tree['fingerprint']}:"
            f"{tree['chunk_digest']}:"
            f"{tree['schema_version']}"
        )

        # Step 1: Find module summary nodes.
        module_ids = nodes[tree["root_id"]]["children"]

        if not module_ids:
            return None

        module_matches = self.summary_store.search(
            repository=repository,
            query_embedding=query_embedding,
            top_k=top_modules,
            allowed_ids=module_ids,
        )

        module_matches = [
            match for match in module_matches
            if match["metadata"].get("version") == version
        ]

        if not module_matches:
            return None

        # Step 2: Traverse selected module branches.
        candidate_file_ids = []

        for match in module_matches:

            node = nodes.get(match["id"])

            if node:
                candidate_file_ids.extend(
                    node["children"]
                )

        candidate_file_ids = list(
            dict.fromkeys(candidate_file_ids)
        )

        if not candidate_file_ids:
            return None

        # Step 3: Rank only relevant file summaries.
        file_matches = self.summary_store.search(
            repository=repository,
            query_embedding=query_embedding,
            top_k=top_files,
            allowed_ids=candidate_file_ids,
        )

        file_matches = [
            match for match in file_matches
            if match["metadata"].get("version") == version
        ]


        # Global file-summary safety net.
        all_file_ids = [
            node["id"]
            for node in nodes.values()
            if node["level"] == 1
        ]

        global_file_matches = (
            self.summary_store.search(
                repository=repository,
                query_embedding=query_embedding,
                top_k=top_files,
                allowed_ids=all_file_ids,
            )
        )

        global_file_matches = [
            match
            for match in global_file_matches
            if match["metadata"].get("version") == version
        ]

        combined_matches = {}

        for match in (
            global_file_matches + file_matches
        ):
            combined_matches.setdefault(
                match["id"],
                match,
            )

        file_matches = list(
            combined_matches.values()
        )

        print(
            "[RAPTOR] Global file-summary matches:",
            [
                nodes[match["id"]]["file"]
                for match in global_file_matches
                if match["id"] in nodes
            ],
            flush=True,
        )


        # Step 4: Collect original code chunk IDs.
        selected_files = []
        selected_chunk_ids = []

        for match in file_matches:

            node = nodes.get(match["id"])

            if not node:
                continue

            selected_files.append(node["file"])

            for child_id in node["children"]:

                child = nodes.get(child_id)

                if child and child["level"] == 0:
                    selected_chunk_ids.append(
                        child["chunk_id"]
                    )

        selected_chunk_ids = list(
            dict.fromkeys(selected_chunk_ids)
        )

        if not selected_chunk_ids:
            return None

        print(
            "[RAPTOR] Selected modules:",
            [
                nodes[match["id"]]["module"]
                for match in module_matches
            ],
        )

        print("[RAPTOR] Selected files:", selected_files)

        print(
            "[RAPTOR] Candidate code chunks:",
            len(selected_chunk_ids),
        )

        return {
            "repository": repository,
            "selected_files": selected_files,
            "allowed_chunk_ids": selected_chunk_ids,
            "total_candidate_chunks": len(selected_chunk_ids),
            "total_repository_chunks": (
                tree["stats"]["code_chunks"]
            ),
        }
