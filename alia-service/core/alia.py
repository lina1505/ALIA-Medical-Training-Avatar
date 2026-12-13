"""Orchestrateur ALIA — extrait du notebook Cell 11."""
import time
from typing import Optional, List, Dict, Any
import numpy as np
from .audio      import AudioPipeline
from .video      import VideoPipeline
from .vocal_stress import VocalStressDetector
from .vlm        import VLMAnalyzer
from .fusion     import FusionModel, StressFeatureVector
from .baseline   import BaselineCalibrator, ALIALogger

class ALIA:
    def __init__(self, use_vlm: bool = True, **kwargs):
        print("=== Initialisation ALIA ===")
        self.audio_pipeline = AudioPipeline()
        self.video_pipeline = VideoPipeline()
        self.vocal_stress   = VocalStressDetector()
        self.fusion         = FusionModel()
        from . import loader
        if loader.BEST_FUSION_MODEL is not None:
            self.fusion.xgb_model = loader.BEST_FUSION_MODEL
            self.fusion._is_trained = True
            print("✅ FusionModel XGBoost activé")
        self.baseline       = BaselineCalibrator()
        self.logger         = ALIALogger()
        self.vlm: Optional[VLMAnalyzer] = None
        if use_vlm:
            try:   self.vlm = VLMAnalyzer()
            except Exception as e: print(f"⚠️  VLM non disponible: {e}")
        print("=== ALIA prête ===")

    def analyze_window(self, audio_np: np.ndarray,
                       video_frames: List[np.ndarray],
                       use_vlm_call: bool = True) -> Dict[str, Any]:
        t0 = time.time()

        audio_r  = self.audio_pipeline.process(audio_np)
        vocal_r  = self.vocal_stress.predict_stress(audio_r["speech_audio"])
        video_r  = self.video_pipeline.process_frames(video_frames)
        self.video_pipeline.baseline_hr = self.baseline.baseline.get("hr_mean", 70.0)

        vlm_r = {"stress_level":5,"indicators":[],"recommendation":""}
        if self.vlm and use_vlm_call:
            vlm_r = self.vlm.analyze(
                face_image   = video_r.get("face_roi"),
                transcript   = audio_r["transcript"],
                vocal_score  = vocal_r["vocal_stress_score"],
                rppg_score   = video_r["rppg_stress_score"],
            )

        fv = StressFeatureVector(
            vocal_stress_score   = float(vocal_r["vocal_stress_score"]),
            rppg_stress_score    = float(video_r["rppg_stress_score"]),
            emotion_stress_score = float(video_r.get("emotion_stress_score", 0.5)),
            vlm_stress_level     = float(vlm_r.get("stress_level", 5)) / 10.0,
            pitch_std            = float(vocal_r["prosody"]["pitch_std"]),
            energy_mean          = float(vocal_r["prosody"]["energy_mean"]),
            heart_rate           = float(video_r.get("heart_rate") or 70.0),
            has_speech           = float(audio_r["has_speech"]),
            face_detected        = float(video_r["face_detected"]),
        )

        raw  = self.fusion.predict(fv)
        cal  = self.baseline.normalize_score(raw["alia_stress_score"])
        result = {**raw, "alia_stress_score_calibrated": cal,
                  "transcript": audio_r["transcript"],
                  "heart_rate": video_r.get("heart_rate"),
                  "emotion": video_r.get("emotion","unknown"),
                  "emotion_stress_score": fv.emotion_stress_score,
                  "rppg_stress_score": fv.rppg_stress_score,
                  "face_detected": video_r["face_detected"],
                  "vlm_analysis": vlm_r,
                  "processing_time_s": round(time.time()-t0, 2)}
        self.logger.log(result)
        if result["alert"]:
            print(f"🚨 ALERTE — Score: {cal:.1f}/10 | {result['emotion']} | HR: {result['heart_rate']}")
        return result
