"""VocalStressDetector — extrait du notebook Cell 6."""
from typing import Dict, Any
import numpy as np
import librosa
import opensmile
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from .config import DEVICE, SAMPLE_RATE

class VocalStressDetector:
    def __init__(self):
        self.smile = opensmile.Smile(
            feature_set=opensmile.FeatureSet.ComParE_2016,
            feature_level=opensmile.FeatureLevel.Functionals)
        self.classifier  = Pipeline([("scaler", StandardScaler()),
                                     ("svm", SVC(kernel="rbf", C=10, gamma="scale",
                                                  probability=True, random_state=42))])
        self._is_trained = False
        print("✅ VocalStressDetector initialisé")

    def extract_prosody(self, audio_np: np.ndarray) -> Dict[str, float]:
        if len(audio_np) < 512:
            return {k:0.0 for k in ("pitch_mean","pitch_std","energy_mean","zcr_mean","mfcc_delta_mean")}
        f0, *_ = librosa.pyin(audio_np, fmin=50, fmax=500, sr=SAMPLE_RATE, frame_length=2048)
        f0_c   = f0[~np.isnan(f0)] if f0 is not None else np.array([0.0])
        rms    = librosa.feature.rms(y=audio_np)[0]
        zcr    = librosa.feature.zero_crossing_rate(audio_np)[0]
        mfcc   = librosa.feature.mfcc(y=audio_np, sr=SAMPLE_RATE, n_mfcc=13)
        return {"pitch_mean":float(np.mean(f0_c)), "pitch_std":float(np.std(f0_c)),
                "energy_mean":float(np.mean(rms)), "zcr_mean":float(np.mean(zcr)),
                "mfcc_delta_mean":float(np.mean(np.abs(librosa.feature.delta(mfcc))))}

    def predict_stress(self, audio_np: np.ndarray) -> Dict[str, Any]:
        from . import loader
        model = loader.BEST_VOCAL_MODEL
        if model is not None:
            return {"vocal_stress_score": model.predict_proba(audio_np),
                    "prosody": self.extract_prosody(audio_np),
                    "is_heuristic": False, "model_name": model.name}
        prosody = self.extract_prosody(audio_np)
        prob    = float(np.mean([min(1.0, prosody["pitch_std"]/50.0),
                                  min(1.0, prosody["energy_mean"]*10)]))
        return {"vocal_stress_score": prob, "prosody": prosody,
                "is_heuristic": True, "model_name": "heuristic"}
