import httpx
import os
from app.db.supabase_client import supabase

SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")

async def create_user(full_name: str, email: str, password: str, role: str, specialite: str = None):
    existing = supabase.table("users").select("id").eq("email", email).execute()
    if existing.data:
        raise Exception("Un utilisateur avec cet email existe déjà")

    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{SUPABASE_URL}/auth/v1/signup",
            json={
                "email": email,
                "password": password,
                "data": {"full_name": full_name, "role": role}
            },
            headers={
                "apikey": SUPABASE_KEY,
                "Content-Type": "application/json"
            }
        )
        if response.status_code != 200:
            raise Exception(f"Erreur Auth: {response.text}")

        auth_data = response.json()
        user = auth_data.get("user")
        if not user:
            raise Exception("Erreur création Auth")

    auth_user_id = user["id"]

    check = supabase.table("users").select("id").eq("auth_user_id", auth_user_id).execute()
    if not check.data:
        user_data = {
            "auth_user_id": auth_user_id,
            "full_name": full_name,
            "email": email,
            "role": role,
        }
        if specialite:
            user_data["specialite"] = specialite
        supabase.table("users").insert(user_data).execute()

    return {"id": auth_user_id, "full_name": full_name, "email": email, "role": role}


def get_all_delegates():
    result = supabase.table("users")\
        .select("id, auth_user_id, full_name, email, role, specialite ,is_active ")\
        .in_("role", ["delegate", "doctor"])\
        .order("full_name")\
        .execute()
    return result.data or []


def delete_user(user_id: str):
    supabase.table("users").update({"is_active": False}).eq("auth_user_id", user_id).execute()
    return {"success": True}