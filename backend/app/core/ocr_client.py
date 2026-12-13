# app/core/ocr_client.py
import base64
import httpx
from app.core.config import settings


class OCRClient:
    """Client HTTP vers ocr_service (port 8002)."""

    def __init__(self):
        self.base_url = settings.OCR_SERVICE_URL
        self.timeout  = 60.0  # OCR peut être lent

    # ── Health check ─────────────────────────────────────────────
    def is_available(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/health", timeout=3.0)
            return r.status_code == 200
        except Exception:
            return False

    # ── Scan depuis bytes ────────────────────────────────────────
    def scan(
        self,
        image_bytes: bytes,
        image_format: str = "jpg",
    ) -> dict:
        """
        Envoie une image en base64 à ocr_service.
        Retourne product_id, product_name, confidence, product_chunks.
        """
        image_base64 = base64.b64encode(image_bytes).decode("utf-8")

        try:
            r = httpx.post(
                f"{self.base_url}/scan",
                json={
                    "image_base64": image_base64,
                    "image_format": image_format,
                },
                timeout=self.timeout,
            )
            r.raise_for_status()
            return r.json()
        except httpx.TimeoutException:
            return {"error": "ocr_service timeout", "found": False}
        except httpx.HTTPStatusError as e:
            return {"error": f"ocr_service HTTP {e.response.status_code}", "found": False}
        except httpx.ConnectError:
            return {"error": "ocr_service non disponible", "found": False}
        except Exception as e:
            return {"error": str(e), "found": False}

    # ── Scan async ───────────────────────────────────────────────
    async def scan_async(
        self,
        image_bytes: bytes,
        image_format: str = "jpg",
    ) -> dict:
        """Version async — ne bloque pas."""
        image_base64 = base64.b64encode(image_bytes).decode("utf-8")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{self.base_url}/scan",
                    json={
                        "image_base64": image_base64,
                        "image_format": image_format,
                    },
                )
                r.raise_for_status()
                return r.json()
        except httpx.TimeoutException:
            return {"error": "ocr_service timeout", "found": False}
        except httpx.HTTPStatusError as e:
            return {"error": f"ocr_service HTTP {e.response.status_code}", "found": False}
        except httpx.ConnectError:
            return {"error": "ocr_service non disponible", "found": False}
        except Exception as e:
            return {"error": str(e), "found": False}


# Instance globale
ocr_client = OCRClient()