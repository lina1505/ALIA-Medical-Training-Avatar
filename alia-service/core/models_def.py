"""
Définitions des classes modèles — nécessaires pour joblib.load().
Copie exacte depuis le notebook (Cell 2a).
"""
from abc import ABC, abstractmethod
import numpy as np
import librosa
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
import xgboost as xgb
from .config import SAMPLE_RATE

class BaseVocalStressModel(ABC):
    name: str = "Base"
    @abstractmethod
    def extract_features(self, audio: np.ndarray) -> np.ndarray: ...
    @abstractmethod
    def fit(self, X: np.ndarray, y: np.ndarray) -> None: ...
    @abstractmethod
    def predict_proba(self, audio: np.ndarray) -> float: ...
    def predict(self, audio, threshold=0.5):
        return int(self.predict_proba(audio) >= threshold)

class OpenSmileEGeMAPSModel(BaseVocalStressModel):
    name = "openSMILE eGeMAPSv02 + SVM"
    def extract_features(self, audio): ...
    def fit(self, X, y): ...
    def predict_proba(self, audio):
        feats = self.extract_features(audio).reshape(1, -1)
        return float(self.classifier.predict_proba(feats)[0][1])

class SpeechBrainECAPAModel(BaseVocalStressModel):
    name = "SpeechBrain ECAPA-TDNN"
    def extract_features(self, audio: np.ndarray) -> np.ndarray:
        if not hasattr(self, "encoder") or self.encoder is None:
            return np.zeros(192, dtype=np.float32)
        try:
            import torch
            tensor = torch.FloatTensor(audio).unsqueeze(0)
            emb = self.encoder.encode_batch(tensor)
            return emb.squeeze().cpu().numpy().astype(np.float32)
        except:
            return np.zeros(192, dtype=np.float32)
    def fit(self, X, y):
        self.classifier.fit(X, y); self._trained = True
    def predict_proba(self, audio: np.ndarray) -> float:
        if not self._trained: return 0.5
        return float(self.classifier.predict_proba(self.extract_features(audio).reshape(1,-1))[0][1])

class LibrosaBaselineModel(BaseVocalStressModel):
    name = "librosa + MFCC/ZCR/Spectral + XGBoost"
    def extract_features(self, audio: np.ndarray) -> np.ndarray:
        try:
            mfcc   = librosa.feature.mfcc(y=audio, sr=SAMPLE_RATE, n_mfcc=40)
            chroma = librosa.feature.chroma_stft(y=audio, sr=SAMPLE_RATE)
            zcr    = librosa.feature.zero_crossing_rate(audio)
            rms    = librosa.feature.rms(y=audio)
            feats  = np.concatenate([
                np.mean(mfcc,1), np.std(mfcc,1),
                np.mean(chroma,1), np.std(chroma,1),
                [np.mean(zcr), np.std(zcr), np.mean(rms), np.std(rms)],
            ]).astype(np.float32)
            return np.nan_to_num(feats)
        except:
            return np.zeros(193, dtype=np.float32)
    def fit(self, X, y):
        self.classifier.fit(X, y); self._trained = True
    def predict_proba(self, audio: np.ndarray) -> float:
        if not self._trained: return 0.5
        return float(self.classifier.predict_proba(self.extract_features(audio).reshape(1,-1))[0][1])

class BaseFacialStressModel(ABC):
    name: str = "Base"
    @abstractmethod
    def extract_features(self, frame: np.ndarray) -> np.ndarray: ...
    @abstractmethod
    def fit(self, X: np.ndarray, y: np.ndarray) -> None: ...
    @abstractmethod
    def predict_proba(self, frame: np.ndarray) -> float: ...
    def predict(self, frame, threshold=0.5):
        return int(self.predict_proba(frame) >= threshold)

class MediaPipeFaceMeshModel(BaseFacialStressModel):
    name = "MediaPipe FaceMesh + ratios géométriques + SVM"
    def __getstate__(self):
        state = self.__dict__.copy(); state.pop("face_landmarker", None); return state
    def __setstate__(self, state):
        self.__dict__.update(state); self._init_landmarker()
    def _init_landmarker(self):
        try:
            import mediapipe as mp
            options = mp.tasks.vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path="models/face_landmarker.task"),
                running_mode=mp.tasks.vision.RunningMode.IMAGE,
                num_faces=1, min_face_detection_confidence=0.5,
            )
            self.face_landmarker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        except Exception as e:
            print(f"⚠ FaceLandmarker non recréé : {e}"); self.face_landmarker = None
    def extract_features(self, frame):
        return np.zeros(getattr(self, "FEAT_DIM_VAL", 20), dtype=np.float32)
    def fit(self, X, y):
        self.classifier.fit(X, y); self._trained = True
    def predict_proba(self, frame):
        if not self._trained: return 0.5
        return float(self.classifier.predict_proba(self.extract_features(frame).reshape(1,-1))[0][1])

class DeepFaceStressModel(BaseFacialStressModel):
    name = "DeepFace (AffectNet/FER2013) → score stress"
    def extract_features(self, frame):
        try:
            from deepface import DeepFace
            r = DeepFace.analyze(frame, actions=["emotion"], enforce_detection=False,
                                  detector_backend="opencv", silent=True)
            emo = r[0]["emotion"] if isinstance(r, list) else r["emotion"]
            return np.array([emo.get(k,0)/100 for k in
                             ["angry","disgust","fear","happy","sad","surprise","neutral"]], dtype=np.float32)
        except: return np.zeros(7, dtype=np.float32)
    def fit(self, X, y):
        self.classifier.fit(X, y); self._trained = True
    def predict_proba(self, frame):
        if not self._trained: return 0.5
        return float(self.classifier.predict_proba(self.extract_features(frame).reshape(1,-1))[0][1])

class PyFeatFACSModel(BaseFacialStressModel):
    name = "py-feat FACS (Action Units) → score stress"
    def extract_features(self, frame): return np.zeros(getattr(self,"_feat_dim_val",20), dtype=np.float32)
    def fit(self, X, y): self.classifier.fit(X, y); self._trained = True
    def predict_proba(self, frame):
        if not self._trained: return 0.5
        return float(self.classifier.predict_proba(self.extract_features(frame).reshape(1,-1))[0][1])
