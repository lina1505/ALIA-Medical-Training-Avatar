"""FusionModel XGBoost + StressFeatureVector — extrait du notebook Cell 9."""
from dataclasses import dataclass
from typing import Dict, Any
import numpy as np
import xgboost as xgb

@dataclass
class StressFeatureVector:
    vocal_stress_score:   float = 0.0
    rppg_stress_score:    float = 0.0
    emotion_stress_score: float = 0.0
    vlm_stress_level:     float = 0.0
    pitch_std:            float = 0.0
    energy_mean:          float = 0.0
    heart_rate:           float = 70.0
    has_speech:           float = 0.0
    face_detected:        float = 0.0

    def to_array(self) -> np.ndarray:
        return np.array([
            self.vocal_stress_score, self.rppg_stress_score,
            self.emotion_stress_score, self.vlm_stress_level,
            self.pitch_std, self.energy_mean,
            self.heart_rate / 200.0, self.has_speech, self.face_detected,
        ], dtype=np.float32)


class FusionModel:
    WEIGHTS = {"vocal":0.25, "rppg":0.25, "emotion":0.20, "vlm":0.30}

    def __init__(self):
        self.xgb_model   = xgb.XGBClassifier(n_estimators=100, max_depth=4,
                           learning_rate=0.05, eval_metric="logloss", random_state=42)
        self._is_trained = False
        print("✅ FusionModel initialisé")

    def predict(self, fv: StressFeatureVector) -> Dict[str, Any]:
        if self._is_trained:
            prob = float(self.xgb_model.predict_proba(fv.to_array().reshape(1,-1))[0][1])
        else:
            prob = (self.WEIGHTS["vocal"]   * fv.vocal_stress_score +
                    self.WEIGHTS["rppg"]    * fv.rppg_stress_score  +
                    self.WEIGHTS["emotion"] * fv.emotion_stress_score +
                    self.WEIGHTS["vlm"]     * fv.vlm_stress_level)
        score = round(float(prob) * 10, 1)
        level = "Faible" if score < 3.5 else ("Modéré" if score < 6.5 else "Élevé")
        return {"alia_stress_score": score, "stress_probability": float(prob),
                "stress_level": level, "alert": score >= 7.0,
                "method": "xgboost" if self._is_trained else "weighted_heuristic"}
