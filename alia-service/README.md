# ALIA — Paraverbal Stress Analysis Service

FastAPI microservice (port 8001) that estimates the delegate's stress level during a simulation from **voice** and **camera** signals. The main backend calls it through `ALIA_SERVICE_URL` (`POST /sessions/{id}/analyze-stress`).

## Pipeline

| Stage | Model | Notes |
|---|---|---|
| Transcription | OpenAI Whisper-small | WER 5.05 %, hallucination filter, Silero VAD |
| Vocal stress | SpeechBrain ECAPA-TDNN embeddings + classifier | Trained on CREMA-D: AUC-ROC 0.889, F1 0.880 |
| Facial stress | MediaPipe FaceMesh (Face Landmarker) | ~4.8 ms per frame |
| Multimodal fusion | VLM indicators + XGBoost | Falls back to a weighted heuristic if no fusion model is present |

Endpoints: `/analyze`, `/transcribe`, `/result/latest`, `/result/history`, `/calibrate/start`, `/label`, `/label/bulk`, `/fusion/train`, `/status`, `/health`.

## Models

Place model files in `models/`:

| File | Source |
|---|---|
| `best_vocal_model.pkl` (93 MB) | Trained by the team. Not stored in Git: *download link to add (Hugging Face Hub)* |
| `best_facial_model.pkl`, `fusion_model.pkl` | Trained by the team (optional: the service starts without them) |
| `face_landmarker.task` | MediaPipe Face Landmarker (included) |
| `ecapa_model/` | Downloaded automatically from `speechbrain/spkrec-ecapa-voxceleb` on first start |

## Run

```bash
python -m venv venv && source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --port 8001
```

Or with Docker:

```bash
docker build -t alia-stress .
docker run -p 8001:8001 -v "$(pwd)/models:/app/models" --env-file .env alia-stress
```
