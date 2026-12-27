<div align="center">

# DevMate AI

**A repository-aware AI coding assistant for Python codebases**

Static analysis · Retrieval-augmented generation · Local language models

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![ChromaDB](https://img.shields.io/badge/Vector%20DB-ChromaDB-5A45FF)
![Ollama](https://img.shields.io/badge/LLM-Ollama%20%7C%20Gemini-222222)
![MCP](https://img.shields.io/badge/Protocol-MCP-6E56CF)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)

[Repository](https://github.com/anushkaSri-04/DevMate-AI) · [CI Runs](https://github.com/anushkaSri-04/DevMate-AI/actions) · [Quick Start](#getting-started) · [Benchmarks](#retrieval-evaluation)

</div>

---

## Overview

Large codebases are hard to navigate by hand, especially when tracing execution, understanding unfamiliar functions, inspecting authentication or following dependencies across files. Generic coding assistants can produce plausible answers that are not grounded in the actual repository.

**DevMate AI retrieves source-code evidence from your repository before it generates an answer.** It connects to a GitHub repository, analyses its Python source, builds a searchable index and answers developer questions with source citations.

> **Project status:** Feature-complete for the current milestone. Retrieval benchmarking and local CPU inference have been demonstrated. Hierarchical retrieval remains experimental.


## Screenshots

### Home page
![DevMate AI home page](docs/screenshots/homepage.png)

### Repository overview
![Connected repository overview](docs/screenshots/repository.png)

### Codebase Q&A with source citations
![Codebase Q&A answer with source citations](docs/screenshots/ans.png)

## Table of Contents

- [Key Results](#key-results)
- [Features](#features)
- [Architecture](#architecture)
- [Technology Stack](#technology-stack)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Retrieval Evaluation](#retrieval-evaluation)
- [Local LLM Performance](#local-llm-performance)
- [Testing and Deployment](#testing-and-deployment)
- [Project Structure](#project-structure)
- [Limitations and Roadmap](#limitations-and-roadmap)
- [Author](#author)

## Key Results

Measured on a 50-question development benchmark over this repository (without query expansion).

| Retrieval method | Recall@10 | Recall@20 | Mean latency |
| --- | ---: | ---: | ---: |
| **Semantic** | **92%** | **98%** | **27.08 ms** |
| Hybrid RRF (default) | 91% | 96% | 83.79 ms |
| Hierarchical Hybrid RRF (experimental) | 76% | 82% | 114.94 ms |

- **Indexed snapshot:** 63 Python files, 287 code chunks and 66 hierarchical summaries.
- **Search-space reduction:** hierarchical routing cut semantic candidates by 87.23%, at the cost of recall.
- **Local inference:** selected optimised runs answered in about 13–20 seconds on a CPU ([details](#local-llm-performance)).

## Features

### Code understanding

- **GitHub integration:** fetches repository metadata, Python sources and issue information through the GitHub API.
- **Static analysis:** uses the Python AST to discover functions, classes, imports, calls, entry points and cross-file relationships.
- **Code indexing:** chunks source code, generates embeddings and stores vectors with source metadata in ChromaDB.

### Retrieval

- **Lexical search:** matches symbols, references, imports, filenames and code keywords.
- **Semantic search:** finds relevant chunks for natural-language questions using sentence-transformer embeddings.
- **Hybrid RRF:** fuses lexical and semantic rankings and identifies identical file/line contexts across methods.
- **Hierarchical routing:** narrows the search through repository, module and file summaries.
- **Query expansion:** expands abbreviations such as AST, MCP and RRF without an extra LLM call.

### Answer generation

- **Conversation context:** keeps session history and uses lightweight rules to tell follow-ups from independent questions.
- **Evidence budgeting:** validates and deduplicates retrieved evidence and controls prompt size.
- **Flexible LLM providers:** local Ollama inference or a configurable Google Gemini integration.

### Interfaces

- **REST API and MCP tools:** repository capabilities exposed through FastAPI and the Model Context Protocol.
- **Web dashboard:** connect, analyse, index and query a repository from the browser.

## Architecture

```mermaid
flowchart TD
    subgraph Indexing
        GH[GitHub repository] --> FETCH[Fetch Python sources]
        FETCH --> AST[AST and cross-file analysis]
        FETCH --> CHUNK[Code chunking]
        CHUNK --> EMB[Sentence-transformer embeddings]
        EMB --> VDB[(ChromaDB code index)]
        CHUNK --> TREE[RAPTOR-inspired summary tree]
        AST --> TREE
        TREE --> SE[(Summary embeddings)]
    end

    subgraph Query["Query and answer"]
        Q[Developer question] --> CONV[Session context and query expansion]
        CONV --> LEX[Global AST lexical search]
        CONV --> QE[Query embedding]
        QE --> SEM[Global or scoped semantic search]
        QE --> ROUTE[Optional hierarchical routing]
        ROUTE --> SEM
        LEX --> FUSION[RRF and optional hierarchy scoring]
        SEM --> FUSION
        FUSION --> EVID[Evidence validation and prompt budgeting]
        CONV --> EVID
        EVID --> LLM[Ollama or Gemini]
        LLM --> ANSWER[Grounded answer with citations]
    end

    SE --> ROUTE
    TREE --> ROUTE
    VDB --> SEM
```

### Hierarchical index

The hierarchy is **RAPTOR-inspired** and adapted to source-code structure. It does not reproduce the original RAPTOR clustering and recursive LLM summarisation algorithm.

```text
Repository summary       1
  └── Module summaries   8
      └── File summaries 57
          └── Code chunks 287

Summary nodes:          66
Total hierarchy nodes: 353
```

- **Indexing:** summaries are built from code structure. Their embeddings are stored separately from code vectors and cached while the index version is unchanged.
- **Retrieval:** one query embedding is reused by the router and the scoped semantic search. Global file-summary matches supplement module-level routing.
- **Fallback:** if no valid scope can be built, or scoped retrieval fails its minimum-result checks, the retriever can fall back to global hybrid search. Global lexical search stays active in the hierarchical branch.

### Reciprocal Rank Fusion

For each retrieved context $d$, the global hybrid retriever combines its rank contributions from the lexical and semantic lists:

```math
\operatorname{RRF}(d)=\sum_{r \in R}\frac{1}{k+\operatorname{rank}_r(d)}
```

- Ranks are one-based.
- The smoothing constant defaults to **k = 60**. It is not the number of retrieved results.
- The experimental hierarchical mode adds a file-rank prior to the RRF score. This is a separate heuristic and not part of standard RRF.

## Technology Stack

| Layer | Technology |
| --- | --- |
| Language | Python 3.11 |
| Backend | FastAPI, Uvicorn |
| Tool protocol | Model Context Protocol (MCP) |
| Repository integration | GitHub REST API, HTTPX |
| Static analysis | Python AST |
| Embeddings and vector store | Sentence Transformers, ChromaDB |
| Local generation | Ollama, Qwen2.5-Coder 3B |
| Cloud generation | Google Gemini (optional) |
| Frontend | HTML, CSS, JavaScript |
| Testing and DevOps | Pytest, Docker, GitHub Actions |

## Getting Started

### Prerequisites

- Python 3.11 and Git
- [Ollama](https://ollama.com), installed and running, for local generation
- A GitHub token with read access to the target repository
- Disk space for model weights and indexes (the 3B model was tested on a Windows laptop with 16 GB RAM)

### 1. Clone and install

```powershell
git clone https://github.com/anushkaSri-04/DevMate-AI.git
cd DevMate-AI
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
```

On Linux or macOS, activate with `source .venv/bin/activate`.

### 2. Configure the environment

Create a `.env` file in the project root. **Never commit credentials.**

```dotenv
GITHUB_TOKEN=your_github_token
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen2.5-coder:3b

HIERARCHICAL_INDEX_ENABLED=true
HIERARCHICAL_RETRIEVAL_ENABLED=false
HIERARCHICAL_TOP_MODULES=2
HIERARCHICAL_TOP_FILES=4
```

This builds the hierarchy but answers questions with global Hybrid RRF.

| Option | How to enable |
| --- | --- |
| Scoped hierarchical retrieval | Set `HIERARCHICAL_RETRIEVAL_ENABLED=true` |
| Google Gemini | Select the Gemini provider, then set `GEMINI_API_KEY` and a supported model |

See `src/devmate/config.py` for any additional settings.

### 3. Download the local model

```powershell
ollama pull qwen2.5-coder:3b
```

Local inference has no per-request API fees, though it uses your own compute.

### 4. Start the backend

From the project root:

```powershell
python -m uvicorn devmate.api:app --reload --app-dir src --host 127.0.0.1 --port 8000
```

### 5. Start the frontend

In a second terminal, from the project root:

```powershell
cd devmate-frontend
python -m http.server 5501
```

| Service | URL |
| --- | --- |
| Dashboard | http://127.0.0.1:5501 |
| FastAPI backend | http://127.0.0.1:8000 |
| Swagger documentation | http://127.0.0.1:8000/docs |
| Health check | http://127.0.0.1:8000/api/health |

> **Troubleshooting:** if the dashboard reports a CORS or connection error, check that the backend is running and that the API configuration permits the frontend origin.

## Usage

1. Open the dashboard and connect a repository by owner and name.
2. Analyse the repository.
3. Select **Index code**.
4. Ask a question.

**Example questions**

- How does DevMate calculate Reciprocal Rank Fusion?
- Where is GitHub authentication handled?
- How is the ChromaDB collection initialised?
- How are MCP tools registered?
- How does the hierarchical retriever select relevant files?
- Where is this function called? *(follow-up)*

## Retrieval Evaluation

### Benchmark setup

| Parameter | Value |
| --- | --- |
| Repository | `anushkaSri-04/DevMate-AI` |
| Dataset | 50 development questions, 59 labelled source sections, concentrated on hybrid retrieval, vector storage and context retrieval |
| Index | Clean build: 63 Python files, 287 code chunks, 66 summary nodes |
| Relevance rule | Same file and at least one overlapping line; each labelled section counted once for recall |
| Retrieval depth | Up to 20 contexts; RRF constant 60 |
| Hierarchical settings | Top 2 modules and top 4 files per summary search, with a global file-summary safety net |
| Aggregation | Macro-average across queries; no LLM generation involved |

### Without query expansion

| Method | Recall@5 | Recall@10 | Recall@20 | MRR@10 | NDCG@10 | Mean latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical | 0.5300 | 0.6900 | 0.7500 | 0.3850 | 0.4470 | 53.252 ms |
| Semantic | **0.8600** | **0.9200** | **0.9800** | **0.7142** | **0.7443** | **27.083 ms** |
| Hybrid RRF | 0.8100 | 0.9100 | 0.9600 | 0.6298 | 0.6709 | 83.794 ms |
| Hierarchical Hybrid RRF | 0.6800 | 0.7600 | 0.8200 | 0.5741 | 0.6027 | 114.938 ms |

### With query expansion

| Method | Recall@5 | Recall@10 | Recall@20 | MRR@10 | NDCG@10 | Mean latency |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Lexical | 0.5500 | 0.7100 | 0.7700 | 0.3890 | 0.4547 | 65.339 ms |
| Semantic | **0.8600** | **0.9200** | **0.9800** | **0.7192** | **0.7483** | **32.784 ms** |
| Hybrid RRF | 0.8300 | 0.9100 | 0.9600 | 0.6432 | 0.6811 | 102.353 ms |
| Hierarchical Hybrid RRF | 0.6600 | 0.7400 | 0.8000 | 0.5657 | 0.5915 | 142.920 ms |

### Hierarchical routing

| Metric | Without expansion | With expansion |
| --- | ---: | ---: |
| Mean code-chunk candidate reduction | 87.23% | 87.55% |
| Mean eligible code chunks (approx.) | 36.65 / 287 | 35.73 / 287 |
| Queries using the hierarchy | 50 / 50 | 50 / 50 |
| Global fallbacks | 0 | 0 |

### Interpretation

- **Semantic retrieval performed best** on this small repository, with the strongest metrics and lowest latency.
- **Hybrid RRF** adds structure-aware lexical evidence but did not exceed semantic search on this benchmark.
- **Hierarchical routing** greatly reduced the semantic search space, but lowered recall and added overhead. It is kept as an optional experiment.

### Reproduce the benchmark

Build a fresh code index and hierarchy from the same GitHub snapshot, and confirm that the labelled source ranges still match it. Then run from the project root:

```powershell
python -m evaluation.evaluate --questions evaluation/questions_v2.json --output-dir evaluation/results_clean
python -m evaluation.evaluate --questions evaluation/questions_v2.json --expand-queries --output-dir evaluation/results_clean_expanded
```

| Report | Contents |
| --- | --- |
| `summary.json` | Aggregated retrieval metrics and latency |
| `per_query.csv` | Query-level scores and candidate statistics |
| `ranked_results.json` | Ranked context metadata |

> **Scope of these results:** the benchmark measures retrieval, not answer correctness. Line-overlap relevance can be generous for large chunks, and fixed method order and shared model caching may affect latency. These are development-set results, not held-out results, and do not show generalisation to other repositories.

## Local LLM Performance

Tested on an Intel Core i5-1335U CPU with 16 GB RAM.

| Stage | Observed end-to-end time |
| --- | --- |
| Initial long-prompt development runs | ~117 s |
| Selected later runs (warm model, prompt budgeting, context changes) | ~13–20 s |

These runs used different queries, prompt lengths and warm/cold conditions, so they are **not a controlled latency benchmark**. LLM generation remains the dominant part of response time. Summary-embedding and repository-analysis caching are implemented; LLM prompt-cache hit rates have not been verified.

## Testing and Deployment

**Run the test suite**

```powershell
python -m pytest -q
```

Earlier development runs recorded 65 passing tests. Re-run the suite to confirm the status of your checkout.

**Build the Docker images**

```powershell
docker build -t devmate-api:local .
docker build -t devmate-frontend:local ./devmate-frontend
```

An earlier [GitHub Actions run](https://github.com/anushkaSri-04/DevMate-AI/actions/runs/42462501341) built both images successfully. Revalidate the latest changes in CI before deployment.

## Project Structure

Selected files and directories:

```text
DevMate-AI/
├── src/devmate/
│   ├── api.py                  # FastAPI application
│   ├── config.py               # Settings
│   ├── clients/
│   │   └── github_client.py
│   ├── mcp/
│   │   └── server.py           # MCP server
│   ├── services/
│   │   ├── source_code.py
│   │   ├── repository_code_analysis.py
│   │   ├── code_chunker.py
│   │   ├── embedding_service.py
│   │   ├── vector_store.py
│   │   ├── repository_indexer.py
│   │   ├── context_retrieval.py
│   │   ├── hybrid_retrieval.py
│   │   ├── hierarchical_index.py
│   │   ├── hierarchical_retriever.py
│   │   ├── query_expansion.py
│   │   ├── evidence_builder.py
│   │   ├── conversation_context.py
│   │   ├── repository_qa.py
│   │   └── llm_service.py
│   └── tools/
├── devmate-frontend/           # Web dashboard
├── evaluation/                 # Benchmark script and question sets
├── tests/
├── .github/workflows/
├── Dockerfile
└── pyproject.toml
```

## Limitations and Roadmap

**Current limitations**

- Analysis is Python-only, and static resolution cannot find every dynamic reference or runtime call.
- Retrieval quality varies with repository structure, chunk boundaries and question wording.
- Long source functions may exceed the prompt budget.

**Planned work**

- [ ] More precise extractive context compression for long functions
- [ ] Stronger relevance-based fallback for hierarchical routing, evaluated on larger repositories
- [ ] Separate evaluation of answer correctness, citation accuracy and follow-up handling
- [ ] Held-out benchmark across multiple repositories with controlled end-to-end latency
- [ ] Verified prompt-cache hit rates
- [ ] Commit-aware index invalidation for robust incremental indexing

## Author

**Anushka Srivastava**<br>
B.Tech in Artificial Intelligence & Data Science<br>
[GitHub](https://github.com/anushkaSri-04)