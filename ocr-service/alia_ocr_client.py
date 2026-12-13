# ============================================================
# alia_ocr_client.py — À ajouter dans ALIA Backend
# Snippet d'intégration : ALIA appelle OCR Service via /scan
# ============================================================
#
# Dans alia_service/main.py, ajouter cet endpoint :
#
#   POST /ocr/scan
#   → reçoit l'image base64 du mobile
#   → appelle OCR Service
#   → initialise la session ALIA avec le produit identifié
#
# ============================================================

import os
import httpx
from fastapi import HTTPException
from pydantic import BaseModel
from typing import Optional

# URL du OCR Service (variable d'environnement)
OCR_SERVICE_URL = os.getenv("OCR_SERVICE_URL", "http://localhost:8001")


class ScanAndStartRequest(BaseModel):
    """Payload envoyé par le mobile à ALIA Backend."""
    image_base64:      str
    image_format:      str      = "jpg"
    mode:              str      = "expert"
    interlocuteur_type: str     = "medecin"
    specialite:        Optional[str] = None
    difficulty:        str      = "debutant"


async def call_ocr_service(image_base64: str, image_format: str = "jpg") -> dict:
    """Appelle POST /scan sur le OCR Service. Retourne le dict OCRResponse."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            f"{OCR_SERVICE_URL}/scan",
            json={"image_base64": image_base64, "image_format": image_format},
        )
        resp.raise_for_status()
    return resp.json()


# ── Endpoint à ajouter dans alia_service/main.py ─────────────

# @app.post("/ocr/scan")
# async def scan_and_start_session(req: ScanAndStartRequest):
#     """
#     Flux complet :
#       1. Envoie l'image au OCR Service
#       2. Récupère product_id + product_name + product_chunks
#       3. Initialise la session ALIA avec ce produit
#       4. Retourne session_id + infos produit au mobile
#     """
#     # 1. Appel OCR Service
#     ocr_data = await call_ocr_service(req.image_base64, req.image_format)
#
#     if not ocr_data["found"]:
#         return {
#             "found":    False,
#             "ocr_text": ocr_data["ocr_text"],
#             "message":  "Produit non identifié. Essayez une photo plus nette.",
#         }
#
#     # 2. Initialise le state ALIA (copie exacte de ton init_state() existant)
#     state = init_state(
#         mode               = req.mode,
#         interlocuteur_type = req.interlocuteur_type,
#         product_id         = ocr_data["product_id"],
#         specialite         = req.specialite,
#     )
#     state["difficulty"] = req.difficulty
#
#     # 3. Injecte les chunks RAG reçus du OCR Service
#     #    (inject_product_into_state() est ton code existant, inchangé)
#     state = inject_product_into_state(state, {
#         "product_id":     ocr_data["product_id"],
#         "product_name":   ocr_data["product_name"],
#         "product_chunks": ocr_data["product_chunks"],   # chunks RAG déjà prêts
#     })
#
#     # 4. Démarre le scénario (Agent 1)
#     state = scenario_generator_node(state)
#
#     # 5. Crée et stocke la session
#     session_id = create_session(state)   # ta logique de session existante
#
#     return {
#         "found":        True,
#         "session_id":   session_id,
#         "product_id":   ocr_data["product_id"],
#         "product_name": ocr_data["product_name"],
#         "confidence":   ocr_data["confidence"],
#         "intro":        state["current_response"],
#     }
