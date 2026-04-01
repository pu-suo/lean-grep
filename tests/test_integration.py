"""End-to-end integration tests for the lean-grep pipeline."""

import time
from unittest.mock import patch

import pytest

from src.lean_grep.index import HybridIndex
from src.lean_grep.intent import apply_refinement, clarify
from src.lean_grep.models import Declaration, SearchResult
from src.lean_grep.reranker import MockReranker
from src.lean_grep.search import SearchEngine
from src.lean_grep.session import SessionManager


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

TEST_DATA = "test_data"


@pytest.fixture(scope="module")
def engine():
    """Build a SearchEngine from test_data once for the module."""
    from src.lean_grep.parser import parse_directory
    declarations = parse_directory(TEST_DATA)
    index = HybridIndex(declarations)
    return SearchEngine(index)  # no reranker — offline


@pytest.fixture(scope="module")
def engine_with_mock_reranker():
    from src.lean_grep.parser import parse_directory
    declarations = parse_directory(TEST_DATA)
    index = HybridIndex(declarations)
    return SearchEngine(index, reranker=MockReranker())


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _make_decl(
    name: str,
    kind: str = "theorem",
    namespace: str | None = None,
    signature: str = "",
    is_finite: bool = False,
) -> Declaration:
    return Declaration(
        name=name,
        qualified_name=(f"{namespace}.{name}" if namespace else name),
        kind=kind,
        file="test.lean",
        line=1,
        signature=signature,
        docstring=None,
        namespace=namespace,
        is_finite=is_finite,
    )


def _sr(name: str, score: float = 1.0, **kwargs) -> SearchResult:
    return SearchResult(declaration=_make_decl(name, **kwargs), score=score)


# ---------------------------------------------------------------------------
# 1. test_simple_search
# ---------------------------------------------------------------------------

def test_simple_search(engine):
    """A query for a known theorem name should return it in the top 5."""
    result = engine.search("add assoc nat", limit=10)

    assert "results" in result
    names = [r["name"] for r in result["results"]]
    assert any("add_assoc_nat" in n for n in names[:5]), (
        f"add_assoc_nat not in top 5; got {names[:5]}"
    )


# ---------------------------------------------------------------------------
# 2. test_full_pipeline_no_reranker
# ---------------------------------------------------------------------------

def test_full_pipeline_no_reranker(engine):
    """Pipeline works without a reranker and returns the expected schema."""
    result = engine.search("list length append", limit=5)

    assert result["confidence"] == "high"
    assert isinstance(result["results"], list)
    assert len(result["results"]) <= 5

    expected_keys = {"name", "kind", "signature", "docstring", "file", "line", "score", "source"}
    for r in result["results"]:
        assert set(r.keys()) == expected_keys
        assert isinstance(r["score"], float)
        assert isinstance(r["line"], int)


def test_full_pipeline_with_mock_reranker(engine_with_mock_reranker):
    """Pipeline with MockReranker completes without error and returns valid schema."""
    result = engine_with_mock_reranker.search("nat add comm", limit=5)

    assert "results" in result
    assert isinstance(result["results"], list)


# ---------------------------------------------------------------------------
# 3. test_clarification_flow
# ---------------------------------------------------------------------------

def test_clarification_flow():
    """Namespace ambiguity triggers a clarification, then refinement filters results."""
    # Scores kept below 0.85 and within 0.15 of each other so that
    # assess_confidence does not short-circuit to "high".
    sr_nat = _sr("add_comm", score=0.75, namespace="Nat",
                 signature="(a b : ℕ) : a + b = b + a")
    sr_int = _sr("add_comm", score=0.70, namespace="Int",
                 signature="(a b : ℤ) : a + b = b + a")
    sr_list = _sr("length_nil", score=0.65, namespace="List",
                  signature="(α : Type*) : [].length = 0")

    candidates = [sr_nat, sr_int, sr_list]

    # Confidence check — mixed namespaces should be low.
    cl_info = clarify(candidates)
    assert cl_info["confidence"] == "low", "Expected low confidence for mixed namespaces"

    clarification = cl_info.get("clarification")
    assert clarification is not None, "Expected a clarification question"
    assert "question" in clarification
    assert "options" in clarification

    # Refine to Nat namespace.
    refined = apply_refinement(candidates, dimension=7, choice="Nat")
    assert len(refined) >= 1
    assert all(sr.declaration.namespace == "Nat" for sr in refined)

    # After refinement the remaining results should be high confidence.
    cl_after = clarify(refined)
    assert cl_after["confidence"] == "high"


# ---------------------------------------------------------------------------
# 4. test_session_expiry
# ---------------------------------------------------------------------------

def test_session_expiry():
    """Sessions expire after the configured timeout."""
    sr1 = _sr("foo", score=1.0)
    sr2 = _sr("bar", score=0.9)

    mgr = SessionManager()
    session = mgr.create_session("test query", [sr1, sr2])
    sid = session.session_id

    # Should be retrievable immediately.
    assert mgr.get_session(sid) is not None

    # Simulate expiry by backdating last_active.
    with patch("time.time", return_value=time.time() + 700):
        mgr.cleanup_expired(timeout_seconds=600)

    assert mgr.get_session(sid) is None, "Session should have been cleaned up"


# ---------------------------------------------------------------------------
# 5. test_error_handling
# ---------------------------------------------------------------------------

def test_error_handling_bad_session():
    """lean_search_refine with a non-existent session_id returns an error dict."""
    from src.lean_grep.server import lean_search_refine

    result = lean_search_refine(session_id="nonexistent-id", choice="Nat")

    assert "error" in result
    assert "not found" in result["error"].lower() or "expired" in result["error"].lower()


def test_error_handling_bad_project_root():
    """lean_search with a non-existent project_root returns an error dict."""
    from src.lean_grep.server import lean_search

    result = lean_search(query="add comm", project_root="/nonexistent/path/that/does/not/exist")

    assert "error" in result
