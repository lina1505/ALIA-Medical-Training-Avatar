"""Module Audio : VAD + Débruitage + Whisper — extrait du notebook Cell 5."""
import re, warnings
from collections import Counter
from typing import Optional, Dict, Any
import numpy as np
import torch
import noisereduce as nr
import whisper
from .config import (DEVICE, SAMPLE_RATE, WHISPER_MODEL_SIZE,
                     WHISPER_NO_SPEECH_THR, WHISPER_LOGPROB_THR,
                     WHISPER_COMPRESSION_THR, WHISPER_MIN_DURATION,
                     WHISPER_RMS_MIN, WHISPER_HALLUCINATIONS)

warnings.filterwarnings("ignore")

class VADProcessor:
    def __init__(self):
        from silero_vad import load_silero_vad, get_speech_timestamps, collect_chunks
        self.model    = load_silero_vad()
        self._get_ts  = get_speech_timestamps
        self._collect = collect_chunks
        print("✅ VAD silero chargé")

    def extract_speech_segments(self, audio_np: np.ndarray) -> np.ndarray:
        tensor = torch.FloatTensor(audio_np)
        ts = self._get_ts(tensor, self.model, sampling_rate=SAMPLE_RATE,
                          threshold=0.45, min_speech_duration_ms=200,
                          min_silence_duration_ms=300, return_seconds=False)
        if not ts: return np.array([], dtype=np.float32)
        return self._collect(ts, tensor).numpy()

    def has_speech_rms(self, audio_np: np.ndarray) -> bool:
        return float(np.sqrt(np.mean(audio_np ** 2))) > WHISPER_RMS_MIN


class AudioDenoiser:
    def denoise(self, audio_np: np.ndarray) -> np.ndarray:
        return nr.reduce_noise(y=audio_np.astype(np.float32), sr=SAMPLE_RATE,
                               stationary=True, prop_decrease=0.75)


class WhisperTranscriber:
    def __init__(self, model_size: str = WHISPER_MODEL_SIZE):
        print(f"Chargement Whisper-{model_size}...")
        self.model = whisper.load_model(model_size, device=DEVICE)
        self._initial_prompt = "Transcription en français. Voici une conversation naturelle : "
        print(f"✅ Whisper-{model_size} chargé sur {DEVICE}")

    @staticmethod
    def _preprocess(audio_np: np.ndarray) -> Optional[np.ndarray]:
        audio = audio_np.astype(np.float32)
        if audio.ndim > 1: audio = audio.mean(axis=1)
        if len(audio) / SAMPLE_RATE < WHISPER_MIN_DURATION: return None
        if float(np.sqrt(np.mean(audio**2))) < WHISPER_RMS_MIN: return None
        peak = float(np.abs(audio).max())
        if peak > 0: audio = audio * (0.95 / peak)
        MAX = SAMPLE_RATE * 30
        if len(audio) > MAX: audio = audio[:MAX]
        elif len(audio) < MAX: audio = np.pad(audio, (0, MAX - len(audio)))
        return audio

    @staticmethod
    def _filter_hallucinations(text: str) -> str:
        if not text: return ""
        low = text.lower()
        for h in WHISPER_HALLUCINATIONS:
            if h in low: return ""
        words = text.split()
        if len(words) >= 4:
            mc = Counter(w.lower() for w in words).most_common(1)[0][1]
            if mc / len(words) > 0.4: return ""
        if not re.sub(r"[^\w\s]", "", text).strip(): return ""
        return text

    def transcribe(self, audio_np: np.ndarray) -> Dict[str, Any]:
        empty = {"text": "", "language": None, "segments": [], "skipped": False}
        audio = self._preprocess(audio_np)
        if audio is None: return {**empty, "skipped": True}
        try:
            result = self.model.transcribe(
                audio, language=None, task="transcribe",
                fp16=(DEVICE == "cuda"), beam_size=5, best_of=5,
                temperature=0.0, no_speech_threshold=WHISPER_NO_SPEECH_THR,
                logprob_threshold=WHISPER_LOGPROB_THR,
                compression_ratio_threshold=WHISPER_COMPRESSION_THR,
                condition_on_previous_text=False,
                initial_prompt=self._initial_prompt, word_timestamps=False,
            )
        except Exception as e:
            print(f"⚠️ Whisper erreur: {e}"); return empty

        print(f"🔍 Whisper raw text: '{result.get('text')}'")
        print(f"🔍 Segments count: {len(result.get('segments', []))}")
        for s in result.get("segments", []):
            print(f"   seg: text='{s['text']}' no_speech={s.get('no_speech_prob',0):.3f} logprob={s.get('avg_logprob',0):.3f}")

        # APRÈS — accès dict correct
        valid = [s for s in result.get("segments", [])
                if s.get("no_speech_prob", 0) <= WHISPER_NO_SPEECH_THR
                and s.get("avg_logprob", -99) >= WHISPER_LOGPROB_THR]
        
        print(f"🔍 Segments valides: {len(valid)}")
        
        if not valid: return {**empty, "language": result.get("language")}
        raw = " ".join(s["text"] for s in valid).strip()
        print(f"🔍 Raw text après filtre segments: '{raw}'")
        
        filtered = self._filter_hallucinations(raw)
        print(f"🔍 Après filtre hallucinations: '{filtered}'")
        
        if not filtered: return {**empty, "language": result.get("language")}
        clean = re.sub(r"\s+", " ", re.sub(r"\[.*?\]|\(.*?\)", "", filtered)).strip()
        return {"text": clean, "language": result.get("language"), "segments": valid, "skipped": False}


class AudioPipeline:
    def __init__(self):
        self.vad         = VADProcessor()
        self.denoiser    = AudioDenoiser()
        self.transcriber = WhisperTranscriber(WHISPER_MODEL_SIZE)

    def process(self, audio_np: np.ndarray) -> Dict[str, Any]:
        print(f"🎤 Audio reçu : {len(audio_np)} samples, durée={len(audio_np)/SAMPLE_RATE:.2f}s, RMS={float(np.sqrt(np.mean(audio_np**2))):.5f}")
        
        clean = self.denoiser.denoise(audio_np)
        
        rms_clean = float(np.sqrt(np.mean(clean**2)))
        print(f"🎤 Après débruitage : RMS={rms_clean:.5f}, seuil={WHISPER_RMS_MIN}")
        
        if not self.vad.has_speech_rms(clean):
            print(f"❌ VAD RMS trop faible — audio ignoré")
            return {"clean_audio": clean, "speech_audio": np.array([], dtype=np.float32),
                    "has_speech": False, "transcript": "", "language": None, "whisper_skipped": True}
        
        speech = self.vad.extract_speech_segments(clean)
        print(f"🎤 VAD segments : {len(speech)} samples, durée={len(speech)/SAMPLE_RATE:.2f}s")
        
        has_speech = len(speech) > SAMPLE_RATE * WHISPER_MIN_DURATION
        print(f"🎤 has_speech={has_speech}")
        
        wr = self.transcriber.transcribe(speech if has_speech else clean)
        print(f"🎤 Whisper résultat : text='{wr['text']}', skipped={wr.get('skipped')}, lang={wr.get('language')}")
        
        return {"clean_audio": clean, "speech_audio": speech if has_speech else clean,
                "has_speech": has_speech, "transcript": wr["text"],
                "language": wr["language"], "whisper_skipped": wr.get("skipped", False)}
