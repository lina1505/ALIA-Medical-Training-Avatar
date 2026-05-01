from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from app.ai.state import ALIAState, init_state
from app.ai.graph import graph
from app.ai.rag import get_selected_product, inject_product_into_state
from app.ai.agents import agent2b_evaluator_node
from app.core.crm_writer import crm_writer_node
from app.core.translation import (
    normalize_language,
    normalize_mode,
    normalize_interlocuteur,
    normalize_difficulty,
)
from app.core.session_store import (
    save_session,
    get_session_state,
    delete_session_state,
)
from app.core.response_mapper import (
    map_start_response,
    map_message_response,
    map_end_response,
)


def _sync_legacy_state(state: ALIAState) -> ALIAState:
    state["dialogue_history"] = state.get("dialogue", {}).get("history", [])
    state["turn_count"] = state.get("dialogue", {}).get("turn_count", 0)
    state["difficulty"] = state.get("session", {}).get("difficulty", "debutant")
    state["scenario"] = state.get("dialogue", {}).get("scenario")
    state["product_id"] = state.get("session", {}).get("product_id")
    state["product"] = state.get("session", {}).get("product")
    state["rag_product_chunks"] = state.get("rag", {}).get("product_chunks", [])
    state["product_context"] = state.get("rag", {}).get("product_context", [])

    scoring_result = state.get("scoring", {}).get("result")
    if scoring_result is not None:
        state["scoring_result"] = scoring_result

    return state


def start_session(
    mode: str = "simulation",
    language: str = "fr",
    difficulty: str = "debutant",
    interlocuteur_type: str = "medecin",
    product_id: Optional[str] = None,
    specialite: Optional[str] = None,
    delegate_id: Optional[str] = None,
    hcp_id: Optional[str] = None,
    save_crm: bool = False,
) -> Dict[str, Any]:

    mode = normalize_mode(mode)
    language = normalize_language(language)
    difficulty = normalize_difficulty(difficulty)
    interlocuteur_type = normalize_interlocuteur(interlocuteur_type)

    session_id = str(uuid.uuid4())

    state = init_state(
        mode=mode,
        language=language,
        difficulty=difficulty,
        interlocuteur_type=interlocuteur_type,
        product_id=product_id,
        specialite=specialite,
    )

    state["session"]["session_id"] = session_id
    state["session"]["delegate_id"] = delegate_id
    state["session"]["hcp_id"] = hcp_id
    state["session"]["save_crm"] = save_crm
    state["session"]["session_start"] = datetime.now().isoformat()

    if product_id:
        product_selection = get_selected_product(product_id)
        state = inject_product_into_state(state, product_selection)
        state["session"]["product_name"] = product_selection.get("product_name")
        state["session"]["product_chunks_count"] = len(product_selection.get("product_chunks", []))

    state = graph.invoke(state)
    state = _sync_legacy_state(state)

    save_session(session_id, state)

    return map_start_response(state, session_id)


def send_message(session_id: str, message: str) -> Dict[str, Any]:
    state = get_session_state(session_id)

    state["dialogue"]["current_input"] = message
    state["dialogue"]["scenario"] = state["dialogue"].get("scenario") or "already_set"

    state["compliance"]["status"] = ""
    state["compliance"]["reason"] = ""
    state["compliance"]["violations"] = []
    state["compliance"]["regeneration_count"] = 0

    state = graph.invoke(state)
    state = _sync_legacy_state(state)

    save_session(session_id, state)

    return map_message_response(state, session_id)


def end_session(
    session_id: str,
    save_crm: Optional[bool] = None,
) -> Dict[str, Any]:

    state = get_session_state(session_id)

    if save_crm is not None:
        state["session"]["save_crm"] = save_crm

    state = _sync_legacy_state(state)

    mode = state["session"].get("mode", "simulation")

    if mode == "simulation" and state.get("dialogue_history"):
        state = agent2b_evaluator_node(state)
        state = _sync_legacy_state(state)

    state["session"]["session_end"] = datetime.now().isoformat()

    if state["session"].get("save_crm", False):
        state = crm_writer_node(state)

    save_session(session_id, state)

    return map_end_response(state, session_id)


def get_session(session_id: str) -> ALIAState:
    return get_session_state(session_id)


def delete_session(session_id: str) -> Dict[str, Any]:
    delete_session_state(session_id)
    return {
        "deleted": True,
        "session_id": session_id,
    }