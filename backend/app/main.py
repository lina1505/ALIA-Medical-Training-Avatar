import os
import asyncio
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel


from app.routers import auth
from app.routers import sessions, users, products, reports
from app.core import alia_service
from app.core.alia_ml_client import alia_ml_client
from app.core.ocr_client import ocr_client
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import dashboard
from app.api import reports as api_reports



load_dotenv()

app = FastAPI(title="ALIA API", version="1.0.0")


# ============================================================
# CORS
# ============================================================

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
# ============================================================
# ROUTERS EXISTANTS
# ============================================================

app.include_router(sessions.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(products.router)
app.include_router(reports.router)


# ============================================================
# STATIC REPORTS
# ============================================================

REPORTS_DIR = Path(__file__).resolve().parent / "data" / "reports"

app.mount(
    "/static/reports",
    StaticFiles(directory=str(REPORTS_DIR)),
    name="reports",
)


# ============================================================
# HEALTH / ROOT
# ============================================================

@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/")
def root():
    return {"message": "ALIA API is running", "docs": "/docs"}


# ============================================================
# SCHEMAS POUR LES ENDPOINTS AJOUTÉS
# ============================================================

class StartRequest(BaseModel):
    mode: str = "simulation"
    language: str = "fr"
    difficulty: str = "debutant"
    interlocuteur_type: str = "medecin"
    product_id: Optional[str] = None
    specialite: Optional[str] = None
    delegate_id: Optional[str] = None
    hcp_id: Optional[str] = None
    save_crm: bool = False


class EndRequest(BaseModel):
    session_id: str
    save_crm: Optional[bool] = None



@app.post("/scan/product")
async def scan_product(
    image: UploadFile = File(...),
    auto_start: bool = Form(False),
):
    """
    Reçoit une photo produit.
    OCR identifie le produit.
    Si auto_start=True, démarre automatiquement une session ALIA avec ce product_id.
    """

    image_bytes = await image.read()
    ext = image.filename.split(".")[-1].lower() if image.filename else "jpg"

    if not ocr_client.is_available():
        return {
            "error": "ocr_service non disponible",
            "found": False,
        }

    result = await ocr_client.scan_async(
        image_bytes,
        image_format=ext,
    )

    if not result.get("found"):
        return {
            "found": False,
            "message": "Produit non identifié",
            "ocr_text": result.get("ocr_text", ""),
        }

    response = {
        "found": True,
        "product_id": result.get("product_id"),
        "product_name": result.get("product_name"),
        "confidence": result.get("confidence"),
        "ocr_text": result.get("ocr_text", ""),
    }

    if auto_start and result.get("product_id"):
        session = alia_service.start_session(
            product_id=result["product_id"],
        )
        response["session"] = session

    return response
app.include_router(dashboard.router, prefix="/dashboard")
app.include_router(api_reports.router, prefix="/reports")
