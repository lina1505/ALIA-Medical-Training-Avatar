"""Module Vidéo : rPPG + DeepFace — extrait du notebook Cell 7."""
import numpy as np
import cv2
from collections import deque
from typing import Optional, Dict, Any, List
from .config import FRAME_RATE

BEST_FACIAL_MODEL = None  # chargé dans loader.py

class VideoNormalizer:
    def __init__(self):
        self.face_cascade = cv2.CascadeClassifier(
            cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        self.clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))

    def normalize_frame(self, frame):
        lab = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
        l, a, b = cv2.split(lab)
        return cv2.cvtColor(cv2.merge([self.clahe.apply(l), a, b]), cv2.COLOR_LAB2BGR)

    def extract_face_roi(self, frame) -> Optional[np.ndarray]:
        gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        faces = self.face_cascade.detectMultiScale(gray, 1.1, 5, minSize=(80,80))
        if len(faces) == 0: return None
        x, y, w, h = max(faces, key=lambda f: f[2]*f[3])
        m = int(0.1*w)
        return frame[max(0,y-m):min(frame.shape[0],y+h+m),
                     max(0,x-m):min(frame.shape[1],x+w+m)]


class RPPGEstimator:
    def __init__(self, window_size=150):
        self.window_size = window_size
        self.rgb_buffer: deque = deque(maxlen=window_size)

    def add_frame(self, face_roi):
        if face_roi is None or face_roi.size == 0: return
        self.rgb_buffer.append(face_roi.mean(axis=(0,1))[::-1])

    def estimate_hr(self) -> Optional[float]:
        if len(self.rgb_buffer) < self.window_size // 2: return None
        sig = np.array(self.rgb_buffer)
        Xs = 3*sig[:,0] - 2*sig[:,1]
        Ys = 1.5*sig[:,0] + sig[:,1] - 1.5*sig[:,2]
        rppg = Xs - (np.std(Xs)/(np.std(Ys)+1e-8))*Ys
        freqs = np.fft.rfftfreq(len(rppg), d=1.0/FRAME_RATE)
        fft_m = np.abs(np.fft.rfft(rppg - rppg.mean()))
        valid = (freqs >= 0.75) & (freqs <= 3.5)
        if not valid.any(): return None
        return float(freqs[valid][np.argmax(fft_m[valid])] * 60)

    def compute_stress_indicator(self, hr, baseline=70.0) -> float:
        if hr is None: return 0.5
        return float(min(1.0, abs(hr - baseline) / 40.0))


class FaceEmotionAnalyzer:
    STRESS_WEIGHTS = {"fear":1.0,"angry":0.8,"disgust":0.6,"sad":0.5,
                      "surprise":0.3,"neutral":0.1,"happy":0.0}

    def analyze(self, face_roi) -> Dict[str, Any]:
        from . import loader
        model = loader.BEST_FACIAL_MODEL
        if model is not None and face_roi is not None and face_roi.size > 0:
            return {"emotion":"benchmark", "emotion_stress_score": model.predict_proba(face_roi),
                    "emotions":{}, "model_name": model.name}
        if face_roi is None or face_roi.size == 0:
            return {"emotion":"unknown", "emotion_stress_score":0.5, "emotions":{}}
        try:
            from deepface import DeepFace
            r = DeepFace.analyze(face_roi, actions=["emotion"],
                                  enforce_detection=False, detector_backend="opencv")
            emo = r[0]["emotion"]; total = sum(emo.values())+1e-8
            score = sum(self.STRESS_WEIGHTS.get(k,0.1)*v/total for k,v in emo.items())
            return {"emotion": r[0]["dominant_emotion"], "emotion_stress_score": float(score),
                    "emotions": {k:float(v) for k,v in emo.items()}}
        except Exception as e:
            return {"emotion":"unknown","emotion_stress_score":0.5,"emotions":{},"error":str(e)}


class VideoPipeline:
    def __init__(self):
        self.normalizer       = VideoNormalizer()
        self.rppg             = RPPGEstimator()
        self.emotion_analyzer = FaceEmotionAnalyzer()
        self.baseline_hr      = 70.0

    def process_frames(self, frames: List[np.ndarray]) -> Dict[str, Any]:
        face_roi = None
        for frame in frames:
            norm = self.normalizer.normalize_frame(frame)
            roi  = self.normalizer.extract_face_roi(norm)
            if roi is not None:
                face_roi = roi
                self.rppg.add_frame(roi)
        hr    = self.rppg.estimate_hr()
        rppg_ = self.rppg.compute_stress_indicator(hr, self.baseline_hr)
        emo   = self.emotion_analyzer.analyze(face_roi)
        return {"heart_rate": hr, "rppg_stress_score": rppg_,
                "face_detected": face_roi is not None, "face_roi": face_roi, **emo}
