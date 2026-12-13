from datetime import datetime
from uuid import uuid4

from app.ai.state import init_state
from app.ai.graph import graph
from app.ai.rag import inject_product_into_state
from core.translation import (
    normalize_language,
    normalize_mode,
    normalize_interlocuteur,
    normalize_difficulty,
)
from app.ai.agents import agent2b_evaluator_node


SESSIONS = {}


def start_session(config: dict) -> dict:
    session_id = config.get("session_id") or str(uuid4())

    mode = normalize_mode(config.get("mode", "simulation"))
    language = normalize_language(config.get("language", "fr"))
    interlocuteur = normalize_interlocuteur(config.get("interlocuteur_type", "medecin"))
    difficulty = normalize_difficulty(config.get("difficulty", "debutant"))

    product_id = config.get("product_id")
    specialite = config.get("specialite")

    state = init_state(
        mode=mode,
        language=language,
        difficulty=difficulty,
        interlocuteur_type=interlocuteur,
        product_id=product_id,
        specialite=specialite,
    )

    state["session"]["session_id"] = session_id
    state["session"]["session_start"] = datetime.now().isoformat()
    state["session"]["save_crm"] = False

    # sync anciennes clés notebook
    state["difficulty"] = difficulty
    state["dialogue_history"] = []
    state["turn_count"] = 0
    state["scenario"] = None
    state["scoring_result"] = None

    if product_id:
        state = inject_product_into_state(state, product_id)

    # génère opening Agent 1
    state = graph.invoke(state)

    SESSIONS[session_id] = state

    return {
        "session_id": session_id,
        "reply": state["dialogue"].get("current_response", ""),
        "mode": mode,
        "language": language,
        "difficulty": difficulty,
        "product_id": product_id,
    }


def send_message(session_id: str, message: str) -> dict:
    if session_id not in SESSIONS:
        return {"error": "session_not_found"}

    state = SESSIONS[session_id]

    state["session"]["save_crm"] = False
    state["dialogue"]["current_input"] = message

    state["dialogue"]["history"].append({
        "role": "user",
        "content": message,
        "turn": state["dialogue"].get("turn_count", 0),
    })

    state = graph.invoke(state)

    state["dialogue_history"] = state["dialogue"].get("history", [])
    state["turn_count"] = state["dialogue"].get("turn_count", 0)

    SESSIONS[session_id] = state

    return {
        "session_id": session_id,
        "reply": state["dialogue"].get("current_response", ""),
        "turn": state["dialogue"].get("turn_count", 0),
        "compliance_status": state["compliance"].get("status"),
        "compliance_reason": state["compliance"].get("reason"),
    }


def end_session(session_id: str) -> dict:
    if session_id not in SESSIONS:
        return {"error": "session_not_found"}

    state = SESSIONS[session_id]

    if state["session"].get("mode") == "simulation":
        state = agent2b_evaluator_node(state)

    state["session"]["save_crm"] = True
    state = graph.invoke(state)

    result = {
        "session_id": session_id,
        "scoring_result": state.get("scoring_result") or state.get("scoring", {}).get("result"),
        "crm": state.get("crm", {}),
    }

    del SESSIONS[session_id]

    return result
