from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.auth.dependencies import get_current_user
from app.db.supabase_client import supabase

import json
import re

router = APIRouter(prefix="/reports", tags=["Reports"])


# ── GET /reports/sessions/history ─────────────────────────────────────────────
@router.get("/sessions/history")
def session_history(
    page: int = Query(1, ge=1),
    limit: int = Query(20, le=100),
    user: dict = Depends(get_current_user)
):
    offset = (page - 1) * limit

    # Récupérer les sessions de l'utilisateur
    sessions_res = supabase.table("sessions") \
        .select("id, started_at, ended_at, product_name, difficulty, mode") \
        .eq("user_id", user["id"]) \
        .order("started_at", desc=True) \
        .range(offset, offset + limit - 1) \
        .execute()

    sessions = sessions_res.data or []

    if not sessions:
        return []

    # Pour chaque session, récupérer le score via session_id
    session_ids = [s["id"] for s in sessions]

    scores_res = supabase.table("score") \
        .select("session_id, global_score, level_achieved, threshold_passed, difficulty_attempted") \
        .in_("session_id", session_ids) \
        .execute()

    # Construire un dict session_id → score
    scores_map = {s["session_id"]: s for s in (scores_res.data or [])}

    # Assembler sessions + scores
    result = []
    for session in sessions:
        session["score"] = scores_map.get(session["id"])
        result.append(session)

    return result


# ── GET /reports/sessions/{session_id}/debrief ────────────────────────────────
@router.get("/sessions/{session_id}/debrief")
def session_debrief(
    session_id: str,
    user: dict = Depends(get_current_user)
):
    # ── .single() retiré → évite PGRST116 si 0 lignes ──────────────────────
    session_res = supabase.table("sessions") \
        .select("*") \
        .eq("id", session_id) \
        .eq("user_id", user["id"]) \
        .execute()

    if not session_res.data:
        raise HTTPException(status_code=404, detail="Session introuvable")

    session_data = session_res.data[0]

    dialogues_res = supabase.table("dialogues") \
        .select("turn_number, speaker, content") \
        .eq("session_id", session_id) \
        .order("turn_number") \
        .execute()

    # Utiliser session_id (pas session_id_fk)
    # report_urls inclus pour que le front ait le lien HTML directement
    score_res = supabase.table("score") \
        .select(
            "global_score, level_achieved, threshold_passed, "
            "difficulty_attempted, strengths, weaknesses, "
            "feedback, coach_feedback, dimension_scores, recommendations"
        ) \
        .eq("session_id", session_id) \
        .execute()

    # Récupérer le rapport HTML lié à cette session (table reports)
    report_res = supabase.table("reports") \
        .select("html_url, json_url, generated_at") \
        .eq("session_id", session_id) \
        .order("generated_at", desc=True) \
        .limit(1) \
        .execute()

    return {
        "session": session_data,
        "dialogues": dialogues_res.data or [],
        "score": score_res.data[0] if score_res.data else None,
        "report": report_res.data[0] if report_res.data else None,
    }


# ── GET /reports/analytics/me ─────────────────────────────────────────────────
@router.get("/analytics/me")
def my_analytics(user: dict = Depends(get_current_user)):
    # Profil avec niveau courant
    user_res = supabase.table("users") \
        .select("full_name, current_level, created_at") \
        .eq("id", user["id"]) \
        .single() \
        .execute()

    # Récupérer les sessions de l'utilisateur
    sessions_res = supabase.table("sessions") \
        .select("id, product_name, mode, started_at") \
        .eq("user_id", user["id"]) \
        .execute()

    sessions = sessions_res.data or []

    if not sessions:
        return {
            "profile": user_res.data,
            "history": [],
        }

    session_ids = [s["id"] for s in sessions]

    # Récupérer les scores via session_id
    scores_res = supabase.table("score") \
        .select(
            "session_id, global_score, level_achieved, "
            "threshold_passed, difficulty_attempted, created_at"
        ) \
        .in_("session_id", session_ids) \
        .order("created_at", desc=True) \
        .execute()

    # Enrichir chaque score avec les infos de la session
    sessions_map = {s["id"]: s for s in sessions}

    history = []
    for score in (scores_res.data or []):
        session_info = sessions_map.get(score["session_id"], {})
        history.append({
            **score,
            "product_name": session_info.get("product_name"),
            "mode": session_info.get("mode"),
        })

    return {
        "profile": user_res.data,
        "history": history,
    }


# ── GET /reports/me/html-reports ──────────────────────────────────────────────
@router.get("/me/html-reports")
def my_html_reports(user=Depends(get_current_user)):
    res = supabase.table("reports") \
        .select("session_id, html_url, json_url, generated_at") \
        .eq("user_id", user["id"]) \
        .order("generated_at", desc=True) \
        .execute()
    return res.data or []


# ── GET /reports/last-score ─────────────────────────────────────────────────
@router.get("/last-score")
def get_last_score(user: dict = Depends(get_current_user)):
    """
    Retourne le dernier score de l'utilisateur connecté
    """
    try:
        result = supabase.table("sessions") \
            .select("id, started_at") \
            .eq("user_id", user["id"]) \
            .order("started_at", desc=True) \
            .limit(1) \
            .execute()

        if not result.data:
            return {"score": None, "message": "Aucune session"}

        session_id = result.data[0]["id"]

        score_result = supabase.table("score") \
            .select("global_score, level_achieved") \
            .eq("session_id", session_id) \
            .execute()

        if not score_result.data:
            return {"score": None, "message": "Pas encore de score"}

        return {
            "score": score_result.data[0]["global_score"],
            "level": score_result.data[0]["level_achieved"],
            "session_id": session_id
        }
    except Exception as e:
        return {"score": None, "error": str(e)}


# ── GET /reports/feedback-cards ──────────────────────────────────────────────
@router.get("/feedback-cards")
def get_feedback_cards(user: dict = Depends(get_current_user)):
    """
    Retourne les feedbacks des sessions précédentes formatés en cartes.

    Correction:
    - Avant: 1 requête Supabase vers score pour chaque session.
    - Maintenant: 1 seule requête Supabase vers score avec in_("session_id", session_ids).
    - Le format retourné au front reste exactement le même: {"cards": [...]}.
    """

    def clean_text(text):
        """Nettoie les caractères échappés et les backslashes"""
        if not text:
            return text

        text = str(text)

        replacements = {
            r'\é': 'é', r'\è': 'è', r'\ê': 'ê', r'\ë': 'ë',
            r'\à': 'à', r'\â': 'â', r'\ä': 'ä',
            r'\î': 'î', r'\ï': 'ï',
            r'\ô': 'ô', r'\ö': 'ö',
            r'\ù': 'ù', r'\û': 'û', r'\ü': 'ü',
            r'\ç': 'ç',
            r'\n': '\n',
            r'\t': ' ',
            r'\"': '"',
            r"\'": "'",
            r'\u00e9': 'é', r'\u00e8': 'è', r'\u00ea': 'ê',
            r'\u00e0': 'à', r'\u00e2': 'â',
            r'\u00ee': 'î', r'\u00ef': 'ï',
            r'\u00f4': 'ô',
            r'\u00f9': 'ù', r'\u00fb': 'û',
            r'\u00e7': 'ç',
            r'\u2028': ' ',
            r'\u2029': ' ',
        }

        for pattern, replacement in replacements.items():
            text = re.sub(pattern, replacement, text)

        # Nettoyer les doubles backslashes
        text = text.replace('\\\\', '\\')

        return text.strip()

    def parse_json_field(value):
        """Tente de parser un champ JSON pour strengths/weaknesses"""
        if not value:
            return []

        if isinstance(value, list):
            return value

        if isinstance(value, str):
            cleaned = clean_text(value)

            try:
                parsed = json.loads(cleaned)

                if isinstance(parsed, list):
                    return parsed

                return [parsed]

            except (json.JSONDecodeError, TypeError):
                # Si ce n'est pas du JSON, retourner la valeur nettoyée
                return [cleaned] if cleaned else []

        return []

    try:
        # 1. Récupérer les sessions de l'utilisateur
        sessions_res = supabase.table("sessions") \
            .select("id, product_name, difficulty, started_at") \
            .eq("user_id", user["id"]) \
            .order("started_at", desc=True) \
            .execute()

        sessions = sessions_res.data or []

        if not sessions:
            return {"cards": []}

        # 2. Récupérer tous les scores en une seule requête
        session_ids = [s["id"] for s in sessions]

        scores_res = supabase.table("score") \
            .select("session_id, global_score, level_achieved, strengths, weaknesses, coach_feedback") \
            .in_("session_id", session_ids) \
            .execute()

        scores_map = {
            score["session_id"]: score
            for score in (scores_res.data or [])
        }

        # 3. Construire les cards sans refaire d'appels Supabase
        cards = []

        for session in sessions:
            session_id = session["id"]
            score_data = scores_map.get(session_id)

            if not score_data:
                continue

            coach_feedback = score_data.get("coach_feedback")

            if not coach_feedback:
                continue

            # Nettoyer le feedback
            feedback_clean = clean_text(coach_feedback)

            # Parser les forces et faiblesses
            strengths_raw = score_data.get("strengths")
            weaknesses_raw = score_data.get("weaknesses")

            strengths = parse_json_field(strengths_raw)
            weaknesses = parse_json_field(weaknesses_raw)

            # Si strengths est une liste de listes, aplatir
            if strengths and isinstance(strengths[0], list):
                strengths = [item for sublist in strengths for item in sublist]

            # Si weaknesses est une liste de listes, aplatir
            if weaknesses and isinstance(weaknesses[0], list):
                weaknesses = [item for sublist in weaknesses for item in sublist]

            # Nettoyer chaque élément
            strengths = [clean_text(str(s)) for s in strengths[:6] if s]
            weaknesses = [clean_text(str(w)) for w in weaknesses[:6] if w]

            card = {
                "id": session_id,
                "product_name": clean_text(session.get("product_name", "Produit")),
                "difficulty": clean_text(session.get("difficulty", "N/A")),
                "score": score_data.get("global_score"),
                "level": clean_text(score_data.get("level_achieved", "N/A")),
                "date": session.get("started_at"),
                "feedback": feedback_clean,
                "strengths": strengths,
                "weaknesses": weaknesses,
            }

            cards.append(card)

        return {"cards": cards}

    except Exception as e:
        print(f"[ERROR] feedback-cards: {e}")
        import traceback
        traceback.print_exc()
        return {"cards": [], "error": str(e)}


# ── GET /reports/{filename}.html ──────────────────────────────────────────────
REPORTS_DIR = Path(__file__).resolve().parent.parent / "data" / "reports"


@router.get("/{filename}")
def get_report_file(filename: str):
    # Route volontairement publique : un iframe/window.open ne peut pas envoyer
    # automatiquement le header Authorization. Les autres routes /reports restent protégées.
    if not filename.endswith(".html"):
        raise HTTPException(status_code=400, detail="Seuls les rapports HTML sont autorisés")

    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Nom de fichier invalide")

    file_path = (REPORTS_DIR / filename).resolve()

    if REPORTS_DIR.resolve() not in file_path.parents:
        raise HTTPException(status_code=400, detail="Chemin de rapport invalide")

    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="Rapport introuvable")

    return FileResponse(
        path=str(file_path),
        media_type="text/html",
    )