# ============================================================
# main.py — OCR Service
# FastAPI — expose le pipeline DSO9 + RAG
#
# Endpoints :
#   POST /scan       → base64 JSON  (utilisé par ALIA Backend)
#   POST /scan/file  → upload direct (tests Swagger)
#   GET  /health     → sanity check
#
# Démarrage : uvicorn main:app --host 0.0.0.0 --port 8001
# ============================================================

import os
import base64
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware

from models       import OCRRequest, OCRResponse, HealthResponse
from rag_loader   import load_rag, get_rag_chunks, get_rag_metadata
from ocr_pipeline import identify_product, _build_dso9_catalog


# ── Lifespan : préchauffage au démarrage ────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    print("=" * 55)
    print("⏳  OCR Service — démarrage...")
    print("=" * 55)

    faiss_index, rag_chunks, rag_metadata, embed_model = load_rag()
    catalog = _build_dso9_catalog()

    print("=" * 55)
    print(f"✅  OCR Service prêt")
    print(f"    {len(rag_chunks)} chunks RAG")
    print(f"    {len(rag_metadata)} metadata entries")
    print(f"    {len(catalog)} produits dans le catalogue DSO9")
    print("=" * 55)

    yield


# ── App ──────────────────────────────────────────────────────
app = FastAPI(
    title="OCR Service",
    description="Identification de produit Vital Tunisia par scan image (DSO9 v13 + RAG)",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Helper interne ────────────────────────────────────────────
def _build_response(result: dict) -> OCRResponse:
    if not result.get("product_id"):
        return OCRResponse(
            found=False,
            product_id=None,
            product_name=None,
            confidence=0.0,
            ocr_text=result.get("ocr_text", ""),
            method=result.get("method", "none"),
            product_chunks=[],
        )
    return OCRResponse(
        found=True,
        product_id=result["product_id"],
        product_name=result["product_name"],
        confidence=result["confidence"],
        ocr_text=result.get("ocr_text", ""),
        method=result.get("method", "none"),
        product_chunks=result.get("product_chunks", []),
    )


# ── Health check ──────────────────────────────────────────────
@app.get("/health", response_model=HealthResponse)
def health():
    """Vérifie que le service et le RAG sont opérationnels."""
    try:
        rag_chunks   = get_rag_chunks()
        rag_metadata = get_rag_metadata()
        catalog      = _build_dso9_catalog()
        return HealthResponse(
            status="ok",
            service="ocr",
            details={
                "rag_chunks":   len(rag_chunks),
                "rag_metadata": len(rag_metadata),
                "dso9_catalog": len(catalog),
            }
        )
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Service non prêt : {e}")


# ── POST /scan — base64 JSON (utilisé par ALIA Backend) ──────
@app.post("/scan", response_model=OCRResponse)
def scan_product(req: OCRRequest):
    """
    Reçoit une image en base64.
    Utilisé par ALIA Backend depuis le mobile.
    """
    if not req.image_base64:
        raise HTTPException(status_code=422, detail="image_base64 est vide")
    try:
        result = identify_product(req.image_base64, req.image_format)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur pipeline OCR : {e}")
    return _build_response(result)


# ── POST /scan/file — upload direct (tests Swagger) ──────────
@app.post("/scan/file", response_model=OCRResponse)
async def scan_product_file(file: UploadFile = File(...)):
    """
    Upload direct d'une image depuis Swagger (bouton Choose File).
    Formats acceptés : jpg, jpeg, png, webp.
    """
    ext = file.filename.split(".")[-1].lower() if file.filename else "jpg"
    if ext not in {"jpg", "jpeg", "png", "webp"}:
        raise HTTPException(
            status_code=422,
            detail=f"Format '{ext}' non supporté. Utilise jpg, png ou webp."
        )

    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(status_code=422, detail="Fichier vide")

    image_base64 = base64.b64encode(image_bytes).decode()

    try:
        result = identify_product(image_base64, ext)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Erreur pipeline OCR : {e}")

    return _build_response(result)
