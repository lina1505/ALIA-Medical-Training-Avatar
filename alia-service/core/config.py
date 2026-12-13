import os
import torch
from dotenv import load_dotenv

load_dotenv()

DEVICE          = "cuda" if torch.cuda.is_available() else "cpu"
SAMPLE_RATE     = 16_000
BUFFER_DURATION = 5
FRAME_RATE      = 30
GROQ_API_KEY    = os.environ.get("GROQ_API_KEY", "")
MODELS_DIR      = os.getenv("MODELS_DIR", "models")
LOG_PATH        = os.getenv("LOG_PATH", "logs/alia_log.jsonl")

WHISPER_MODEL_SIZE      = os.getenv("WHISPER_MODEL", "small")
WHISPER_NO_SPEECH_THR   = 0.9    # était 0.6 — plus permissif
WHISPER_LOGPROB_THR     = -2.0   # était -1.2 — plus permissif
WHISPER_COMPRESSION_THR = 3.0    # était 2.4 — plus permissif
WHISPER_MIN_DURATION    = 0.3    # était 0.5 — accepte les courts
WHISPER_RMS_MIN         = 0.001  # était 0.005 — plus sensible
WHISPER_HALLUCINATIONS  = [
    "sous-titres", "amara.org", "merci d'avoir regardé", "abonnez-vous",
    "transcription", "sous titres", "sous-titre", "www.", ".com",
    "merci de votre attention", "fin du sous-titrage", "générique",
    "musique", "[musique]", "[ musique ]", "♪", "(musique)",
    "inaudible", "[inaudible]", "silence", "[silence]",
]
