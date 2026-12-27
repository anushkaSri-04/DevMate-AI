"""Hybrid lexical and semantic retrieval for DevMate AI."""

from typing import Any

from devmate.services.context_retrieval import (
    build_context_package,
    extract_source_context,
)
from devmate.services.embedding_service import EmbeddingService
from devmate.services.vector_store import VectorStore

from devmate.config import settings
from devmate.services.hierarchical_retriever import HierarchicalRetriever


class HybridRetriever:
    """Combine AST-based lexical retrieval with vector similarity search."""

    
    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        vector_store: VectorStore | None = None,
        enable_hierarchy: bool = False,
    ):
        self.embedding_service = (
            embedding_service or EmbeddingService()
        )

        self.vector_store = vector_store or VectorStore()

        self.hierarchy_router = None

        if enable_hierarchy:

            self.hierarchy_router = HierarchicalRetriever(
                persist_directory=(
                    self.vector_store.persist_directory
                )
            )

    @staticmethod
    def _context_key(context: dict) -> tuple:
        """Identify the same code section across retrieval methods."""

        return (
            context.get("file"),
            context.get("start_line"),
            context.get("end_line"),
        )



    @staticmethod
    def _reciprocal_rank(rank: int, k: int = 60) -> float:
        """Calculate a Reciprocal Rank Fusion contribution."""

        return 1.0 / (k + rank)


    def retrieve(
        self,
        analysis: dict[str, Any],
        source_files: list[dict[str, Any]],
        query: str,
        repository: str | None = None,
        max_contexts: int = 10,
        semantic_top_k: int = 10,
        rrf_k: int = 60,
    ) -> dict[str, Any]:

        arguments = {
            "analysis": analysis,
            "source_files": source_files,
            "query": query,
            "repository": repository,
            "max_contexts": max_contexts,
            "semantic_top_k": semantic_top_k,
            "rrf_k": rrf_k,
        }

        # Preserve the original retrieval method.
        if (
            self.hierarchy_router is None
            or not query
            or not query.strip()
        ):
            return self._retrieve_ranked(**arguments)

        repository = repository or analysis.get("repository")

        if not repository:
            return self._retrieve_ranked(**arguments)

        arguments["repository"] = repository

        # Generate the query embedding exactly once.
        query_embedding = self.embedding_service.embed_query(
            query
        )

        arguments["query_embedding"] = query_embedding

        scope = None

        try:

            scope = self.hierarchy_router.select_scope(
                repository=repository,
                query_embedding=query_embedding,
                source_files=source_files,
                top_modules=settings.hierarchical_top_modules,
                top_files=settings.hierarchical_top_files,
            )

        except Exception as exc:

            print(
                f"[RAPTOR] Scope selection failed: "
                f"{type(exc).__name__}",
                flush=True,
            )

        # No valid hierarchy: use global retrieval.
        if not scope:

            print(
                "[RAPTOR] Falling back to global retrieval.",
                flush=True,
            )

            result = self._retrieve_ranked(**arguments)

            result["hierarchy_used"] = False

            return result

        print(
            "[RAPTOR] Running scoped hybrid retrieval.",
            flush=True,
        )

        try:

            result = self._retrieve_ranked(
                **arguments,
                allowed_files=scope["selected_files"],
                allowed_chunk_ids=scope["allowed_chunk_ids"],
            )

            minimum_contexts = min(2, max_contexts)

            sufficient = (
                result["total_contexts"] >= minimum_contexts
                and result["semantic_results"] > 0
            )

            if sufficient:

                result["hierarchy_used"] = True
                result["hierarchy_scope"] = scope

                result["retrieval_method"] = (
                    "hierarchical_hybrid_rrf"
                )

                return result

        except Exception as exc:

            print(
                f"[RAPTOR] Scoped retrieval failed: "
                f"{type(exc).__name__}",
                flush=True,
            )

        print(
            "[RAPTOR] Falling back to global retrieval.",
            flush=True,
        )

        result = self._retrieve_ranked(**arguments)

        result["hierarchy_used"] = False
        result["hierarchy_scope"] = scope

        return result


    
    def _retrieve_ranked(
        self,
        analysis: dict[str, Any],
        source_files: list[dict[str, Any]],
        query: str,
        repository: str | None = None,
        max_contexts: int = 10,
        semantic_top_k: int = 10,
        rrf_k: int = 60,
        query_embedding: list[float] | None = None,
        allowed_files: list[str] | None = None,
        allowed_chunk_ids: list[str] | None = None,
    ) -> dict[str, Any]:

        """
        Retrieve and rank code using lexical and semantic search.

        Lexical retrieval:
            AST symbols, references, imports, files and keywords.

        Semantic retrieval:
            Embeddings and ChromaDB similarity search.

        Final ranking:
            Reciprocal Rank Fusion (RRF).
        """

        if not query or not query.strip():
            return {
                "repository": repository,
                "query": query,
                "total_contexts": 0,
                "lexical_results": 0,
                "semantic_results": 0,
                "contexts": [],
                "related_files": [],
                "insufficient_context": True,
            }

        repository = repository or analysis.get("repository")

        if not repository:
            raise ValueError(
                "Repository identifier is required for hybrid retrieval."
            )

        # ----------------------------------------------------
        # 1. Existing lexical and contextual retrieval
        # ----------------------------------------------------

        # if allowed_files is not None:
        #     allowed_file_set = set(allowed_files)

        #     source_files = [
        #         file
        #         for file in source_files
        #         if file.get("path") in allowed_file_set
        #     ]
        
        lexical_package = build_context_package(
            analysis=analysis,
            source_files=source_files,
            query=query,
            max_contexts=max_contexts * 2,
        )

        lexical_contexts = lexical_package["code_context"]

        # if allowed_files is not None:
        #     allowed_file_set = set(allowed_files)
        #
        #     lexical_contexts = [
        #         context
        #         for context in lexical_contexts
        #         if context.get("file") in allowed_file_set
        #     ]

        # ----------------------------------------------------
        # 2. Semantic retrieval through ChromaDB
        # ----------------------------------------------------

        if query_embedding is None:
            query_embedding = self.embedding_service.embed_query(
                query
            )

        search_options = {}

        if allowed_chunk_ids is not None:
            search_options["allowed_ids"] = allowed_chunk_ids

        semantic_results = self.vector_store.search(
            repository=repository,
            query_embedding=query_embedding,
            top_k=semantic_top_k,
            **search_options,
        )

        source_contexts = {}

        # ----------------------------------------------------
        # 3. Prepare lexical results
        # ----------------------------------------------------

        for context in lexical_contexts:
            key = self._context_key(context)

            if not all(key):
                continue

            if key not in source_contexts:
                source_contexts[key] = {
                    **context,
                    "retrieval_sources": ["lexical"],
                    "rrf_score": 0.0,
                }

        # ----------------------------------------------------
        # 4. Prepare semantic results
        # ----------------------------------------------------

        semantic_contexts = []

        for result in semantic_results:
            metadata = result.get("metadata", {})

            file_path = metadata.get("file")
            start_line = metadata.get("start_line")
            end_line = metadata.get("end_line")

            if (
                not file_path
                or start_line is None
                or end_line is None
            ):
                continue

            source = extract_source_context(
                source_files=source_files,
                file_path=file_path,
                start_line=int(start_line),
                end_line=int(end_line),
                padding=2,
            )

            if source is None:
                continue

            context = {
                **source,
                "type": "semantic_match",
                "symbol": metadata.get("symbol"),
                "semantic_similarity": result.get("similarity"),
                "vector_distance": result.get("distance"),
                "vector_chunk_id": result.get("id"),
                "retrieval_sources": ["semantic"],
                "rrf_score": 0.0,
            }

            semantic_contexts.append(context)

        # ----------------------------------------------------
        # 5. Apply Reciprocal Rank Fusion
        # ----------------------------------------------------

        for rank, context in enumerate(
            lexical_contexts,
            start=1,
        ):
            key = self._context_key(context)

            if key not in source_contexts:
                continue

            source_contexts[key]["rrf_score"] += (
                self._reciprocal_rank(rank, rrf_k)
            )

        for rank, context in enumerate(
            semantic_contexts,
            start=1,
        ):
            key = self._context_key(context)

            if key not in source_contexts:
                source_contexts[key] = context

            else:
                existing = source_contexts[key]

                if "semantic" not in existing["retrieval_sources"]:
                    existing["retrieval_sources"].append("semantic")

                existing["semantic_similarity"] = (
                    context["semantic_similarity"]
                )
                existing["vector_distance"] = (
                    context["vector_distance"]
                )
                existing["vector_chunk_id"] = (
                    context["vector_chunk_id"]
                )

            source_contexts[key]["rrf_score"] += (
                self._reciprocal_rank(rank, rrf_k)
            )

        # ----------------------------------------------------
        # 6. Sort combined results
        # ----------------------------------------------------

        combined_contexts = list(source_contexts.values())

        # Preserve the ranking produced by hierarchical retrieval.
        file_ranks = {
            file_path: rank
            for rank, file_path in enumerate(
                allowed_files or [],
                start=1,
            )
        }

        for context in combined_contexts:

            file_path = context.get("file")
            hierarchy_rank = file_ranks.get(file_path)

            hierarchy_score = 0.0

            if hierarchy_rank is not None:
                hierarchy_score = self._reciprocal_rank(
                    hierarchy_rank,
                    rrf_k,
                )

            context["hierarchy_rank"] = hierarchy_rank
            context["hierarchy_score"] = hierarchy_score

            context["ranking_score"] = (
                context["rrf_score"] + hierarchy_score
            )

        combined_contexts.sort(
            key=lambda item: (
                -item["ranking_score"],
                -item["rrf_score"],
                item["file"],
                item["start_line"],
            )
        )

        print("\n[RANKING] Top candidate contexts:")

        for index, context in enumerate(
            combined_contexts[:10],
            start=1,
        ):
            print(
                f"Rank: {index} | "
                f"File: {context.get('file')} | "
                f"Symbol: {context.get('symbol')} | "
                f"RRF: {context['rrf_score']:.5f} | "
                f"Hierarchy: {context['hierarchy_score']:.5f} | "
                f"Final: {context['ranking_score']:.5f}",
                flush=True,
            )

        selected_contexts = combined_contexts[:max_contexts]

        # ----------------------------------------------------
        # 7. Return hybrid retrieval package
        # ----------------------------------------------------

        return {
            "repository": repository,
            "query": query,
            "total_contexts": len(selected_contexts),
            "lexical_results": len(lexical_contexts),
            "semantic_results": len(semantic_contexts),
            "total_candidates": len(combined_contexts),
            "contexts": selected_contexts,
            "related_files": lexical_package["related_files"],
            "insufficient_context": len(selected_contexts) == 0,
            "retrieval_method": "hybrid_rrf",
        }