import uuid
from datetime import datetime

from app.ai.state import ALIAState
from app.db.supabase_client import supabase


_SESSIONS: dict[str, ALIAState] = {}


def _as_uuid_or_none(value):
    if not value:
        return None

    try:
        return str(uuid.UUID(str(value)))
    except ValueError:
        return None


def save_session(session_id: str, state: ALIAState) -> None:
    """Sauvegarde la session en mémoire ET dans Supabase"""

    _SESSIONS[session_id] = state

    try:
        session_data = state.get("session", {})
        dialogue_data = state.get("dialogue", {})

        delegate_id = session_data.get("delegate_id")

        session_record = {
            "id": str(session_id),

            # Ta table sessions exige user_id NOT NULL.
            # Dans ton architecture, user_id = delegate_id.
            "user_id": delegate_id,
            "delegate_id": delegate_id,

            # Supabase attend un UUID.
            # Si le RAG fournit un product_key texte, on met None.
            "product_id": _as_uuid_or_none(session_data.get("product_id")),

            "product_name": (
                session_data.get("product_name")
                or session_data.get("product")
                or session_data.get("product_id")
                or "inconnu"
            ),

            "mode": session_data.get("mode", "simulation"),
            "difficulty": session_data.get("difficulty", "debutant"),
            "language": session_data.get("language", "fr"),
            "interlocuteur_type": session_data.get("interlocuteur_type", "medecin"),
            "status": session_data.get("status", "active"),
            "turn_count": dialogue_data.get("turn_count", 0),
            "save_crm": session_data.get("save_crm", False),
            "started_at": session_data.get("session_start") or datetime.now().isoformat(),
        }

        supabase.table("sessions").upsert(session_record).execute()
        print(f"✅ Session {session_id} sauvegardée dans Supabase")

    except Exception as e:
        print(f"⚠️ Erreur Supabase (session non persistée): {e}")


def get_session_state(session_id: str) -> ALIAState:
    """Récupère la session depuis la mémoire d'abord, puis Supabase"""

    if session_id in _SESSIONS:
        return _SESSIONS[session_id]

    try:
        result = (
            supabase
            .table("sessions")
            .select("*")
            .eq("id", session_id)
            .execute()
        )

        if result.data:
            session_data = result.data[0]

            state = {
                "session": {
                    "session_id": session_id,
                    "user_id": session_data.get("user_id"),
                    "delegate_id": session_data.get("delegate_id")
                    or session_data.get("user_id"),
                    "product_id": session_data.get("product_id"),
                    "product_name": session_data.get("product_name"),
                    "mode": session_data.get("mode") or "simulation",
                    "difficulty": session_data.get("difficulty") or "debutant",
                    "language": session_data.get("language") or "fr",
                    "interlocuteur_type": session_data.get("interlocuteur_type") or "medecin",
                    "status": session_data.get("status") or "active",
                    "save_crm": session_data.get("save_crm", False),
                    "session_start": session_data.get("started_at"),
                    "session_end": session_data.get("ended_at"),
                },
                "dialogue": {
                    "turn_count": session_data.get("turn_count", 0),
                    "history": [],
                    "current_input": "",
                    "current_response": "",
                    "scenario": None,
                },
                "compliance": {
                    "status": "",
                    "reason": "",
                    "violations": [],
                    "regeneration_count": 0,
                },
                "rag": {
                    "product_chunks": [],
                    "product_context": [],
                },
                "scoring": {},
                "crm": {},
            }

            _SESSIONS[session_id] = state
            return state

    except Exception as e:
        print(f"⚠️ Erreur lecture Supabase: {e}")

    raise ValueError("SESSION_NOT_FOUND")


def delete_session_state(session_id: str) -> None:
    """Supprime la session de la mémoire ET de Supabase"""

    _SESSIONS.pop(session_id, None)

    try:
        (
            supabase
            .table("sessions")
            .delete()
            .eq("id", session_id)
            .execute()
        )
        print(f"✅ Session {session_id} supprimée de Supabase")

    except Exception as e:
        print(f"⚠️ Erreur suppression Supabase: {e}")


def session_exists(session_id: str) -> bool:
    """Vérifie si la session existe en mémoire ou dans Supabase"""

    if session_id in _SESSIONS:
        return True

    try:
        result = (
            supabase
            .table("sessions")
            .select("id")
            .eq("id", session_id)
            .execute()
        )

        return bool(result.data)

    except Exception as e:
        print(f"⚠️ Erreur vérification session: {e}")
        return False