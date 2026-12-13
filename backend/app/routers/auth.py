from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
import httpx
from app.core.config import settings
from app.db.supabase_client import supabase

router = APIRouter(prefix="/auth", tags=["Authentication"])



class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: str
    role: str = "delegate"
    specialite: Optional[str] = None

class LoginRequest(BaseModel):
    email: str
    password: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict

# ============================================
# Route d'inscription (register)
# ============================================
@router.post("/register", response_model=TokenResponse)
async def register(req: RegisterRequest):
    # Vérifier que le rôle est valide
    if req.role not in ["delegate", "doctor","admin"]:
        raise HTTPException(status_code=400, detail="Le rôle doit être 'delegate' ou 'doctor ou admin'")
    
    # 1. Vérifier si l'utilisateur existe déjà
    existing = supabase.table("users").select("*").eq("email", req.email).execute()
    if existing.data:
        raise HTTPException(status_code=400, detail="Email déjà utilisé")
    
    async with httpx.AsyncClient() as client:
        # 2. Créer l'utilisateur dans Supabase Auth (méthode simple)
        response = await client.post(
            f"{settings.SUPABASE_URL}/auth/v1/signup",
            json={
                "email": req.email,
                "password": req.password,
                "data": {
                    "full_name": req.full_name,
                    "role": req.role,
                    "specialite": req.specialite
                }
            },
            headers={
                "apikey": settings.SUPABASE_KEY,
                "Content-Type": "application/json"
            }
        )
        
        # Afficher l'erreur pour debug
        if response.status_code != 200:
            error_text = response.text
            print(f"Erreur signup: {error_text}")
            raise HTTPException(status_code=400, detail=f"Erreur Supabase: {error_text}")
        
        auth_data = response.json()
        user = auth_data.get("user")
        
        if not user:
            raise HTTPException(status_code=400, detail="Erreur lors de la création de l'utilisateur")
        
        # 3. Définir current_level
        current_level_value = None if req.role == "doctor" else "debutant"
        
        # 4. Vérifier si l'utilisateur n'a pas déjà été ajouté par le trigger
        check_user = supabase.table("users").select("*").eq("auth_user_id", user["id"]).execute()
        
        if not check_user.data:
            # Ajouter l'utilisateur dans la table public.users
            result = supabase.table("users").insert({
                "auth_user_id": user["id"],
                "email": req.email,
                "full_name": req.full_name,
                "role": req.role,
                "specialite": req.specialite,
                "language": "fr",
                "is_active": True,
                "current_level": current_level_value
            }).execute()
            print(f"Insert result: {result}")
        
        # 5. Retourner le token
        return {
            "access_token": auth_data["access_token"],
            "token_type": "bearer",
            "user": {
                "id": user["id"],
                "email": req.email,
                "full_name": req.full_name,
                "role": req.role,
                "specialite": req.specialite,
                "current_level": current_level_value
            }
        }

# ============================================
# Route de connexion (login)
# ============================================
@router.post("/login", response_model=TokenResponse)
async def login(req: LoginRequest):
    # Utiliser la clé anon (publique) pour le login, PAS la service_role
    anon_key = settings.SUPABASE_ANON_KEY
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{settings.SUPABASE_URL}/auth/v1/token?grant_type=password",
            json={
                "email": req.email,
                "password": req.password
            },
            headers={
                "apikey": anon_key,  # ← Utiliser la clé ANON, pas SUPABASE_KEY
                "Content-Type": "application/json"
            }
        )
        
        print(f"Login status: {response.status_code}")
        print(f"Login response: {response.text}")
        
        if response.status_code != 200:
            raise HTTPException(status_code=401, detail="Email ou mot de passe incorrect")
        
        auth_data = response.json()
        
        # Récupérer l'utilisateur depuis public.users
        user_data = supabase.table("users").select("*").eq("email", req.email).execute()
        
        if not user_data.data:
            raise HTTPException(status_code=404, detail="Utilisateur non trouvé")
        
        user = user_data.data[0]
        
        return {
            "access_token": auth_data["access_token"],
            "token_type": "bearer",
            "user": {
                "id": user["id"],
                "email": req.email,
                "full_name": user["full_name"],
                "role": user["role"],
                "specialite": user.get("specialite"),
                "language": user.get("language", "fr"),
                "current_level": user.get("current_level"),
                "is_active": user.get("is_active", True)
            }
        }


        # ============================================
