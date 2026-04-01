"""Shared data models for lean-grep."""

from dataclasses import dataclass, field

@dataclass
class Declaration:
    name: str
    qualified_name: str
    kind: str  # theorem / lemma / def / instance
    file: str
    line: int
    signature: str
    docstring: str | None
    namespace: str | None
    source: str = field(default="local")
    
    # --- New Semantic Enrichment Fields ---
    algebraic_level: str | None = None
    is_finite: bool = False
    prop_strength: str | None = None
    type_instances: list[str] = field(default_factory=list)
    direction: str | None = None          # <-- ADD THIS
    kind_level: str | None = None         # <-- ADD THIS

@dataclass
class SearchResult:
    declaration: Declaration
    score: float