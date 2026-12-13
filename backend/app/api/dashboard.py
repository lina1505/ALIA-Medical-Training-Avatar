from app.db.supabase_client import supabase     
from fastapi import APIRouter, Query, HTTPException
from typing import Optional
from pydantic import BaseModel
from app.services.dashboard_service import (
    get_overview,
    get_recent_sessions,
    get_progress,
    get_by_difficulty,
    get_top_products,
    get_all_users,
    get_mode_stats,
)
from app.services.user_service import create_user, get_all_delegates, delete_user
router = APIRouter()



@router.get("/overview")
def overview():
    return get_overview()

@router.get("/users")
def users():
    """Retourne la liste de tous les utilisateurs (délégués + médecins)."""
    return get_all_users()

@router.get("/sessions")
def sessions(user_id: Optional[str] = Query(default=None)):
    """Sessions récentes, filtrables par user_id."""
    return get_recent_sessions(user_id=user_id)

@router.get("/progress/{user_id}")
def progress(user_id: str):
    return get_progress(user_id)

@router.get("/difficulty")
def difficulty():
    return get_by_difficulty()

@router.get("/products")
def products():
    return get_top_products()

@router.get("/modes")
def modes():
    """Stats séparées simulation vs présentation médicale."""
    return get_mode_stats()

@router.get("/dialogues/{session_id}")
def dialogues(session_id: str):
    from app.services.crm_service import get_dialogues
    return get_dialogues(session_id)

@router.get("/score/{session_id}")
def score(session_id: str):
    from app.services.crm_service import get_all_scores
    scores = get_all_scores()
    for s in scores:
        if s["session_id"] == session_id:
            return s
    return {}

@router.get("/delegate/{user_id}")
def delegate_detail(user_id: str):
    from app.services.dashboard_service import get_delegate_detail
    return get_delegate_detail(user_id)

@router.get("/delegates")
def delegates():
    from app.services.dashboard_service import get_delegates_only
    return get_delegates_only()






@router.get("/users-list")
def list_users(role: Optional[str] = Query(default=None)):
    """
    Retourne les utilisateurs de la table users.
    Filtrable par rôle : ?role=delegate ou ?role=doctor
    """
    query = supabase.table("users").select("id, auth_user_id, role, full_name, specialite, is_active")

    if role:
        query = query.eq("role", role)
    else:
        query = query.in_("role", ["delegate", "doctor"])

    result = query.order("full_name").execute()
    return result.data or []

class CreateUserPayload(BaseModel):
    full_name: str
    email: str
    password: str
    role: str
    specialite: Optional[str] = None

@router.post("/users-create")
async def create_user_endpoint(payload: CreateUserPayload):
    try:
        return await create_user(
            full_name=payload.full_name,
            email=payload.email,
            password=payload.password,
            role=payload.role,
            specialite=payload.specialite
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
@router.get("/delegates/list")
def delegates_list():
    return get_all_delegates()

@router.delete("/users-delete/{user_id}")
def delete_user_endpoint(user_id: str):
    try:
        return delete_user(user_id)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))