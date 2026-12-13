import os
import re
import json
from datetime import datetime
from supabase import create_client
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()

def _get_supabase_client():
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")

    if not url or not key:
        return None

    return create_client(url, key)
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

def _clean_content(content: str) -> str:
    content = re.sub(r"\*\*[^*]+:\*\*\s*", "", content)
    content = re.sub(r"\*[^*]+\*", "", content)
    content = re.sub(r"\s+", " ", content).strip()
    return content


def _resolve_speaker(role: str, mode: str, interlocuteur: str) -> str:
    if role in ("assistant", "ai"):
        return "ALIA"

    if role == "user":
        if mode == "simulation":
            return "délégué"
        return interlocuteur or "utilisateur"

    return role


def crm_writer_node(state: dict) -> dict:
    """
    Sauvegarde session + dialogues + score dans Supabase.
    Ne s'exécute que si state["session"]["save_crm"] == True.
    """

    if not state.get("session", {}).get("save_crm", False):
        return state

    supabase = _get_supabase_client()

    if supabase is None:
        state.setdefault("crm", {})
        state["crm"]["written"] = False
        state["crm"]["reason"] = "SUPABASE_URL or SUPABASE_KEY missing"
        return state

    session = state.get("session", {})
    dialogue = state.get("dialogue", {})

    session_start = session.get("session_start") or datetime.now().isoformat()

    try:
        session_res = supabase.table("sessions").insert({
             "id":       session.get("session_id"), 
            "user_id": session.get("delegate_id") or "user_test",
            "product_name": (
                session.get("product_name")
                or session.get("product")
                or session.get("product_id")
                or "inconnu"
            ),
            "mode": session.get("mode", "simulation"),
            "difficulty": session.get("difficulty", "debutant"),
            "language": session.get("language", "fr"),
            "turn_count": dialogue.get("turn_count", 0),
            "started_at": session_start,
            "ended_at": datetime.now().isoformat(),
        }).execute()

        session_id = session_res.data[0]["id"]

    except Exception as e:
        state.setdefault("crm", {})
        state["crm"]["written"] = False
        state["crm"]["reason"] = f"Session insert failed: {e}"
        return state

    try:
        rows = []
        internal_roles = {"system", "internal", "assistant_internal", "tool"}

        mode = session.get("mode", "simulation")
        interlocuteur = session.get("interlocuteur_type", "medecin")

        seen_turns = set()
        seen_content = set()

        for i, turn in enumerate(dialogue.get("history", [])):
            if not isinstance(turn, dict):
                continue

            role = str(turn.get("role") or "").lower()
            content = str(turn.get("content") or "").strip()

            if role in internal_roles or not content:
                continue

            meta = turn.get("meta", {}) or {}

            if meta.get("generated_by") == "agent_1":
                continue

            content_clean = _clean_content(content)

            dedup_key = (turn.get("turn", i), role, content_clean[:50])
            if dedup_key in seen_turns:
                continue
            seen_turns.add(dedup_key)

            content_key = (role, content_clean[:80])
            if content_key in seen_content:
                continue
            seen_content.add(content_key)

            rows.append({
                "session_id": session_id,
                "turn_number": turn.get("turn", i),
                "speaker": _resolve_speaker(role, mode, interlocuteur),
                "content": content_clean,
            })

        if rows:
            supabase.table("dialogues").insert(rows).execute()

    except Exception as e:
        state.setdefault("crm", {})
        state["crm"]["dialogues_written"] = False
        state["crm"]["dialogues_reason"] = str(e)

    if session.get("mode", "simulation") == "simulation":
        try:
            score_data = (
                state.get("scoring_result")
                or state.get("scoring", {}).get("result")
                or {}
            )

            threshold_check   = score_data.get("threshold_check", {})
            threshold_passed  = threshold_check.get("passed", False)
            level_achieved    = score_data.get("level_achieved")
            difficulty_attempted = session.get("difficulty", "debutant")

            supabase.table("score").insert({
                "session_id":          session_id,
                "global_score":        score_data.get("global_score"),
                "strengths":           json.dumps(score_data.get("strengths", []), ensure_ascii=False),
                "weaknesses":          json.dumps(score_data.get("improvement_areas", []), ensure_ascii=False),
                "feedback":            score_data.get("coach_feedback") or score_data.get("feedback"),
                "level_achieved":      level_achieved,
                "threshold_passed":    threshold_passed,
                "difficulty_attempted": difficulty_attempted,
                "scoring_result":      json.dumps(score_data, ensure_ascii=False, default=str),
            }).execute()

            # Mise à jour du niveau du délégué si seuil validé
            if threshold_passed and session.get("delegate_id"):
                try:
                    # Extraire le prochain niveau depuis target_threshold
                    # "debutant_to_junior" → "junior"
                    # "junior_to_confirme" → "confirme"
                    # "confirme_to_expert" → "expert"
                    target = threshold_check.get("target_threshold", "")
                    next_level = target.split("_to_")[-1] if "_to_" in target else None

                    if next_level:
                        supabase.table("users").update({
                            "current_level": next_level
                        }).eq("id", session.get("delegate_id")).execute()
                except Exception as e:
                    state.setdefault("crm", {})
                    state["crm"]["level_update_error"] = str(e)

        except Exception as e:
            state.setdefault("crm", {})
            state["crm"]["score_written"] = False
            state["crm"]["score_reason"] = str(e)

    state.setdefault("crm", {})
    state["crm"]["written"] = True
    state["crm"]["session_id"] = session_id

    return state