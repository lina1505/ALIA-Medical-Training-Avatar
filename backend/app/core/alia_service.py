from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import HTTPException

from app.ai.state import ALIAState, init_state
from app.ai.graph import graph
from app.ai.rag import get_selected_product, inject_product_into_state
from app.ai.agents import agent2b_evaluator_node
from app.ai.tts import ALIASpeaker
from app.core.crm_writer import crm_writer_node
from app.db.supabase_client import supabase
from app.core.alia_ml_client import alia_ml_client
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


# Initialisation unique du speaker TTS
_speaker = ALIASpeaker()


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


def _extract_alia_text(state: ALIAState) -> Optional[str]:
    """
    Extrait le dernier message d'ALIA depuis le state.
    Compatible avec ton ancien state + le state enrichi.
    """

    dialogue = state.get("dialogue", {})

    current_response = dialogue.get("current_response")
    if current_response:
        return current_response

    response_fr = dialogue.get("response_fr")
    if response_fr:
        return response_fr

    last_response = dialogue.get("last_response")
    if last_response:
        return last_response

    history = dialogue.get("history", [])
    for turn in reversed(history):
        if not isinstance(turn, dict):
            continue

        if turn.get("role") in ("assistant", "alia", "ai"):
            return turn.get("content") or turn.get("text") or turn.get("message")

    return None


def start_session(
    mode: str = "simulation",
    language: str = "fr",
    difficulty: str = "debutant",
    interlocuteur_type: str = "medecin",
    product_id: Optional[str] = None,
    specialite: Optional[str] = None,
    delegate_id: Optional[str] = None,
    delegate_current_level: Optional[str] = None,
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
    state["session"]["delegate_current_level"] = delegate_current_level or difficulty
    state["session"]["hcp_id"] = hcp_id
    state["session"]["save_crm"] = save_crm
    state["session"]["session_start"] = datetime.now().isoformat()

    # ─────────────────────────────────────────────
    # Injection produit RAG
    # ─────────────────────────────────────────────
    if product_id:

        # Produit RAG : clé texte, exemple pediakids_apigorge_8
        product_selection = get_selected_product(product_id)

        if not product_selection:
            raise HTTPException(
                status_code=400,
                detail=f"Produit introuvable dans le RAG: {product_id}",
            )

        state = inject_product_into_state(
            state,
            product_selection
        )

        # Nom produit
        state["session"]["product_name"] = (
            product_selection.get("product_name")
        )

        # Stats RAG
        product_chunks = product_selection.get("product_chunks", []) or []
        state["session"]["product_chunks_count"] = len(product_chunks)

        # ─────────────────────────────────────────────
        # Récupération UUID réel depuis Supabase
        # ─────────────────────────────────────────────
        product_row = supabase.table("products") \
            .select("id") \
            .eq("product_key", product_id) \
            .single() \
            .execute()

        real_product_id = product_row.data["id"]

        # On garde toujours l'UUID DB séparé pour la sauvegarde Supabase.
        state["session"]["product_db_id"] = real_product_id

        # ─────────────────────────────────────────────
        # IMPORTANT
        #
        # Mode simulation :
        #   On garde le comportement actuel pour ne pas casser le scoring.
        #   Dans ton code actuel, product_id devient l'UUID Supabase.
        #
        # Mode expert :
        #   ALIA commence la conversation.
        #   Donc le graph/agents doivent recevoir la clé RAG, pas l'UUID.
        # ─────────────────────────────────────────────
        if mode == "expert":
            if not product_chunks:
                raise HTTPException(
                    status_code=400,
                    detail=f"Mode expert impossible: aucun contexte produit trouvé pour {product_id}",
                )

            state["session"]["product_key"] = product_id
            state["session"]["product_id"] = product_id

            print("DEBUG EXPERT PRODUCT CONTEXT")
            print("MODE =", mode)
            print("PRODUCT KEY =", product_id)
            print("PRODUCT DB ID =", real_product_id)
            print("PRODUCT NAME =", state["session"].get("product_name"))
            print("CHUNKS COUNT =", len(product_chunks))

        else:
            # Ne pas modifier le comportement actuel du mode simulation.
            state["session"]["product_id"] = real_product_id

    state = graph.invoke(state)
    state = _sync_legacy_state(state)

    # TTS sur le message d'ouverture d'ALIA
    alia_text = _extract_alia_text(state)
    audio_b64 = None

    if alia_text:
        audio_b64 = _speaker.speak_to_base64(alia_text, language=language)

    save_session(session_id, state)

    # ─────────────────────────────────────────────
    # Sauvegarde session Supabase
    # ─────────────────────────────────────────────
    try:
        supabase.table("sessions").upsert({

            "id":
                session_id,

            "user_id":
                delegate_id,

            # Pour la DB, on sauvegarde toujours l'UUID Supabase si disponible.
            # En mode expert, state["session"]["product_id"] reste la clé RAG,
            # donc il ne faut pas l'utiliser ici.
            "product_id":
                state["session"].get("product_db_id") or state["session"].get("product_id"),

            "product_name":
                state["session"].get("product_name"),

            "difficulty":
                difficulty,

            "mode":
                mode,

            "language":
                language,

            "started_at":
                state["session"].get("session_start"),

        }).execute()

        print(f"✅ Session {session_id} sauvegardée dans Supabase")

    except Exception as e:
        print(f"[SUPABASE SESSION INSERT ERROR] {e}")

    response = map_start_response(state, session_id)
    response["audio_base64"] = audio_b64
    response["audio_format"] = "wav"

    return response


def send_message(
    session_id: str,
    message: str,
    audio_bytes: Optional[bytes] = None,
    image_bytes: Optional[bytes] = None,
) -> Dict[str, Any]:

    print(f"[DEBUG] audio_bytes : {len(audio_bytes) if audio_bytes else None}")
    print(f"[DEBUG] image_bytes : {len(image_bytes) if image_bytes else None}")
    print(f"[DEBUG] message reçu : '{message}'")

    state = get_session_state(session_id)

    # ─────────────────────────────────────────────
    # Sauvegarde message USER
    # ─────────────────────────────────────────────
    history_before = len(state["dialogue"].get("history", []))

    try:
        supabase.table("dialogues").insert({
            "session_id": session_id,
            "turn_number": history_before + 1,
            "speaker": "délégué",
            "content": message,
        }).execute()

    except Exception as e:
        print(f"[SUPABASE USER INSERT ERROR] {e}")

    # ─────────────────────────────────────────────
    # Pipeline IA
    # ─────────────────────────────────────────────
    state["dialogue"]["current_input"] = message
    state["dialogue"]["scenario"] = (
        state["dialogue"].get("scenario") or "already_set"
    )

    state["compliance"]["status"] = ""
    state["compliance"]["reason"] = ""
    state["compliance"]["violations"] = []
    state["compliance"]["regeneration_count"] = 0

    state = graph.invoke(state)
    state = _sync_legacy_state(state)

    # ─────────────────────────────────────────────
    # Stress
    # ─────────────────────────────────────────────
    # Stocker audio/frame pour analyse stress ultérieure
    if audio_bytes:
        state["last_audio_bytes"] = audio_bytes

    if image_bytes:
        state["last_image_bytes"] = image_bytes

    # ─────────────────────────────────────────────
    # TTS sur la réponse d'ALIA
    # ─────────────────────────────────────────────
    language = state.get("session", {}).get("language", "fr")
    alia_text = _extract_alia_text(state)

    audio_b64 = None

    if alia_text:
        audio_b64 = _speaker.speak_to_base64(
            alia_text,
            language=language
        )

    # ─────────────────────────────────────────────
    # Sauvegarde réponse AI
    # ─────────────────────────────────────────────
    history = state["dialogue"].get("history", [])

    if history:

        last_turn = history[-1]

        if last_turn.get("role") == "ai":

            try:
                supabase.table("dialogues").insert({
                    "session_id": session_id,
                    "turn_number": history_before + 2,
                    "speaker": "ALIA",
                    "content": last_turn.get("content", ""),
                }).execute()

            except Exception as e:
                print(f"[SUPABASE AI INSERT ERROR] {e}")

    # ─────────────────────────────────────────────
    # Sauvegarde mémoire session
    # ─────────────────────────────────────────────
    save_session(session_id, state)

    # ─────────────────────────────────────────────
    # Response API
    # ─────────────────────────────────────────────
    response = map_message_response(state, session_id)

    response["audio_base64"] = audio_b64
    response["audio_format"] = "wav"

    return response


def end_session(
    session_id: str,
    save_crm: Optional[bool] = None,
) -> Dict[str, Any]:

    state = get_session_state(session_id)

    if save_crm is not None:
        state["session"]["save_crm"] = save_crm

    state = _sync_legacy_state(state)

    mode = state["session"].get("mode", "simulation")

    # ─────────────────────────────────────────────
    # Evaluation / scoring
    # ─────────────────────────────────────────────
    if mode == "simulation" and state.get("dialogue_history"):

        state = agent2b_evaluator_node(state)

        state = _sync_legacy_state(state)

        # ─────────────────────────────────────────────
        # Sauvegarde score Supabase
        # ─────────────────────────────────────────────
        scoring = state.get("scoring_result", {})

        if scoring:

            try:

                supabase.table("score").update({

                    "global_score":
                        scoring.get("global_score"),

                    "level_achieved":
                        scoring.get("level_achieved"),

                    "threshold_passed":
                        scoring.get("threshold_check", {}).get("passed"),

                    "difficulty_attempted":
                        scoring.get("evaluated_level"),

                    "feedback":
                        scoring.get("coach_feedback"),

                    "coach_feedback":
                        scoring.get("coach_feedback"),

                    "strengths":
                        scoring.get("strengths"),

                    "weaknesses":
                        scoring.get("improvement_areas"),

                    "recommendations":
                        scoring.get("improvement_areas"),

                    "dimension_scores":
                        scoring.get("competency_scores"),

                }).eq("session_id", session_id).execute()

                print("[SUPABASE] score saved")

                # ─────────────────────────────────────────────
                # Promotion automatique du délégué
                # ─────────────────────────────────────────────
                passed = scoring.get("threshold_check", {}).get("passed")

                new_level = scoring.get("level_achieved")

                user_id = state["session"].get("user_id")

                if passed and new_level and user_id:

                    supabase.table("users").update({

                        "current_level": new_level

                    }).eq("id", user_id).execute()

                    print(f"[SUPABASE] user promoted to {new_level}")

            except Exception as e:

                print(f"[SUPABASE SCORE INSERT ERROR] {e}")

    # ─────────────────────────────────────────────
    # Fin session
    # ─────────────────────────────────────────────
    state["session"]["session_end"] = datetime.now().isoformat()

    # ─────────────────────────────────────────────
    # CRM optional
    # ─────────────────────────────────────────────
    if state["session"].get("save_crm", False):

        state = crm_writer_node(state)

    # ─────────────────────────────────────────────
    # Sauvegarde mémoire locale
    # ─────────────────────────────────────────────
    save_session(session_id, state)

    # ─────────────────────────────────────────────
    # Update session DB
    # ─────────────────────────────────────────────
    try:

        supabase.table("sessions").update({

            "ended_at":
                state["session"].get("session_end")

        }).eq("id", session_id).execute()

        print("[SUPABASE] session ended")

    except Exception as e:

        print(f"[SUPABASE SESSION UPDATE ERROR] {e}")

    # ─────────────────────────────────────────────
    # API response
    # ─────────────────────────────────────────────
    return map_end_response(state, session_id)


# nzidou fonction hedi copier coller jdida
async def analyze_stress(session_id: str) -> Dict[str, Any]:
    state = get_session_state(session_id)

    audio_bytes = state.get("last_audio_bytes")
    image_bytes = state.get("last_image_bytes")

    if not audio_bytes:
        return {"error": "Aucun audio disponible. Envoyez d'abord un message vocal."}

    if not alia_ml_client.is_available():
        return {"error": "Service ML indisponible."}

    print("[DEBUG] Analyse stress à la demande...")

    stress_result = await alia_ml_client.analyze_async(
        audio_bytes=audio_bytes,
        image_bytes=image_bytes,
        use_vlm=True,
    )

    print(f"[DEBUG] stress_result reçu : {stress_result}")

    if "error" in stress_result:
        return {"error": stress_result["error"]}

    return {
        "score": stress_result.get("alia_stress_score_calibrated"),
        "emotion": stress_result.get("emotion"),
        "heart_rate": stress_result.get("heart_rate"),
        "alert": stress_result.get("alert", False),
        "transcript": stress_result.get("transcript", ""),
    }


def get_session(session_id: str) -> ALIAState:
    return get_session_state(session_id)


def delete_session(session_id: str) -> Dict[str, Any]:
    delete_session_state(session_id)

    return {
        "deleted": True,
        "session_id": session_id,
    }