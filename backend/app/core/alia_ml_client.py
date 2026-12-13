#copier coller classe lkol
# app/core/alia_ml_client.py
import httpx
from app.core.config import settings


class AliaMLClient:
    """Client HTTP vers alia_service (port 8001)."""

    def __init__(self):
        self.base_url = settings.ALIA_SERVICE_URL
        self.timeout = httpx.Timeout(connect=5.0, read=180.0, write=30.0, pool=5.0)


    # ── Health check ─────────────────────────────────────────────
    def is_available(self) -> bool:
        try:
            r = httpx.get(f"{self.base_url}/health", timeout=3.0)
            return r.status_code == 200
        except Exception:
            return False

    # ── Analyse principale (sync) ────────────────────────────────
    def analyze(
        self,
        audio_bytes: bytes,
        audio_filename: str = "audio.webm",        # ← webm
        image_bytes: bytes = None,
        use_vlm: bool = False,
    ) -> dict:
        files = {"audio": (audio_filename, audio_bytes, "audio/webm")}  # ← webm
        if image_bytes is not None:
            files["image"] = ("frame.jpg", image_bytes, "image/jpeg")

        try:
            r = httpx.post(
                f"{self.base_url}/analyze",
                files=files,
                data={"use_vlm": str(use_vlm).lower()},
                timeout=self.timeout,
            )
            r.raise_for_status()
            return r.json()
        except httpx.TimeoutException:
            return {"error": "timed out"}
        except httpx.HTTPStatusError as e:
            return {"error": f"alia_service HTTP {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "alia_service non disponible"}
        except Exception as e:
            return {"error": str(e)}

    # ── Analyse principale (async) ───────────────────────────────
    async def analyze_async(
        self,
        audio_bytes: bytes,
        audio_filename: str = "audio.webm",        # ← webm
        image_bytes: bytes = None,
        use_vlm: bool = False,
    ) -> dict:
        """Version async — ne bloque pas la réponse d'ALIA."""
        if not audio_bytes:
            return {"error": "no audio provided"}

        files = {"audio": (audio_filename, audio_bytes, "audio/webm")}  # ← webm
        if image_bytes is not None:
            files["image"] = ("frame.jpg", image_bytes, "image/jpeg")

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                r = await client.post(
                    f"{self.base_url}/analyze",
                    files=files,
                    data={"use_vlm": str(use_vlm).lower()},
                )
                r.raise_for_status()
                return r.json()
        except httpx.TimeoutException:
            return {"error": "timed out"}
        except httpx.HTTPStatusError as e:
            return {"error": f"alia_service HTTP {e.response.status_code}"}
        except httpx.ConnectError:
            return {"error": "alia_service non disponible"}
        except Exception as e:
            return {"error": str(e)}
        
    def transcribe(self, audio_bytes: bytes, audio_filename: str = "audio.webm") -> str:
        """Transcription rapide via alia_service /transcribe."""
        try:
            r = httpx.post(
                f"{self.base_url}/transcribe",
                files={"audio": (audio_filename, audio_bytes, "audio/webm")},
                timeout=httpx.Timeout(connect=5.0, read=60.0, write=30.0, pool=5.0),
            )
            r.raise_for_status()
            return r.json().get("text", "")
        except Exception:
            return ""

    # ── Dernier résultat ─────────────────────────────────────────
    def get_latest_result(self) -> dict:
        try:
            r = httpx.get(f"{self.base_url}/result/latest", timeout=5.0)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    # ── Historique ───────────────────────────────────────────────
    def get_history(self, limit: int = 50) -> dict:
        try:
            r = httpx.get(
                f"{self.base_url}/result/history",
                params={"limit": limit},
                timeout=5.0,
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    # ── Statut ───────────────────────────────────────────────────
    def get_status(self) -> dict:
        try:
            r = httpx.get(f"{self.base_url}/status", timeout=5.0)
            r.raise_for_status()
            return r.json()
        except Exception as e:
            return {"error": str(e)}

    # ── Calibration ──────────────────────────────────────────────
    def start_calibration(self, n_samples: int = 10) -> dict:
        try:
            r = httpx.post(
                f"{self.base_url}/calibrate/start",
                params={"n_samples": n_samples},
                timeout=5.0,
            )
            r.raise_for_status()
            return r.json()
        except Exception as e:
            return {"error": str(e)}
        
   


# Instance globale
alia_ml_client = AliaMLClient()