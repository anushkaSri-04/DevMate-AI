
"""Persistent AST-aware hierarchical indexing for DevMate AI."""

import ast
import hashlib
import json
import os
import tempfile

from collections import defaultdict
from pathlib import Path, PurePosixPath
from typing import Any


class HierarchicalIndex:
    """Build and persist repository summary trees."""

    SCHEMA_VERSION = 1

    def __init__(self, persist_directory: str = "data/hierarchy"):
        self.persist_directory = Path(persist_directory)
        self.persist_directory.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _hash(value: str) -> str:
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    def _tree_path(self, repository: str) -> Path:
        repo_hash = self._hash(repository)
        return self.persist_directory / f"{repo_hash}.json"

    @staticmethod
    def _compact(text: str, limit: int = 1200) -> str:
        return " ".join(text.split())[:limit]

    def _fingerprint(
        self,
        source_files: list[dict[str, Any]],
    ) -> str:

        files = sorted(
            [
                (item.get("path", ""), item.get("content", ""))
                for item in source_files
            ]
        )

        return self._hash(
            json.dumps(files, ensure_ascii=False)
        )

    def _summarize_file(
        self,
        file_path: str,
        content: str,
        chunks: list[dict[str, Any]],
    ) -> str:

        symbols = sorted({
            chunk["metadata"]["symbol"]
            for chunk in chunks
        })

        imports = set()
        calls = set()
        docstring = ""

        try:
            tree = ast.parse(content)
            docstring = ast.get_docstring(tree) or ""

            for node in ast.walk(tree):

                if isinstance(node, ast.Import):
                    imports.update(
                        alias.name for alias in node.names
                    )

                elif isinstance(node, ast.ImportFrom):
                    imports.add(node.module or "")

                elif isinstance(node, ast.Call):

                    if isinstance(node.func, ast.Name):
                        calls.add(node.func.id)

                    elif isinstance(node.func, ast.Attribute):
                        calls.add(node.func.attr)

        except SyntaxError:
            pass

        return self._compact(
            f"File: {file_path}. "
            f"Description: {docstring}. "
            f"Symbols: {', '.join(symbols)}. "
            f"Imports: {', '.join(sorted(imports))}. "
            f"Function calls: {', '.join(sorted(calls))}."
        )

    def build(
        self,
        repository: str,
        chunks: list[dict[str, Any]],
        source_files: list[dict[str, Any]],
    ) -> dict[str, Any]:

        fingerprint = self._fingerprint(source_files)

        chunk_digest = self._hash(json.dumps(
            sorted(
                (chunk["id"], chunk["text"])
                for chunk in chunks
            ),
            ensure_ascii=False,
        ))

        cached = self.load(repository)

        if (
            cached
            and cached.get("fingerprint") == fingerprint
            and cached.get("chunk_digest") == chunk_digest
            and cached.get("schema_version") == self.SCHEMA_VERSION
        ):
            print("[HIERARCHY] Cache hit.")
            return cached

        print("[HIERARCHY] Building summary tree...")

        sources = {
            item["path"]: item["content"]
            for item in source_files
        }

        files = defaultdict(list)
        modules = defaultdict(list)
        nodes = {}

        # Level 0: existing code chunks

        for chunk in chunks:
            metadata = chunk["metadata"]
            file_path = metadata["file"]

            node_id = f"chunk:{chunk['id']}"

            nodes[node_id] = {
                "id": node_id,
                "chunk_id": chunk["id"],
                "level": 0,
                "type": "code",
                "file": file_path,
                "symbol": metadata["symbol"],
                "start_line": metadata["start_line"],
                "end_line": metadata["end_line"],
                "summary": (
                    f"{metadata['type']} "
                    f"{metadata['symbol']} in {file_path}"
                ),
                "children": [],
            }

            files[file_path].append(chunk)

        # Level 1: file summaries

        for file_path, file_chunks in sorted(files.items()):

            node_id = f"file:{self._hash(file_path)}"

            summary = self._summarize_file(
                file_path,
                sources.get(file_path, ""),
                file_chunks,
            )

            nodes[node_id] = {
                "id": node_id,
                "level": 1,
                "type": "file_summary",
                "file": file_path,
                "summary": summary,
                "children": [
                    f"chunk:{chunk['id']}"
                    for chunk in file_chunks
                ],
            }

            module_path = str(
                PurePosixPath(file_path).parent
            )

            modules[module_path].append(node_id)

        # Level 2: module summaries

        module_ids = []

        for module_path, children in sorted(modules.items()):

            node_id = f"module:{self._hash(module_path)}"

            child_summaries = [
                self._compact(nodes[child]["summary"], 350)
                for child in children
            ]

            nodes[node_id] = {
                "id": node_id,
                "level": 2,
                "type": "module_summary",
                "module": module_path,
                "summary": self._compact(
                    f"Module: {module_path}. "
                    + " ".join(child_summaries),
                    1800,
                ),
                "children": children,
            }

            module_ids.append(node_id)

        # Level 3: repository summary

        root_id = "root"

        nodes[root_id] = {
            "id": root_id,
            "level": 3,
            "type": "repository_summary",
            "summary": self._compact(
                f"Repository: {repository}. "
                + " ".join(
                    nodes[node]["summary"]
                    for node in module_ids
                ),
                2400,
            ),
            "children": module_ids,
        }

        # Add parent references.

        for node in nodes.values():
            node["parent_id"] = None

        for parent in nodes.values():
            for child in parent["children"]:
                nodes[child]["parent_id"] = parent["id"]

        result = {
            "repository": repository,
            "schema_version": self.SCHEMA_VERSION,
            "fingerprint": fingerprint,
            "chunk_digest": chunk_digest,
            "root_id": root_id,
            "nodes": nodes,
            "stats": {
                "code_chunks": len(chunks),
                "file_summaries": len(files),
                "module_summaries": len(modules),
                "repository_summaries": 1,
                "total_nodes": len(nodes),
            },
        }

        self.save(repository, result)

        return result

    def save(
        self,
        repository: str,
        tree: dict[str, Any],
    ) -> None:

        path = self._tree_path(repository)

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=self.persist_directory,
            delete=False,
        ) as temp:

            json.dump(tree, temp, indent=2, ensure_ascii=False)
            temp_path = temp.name

        try:
            os.replace(temp_path, path)
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

        print(f"[HIERARCHY] Tree saved: {path}")

    def load(
        self,
        repository: str,
    ) -> dict[str, Any] | None:

        path = self._tree_path(repository)

        if not path.exists():
            return None

        try:
            tree = json.loads(
                path.read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            return None

        if tree.get("repository") != repository:
            return None

        return tree
