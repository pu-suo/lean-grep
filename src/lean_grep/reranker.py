"""Reranker: integrates Lean Finder signals to rerank candidate declarations."""

import logging
import os
import random
import re

from .models import SearchResult

logger = logging.getLogger(__name__)

_DEFAULT_ENDPOINT = "delta-lab-ai/Lean-Finder"


class LeanFinderReranker:
    def __init__(self, endpoint_url: str | None = None, alpha: float = 0.5) -> None:
        self.endpoint_url = (
            endpoint_url
            or os.environ.get("LEAN_FINDER_URL")
            or _DEFAULT_ENDPOINT
        )
        self.alpha = alpha

    @property
    def is_available(self) -> bool:
        return True

    def rerank(
        self, query: str, candidates: list[SearchResult], top_k: int = 10
    ) -> list[SearchResult]:
        if not candidates:
            return candidates

        try:
            from gradio_client import Client

            client = Client(self.endpoint_url)
            result = client.predict(
                query=query,
                k=top_k,
                mode="Normal",
                api_name="/retrieve",
            )

            html = result[0] if isinstance(result, (list, tuple)) else result
            lf_names = re.findall(r'pattern=([^#"\'&]+)#doc', html)

            for sr in candidates:
                qname = sr.declaration.qualified_name
                if qname in lf_names:
                    api_rank = lf_names.index(qname) + 1
                    sr.score = sr.score * (1.0 + (self.alpha / api_rank))

        except Exception as e:
            logger.warning("LeanFinderReranker failed, returning unmodified candidates: %s", e)
            return candidates[:top_k]

        candidates.sort(key=lambda sr: sr.score, reverse=True)
        return candidates[:top_k]


class MockReranker:
    """Offline reranker for testing — adds a small random perturbation to scores."""

    def rerank(
        self, _query: str, candidates: list[SearchResult], top_k: int = 10
    ) -> list[SearchResult]:
        for sr in candidates:
            sr.score += random.uniform(0.0, 0.05)
        candidates.sort(key=lambda sr: sr.score, reverse=True)
        return candidates[:top_k]
