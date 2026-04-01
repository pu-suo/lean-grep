"""Index builder: constructs BM25, dense (neural), and hybrid indexes over parsed declarations."""

import os
import pickle
import re

import bm25s
import numpy as np
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

from .models import Declaration, SearchResult

# Symbols to strip when tokenizing signatures/docstrings.
_SYMBOL_RE = re.compile(r'[→←↔∀∃λ∈∉⊆⊇∪∩≤≥≠≡():\[\]{},;.!?@#$%^&*+=|<>/\\\'"`~]')


def tokenize_declaration(decl: Declaration) -> list[str]:
    """Return a bag-of-words token list for *decl*."""
    tokens: list[str] = []

    # qualified_name: split on "." and "_"
    for part in re.split(r'[._]', decl.qualified_name):
        t = part.strip().lower()
        if t:
            tokens.append(t)

    # signature: remove symbols, split on whitespace
    sig_clean = _SYMBOL_RE.sub(' ', decl.signature)
    for t in sig_clean.split():
        t = t.lower()
        if t:
            tokens.append(t)

    # docstring: split on whitespace, lowercase
    if decl.docstring:
        for t in decl.docstring.split():
            t = t.lower()
            if t:
                tokens.append(t)

    return tokens


def _tokenize_query(query: str) -> list[str]:
    """Tokenize a free-text query the same way as declaration names."""
    tokens: list[str] = []
    for part in re.split(r'[._\s]+', query):
        t = part.strip().lower()
        if t:
            tokens.append(t)
    return tokens


class BM25Index:
    def __init__(self, declarations: list[Declaration]) -> None:
        self.declarations = declarations

        token_lists = [tokenize_declaration(d) for d in declarations]

        self._retriever = bm25s.BM25()
        self._retriever.index(token_lists)

    def search(self, query: str, top_k: int = 50) -> list[SearchResult]:
        if not self.declarations:
            return []

        q_tokens = _tokenize_query(query)
        if not q_tokens:
            return []

        k = min(top_k, len(self.declarations))
        results, scores = self._retriever.retrieve([q_tokens], k=k)

        out: list[SearchResult] = []
        for idx, score in zip(results[0], scores[0]):
            out.append(SearchResult(
                declaration=self.declarations[int(idx)],
                score=float(score),
            ))
        return out

    def save(self, path: str) -> None:
        """Serialize the index to *path* (a directory)."""
        os.makedirs(path, exist_ok=True)
        self._retriever.save(path)
        with open(os.path.join(path, 'declarations.pkl'), 'wb') as fh:
            pickle.dump(self.declarations, fh)

    @classmethod
    def load(cls, path: str) -> 'BM25Index':
        """Deserialize an index previously saved to *path*."""
        with open(os.path.join(path, 'declarations.pkl'), 'rb') as fh:
            declarations = pickle.load(fh)

        obj = cls.__new__(cls)
        obj.declarations = declarations
        obj._retriever = bm25s.BM25.load(path)
        return obj


# ---------------------------------------------------------------------------
# Dense index (TF-IDF cosine similarity)
# ---------------------------------------------------------------------------

def declaration_to_text(decl: Declaration) -> str:
    """Return a single searchable text string for *decl*."""
    return f"{decl.qualified_name} {decl.signature} {decl.docstring or ''}"


class DenseIndex:
    _MODEL_NAME = 'nomic-ai/nomic-embed-text-v1.5'

    def __init__(self, declarations: list[Declaration]) -> None:
        self.declarations = declarations
        self.model = SentenceTransformer(self._MODEL_NAME, trust_remote_code=True)

        texts = [declaration_to_text(d) for d in declarations]
        self.embeddings = self.model.encode(
            texts,
            batch_size=64,
            show_progress_bar=True,
            convert_to_numpy=True,
        )  # (n_docs, embedding_dim)

    def search(self, query: str, top_k: int = 50) -> list[SearchResult]:
        if not self.declarations:
            return []

        q_vec = self.model.encode(query)                           # (embedding_dim,)
        sims = cosine_similarity([q_vec], self.embeddings)[0]      # (n_docs,)

        k = min(top_k, len(self.declarations))
        top_indices = np.argpartition(sims, -k)[-k:]
        top_indices = top_indices[np.argsort(sims[top_indices])[::-1]]

        return [
            SearchResult(declaration=self.declarations[int(i)], score=float(sims[i]))
            for i in top_indices
        ]

    def save(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        np.save(os.path.join(path, 'embeddings.npy'), self.embeddings)
        with open(os.path.join(path, 'declarations.pkl'), 'wb') as fh:
            pickle.dump(self.declarations, fh)

    @classmethod
    def load(cls, path: str) -> 'DenseIndex':
        with open(os.path.join(path, 'declarations.pkl'), 'rb') as fh:
            declarations = pickle.load(fh)
        obj = cls.__new__(cls)
        obj.declarations = declarations
        obj.embeddings = np.load(os.path.join(path, 'embeddings.npy'))
        obj.model = SentenceTransformer(cls._MODEL_NAME, trust_remote_code=True)
        return obj


# ---------------------------------------------------------------------------
# Hybrid index (BM25 + Dense via Reciprocal Rank Fusion)
# ---------------------------------------------------------------------------

class HybridIndex:
    def __init__(self, declarations: list[Declaration]) -> None:
        self.declarations = declarations
        self._bm25  = BM25Index(declarations)
        self._dense = DenseIndex(declarations)

    def search(self, query: str, top_k: int = 50) -> list[SearchResult]:
        if not self.declarations:
            return []

        bm25_results  = self._bm25.search(query, top_k=50)
        dense_results = self._dense.search(query, top_k=50)

        # Reciprocal Rank Fusion: RRF_score(d) = Σ 1 / (60 + rank)
        rrf: dict[str, float] = {}
        # Use qualified_name + file + line as a stable key.
        def _key(d: Declaration) -> str:
            return f"{d.file}:{d.line}:{d.qualified_name}"

        for rank, sr in enumerate(bm25_results):
            if sr.score <= 0.0:
                continue
            k = _key(sr.declaration)
            rrf[k] = rrf.get(k, 0.0) + 1.0 / (60 + rank + 1)

        for rank, sr in enumerate(dense_results):
            if sr.score <= 0.0:
                continue
            k = _key(sr.declaration)
            rrf[k] = rrf.get(k, 0.0) + 1.0 / (60 + rank + 1)

        # Build a lookup from key → SearchResult (prefer bm25 entry).
        sr_map: dict[str, SearchResult] = {}
        for sr in (*bm25_results, *dense_results):
            k = _key(sr.declaration)
            if k not in sr_map:
                sr_map[k] = sr

        # Sort by RRF score descending.
        ranked = sorted(rrf.items(), key=lambda x: x[1], reverse=True)

        # Normalize scores to [0, 1].
        max_score = ranked[0][1] if ranked else 1.0
        results = [
            SearchResult(declaration=sr_map[k].declaration, score=score / max_score)
            for k, score in ranked[:top_k]
        ]
        return results

    def save(self, path: str) -> None:
        os.makedirs(path, exist_ok=True)
        self._bm25.save(os.path.join(path, 'bm25'))
        self._dense.save(os.path.join(path, 'dense'))

    @classmethod
    def load(cls, path: str) -> 'HybridIndex':
        obj = cls.__new__(cls)
        obj._bm25  = BM25Index.load(os.path.join(path, 'bm25'))
        obj._dense = DenseIndex.load(os.path.join(path, 'dense'))
        obj.declarations = obj._bm25.declarations
        return obj
