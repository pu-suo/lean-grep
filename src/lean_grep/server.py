"""MCP server: exposes lean-grep search as a Model Context Protocol tool."""

import threading
import time

from mcp.server.fastmcp import FastMCP

from .intent import apply_refinement, clarify
from .models import Declaration, SearchResult
from .search import SearchEngine, create_engine
from .session import SessionManager

mcp = FastMCP("lean-grep")

# ---------------------------------------------------------------------------
# Engine cache  (project_root → SearchEngine)
# ---------------------------------------------------------------------------

_engine_cache: dict[str, SearchEngine] = {}
_cache_lock = threading.Lock()

_DEFAULT_ROOT = "."


def _get_engine(project_root: str | None, alpha: float = 0.5) -> SearchEngine:
    root = project_root or _DEFAULT_ROOT
    cache_key = f"{root}:alpha={alpha}"
    with _cache_lock:
        if cache_key not in _engine_cache:
            _engine_cache[cache_key] = create_engine(root, alpha=alpha)
        return _engine_cache[cache_key]


# ---------------------------------------------------------------------------
# Session manager + background cleanup
# ---------------------------------------------------------------------------

_sessions = SessionManager()


def _start_cleanup_thread() -> None:
    def _loop() -> None:
        while True:
            time.sleep(120)
            _sessions.cleanup_expired(600)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


_start_cleanup_thread()


# ---------------------------------------------------------------------------
# MCP tools
# ---------------------------------------------------------------------------

@mcp.tool()
def lean_search(
    query: str,
    limit: int = 10,
    project_root: str | None = None,
    session_id: str | None = None,
    search_scope: str = "all",
    alpha: float = 0.5,
) -> dict:
    """Search Lean declarations using hybrid BM25 + TF-IDF retrieval with optional reranking.

    Returns ranked results and, when confidence is low, a clarification question
    together with a session_id to use in lean_search_refine.

    search_scope controls which sources are included in reranking:
      - "all"     (default) — local index + Mathlib reranker
      - "mathlib" — same as "all"; explicitly requests Mathlib reranking
      - "local"   — skips the Mathlib reranker entirely; returns Stage 1 RRF results
                    so local declarations are not buried by Mathlib scores
    """
    try:
        engine = _get_engine(project_root, alpha=alpha)

        # Resume an existing session's result set if session_id is provided.
        if session_id:
            session = _sessions.get_session(session_id)
            if session is not None and not session.can_clarify:
                # Max rounds reached — return current results as-is.
                return _format_final(session.current_results[:limit])
            results = session.current_results if session else _run_search(engine, query, limit, search_scope)
        else:
            results = _run_search(engine, query, limit, search_scope)

        clarification_info = clarify(results)

        if clarification_info["confidence"] == "high":
            return _format_final(results[:limit])

        # Low confidence — create a session and return a clarification question.
        cl = clarification_info.get("clarification")
        if cl is None:
            # Low confidence but no specific question to ask.
            return _format_final(results[:limit], confidence="low")

        new_session = _sessions.create_session(query, results)
        return {
            "confidence":   "low",
            "session_id":   new_session.session_id,
            "clarification": cl,
            "results":      _to_dicts(results[:limit]),
        }

    except Exception as e:
        return {"error": str(e)}


@mcp.tool()
def lean_search_refine(session_id: str, choice: str) -> dict:
    """Refine a previous lean_search by answering a clarification question.

    Pass the session_id from the previous lean_search response and the chosen
    option string from the clarification.options list.
    """
    try:
        session = _sessions.get_session(session_id)
        if session is None:
            return {"error": "session_id not found or expired"}

        if not session.can_clarify:
            return _format_final(session.current_results)

        # Determine which dimension we're refining.
        # We re-run clarify on the current results to find the active dimension.
        cl_info = clarify(session.current_results)
        cl = cl_info.get("clarification")
        dimension = cl["dimension"] if cl else 0

        refined = apply_refinement(session.current_results, dimension, choice)
        _sessions.update_session(session_id, refined, dimension)

        # Re-run clarification on the refined set.
        session = _sessions.get_session(session_id)  # refreshed
        new_cl_info = clarify(refined)

        if new_cl_info["confidence"] == "high" or not session.can_clarify:
            return _format_final(refined)

        new_cl = new_cl_info.get("clarification")
        if new_cl is None:
            return _format_final(refined, confidence="low")

        return {
            "confidence":    "low",
            "session_id":    session_id,
            "clarification": new_cl,
            "results":       _to_dicts(refined),
        }

    except Exception as e:
        return {"error": str(e)}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _run_search(engine: SearchEngine, query: str, limit: int, search_scope: str = "all"):
    raw = engine.search(query, limit=50, search_scope=search_scope)
    return [_sr_from_dict(r) for r in raw["results"]][:limit]


def _sr_from_dict(r: dict):
    decl = Declaration(
        name           = r["name"],
        qualified_name = r["name"],
        kind           = r["kind"],
        file           = r["file"],
        line           = r["line"],
        signature      = r["signature"],
        docstring      = r["docstring"],
        namespace      = r["name"].rsplit(".", 1)[0] if "." in r["name"] else None,
        source         = r["source"],
    )
    return SearchResult(declaration=decl, score=r["score"])


def _to_dicts(results) -> list[dict]:
    return [
        {
            "name":      sr.declaration.qualified_name,
            "kind":      sr.declaration.kind,
            "signature": sr.declaration.signature,
            "docstring": sr.declaration.docstring,
            "file":      sr.declaration.file,
            "line":      sr.declaration.line,
            "score":     sr.score,
            "source":    sr.declaration.source,
        }
        for sr in results
    ]


def _format_final(results, confidence: str = "high") -> dict:
    return {
        "confidence": confidence,
        "results":    _to_dicts(results),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def serve() -> None:
    mcp.run()


if __name__ == "__main__":
    serve()
