"""Tests for the search pipeline, including reranker fallback behaviour."""

from src.lean_grep.index import HybridIndex
from src.lean_grep.models import Declaration, SearchResult
from src.lean_grep.reranker import LeanFinderReranker, MockReranker
from src.lean_grep.search import SearchEngine


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_declaration(name: str, kind: str = "theorem") -> Declaration:
    return Declaration(
        name=name,
        qualified_name=name,
        kind=kind,
        file="test.lean",
        line=1,
        signature=f"({name} : ℕ) : True",
        docstring=None,
        namespace=None,
    )


def _make_candidates(names: list[str]) -> list[SearchResult]:
    return [
        SearchResult(declaration=_make_declaration(n), score=float(i + 1))
        for i, n in enumerate(reversed(names))  # highest score first
    ]


# ---------------------------------------------------------------------------
# Fallback: garbage URL must not crash the pipeline
# ---------------------------------------------------------------------------

def test_lean_finder_reranker_fallback_on_bad_url():
    reranker   = LeanFinderReranker(endpoint_url="http://127.0.0.1:1")
    candidates = _make_candidates(["foo", "bar", "baz"])
    original_names = [sr.declaration.name for sr in candidates]

    result = reranker.rerank("add comm", candidates, top_k=3)

    assert isinstance(result, list)
    assert len(result) <= 3
    # Fallback returns the original slice unmodified.
    assert [sr.declaration.name for sr in result] == original_names


# ---------------------------------------------------------------------------
# MockReranker
# ---------------------------------------------------------------------------

def test_mock_reranker_returns_top_k():
    reranker   = MockReranker()
    candidates = _make_candidates(["a", "b", "c", "d", "e"])
    result     = reranker.rerank("anything", candidates, top_k=3)

    assert len(result) == 3
    scores = [r.score for r in result]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------------------
# SearchEngine with MockReranker: end-to-end
# ---------------------------------------------------------------------------

def test_search_engine_with_mock_reranker():
    declarations = [_make_declaration(n) for n in ["alpha", "beta", "gamma", "delta", "epsilon"]]
    index  = HybridIndex(declarations)
    engine = SearchEngine(index, reranker=MockReranker())

    out = engine.search("alpha", limit=3)

    assert "results" in out
    assert out["confidence"] == "high"
    assert len(out["results"]) <= 3
    expected_keys = {"name", "kind", "signature", "docstring", "file", "line", "score", "source"}
    for r in out["results"]:
        assert set(r.keys()) == expected_keys


# ---------------------------------------------------------------------------
# SearchEngine without reranker: plain slice
# ---------------------------------------------------------------------------

def test_search_engine_no_reranker():
    declarations = [_make_declaration(n) for n in ["x", "y", "z"]]
    index  = HybridIndex(declarations)
    engine = SearchEngine(index)

    out = engine.search("x", limit=2)

    assert len(out["results"]) <= 2
    assert out["confidence"] == "high"
