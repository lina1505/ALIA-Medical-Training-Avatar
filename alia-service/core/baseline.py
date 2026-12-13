"""Baseline + Logger — extrait du notebook Cell 10."""
import os, json
from datetime import datetime
from typing import Dict, Any
import numpy as np
from .config import LOG_PATH
from .utils import to_serializable

class BaselineCalibrator:
    def __init__(self):
        self.baseline: Dict[str, float] = {}
        self._data: list = []

    def add_calibration_sample(self, score: Dict[str, Any]):
        self._data.append(score)

    def compute_baseline(self) -> Dict[str, float]:
        if not self._data:
            self.baseline = {"stress_score_mean":2.0,"stress_score_std":0.5,"hr_mean":70.0}
            return self.baseline
        scores = [float(d["alia_stress_score"]) for d in self._data]
        hrs    = [float(d["heart_rate"]) for d in self._data if d.get("heart_rate")]
        self.baseline = {"stress_score_mean": float(np.mean(scores)),
                         "stress_score_std":  float(np.std(scores)),
                         "hr_mean": float(np.mean(hrs)) if hrs else 70.0}
        print(f"✅ Baseline calculée: {self.baseline}")
        return self.baseline

    def normalize_score(self, raw: float) -> float:
        if not self.baseline: return raw
        mu    = self.baseline["stress_score_mean"]
        sigma = self.baseline["stress_score_std"] + 0.1
        z     = (raw - mu) / sigma
        return float(np.clip(10 / (1 + np.exp(-0.5*z)), 0, 10))


class ALIALogger:
    def __init__(self, log_path: str = LOG_PATH):
        self.log_path      = log_path
        self.session_start = datetime.now().isoformat()

    def log(self, result: Dict[str, Any], extra: Dict = None):
        entry = {"timestamp": datetime.now().isoformat(), "session_start": self.session_start}
        safe  = to_serializable({**result, **(extra or {})})
        for k in ("face_roi","clean_audio","speech_audio"): safe.pop(k, None)
        entry.update(safe)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def load_history(self) -> list:
        if not os.path.exists(self.log_path): return []
        with open(self.log_path, encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
