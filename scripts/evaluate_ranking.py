"""A/B benchmark for the lean-grep ranking pipeline.

Reports Mean Reciprocal Rank (MRR) for the baseline hybrid retriever vs. the
asymmetric multiplicative reranker, using a deterministic mock that simulates
the Lean-Finder API so results are reproducible.
"""

import json
import os
import statistics
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from lean_grep.index import HybridIndex
from lean_grep.models import SearchResult
from lean_grep.parser import parse_directory
from lean_grep.search import SearchEngine


REPO_ROOT = os.path.join(os.path.dirname(__file__), '..')
QRELS_PATH = os.path.join(REPO_ROOT, 'tests', 'benchmark_qrels.json')
TEST_DATA_DIR = os.path.join(REPO_ROOT, 'test_data')


class DeterministicMockReranker:
    """Reproducible stand-in for LeanFinderReranker.

    Looks up a hardcoded API response per query instead of calling the live
    Gradio endpoint, then applies the same asymmetric multiplicative boost as
    the production reranker so benchmarks measure the formula, not network jitter.
    """

    def __init__(
        self,
        query_to_lf_names: dict[str, list[str]],
        alpha: float = 0.5,
    ) -> None:
        self.query_to_lf_names = query_to_lf_names
        self.alpha = alpha

    def rerank(
        self, query: str, candidates: list[SearchResult], top_k: int = 10
    ) -> list[SearchResult]:
        if not candidates:
            return candidates

        lf_names = self.query_to_lf_names.get(query, [])

        for sr in candidates:
            qname = sr.declaration.qualified_name
            if qname in lf_names:
                api_rank = lf_names.index(qname) + 1
                sr.score = sr.score * (1.0 + (self.alpha / api_rank))

        candidates.sort(key=lambda sr: sr.score, reverse=True)
        return candidates[:top_k]


# Simulated Lean-Finder API responses. Empty lists for queries about local
# declarations model the real failure mode: the live API only indexes Mathlib,
# so it returns nothing and the baseline's additive boost would have buried
# the local hit under any Mathlib competitors that did appear.
QUERY_TO_LF_NAMES: dict[str, list[str]] = {
    "filter with always-true predicate returns the original finset": [],
    "reversing a list twice gives back the original list": [],
    "map of a function composition equals composition of maps": [],
    "addition on natural numbers is associative": [
        "Nat.add_assoc",
        "AddSemigroup.add_assoc",
        "add_assoc",
    ],
    "commutativity of addition in a commutative ring": [
        "add_comm",
        "CommRing.add_comm",
        "AddCommMonoid.add_comm",
    ],
    "nonzero field element times its inverse equals one": [
        "mul_inv_cancel",
        "Field.mul_inv_cancel",
        "GroupWithZero.mul_inv_cancel",
    ],
    "square of a natural number": [
        "sq",
        "Nat.sq",
        "pow_two",
    ],
    "Foo namespace add_comm lemma": [
        "add_comm",
        "Nat.add_comm",
    ],
}


def calculate_mrr(results: list[dict], expected_name: str) -> float:
    for rank, r in enumerate(results[:10]):
        if r["name"] == expected_name:
            return 1.0 / (rank + 1)
    return 0.0


def run_benchmark(
    engine: SearchEngine,
    qrels_path: str,
    label: str,
    verbose: bool = True,
) -> tuple[float, dict]:
    with open(qrels_path) as f:
        qrels = json.load(f)

    if verbose:
        print(f"\n=== {label} ===")
        print(f"{'MRR':>6}  {'intent':<22}  query")
        print("-" * 90)

    per_intent: dict[str, list[float]] = defaultdict(list)
    all_scores: list[float] = []

    for q in qrels:
        response = engine.search(q["query"], limit=10)
        mrr = calculate_mrr(response["results"], q["expected_top_1"])
        all_scores.append(mrr)
        per_intent[q["intent"]].append(mrr)
        if verbose:
            print(f"{mrr:>6.3f}  {q['intent']:<22}  {q['query']}")

    mean = statistics.mean(all_scores) if all_scores else 0.0
    if verbose:
        print(f"\nMean MRR ({label}): {mean:.4f}")
    intent_means = {k: statistics.mean(v) for k, v in per_intent.items()}
    return mean, intent_means


def sweep_alpha(
    index: HybridIndex,
    qrels_path: str,
    alphas: list[float],
) -> list[dict]:
    results: list[dict] = []
    for alpha in alphas:
        engine = SearchEngine(
            index,
            reranker=DeterministicMockReranker(
                query_to_lf_names=QUERY_TO_LF_NAMES,
                alpha=alpha,
            ),
        )
        overall, by_intent = run_benchmark(
            engine, qrels_path, f"alpha={alpha}", verbose=False
        )
        results.append({
            "alpha": alpha,
            "overall_mrr": overall,
            "by_intent": by_intent,
        })
    return results


def print_sweep_table(
    sweep_results: list[dict],
    baseline_by_intent: dict,
    baseline_overall: float,
) -> None:
    intents = ["local_only", "local_over_mathlib", "pure_mathlib", "namespace_ambiguity"]

    baseline_local_only = baseline_by_intent.get("local_only", 0.0)
    best = max(sweep_results, key=lambda r: r["overall_mrr"])

    print("\n" + "=" * 96)
    print("ALPHA SWEEP — DeterministicMockReranker")
    print("=" * 96)

    header = f"{'alpha':>7}  {'overall':>9}"
    for intent in intents:
        header += f"  {intent:>20}"
    header += "  flag"
    print(header)
    print("-" * len(header))

    baseline_row = f"{'(none)':>7}  {baseline_overall:>9.4f}"
    for intent in intents:
        baseline_row += f"  {baseline_by_intent.get(intent, 0.0):>20.4f}"
    baseline_row += "  baseline"
    print(baseline_row)
    print("-" * len(header))

    for r in sweep_results:
        local_only = r["by_intent"].get("local_only", 0.0)

        flags: list[str] = []
        if local_only < baseline_local_only:
            flags.append(
                f"REGRESSION: local_only {local_only:.4f} < baseline {baseline_local_only:.4f}"
            )
        if r is best:
            flags.append("<- best overall")

        marker = " *" if r is best else "  "
        row = f"{r['alpha']:>7.2f}  {r['overall_mrr']:>9.4f}"
        for intent in intents:
            row += f"  {r['by_intent'].get(intent, 0.0):>20.4f}"
        row += f"  {marker}{'; '.join(flags)}"
        print(row)

    print("-" * len(header))
    print(
        f"\nBest alpha: {best['alpha']} (overall MRR {best['overall_mrr']:.4f}). "
        f"Asterisks mark the winner; REGRESSION rows over-correct and bury local files."
    )


def print_summary(
    baseline_overall: float,
    boosted_overall: float,
    baseline_by_intent: dict,
    boosted_by_intent: dict,
) -> None:
    print("\n" + "=" * 70)
    print("SUMMARY: Baseline vs. Asymmetric Boost")
    print("=" * 70)
    print(f"{'Intent':<25}  {'Baseline':>10}  {'Boosted':>10}  {'Δ':>10}")
    print("-" * 70)

    intents = sorted(set(baseline_by_intent) | set(boosted_by_intent))
    for intent in intents:
        b = baseline_by_intent.get(intent, 0.0)
        r = boosted_by_intent.get(intent, 0.0)
        print(f"{intent:<25}  {b:>10.4f}  {r:>10.4f}  {r - b:>+10.4f}")

    print("-" * 70)
    print(
        f"{'OVERALL':<25}  {baseline_overall:>10.4f}  "
        f"{boosted_overall:>10.4f}  {boosted_overall - baseline_overall:>+10.4f}"
    )


def main() -> None:
    print(f"Parsing {TEST_DATA_DIR} ...")
    declarations = parse_directory(TEST_DATA_DIR)
    print(f"Found {len(declarations)} declarations. Building HybridIndex (in-memory)...")
    index = HybridIndex(declarations)

    baseline_engine = SearchEngine(index, reranker=None)
    baseline_overall, baseline_by_intent = run_benchmark(
        baseline_engine, QRELS_PATH, "Baseline (BM25+Dense only)"
    )

    boosted_engine = SearchEngine(
        index,
        reranker=DeterministicMockReranker(
            query_to_lf_names=QUERY_TO_LF_NAMES,
            alpha=0.5,
        ),
    )
    boosted_overall, boosted_by_intent = run_benchmark(
        boosted_engine, QRELS_PATH, "Asymmetric Boost (alpha=0.5)"
    )

    print_summary(baseline_overall, boosted_overall, baseline_by_intent, boosted_by_intent)

    sweep_results = sweep_alpha(
        index, QRELS_PATH, alphas=[0.1, 0.3, 0.5, 0.8, 1.2, 2.0]
    )
    print_sweep_table(sweep_results, baseline_by_intent, baseline_overall)


if __name__ == "__main__":
    main()
