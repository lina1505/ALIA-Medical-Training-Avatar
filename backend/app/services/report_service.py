from app.services.crm_service import get_all_sessions, get_all_scores, get_dialogues

def get_session_report(session_id: str):
    sessions = get_all_sessions()
    scores = get_all_scores()

    session = next((s for s in sessions if s["id"] == session_id), None)
    if not session:
        return {"error": "Session non trouvée"}

    score = next((s for s in scores if s["session_id"] == session_id), None)

    dialogues = get_dialogues(session_id)

    return {
        "session": {
            "id": session["id"],
            "user_id": session.get("user_id"),
            "product_name": session.get("product_name"),
            "mode": session.get("mode"),
            "difficulty": session.get("difficulty"),
            "started_at": session.get("started_at"),
        },
        "score": {
            "global_score": score.get("global_score") if score else None,
            "strengths": score.get("strengths") if score else None,
            "weaknesses": score.get("weaknesses") if score else None,
            "feedback": score.get("feedback") if score else None,
        } if score else None,
        "dialogue": dialogues,
        "turn_count": len(dialogues)
    }

def get_compliance_rate():
    sessions = get_all_sessions()
    scores = get_all_scores()
    
    scores_dict = {s["session_id"]: s for s in scores}
    
    total = len(sessions)
    if total == 0:
        return {"compliance_rate": 0, "total_sessions": 0}

    scored = [s for s in sessions if scores_dict.get(s["id"], {}).get("global_score")]
    
    high_score = [s for s in scored if scores_dict[s["id"]]["global_score"] >= 6]
    
    compliance_rate = round((len(high_score) / total) * 100, 1)
    
    return {
        "compliance_rate": compliance_rate,
        "total_sessions": total,
        "scored_sessions": len(scored),
        "compliant_sessions": len(high_score)
    }