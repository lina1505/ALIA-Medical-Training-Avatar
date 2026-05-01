from typing import Any
from app.ai.state import ALIAState


def map_start_response(state: ALIAState, session_id: str) -> dict[str, Any]:
    return {
        "session": {
            "id": session_id,
            "mode": state["session"].get("mode"),
            "language": state["session"].get("language"),
            "difficulty": state["session"].get("difficulty"),
            "ready": state["session"].get("session_ready", False),
        },
        "product": {
            "id": state["session"].get("product_id"),
            "name": state["session"].get("product_name") or state["session"].get("product"),
        },
        "message": {
            "text": state["dialogue"].get("current_response", ""),
        },
        "compliance": state.get("compliance", {}),
    }


def map_message_response(state: ALIAState, session_id: str) -> dict[str, Any]:
    return {
        "session": {
            "id": session_id,
            "mode": state["session"].get("mode"),
        },
        "message": {
            "text": state["dialogue"].get("current_response", ""),
            "text_fr": state["dialogue"].get("response_fr"),
        },
        "compliance": state.get("compliance", {}),
        "meta": {
            "turn_count": state["dialogue"].get("turn_count", 0),
        },
    }


def map_end_response(state: ALIAState, session_id: str) -> dict[str, Any]:
    return {
        "session": {
            "id": session_id,
            "mode": state["session"].get("mode"),
            "ended": True,
        },
        "scoring": state.get("scoring", {}),
        "scoring_result": state.get("scoring_result"),
        "crm": state.get("crm", {}),
    }