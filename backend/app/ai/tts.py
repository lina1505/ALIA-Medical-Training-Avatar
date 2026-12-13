# app/ai/tts.py
import io
import base64
import asyncio
import nest_asyncio          # ← FIX asyncio dans FastAPI
import edge_tts
import soundfile as sf
import numpy as np

nest_asyncio.apply()         # ← permet loop.run_until_complete() dans FastAPI


class ALIASpeaker:
    VOICES = {
        "fr": "fr-FR-DeniseNeural",
        "en": "en-US-JennyNeural",
        "ar": "ar-SA-ZariyahNeural",
    }

    def __init__(self):
        self.samplerate = 24000

    @staticmethod
    def _to_wav_bytes(audio_input) -> bytes:
        """
        Convertit n'importe quel format audio → WAV bytes.
        Accepte : str (chemin fichier), bytes, BytesIO
        Sans pydub, sans ffmpeg — via soundfile uniquement.
        """
        if isinstance(audio_input, str):
            data, samplerate = sf.read(audio_input, dtype="float32")
        elif isinstance(audio_input, bytes):
            data, samplerate = sf.read(io.BytesIO(audio_input), dtype="float32")
        elif isinstance(audio_input, io.BytesIO):
            audio_input.seek(0)
            data, samplerate = sf.read(audio_input, dtype="float32")
        else:
            raise ValueError(f"Type audio non supporté : {type(audio_input)}")

        buf_out = io.BytesIO()
        sf.write(buf_out, data, samplerate, format="WAV", subtype="PCM_16")
        buf_out.seek(0)
        return buf_out.read()

    async def _generate_audio_bytes(self, text: str, language: str) -> bytes:
        """Génère l'audio via edge-tts et retourne des bytes MP3."""
        voice = self.VOICES.get(language, self.VOICES["fr"])
        communicate = edge_tts.Communicate(text, voice)
        buf = io.BytesIO()
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                buf.write(chunk["data"])
        buf.seek(0)
        return buf.read()

    def speak_to_base64(self, text: str, language: str = "fr", speaker_wav=None) -> str:
        """Génère la voix d'ALIA → retourne base64 WAV."""
        loop = asyncio.get_event_loop()
        mp3_bytes = loop.run_until_complete(self._generate_audio_bytes(text, language))
        wav_bytes = self._to_wav_bytes(mp3_bytes)
        return base64.b64encode(wav_bytes).decode("utf-8")

    def speak_to_file(self, text: str, output_path: str, language: str = "fr"):
        """Sauvegarde la voix en fichier WAV."""
        loop = asyncio.get_event_loop()
        mp3_bytes = loop.run_until_complete(self._generate_audio_bytes(text, language))
        wav_bytes = self._to_wav_bytes(mp3_bytes)
        with open(output_path, "wb") as f:
            f.write(wav_bytes)

    @staticmethod
    def audio_to_base64(audio_input) -> str:
        """Convertit n'importe quel audio uploadé → base64 WAV."""
        wav_bytes = ALIASpeaker._to_wav_bytes(audio_input)
        return base64.b64encode(wav_bytes).decode("utf-8")