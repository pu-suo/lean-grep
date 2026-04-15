"""Live A/B comparison: baseline hybrid retrieval vs. Lean-Finder reranker.

Calls the live Lean-Finder Hugging Face API. If the call fails the reranker
falls back to the baseline order on its own.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from lean_grep.index import HybridIndex
from lean_grep.reranker import LeanFinderReranker
from lean_grep.search import SearchEngine


def load_or_build_index(lean_dir: str, index_path: str | None) -> HybridIndex:
    save_path = index_path or os.path.join(lean_dir, '.lean_grep_index')

    if os.path.isdir(save_path):
        print(f"Loading index from {save_path} ...")
        return HybridIndex.load(save_path)

    print(f"No index at {save_path}; parsing {lean_dir} ...")
    from lean_grep.parser import parse_directory

    declarations = parse_directory(lean_dir)
    print(f"Parsed {len(declarations)} declarations. Building index...")
    index = HybridIndex(declarations)
    print(f"Saving index to {save_path}")
    index.save(save_path)
    return index


def _ranks_by_name(results: list[dict]) -> dict[str, int]:
    return {r["name"]: rank + 1 for rank, r in enumerate(results)}


def compare(
    engine_base: SearchEngine,
    engine_boosted: SearchEngine,
    query: str,
    limit: int,
) -> None:
    base = engine_base.search(query, limit=limit)["results"]
    boosted = engine_boosted.search(query, limit=limit)["results"]

    base_ranks = _ranks_by_name(base)
    boosted_ranks = _ranks_by_name(boosted)

    all_names = set(base_ranks) | set(boosted_ranks)

    def sort_key(name: str) -> tuple[int, int]:
        b = boosted_ranks.get(name)
        return (0, b) if b is not None else (1, base_ranks.get(name, 10**9))

    rows = sorted(all_names, key=sort_key)

    print(f"\n=== Query: {query!r} ===")
    header = f"{'Baseline':>9}  {'Boosted':>8}  {'Δ':>6}  qualified_name"
    print(header)
    print("-" * max(len(header), 60))

    for name in rows:
        b = base_ranks.get(name)
        r = boosted_ranks.get(name)

        b_str = f"{b}" if b is not None else "-"
        r_str = f"{r}" if r is not None else "-"

        if b is None and r is not None:
            delta = "new"
        elif r is None and b is not None:
            delta = "gone"
        else:
            diff = b - r
            delta = f"{diff:+d}"

        print(f"{b_str:>9}  {r_str:>8}  {delta:>6}  {name}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Live comparison of baseline vs. Lean-Finder-reranked search."
    )
    parser.add_argument("lean_dir", help="Root of a Lean/Mathlib project")
    parser.add_argument(
        "--index",
        default=None,
        help="Path to a pre-built .lean_grep_index directory "
        "(default: <lean_dir>/.lean_grep_index)",
    )
    parser.add_argument(
        "--alpha",
        type=float,
        default=0.5,
        help="alpha for LeanFinderReranker asymmetric boost (default: 0.5)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="Number of results per engine to compare (default: 10)",
    )
    parser.add_argument(
        "--query",
        nargs="+",
        default=None,
        help="One or more queries to run non-interactively. "
        "If omitted, drops into an interactive REPL.",
    )
    args = parser.parse_args()

    index = load_or_build_index(args.lean_dir, args.index)

    engine_base = SearchEngine(index, reranker=None)
    engine_boosted = SearchEngine(
        index, reranker=LeanFinderReranker(alpha=args.alpha)
    )

    if args.query:
        for q in args.query:
            compare(engine_base, engine_boosted, q, args.limit)
        return

    print("\nInteractive mode. Empty line or Ctrl-C to exit.")
    while True:
        try:
            q = input("Query: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not q:
            break
        compare(engine_base, engine_boosted, q, args.limit)


if __name__ == "__main__":
    main()
