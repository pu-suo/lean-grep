"""Intent clarification: rule-based query analysis and disambiguation."""

import re
from .models import SearchResult

# ---------------------------------------------------------------------------
# Heuristic extractors
# (used when Declaration semantic fields are not pre-populated)
# ---------------------------------------------------------------------------

_TYPE_NAMES = [
    "Nat", "Int", "Real", "Rat", "Float", "Complex",
    "Bool", "Char", "String", "Fin", "ZMod",
]

_ALGEBRAIC_LEVELS = [
    "Field", "CommRing", "Ring", "CommGroup", "Group",
    "CommMonoid", "Monoid", "Semiring", "AddCommGroup",
    "AddGroup", "AddCommMonoid", "AddMonoid",
    "Lattice", "LinearOrder", "PartialOrder",
]

_PROP_STRENGTHS = {
    "iff":   re.compile(r'↔|<->|\bIff\b'),
    "eq":    re.compile(r'\b=\b|:= rfl'),
    "le":    re.compile(r'≤|<='),
    "lt":    re.compile(r'<(?!=)'),
    "impl":  re.compile(r'→|->'),
    "ne":    re.compile(r'≠|!='),
    "mem":   re.compile(r'∈'),
    "sub":   re.compile(r'⊆|⊂'),
}


def _get_type_instances(sr: SearchResult) -> list[str]:
    if sr.declaration.type_instances:
        return sr.declaration.type_instances
    text = sr.declaration.qualified_name + " " + sr.declaration.signature
    return [t for t in _TYPE_NAMES if re.search(r'\b' + t + r'\b', text)]


def _get_is_finite(sr: SearchResult) -> bool:
    if sr.declaration.is_finite:
        return True
    text = sr.declaration.qualified_name + " " + sr.declaration.signature
    return bool(re.search(r'\bFinset\b', text))


def _get_prop_strength(sr: SearchResult) -> str | None:
    if sr.declaration.prop_strength:
        return sr.declaration.prop_strength
    sig = sr.declaration.signature
    for strength, pattern in _PROP_STRENGTHS.items():
        if pattern.search(sig):
            return strength
    return None


def _get_algebraic_level(sr: SearchResult) -> str | None:
    if sr.declaration.algebraic_level:
        return sr.declaration.algebraic_level
    sig = sr.declaration.signature
    for level in _ALGEBRAIC_LEVELS:
        if re.search(r'\b' + level + r'\b', sig):
            return level
    return None


def _get_direction(sr: SearchResult) -> str:
    sig = sr.declaration.signature
    if re.search(r'↔|<->', sig):
        return "iff"
    if re.search(r'→|->', sig):
        return "forward"
    return "backward"


def _get_kind_level(sr: SearchResult) -> str:
    """Heuristically decide if a declaration lives in Prop or Type."""
    decl = sr.declaration
    # Theorems and lemmas are always Prop.
    if decl.kind in ("theorem", "lemma"):
        return "Prop"
    # Instances, classes, structures are Type-level.
    if decl.kind in ("instance", "class", "structure"):
        return "Type"
    # Defs: look for propositional return indicators.
    sig = decl.signature
    if re.search(r':\s*(Prop|True|False|∃|∀|↔|≤|≥|=|<|>)\b', sig):
        return "Prop"
    return "Type"


# ---------------------------------------------------------------------------
# Confidence assessment
# ---------------------------------------------------------------------------

def assess_confidence(results: list[SearchResult]) -> str:
    if not results:
        return "low"
    if len(results) == 1:
        return "high"

    top1, top2 = results[0].score, results[1].score
    if top1 - top2 > 0.15:
        return "high"
    if top1 > 0.85:
        return "high"

    namespaces = {sr.declaration.namespace for sr in results}
    kinds      = {sr.declaration.kind      for sr in results}
    if len(namespaces) == 1 and len(kinds) == 1:
        return "high"

    return "low"


# ---------------------------------------------------------------------------
# Ambiguity detectors
# ---------------------------------------------------------------------------

def _split_evenness(results: list[SearchResult], groups: dict) -> float:
    """Return a score for how evenly results split across groups (higher = more even)."""
    counts = [len(v) for v in groups.values()]
    if not counts:
        return 0.0
    n = len(results)
    ideal = n / len(counts)
    variance = sum((c - ideal) ** 2 for c in counts) / len(counts)
    return 1.0 / (1.0 + variance)


def detect_type_instance_ambiguity(results: list[SearchResult]) -> dict | None:
    groups: dict[str, list] = {}
    for sr in results:
        for t in (_get_type_instances(sr) or ["General"]):
            groups.setdefault(t, []).append(sr)
    if len(groups) < 2:
        return None
    options = sorted(groups.keys())
    if "General" not in options:
        options.append("General type class")
    return {
        "dimension": 1,
        "question":  "Which type version do you need?",
        "options":   options,
        "_groups":   groups,
    }


def detect_finite_ambiguity(results: list[SearchResult]) -> dict | None:
    finite   = [sr for sr in results if     _get_is_finite(sr)]
    infinite = [sr for sr in results if not _get_is_finite(sr)]
    if not finite or not infinite:
        return None
    return {
        "dimension": 2,
        "question":  "Is your object finite or arbitrary?",
        "options":   ["Finset (finite)", "Set (arbitrary)", "Show both"],
        "_groups":   {"Finset (finite)": finite, "Set (arbitrary)": infinite},
    }


def detect_prop_strength_ambiguity(results: list[SearchResult]) -> dict | None:
    groups: dict[str, list] = {}
    for sr in results:
        s = _get_prop_strength(sr)
        if s:
            groups.setdefault(s, []).append(sr)
    if len(groups) < 2:
        return None
    return {
        "dimension": 3,
        "question":  "Which relation form do you need?",
        "options":   sorted(groups.keys()),
        "_groups":   groups,
    }


def detect_classical_ambiguity(_results: list[SearchResult]) -> dict | None:
    # Placeholder — needs LSP data not available in MVP.
    return None


def detect_algebraic_level_ambiguity(results: list[SearchResult]) -> dict | None:
    groups: dict[str, list] = {}
    for sr in results:
        level = _get_algebraic_level(sr)
        if level:
            groups.setdefault(level, []).append(sr)
    if len(groups) < 2:
        return None
    return {
        "dimension": 5,
        "question":  "What algebraic structure does your type satisfy?",
        "options":   sorted(groups.keys()),
        "_groups":   groups,
    }


def detect_direction_ambiguity(results: list[SearchResult]) -> dict | None:
    directions = {_get_direction(sr) for sr in results}
    if len(directions) < 2:
        return None
    groups: dict[str, list] = {}
    for sr in results:
        groups.setdefault(_get_direction(sr), []).append(sr)
    return {
        "dimension": 6,
        "question":  "Do you want left-to-right or right-to-left?",
        "options":   ["Left to right", "Right to left", "Both (iff)"],
        "_groups":   groups,
    }


def detect_namespace_ambiguity(results: list[SearchResult]) -> dict | None:
    name_to_ns: dict[str, set[str]] = {}
    for sr in results:
        short = sr.declaration.name
        ns    = sr.declaration.namespace or ""
        name_to_ns.setdefault(short, set()).add(ns)

    # At least one short name must appear in 2+ namespaces.
    if not any(len(nss) >= 2 for nss in name_to_ns.values()):
        return None

    all_namespaces = sorted({sr.declaration.namespace or "" for sr in results})
    groups: dict[str, list] = {}
    for sr in results:
        ns = sr.declaration.namespace or ""
        groups.setdefault(ns, []).append(sr)

    return {
        "dimension": 7,
        "question":  "Which data structure are you using?",
        "options":   all_namespaces,
        "_groups":   groups,
    }


def detect_prop_type_ambiguity(results: list[SearchResult]) -> dict | None:
    props = [sr for sr in results if _get_kind_level(sr) == "Prop"]
    types = [sr for sr in results if _get_kind_level(sr) == "Type"]
    if not props or not types:
        return None
    return {
        "dimension": 8,
        "question":  "Do you need a proposition (Prop) or data (Type)?",
        "options":   ["Proposition (Prop)", "Data (Type)"],
        "_groups":   {"Proposition (Prop)": props, "Data (Type)": types},
    }


_DETECTORS = [
    detect_type_instance_ambiguity,
    detect_finite_ambiguity,
    detect_prop_strength_ambiguity,
    detect_classical_ambiguity,
    detect_algebraic_level_ambiguity,
    detect_direction_ambiguity,
    detect_namespace_ambiguity,
    detect_prop_type_ambiguity,
]


# ---------------------------------------------------------------------------
# Main disambiguation entry points
# ---------------------------------------------------------------------------

def detect_ambiguity(results: list[SearchResult]) -> dict | None:
    triggered = [d for f in _DETECTORS if (d := f(results)) is not None]
    if not triggered:
        return None

    # Pick the detector that splits results most evenly.
    def _score(d: dict) -> float:
        return _split_evenness(results, d.get("_groups", {}))

    winner = max(triggered, key=_score)
    # Strip internal key before returning.
    return {k: v for k, v in winner.items() if k != "_groups"}


def clarify(results: list[SearchResult]) -> dict:
    confidence = assess_confidence(results)
    if confidence == "high":
        return {"confidence": "high"}

    ambiguity = detect_ambiguity(results)
    if ambiguity:
        return {"confidence": "low", "clarification": ambiguity}
    return {"confidence": "low"}


# ---------------------------------------------------------------------------
# Refinement
# ---------------------------------------------------------------------------

_FINSET_CHOICE = "Finset (finite)"

def apply_refinement(
    results: list[SearchResult], dimension: int, choice: str
) -> list[SearchResult]:
    if dimension == 1:  # type instance
        return [
            sr for sr in results
            if choice in (_get_type_instances(sr) or ["General"])
               or choice == "General type class"
        ]

    if dimension == 2:  # finite vs arbitrary
        want_finite = choice == _FINSET_CHOICE
        return [sr for sr in results if _get_is_finite(sr) == want_finite]

    if dimension == 3:  # prop strength
        return [sr for sr in results if _get_prop_strength(sr) == choice]

    if dimension == 5:  # algebraic level
        return [sr for sr in results if _get_algebraic_level(sr) == choice]

    if dimension == 6:  # direction
        direction_map = {
            "Left to right": "forward",
            "Right to left": "backward",
            "Both (iff)":    "iff",
        }
        want = direction_map.get(choice)
        if want:
            return [sr for sr in results if _get_direction(sr) == want]

    if dimension == 7:  # namespace
        return [sr for sr in results if (sr.declaration.namespace or "") == choice]

    if dimension == 8:  # Prop vs Type
        want = "Prop" if "Prop" in choice else "Type"
        return [sr for sr in results if _get_kind_level(sr) == want]

    return results
