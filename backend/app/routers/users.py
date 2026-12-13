from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from typing import Optional, List
from app.auth.dependencies import get_current_user, require_role
from app.db.supabase_client import supabase

router = APIRouter(prefix="/users", tags=["Users"])

class UpdateProfileRequest(BaseModel):
    full_name: Optional[str] = None
    specialite: Optional[str] = None
    language: Optional[str] = None

class UpdatePasswordRequest(BaseModel):
    current_password: str
    new_password: str

# ============================================
# 1. Récupérer son propre profil
# ============================================
@router.get("/me")
def get_me(user=Depends(get_current_user)):
    return user

# ============================================
# 2. Mettre à jour son propre profil
# ============================================
@router.patch("/me")
def update_me(req: UpdateProfileRequest, user=Depends(get_current_user)):
    updates = req.model_dump(exclude_none=True)
    if not updates:
        raise HTTPException(status_code=400, detail="Nothing to update")
    
    res = supabase.table("users").update(updates).eq("id", user["id"]).execute()
    return res.data[0]

# ============================================
# 3. Récupérer tous les utilisateurs (admin seulement)
# ============================================
@router.get("/", response_model=List[dict])
def list_users(
    page: int = Query(1, ge=1),
    limit: int = Query(20, le=100),
    role: Optional[str] = None,
    user=Depends(require_role("admin"))
):
    offset = (page - 1) * limit
    
    query = supabase.table("users").select("*")
    
    if role:
        query = query.eq("role", role)
    
    res = query.range(offset, offset + limit - 1).order("created_at", desc=True).execute()
    
    return res.data

# ============================================
# 4. Récupérer un utilisateur par ID (admin seulement)
# ============================================
@router.get("/{user_id}")
def get_user_by_id(user_id: str, user=Depends(require_role("admin"))):
    res = supabase.table("users").select("*").eq("id", user_id).execute()
    
    if not res.data:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    return res.data[0]

# ============================================
# 5. Modifier le rôle d'un utilisateur (admin seulement)
# ============================================
@router.patch("/{user_id}/role")
def update_user_role(user_id: str, role: str, user=Depends(require_role("admin"))):
    if role not in ["delegate", "doctor", "admin"]:
        raise HTTPException(status_code=400, detail="Rôle invalide")
    
    res = supabase.table("users").update({"role": role}).eq("id", user_id).execute()
    
    if not res.data:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    return res.data[0]

# ============================================
# 6. Activer/désactiver un utilisateur (admin seulement)
# ============================================
@router.patch("/{user_id}/toggle-active")
def toggle_user_active(user_id: str, user=Depends(require_role("admin"))):
    # Récupérer l'état actuel
    current = supabase.table("users").select("is_active").eq("id", user_id).execute()
    
    if not current.data:
        raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
    
    new_status = not current.data[0]["is_active"]
    
    res = supabase.table("users").update({"is_active": new_status}).eq("id", user_id).execute()
    
    return {
        "user_id": user_id,
        "is_active": new_status,
        "message": f"Utilisateur {'activé' if new_status else 'désactivé'}"
    }

# ============================================
# 7. Supprimer un utilisateur (admin seulement)
# ============================================
@router.delete("/{user_id}")
def delete_user(user_id: str, user=Depends(require_role("admin"))):
    # 1. Vérifier que l'utilisateur existe
    check = supabase.table("users").select("id, email").eq("id", user_id).execute()
    
    if not check.data:
        raise HTTPException(status_code=404, detail=f"Utilisateur {user_id} non trouvé")
    
    # 2. Récupérer l'auth_user_id pour supprimer aussi de auth.users (optionnel)
    auth_user_id = check.data[0].get("auth_user_id")
    
    # 3. Supprimer de public.users
    result = supabase.table("users").delete().eq("id", user_id).execute()
    
    # 4. (Optionnel) Supprimer aussi de auth.users
    if auth_user_id:
        # Nécessite la clé service_role, attention !
        # supabase.auth.admin.delete_user(auth_user_id)
        pass
    
    return {
        "message": f"Utilisateur {user_id} supprimé avec succès",
        "deleted_user": check.data[0],
        "deleted": True
    }

# ============================================
# 8. Statistiques des utilisateurs (admin seulement)
# ============================================
@router.get("/stats/summary")
def get_user_stats(user=Depends(require_role("admin"))):
    # Compter par rôle
    delegates = supabase.table("users").select("*", count="exact").eq("role", "delegate").execute()
    doctors = supabase.table("users").select("*", count="exact").eq("role", "doctor").execute()
    admins = supabase.table("users").select("*", count="exact").eq("role", "admin").execute()
    active = supabase.table("users").select("*", count="exact").eq("is_active", True).execute()
    
    return {
        "total": len(delegates.data) + len(doctors.data) + len(admins.data),
        "by_role": {
            "delegate": len(delegates.data),
            "doctor": len(doctors.data),
            "admin": len(admins.data)
        },
        "active_users": len(active.data)
    }