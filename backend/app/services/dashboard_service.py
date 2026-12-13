from app.services.crm_service import get_all_sessions, get_all_scores
from app.db.supabase_client import supabase
# Modes exacts dans Supabase
SIMULATION_MODES = ["simulation"]
EXPERT_MODES     = ["expert"]

def _is_simulation(mode: str) -> bool:
    return (mode or "").lower().strip() in SIMULATION_MODES

def _is_expert(mode: str) -> bool:
    return (mode or "").lower().strip() in EXPERT_MODES


def get_overview():
    sessions = get_all_sessions()
    scores   = get_all_scores()

    total_sessions = len(sessions)

    score_values = [s["global_score"] for s in scores if s.get("global_score")]
    average_score = round(sum(score_values) / len(score_values), 2) if score_values else 0

    users = set(s["user_id"] for s in sessions if s.get("user_id"))
    total_users = len(users)

    scored_sessions = [s for s in scores if s.get("global_score") is not None]
    compliant = [s for s in scored_sessions if s.get("global_score", 0) >= 6]
    compliance_rate = round((len(compliant) / len(scored_sessions)) * 100, 1) if scored_sessions else 0

    simulation_count = len([s for s in sessions if _is_simulation(s.get("mode", ""))])
    expert_count     = len([s for s in sessions if _is_expert(s.get("mode", ""))])
    delegate_ids = set(s["user_id"] for s in sessions if _is_simulation(s.get("mode","")) and s.get("user_id"))
    doctor_ids   = set(s["user_id"] for s in sessions if _is_expert(s.get("mode","")) and s.get("user_id"))
    return {
        "total_sessions":   total_sessions,
        "average_score":    average_score,
        "total_users":      total_users,
        "compliance_rate":  compliance_rate,
        "simulation_count": simulation_count,
        "expert_count":     expert_count,
        "total_users":    len(delegate_ids | doctor_ids),
        "delegate_count": len(delegate_ids),
        "doctor_count":   len(doctor_ids),
    }


def get_all_users():
    result = supabase.table("users").select("id, full_name").execute()
    return [{"id": str(u["id"]), "label": u["full_name"] or str(u["id"])} for u in result.data]

def get_recent_sessions(user_id=None):
    sessions = get_all_sessions()
    scores   = get_all_scores()

    # Charger la map auth_user_id → full_name
    users_result = supabase.table("users").select("id, full_name").execute()
    users_map = {str(u["id"]): u["full_name"] for u in users_result.data}
    scores_dict = {s["session_id"]: s["global_score"] for s in scores}

    if user_id:
        sessions = [s for s in sessions if s.get("user_id") == user_id]

    result = []
    for s in sessions:
        uid = s.get("user_id")
        result.append({
            "id":           s["id"],
            "user_id":      uid,
            "full_name":    users_map.get(uid, uid),  # ← nom complet
            "product_name": s.get("product_name"),
            "mode":         s.get("mode"),
            "difficulty":   s.get("difficulty"),
            "started_at":   s.get("started_at"),
            "global_score": None if _is_expert(s.get("mode", "")) else scores_dict.get(s["id"])
        })
    return result

def get_progress(user_id: str):
    sessions = get_all_sessions()
    scores   = get_all_scores()

    scores_dict = {s["session_id"]: s["global_score"] for s in scores}

    user_sessions = [s for s in sessions if s.get("user_id") == user_id]
    user_sessions = sorted(user_sessions, key=lambda x: x.get("started_at", ""))

    progression = []
    for s in user_sessions:
        if _is_expert(s.get("mode", "")):
            continue  # Pas de score pour les sessions expert
        score = scores_dict.get(s["id"])
        if score:
            progression.append({
                "date":    s.get("started_at", "")[:10],
                "score":   score,
                "product": s.get("product_name")
            })
    return progression



def get_by_difficulty():
    sessions = get_all_sessions()

    # ✅ Seulement les sessions simulation (qui ont un niveau de difficulté)
    sim_sessions = [s for s in sessions if _is_simulation(s.get("mode", ""))]
    total = len(sim_sessions)

    if total == 0:
        return {}

    counts = {}
    for s in sim_sessions:
        diff = (s.get("difficulty") or "").strip()
        if not diff:
            continue  # ignorer les sessions sans difficulté
        counts[diff] = counts.get(diff, 0) + 1

    return {
        diff: round((count / total) * 100, 1)
        for diff, count in counts.items()
    }


def get_top_products():
    sessions = get_all_sessions()

    counts = {}
    for s in sessions:
        product = s.get("product_name", "inconnu")
        counts[product] = counts.get(product, 0) + 1

    sorted_products = sorted(counts.items(), key=lambda x: x[1], reverse=True)
    return [{"product": p, "count": c} for p, c in sorted_products[:5]]


# REMPLACER tout get_mode_stats() par :
def get_mode_stats():
    sessions = get_all_sessions()
    scores   = get_all_scores()
    scores_dict = {s["session_id"]: s["global_score"] for s in scores}

    simulation_sessions = [s for s in sessions if _is_simulation(s.get("mode", ""))]
    expert_sessions     = [s for s in sessions if _is_expert(s.get("mode", ""))]

    def avg_score(sess_list):
        vals = [scores_dict[s["id"]] for s in sess_list if scores_dict.get(s["id"])]
        return round(sum(vals) / len(vals), 2) if vals else 0

    return {
        "simulation": {
            "count":     len(simulation_sessions),
            "avg_score": avg_score(simulation_sessions)
        },
        "expert": {
            "count":     len(expert_sessions),
            "avg_score": None
        }
    }
def get_delegate_detail(user_id: str):
    sessions = get_all_sessions()
    scores   = get_all_scores()

    user_sessions = [s for s in sessions if s.get("user_id") == user_id]
    scores_dict   = {s["session_id"]: s for s in scores}

    scored = [scores_dict[s["id"]] for s in user_sessions if s["id"] in scores_dict]
    score_values = [s["global_score"] for s in scored if s.get("global_score")]
    avg_score = round(sum(score_values) / len(score_values), 2) if score_values else None

    # Progression longitudinale
    user_sessions_sorted = sorted(user_sessions, key=lambda x: x.get("started_at", ""))
    progression = []
    for s in user_sessions_sorted:
        sc = scores_dict.get(s["id"])
        if sc and sc.get("global_score"):
            progression.append({
                "date":    s.get("started_at", "")[:10],
                "score":   sc["global_score"],
                "product": s.get("product_name"),
                "difficulty": s.get("difficulty")
            })

    # Aggrégation strengths/weaknesses
    all_strengths = []
    all_weaknesses = []
    import json
    for sc in scored:
        try:
            s_list = json.loads(sc.get("strengths") or "[]")
            w_list = json.loads(sc.get("weaknesses") or "[]")
            for item in (s_list if isinstance(s_list, list) else []):
                if isinstance(item, str):
                    all_strengths.append(item)
                elif isinstance(item, dict):
                    all_strengths.append(item.get("commentaire") or item.get("axe") or str(item))
            for item in (w_list if isinstance(w_list, list) else []):
                if isinstance(item, str):
                    all_weaknesses.append(item)
                elif isinstance(item, dict):
                    all_weaknesses.append(item.get("commentaire") or item.get("axe") or str(item))
        except:
            pass

    # Top produits travaillés
    products = {}
    for s in user_sessions:
        p = s.get("product_name", "inconnu")
        products[p] = products.get(p, 0) + 1

    # Niveaux de difficulté travaillés
    difficulties = list(set(s.get("difficulty") for s in user_sessions if s.get("difficulty")))

    return {
        "user_id":       user_id,
        "total_sessions": len(user_sessions),
        "average_score":  avg_score,
        "progression":    progression,
        "top_strengths":  all_strengths[:5],
        "top_weaknesses": all_weaknesses[:5],
        "products":       [{"product": p, "count": c} for p, c in sorted(products.items(), key=lambda x: x[1], reverse=True)],
        "difficulties":   difficulties,
    }
def get_delegates_only():
    sessions = get_all_sessions()
    
    # Uniquement les user_id avec mode simulation
    delegate_ids = set(
        s["user_id"] for s in sessions 
        if _is_simulation(s.get("mode", "")) and s.get("user_id")
    )
    
    if not delegate_ids:
        return []
    
    result = supabase.table("users").select("id, full_name").execute()
    users_map = {str(u["id"]): u["full_name"] for u in result.data}
    
    return [
        {"id": uid, "label": users_map.get(uid, uid)}
        for uid in delegate_ids
    ]