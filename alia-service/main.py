"""
main.py — FastAPI ALIA Stress Service
Endpoints consommables par le backend de ta camarade.
"""
from contextlib import asynccontextmanager
from typing import Optional
import numpy as np
import cv2
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from core.loader import load_models
from core.alia   import ALIA
from core.utils  import decode_audio_bytes, to_serializable

# ── État global ───────────────────────────────────────────────────────────────
alia_instance: Optional[ALIA] = None

RT_STATE = {
    "running":           False,
    "last_result":       None,
    "session_results":   [],
    "calibrating":       False,
    "calibration_samples":  0,
    "calibration_target":  10,
    "audio_chunk_count": 0,
    "frame_count":       0,
}

# ── Lifespan : chargement au démarrage ───────────────────────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    global alia_instance
    print("⏳ Chargement des modèles...")
    load_models()                         # charge les .pkl
    alia_instance = ALIA(use_vlm=True)    # initialise ALIA
    RT_STATE["running"] = True
    yield
    RT_STATE["running"] = False

app = FastAPI(title="ALIA Stress API", version="1.0.0", lifespan=lifespan)

app.add_middleware(CORSMiddleware, allow_origins=["*"],
                   allow_methods=["*"], allow_headers=["*"])

# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 1 — Analyse complète : audio + image → score de stress
# Ta camarade envoie un chunk audio et une frame vidéo toutes les 5 sec
# ─────────────────────────────────────────────────────────────────────────────
@app.post("/analyze")
async def analyze(
    audio:   UploadFile = File(...),         # webm / wav / ogg
    image:   UploadFile = File(None),        # JPEG frame visage (optionnel)
    use_vlm: bool       = Form(False),       # True = appel Groq (~1-2 sec)
):
    if alia_instance is None:
        raise HTTPException(503, "ALIA non initialisée")

    audio_np = decode_audio_bytes(await audio.read())

    frames = []
    if image is not None:
        img_bytes = await image.read()
        nparr = np.frombuffer(img_bytes, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        if frame is not None:
            frames = [frame]

    result = alia_instance.analyze_window(audio_np, frames, use_vlm_call=use_vlm)

    RT_STATE["last_result"] = result
    RT_STATE["session_results"].append(result)
    RT_STATE["audio_chunk_count"] += 1
    RT_STATE["frame_count"] += len(frames)

    # Calibration automatique si active
    if RT_STATE["calibrating"]:
        alia_instance.baseline.add_calibration_sample(result)
        RT_STATE["calibration_samples"] += 1
        if RT_STATE["calibration_samples"] >= RT_STATE["calibration_target"]:
            alia_instance.baseline.compute_baseline()
            RT_STATE["calibrating"] = False
            result["baseline_computed"] = True

    return to_serializable(result)


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 2 — Dernier score (polling léger sans envoyer de données)
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/result/latest")
def latest():
    last = RT_STATE.get("last_result")
    if last is None:
        return {"status": "no_data"}
    safe = {k: v for k, v in last.items()
            if k not in ("face_roi","clean_audio","speech_audio")}
    return to_serializable(safe)


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 3 — Historique de la session
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/result/history")
def history(limit: int = 50):
    h = RT_STATE["session_results"][-limit:]
    return to_serializable([{k:v for k,v in r.items()
                              if k not in ("face_roi","clean_audio","speech_audio")}
                             for r in h])


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 4 — Statut système
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/status")
def status():
    return {"running":       RT_STATE["running"],
            "calibrating":   RT_STATE["calibrating"],
            "vlm_available": alia_instance.vlm is not None if alia_instance else False,
            "audio_chunks":  RT_STATE["audio_chunk_count"],
            "video_frames":  RT_STATE["frame_count"]}


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 5 — Démarrer une calibration baseline
# ─────────────────────────────────────────────────────────────────────────────
@app.post("/calibrate/start")
def calibrate_start(n_samples: int = 10):
    RT_STATE["calibrating"]          = True
    RT_STATE["calibration_samples"]  = 0
    RT_STATE["calibration_target"]   = n_samples
    return {"status": "calibration_started", "target_samples": n_samples}


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT 6 — Health check
# ─────────────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/transcribe")
async def transcribe(audio: UploadFile = File(...)):
    """Transcription rapide via Whisper — sans stress ni VLM."""
    if alia_instance is None:
        raise HTTPException(503, "ALIA non initialisée")

    audio_np = decode_audio_bytes(await audio.read())
    result = alia_instance.audio_pipeline.process(audio_np)

    return {"text": result.get("transcript", "")}


@app.post("/label")
def label_last_result(stress_label: int):
    last = RT_STATE.get("last_result")
    if last is None:
        raise HTTPException(400, "Aucun résultat à labelliser")

    entry = {
        "features": [
            last.get("alia_stress_score", 0.5) / 10.0,
            last.get("rppg_stress_score", 0.5),
            last.get("emotion_stress_score", 0.5),
            last.get("vlm_analysis", {}).get("stress_level", 5) / 10.0,
            0.0,
            0.0,
            float(last.get("heart_rate") or 70.0),
            float(bool(last.get("transcript", ""))),
            float(last.get("face_detected", False)),
        ],
        "label": stress_label
    }
    RT_STATE.setdefault("training_data", []).append(entry)
    return {"status": "ok", "total_samples": len(RT_STATE["training_data"])}


# ─────────────────────────────────────────────────────────────────────────────
# ENDPOINT BULK LABEL — Injecter plusieurs entrées labellisées d'un coup
# ─────────────────────────────────────────────────────────────────────────────
from pydantic import BaseModel
from typing import List

class BulkLabelEntry(BaseModel):
    features: List[float]
    label: int

class BulkLabelRequest(BaseModel):
    entries: List[BulkLabelEntry]

@app.post("/label/bulk")
def label_bulk(req: BulkLabelRequest):
    """Injecter jusqu'à 200+ entrées labellisées en un seul appel."""
    added   = 0
    skipped = 0

    for entry in req.entries:
        if len(entry.features) != 9:
            skipped += 1
            continue
        if entry.label not in (0, 1):
            skipped += 1
            continue
        RT_STATE.setdefault("training_data", []).append({
            "features": entry.features,
            "label":    entry.label,
        })
        added += 1

    return {
        "status":       "ok",
        "added":        added,
        "skipped":      skipped,
        "total_samples": len(RT_STATE.get("training_data", [])),
    }



@app.post("/fusion/train")
def train_fusion(min_samples: int = 20):
    """Entraîne le FusionModel XGBoost sur les données collectées."""
    data = RT_STATE.get("training_data", [])
    if len(data) < min_samples:
        raise HTTPException(400, f"Pas assez de données : {len(data)}/{min_samples}")
    
    X = np.array([d["features"] for d in data], dtype=np.float32)
    y = np.array([d["label"]    for d in data], dtype=np.int32)
    
    alia_instance.fusion.xgb_model.fit(X, y)
    alia_instance.fusion._is_trained = True
    
    # Sauvegarder le modèle entraîné
    import joblib
    joblib.dump(alia_instance.fusion.xgb_model, "models/fusion_model.pkl")
    
    return {
        "status": "trained",
        "samples_used": len(data),
        "model": "XGBoost fusion"
    }
