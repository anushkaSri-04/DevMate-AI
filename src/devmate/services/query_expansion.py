"""Technical abbreviation expansion for repository retrieval."""

import re


QUERY_EXPANSIONS = {
    "rrf": "reciprocal rank fusion",
    "ast": "abstract syntax tree",
    "rag": "retrieval augmented generation",
    "mcp": "model context protocol",
    "hyde": "hypothetical document embeddings",
    "raptor": "recursive abstractive processing for tree-organized retrieval",
    "llm": "large language model",
    "api": "application programming interface",
    "mrr": "mean reciprocal rank",
    "ndcg": "normalized discounted cumulative gain",
}


def expand_query(query: str) -> str:
    """Expand technical abbreviations while preserving the original query."""

    expansions = []

    for abbreviation, meaning in QUERY_EXPANSIONS.items():
        if re.search(rf"\b{re.escape(abbreviation)}\b", query, re.IGNORECASE):
            if meaning.lower() not in query.lower():
                expansions.append(meaning)

    if expansions:
        return f"{query} {' '.join(expansions)}"

    return query