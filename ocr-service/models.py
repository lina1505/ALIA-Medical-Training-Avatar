# ============================================================
# models.py — OCR Service
# Schémas Pydantic pour l'API FastAPI
# ============================================================

from pydantic import BaseModel, Field
from typing import Optional, List, Any


class OCRRequest(BaseModel):
    """Payload envoyé par ALIA Backend (ou le mobile via ALIA)."""
    image_base64: str = Field(..., description="Image encodée en base64")
    image_format: str = Field(default="jpg", description="Format de l'image : jpg, png, webp")


class OCRResponse(BaseModel):
    """
    Réponse retournée à ALIA Backend.
    Si found=True → ALIA peut directement appeler inject_product_into_state()
    avec product_id, product_name, product_chunks.
    """
    found:          bool
    product_id:     Optional[str]   = None
    product_name:   Optional[str]   = None
    confidence:     float           = 0.0
    ocr_text:       str             = ""
    method:         str             = "none"   # "direct_v13" | "none"
    product_chunks: List[Any]       = []        # chunks RAG prêts pour inject_product_into_state()


class HealthResponse(BaseModel):
    status:  str
    service: str
    details: Optional[dict] = None
