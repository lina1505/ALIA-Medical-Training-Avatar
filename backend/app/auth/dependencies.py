from fastapi import Depends, HTTPException, Header
from app.core.config import settings
from app.db.supabase_client import supabase
import base64
import json

async def get_current_user(authorization: str = Header(...)) -> dict:
    try:
        # 1. Récupérer le token
        token = authorization.replace("Bearer ", "")

        # 2. Décoder le token manuellement (sans vérifier la signature)
        parts = token.split('.')
        if len(parts) < 2:
            raise ValueError("Token invalide")

        # Décoder la partie payload
        payload_base64 = parts[1]
        # Ajuster le padding base64
        padding = 4 - (len(payload_base64) % 4)
        if padding != 4:
            payload_base64 += '=' * padding

        payload_json = base64.urlsafe_b64decode(payload_base64)
        payload = json.loads(payload_json)

        # Extraire l'ID utilisateur Supabase
        auth_user_id = payload.get("sub")
        if not auth_user_id:
            raise ValueError("sub field not found in token")

        # 3. Chercher l'utilisateur dans notre table 'users'
        res = supabase.table("users") \
            .select("*") \
            .eq("auth_user_id", auth_user_id) \
            .single() \
            .execute()

        if not res.data:
            raise HTTPException(status_code=404, detail="Utilisateur introuvable dans la base de données.")

        return res.data

    except Exception as e:
        print(f"Erreur d'authentification: {e}") # Pour le debug
        raise HTTPException(status_code=401, detail="Token invalide ou utilisateur non trouvé")

def require_role(*roles):
    async def guard(user: dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Accès interdit")
        return user
    return guard