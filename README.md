# lean-grep

Hybrid semantic search over Lean 4 / Mathlib declarations. Combines BM25 sparse retrieval with a neural dense retriever (nomic-embed-text), and optionally reranks with the [Lean-Finder](https://huggingface.co/spaces/delta-lab-ai/Lean-Finder) Hugging Face API using an asymmetric multiplicative boost that promotes Mathlib hits without burying local declarations. Exposed as a Model Context Protocol (MCP) server tool for use from MCP-compatible clients.

## Installation

Requires Python 3.13+.

```bash
git clone <repo-url> lean-grep
cd lean-grep
python -m venv venv
source venv/bin/activate
pip install -e ".[dev]"
```

## Quick start

**1. Build an index** — recursively parses `.lean` files and writes a BM25 + dense index to disk.

```bash
build-index /path/to/lean/project --output /path/to/index
```

**2. Live ranking comparison** — runs each query through both the baseline retriever and the Lean-Finder-reranked pipeline, side by side. Requires internet (calls the live Hugging Face API).

```bash
python scripts/live_test.py /path/to/project --alpha 0.5
python scripts/live_test.py /path/to/project --alpha 0.5 \
  --query "filter preserves membership" "list append associativity"
```

Without `--query`, drops into an interactive REPL.

**3. Offline benchmark** — fully deterministic, no API calls.

```bash
pytest tests/ -v
python scripts/evaluate_ranking.py
```

## Live test output

`scripts/live_test.py` prints a four-column comparison per query:

| Column | Meaning |
|---|---|
| Baseline | Rank in the BM25+Dense-only result list (1-indexed; `-` if not in top `--limit`) |
| Boosted | Rank after Lean-Finder reranking |
| Δ | Positions moved. Positive means the result moved **up** after the boost; negative means it moved down. `new` = appeared only after reranking; `gone` = present in baseline but pushed out of the boosted top-N |
| Name | The declaration's qualified name |

Rows are sorted by boosted rank, with `gone` entries at the bottom.

## Offline benchmark

`scripts/evaluate_ranking.py` evaluates the ranking pipeline against the ground truth in `tests/benchmark_qrels.json`. It uses a `DeterministicMockReranker` that simulates the Lean-Finder API from a hardcoded query→names table, so results are reproducible and require no internet.

The script reports Mean Reciprocal Rank (MRR) broken down by intent category:

- `local_only` — declaration exists only in your local corpus; Lean-Finder cannot return it
- `local_over_mathlib` — local declaration that competes with strong Mathlib analogues
- `namespace_ambiguity` — multiple matching declarations differ only by namespace

It then sweeps alpha across `[0.1, 0.3, 0.5, 0.8, 1.2, 2.0]` and flags any value that regresses `local_only` MRR below the baseline — that is the failure mode the asymmetric boost is designed to prevent.

## MCP server

```bash
python -m lean_grep.server
```

Two tools are exposed:

- `lean_search(query, limit=10, project_root=None, session_id=None, search_scope="all", alpha=0.5)` — primary search entry point. Returns ranked results, or a clarification question plus `session_id` when intent is ambiguous.
- `lean_search_refine(session_id, choice)` — answer a clarification question from a previous `lean_search` call to refine the result set.

The `search_scope="local"` option skips the Lean-Finder reranker entirely, returning Stage 1 hybrid results only — useful when you know the target lives in the local project and want to avoid Mathlib competition.

## Tuning alpha

`alpha` controls how much authority the Lean-Finder API has over result ordering. `alpha=0` disables the boost entirely (pure BM25+Dense). Higher values give the API more pull on results it surfaces. Local files are never penalised regardless of alpha — the boost is multiplicative and only fires on qualified names the API returns, which are always Mathlib declarations. Start at `0.5` and use the sweep in `scripts/evaluate_ranking.py` to tune for your corpus.

## Project layout

| File | Responsibility |
|---|---|
| `src/lean_grep/parser.py` | Walks `.lean` files via ripgrep + regex and produces `Declaration` records |
| `src/lean_grep/index.py` | `HybridIndex`: BM25 sparse + neural dense embeddings, RRF-fused at search time |
| `src/lean_grep/reranker.py` | `LeanFinderReranker` (live API) and the asymmetric multiplicative boost formula |
| `src/lean_grep/search.py` | `SearchEngine` orchestration and the `create_engine` factory |
| `src/lean_grep/server.py` | MCP server exposing `lean_search` and `lean_search_refine` |
| `src/lean_grep/intent.py` | Low-confidence detection and clarification question generation |
| `src/lean_grep/session.py` | Multi-turn refinement session storage with TTL cleanup |
| `src/lean_grep/models.py` | Shared dataclasses: `Declaration`, `SearchResult` |

## Running tests

```bash
pytest tests/ -v
```
