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


from pathlib import Path

from typing import Any
from pathlib import Path
from app.ai.state import ALIAState


def map_end_response(state: ALIAState, session_id: str) -> dict[str, Any]:
    reports_dir = Path(__file__).resolve().parent.parent / "data" / "reports"

    latest_html_url = None
    latest_html_path = None

    if reports_dir.exists():
        html_files = sorted(
            reports_dir.glob("ALIA_Evaluation_*.html"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )

        if html_files:
            latest_html_path = str(html_files[0])
            latest_html_url = f"/reports/{html_files[0].name}"

    return {
        "session": {
            "id": session_id,
            "mode": state["session"].get("mode"),
            "ended": True,
        },
        "scoring": state.get("scoring", {}),
        "scoring_result": state.get("scoring_result"),
        "crm": state.get("crm", {}),
        "report": {
            "html_path": latest_html_path,
            "html_url": latest_html_url,
            "full_html_url": f"http://127.0.0.1:8000{latest_html_url}" if latest_html_url else None,
        },
    }

