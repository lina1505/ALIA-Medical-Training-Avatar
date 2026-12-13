from fastapi import APIRouter
from collections import Counter
from app.services.crm_service import get_all_sessions, get_all_scores, supabase

router = APIRouter()

SIMULATION_MODES = ["simulation"]
EXPERT_MODES     = ["expert"]

def _is_simulation(mode: str) -> bool:
    return (mode or "").lower().strip() in SIMULATION_MODES

def _is_expert(mode: str) -> bool:
    return (mode or "").lower().strip() in EXPERT_MODES

def _extract_gamme(product_key: str) -> str:
    if not product_key:
        return "Autre"
    return product_key.split("_")[0].upper()


@router.get("/products")
def product_report():
    sessions = get_all_sessions()
    scores   = get_all_scores()

    products_result  = supabase.table("products").select("id, name, product_key").execute()
    products_by_id   = {str(p["id"]): p for p in products_result.data}
    products_by_key  = {p["product_key"]: p for p in products_result.data}
    products_by_name = {p["name"]: p for p in products_result.data}

    scores_map = {s["session_id"]: s for s in scores}

    product_data: dict = {}

    for s in sessions:
        name = s.get("product_name") or "Inconnu"
        mode = s.get("mode") or ""

        if name not in product_data:
            pid = str(s.get("product_id") or "")
            prod_info = (
                products_by_id.get(pid) or
                products_by_key.get(name) or
                products_by_name.get(name) or
                {}
            )
            product_key = prod_info.get("product_key", "")
            product_data[name] = {
                "product":         name,
                "product_key":     product_key,
                "gamme":           _extract_gamme(product_key),
                "sim_sessions":    [],
                "expert_sessions": [],
                "scores":          [],
                "threshold":       [],
                "levels":          [],
                "dimensions":      [],
                "delegates":       set(),
                "by_difficulty":   {},
            }

        score_data = scores_map.get(s["id"])

        # Track unique delegates
        product_data[name]["delegates"].add(s.get("user_id"))

        # Track scores by difficulty
        diff = (s.get("difficulty") or "inconnu").lower()
        if diff not in product_data[name]["by_difficulty"]:
            product_data[name]["by_difficulty"][diff] = []
        if score_data and score_data.get("global_score"):
            product_data[name]["by_difficulty"][diff].append(float(score_data["global_score"]))

        if _is_simulation(mode):
            product_data[name]["sim_sessions"].append(s)
            if score_data and not score_data.get("scoring_unavailable"):
                gs = score_data.get("global_score")
                if gs is not None:
                    product_data[name]["scores"].append(float(gs))
                tp = score_data.get("threshold_passed")
                if tp is not None:
                    product_data[name]["threshold"].append(bool(tp))
                lv = score_data.get("level_achieved")
                if lv:
                    product_data[name]["levels"].append(lv)
                ds = score_data.get("dimension_scores")
                if ds and isinstance(ds, dict):
                    product_data[name]["dimensions"].append(ds)

        elif _is_expert(mode):
            product_data[name]["expert_sessions"].append(s)

    result = []
    for name, data in product_data.items():
        sc = data["scores"]

        dim_avg = {}
        if data["dimensions"]:
            all_keys = set()
            for ds in data["dimensions"]:
                all_keys.update(ds.keys())
            for key in all_keys:
                vals = [ds[key] for ds in data["dimensions"] if key in ds and ds[key] is not None]
                if vals:
                    dim_avg[key] = round(sum(vals) / len(vals), 2)

        level_mode = None
        if data["levels"]:
            level_mode = Counter(data["levels"]).most_common(1)[0][0]

        result.append({
            "product":         name,
            "gamme":           data["gamme"],
            "product_key":     data["product_key"],
            "sim_sessions":    len(data["sim_sessions"]),
            "expert_sessions": len(data["expert_sessions"]),
            "total_sessions":  len(data["sim_sessions"]) + len(data["expert_sessions"]),
            "avg_score":       round(sum(sc) / len(sc), 2) if sc else None,
            "min_score":       round(min(sc), 2) if sc else None,
            "max_score":       round(max(sc), 2) if sc else None,
            "scored_sessions": len(sc),
            "delegates_count": len(data["delegates"]),
            "by_difficulty":   {
                diff: round(sum(scores) / len(scores), 2)
                for diff, scores in data["by_difficulty"].items() if scores
            },
            "level_achieved":  level_mode,
            "dimension_scores": dim_avg,
        })

    return sorted(result, key=lambda x: x["total_sessions"], reverse=True)


@router.get("/compliance")
def compliance_report():
    scores = get_all_scores()
    scored = [s for s in scores if s.get("global_score") is not None and not s.get("scoring_unavailable")]
    compliant = [s for s in scored if s.get("threshold_passed") is True]
    return {
        "total_scores":    len(scores),
        "scored_sessions": len(scored),
        "compliant":       len(compliant),
        "compliance_rate": round(len(compliant) / len(scored) * 100, 1) if scored else 0
    }


@router.get("/products/uncovered")
def uncovered_products():
    sessions = get_all_sessions()
    practiced = set(s.get("product_name") for s in sessions if s.get("product_name"))
    all_products = supabase.table("products").select("id, name, product_key").execute()
    return [
        {"name": p["name"], "product_key": p["product_key"]}
        for p in all_products.data
        if p["name"] not in practiced
    ]