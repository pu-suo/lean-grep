"""Stage 1 + Stage 2 search pipeline."""

from .index import HybridIndex
from .models import Declaration


def _decl_to_dict(decl: Declaration, score: float) -> dict:
    return {
        "name":      decl.qualified_name,
        "kind":      decl.kind,
        "signature": decl.signature,
        "docstring": decl.docstring,
        "file":      decl.file,
        "line":      decl.line,
        "score":     score,
        "source":    decl.source,
    }


class SearchEngine:
    def __init__(self, index: HybridIndex, reranker=None) -> None:
        self._index    = index
        self._reranker = reranker

    def search(self, query: str, limit: int = 10, search_scope: str = "all") -> dict:
        results = self._index.search(query, top_k=50)

        if self._reranker is not None and search_scope != "local":
            results = self._reranker.rerank(query, results, top_k=limit)
        else:
            results = results[:limit]

        return {
            "results":    [_decl_to_dict(r.declaration, r.score) for r in results],
            "confidence": "high",
        }


def create_engine(
    lean_dir: str,
    index_path: str | None = None,
    alpha: float = 0.5,
) -> SearchEngine:
    """Load or build a HybridIndex and return a SearchEngine with a LeanFinderReranker."""
    import os

    from .reranker import LeanFinderReranker

    save_path = index_path or os.path.join(lean_dir, '.lean_grep_index')

    if os.path.isdir(save_path):
        index = HybridIndex.load(save_path)
    else:
        from .parser import parse_directory
        declarations = parse_directory(lean_dir)
        index = HybridIndex(declarations)
        index.save(save_path)

    return SearchEngine(index, reranker=LeanFinderReranker(alpha=alpha))


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python -m lean_grep.search <lean_dir> [index_path]")
        sys.exit(1)

    lean_dir   = sys.argv[1]
    index_path = sys.argv[2] if len(sys.argv) > 2 else None
    engine     = create_engine(lean_dir, index_path)

    while True:
        try:
            query = input("Query: ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not query:
            continue
        results = engine.search(query)
        for r in results["results"][:5]:
            print(f"  {r['score']:.3f}  {r['name']}  ({r['kind']})")
