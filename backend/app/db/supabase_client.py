from supabase import create_client, Client
from app.core.config import settings

# DEBUG : Vérifier que les valeurs sont bien chargées
print(f"URL: {settings.SUPABASE_URL}")

supabase: Client = create_client(
    settings.SUPABASE_URL,
    settings.SUPABASE_KEY
)