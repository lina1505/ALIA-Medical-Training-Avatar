import os
from dotenv import load_dotenv
load_dotenv()
from supabase import create_client, Client

class Settings:
    # ── LLM ─────────────────────
    GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "")
    MISTRAL_API_KEY: str = os.getenv("MISTRAL_API_KEY", "")

    # ── Supabase ───────────────
    SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
    SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")
    SUPABASE_JWT_SECRET: str = os.getenv("SUPABASE_JWT_SECRET", "")
    SUPABASE_ANON_KEY: str = os.getenv("SUPABASE_ANON_KEY", "")  # public anon/publishable key, used for login

    # ── App ────────────────────
    DEBUG: bool = os.getenv("DEBUG", "true").lower() == "true"
    ENV: str = os.getenv("ENV", "dev")
    # ── Services externes ──────
    ALIA_SERVICE_URL: str = os.getenv("ALIA_SERVICE_URL", "http://localhost:8001")

    # app/core/config.py
    OCR_SERVICE_URL: str = os.getenv("OCR_SERVICE_URL", "http://localhost:8002")


settings = Settings()
SUPABASE_URL = settings.SUPABASE_URL
SUPABASE_KEY = settings.SUPABASE_KEY
SUPABASE_JWT_SECRET = settings.SUPABASE_JWT_SECRET

supabase_admin: Client = create_client(SUPABASE_URL, SUPABASE_KEY)

