"""Session state management: tracks query history and user context."""

import time
import uuid
from dataclasses import dataclass, field

from .models import SearchResult

MAX_ROUNDS = 2


@dataclass
class Session:
    session_id:          str
    original_query:      str
    current_results:     list[SearchResult]
    triggered_dimensions: list[int] = field(default_factory=list)
    rounds_completed:    int        = 0
    created_at:          float      = field(default_factory=time.time)
    last_active:         float      = field(default_factory=time.time)

    @property
    def can_clarify(self) -> bool:
        return self.rounds_completed < MAX_ROUNDS


class SessionManager:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}

    def create_session(self, query: str, results: list[SearchResult]) -> Session:
        session = Session(
            session_id      = str(uuid.uuid4()),
            original_query  = query,
            current_results = results,
        )
        self._sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> Session | None:
        session = self._sessions.get(session_id)
        if session is not None:
            session.last_active = time.time()
        return session

    def update_session(
        self, session_id: str, results: list[SearchResult], dimension: int
    ) -> None:
        session = self._sessions.get(session_id)
        if session is None:
            return
        session.current_results = results
        session.triggered_dimensions.append(dimension)
        session.rounds_completed += 1
        session.last_active = time.time()

    def cleanup_expired(self, timeout_seconds: int = 600) -> None:
        cutoff = time.time() - timeout_seconds
        expired = [sid for sid, s in self._sessions.items() if s.last_active < cutoff]
        for sid in expired:
            del self._sessions[sid]
