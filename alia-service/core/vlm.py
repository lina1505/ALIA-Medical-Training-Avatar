"""VLM via Groq API — extrait du notebook Cell 8."""
import re, json, base64, io
from typing import Optional, Dict, Any
import numpy as np
import cv2
from PIL import Image
from groq import Groq
from .config import GROQ_API_KEY

class VLMAnalyzer:
    def __init__(self, **kwargs):
        if not GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY manquante dans .env")
        self.client = Groq(api_key=GROQ_API_KEY)
        self.model  = "meta-llama/llama-4-scout-17b-16e-instruct"
        print(f"✅ VLMAnalyzer → Groq {self.model}")

    def analyze(self, face_image: Optional[np.ndarray],
                transcript: str, vocal_score: float, rppg_score: float) -> Dict[str, Any]:
        image_content = None
        if face_image is not None:
            pil = Image.fromarray(cv2.cvtColor(face_image, cv2.COLOR_BGR2RGB)).resize((224,224))
            buf = io.BytesIO(); pil.save(buf, format="JPEG", quality=85)
            b64 = base64.b64encode(buf.getvalue()).decode()
            image_content = {"type":"image_url","image_url":{"url":f"data:image/jpeg;base64,{b64}"}}

        user_content = [{"type":"text","text":(
            f'Transcription: "{transcript}"\n'
            f'Score vocal: {vocal_score:.2f}/1.0\n'
            f'Score rPPG: {rppg_score:.2f}/1.0\n'
            'Réponds UNIQUEMENT en JSON : {"stress_level":0-10,"indicators":[...],"recommendation":"..."}'
        )}]
        if image_content: user_content.insert(0, image_content)

        try:
            resp = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role":"system","content":"Tu es ALIA. Réponds UNIQUEMENT en JSON valide, sans markdown."},
                    {"role":"user","content":user_content}
                ],
                max_tokens=256, temperature=0.3,
            )
            text = resp.choices[0].message.content
            m = re.search(r"\{.*\}", text, re.DOTALL)
            if m: return json.loads(m.group())
        except Exception as e:
            print(f"⚠️ VLM Groq error: {e}")
        return {"stress_level":5,"indicators":[],"recommendation":""}
