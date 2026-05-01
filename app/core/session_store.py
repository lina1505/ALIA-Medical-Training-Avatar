from app.ai.state import ALIAState

_SESSIONS: dict[str, ALIAState] = {}


def save_session(session_id: str, state: ALIAState) -> None:
    _SESSIONS[session_id] = state


def get_session_state(session_id: str) -> ALIAState:
    if session_id not in _SESSIONS:
        raise ValueError("SESSION_NOT_FOUND")
    return _SESSIONS[session_id]


def delete_session_state(session_id: str) -> None:
    _SESSIONS.pop(session_id, None)


def session_exists(session_id: str) -> bool:
    return session_id in _SESSIONS