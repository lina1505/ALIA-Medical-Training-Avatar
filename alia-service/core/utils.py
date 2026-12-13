import os, json, tempfile, subprocess
import numpy as np
import soundfile as sf
import torch
import imageio_ffmpeg
from typing import Any
from .config import SAMPLE_RATE

class NumpyEncoder(json.JSONEncoder):
    def default(self, obj):
        if isinstance(obj, (np.integer,)):   return int(obj)
        if isinstance(obj, (np.floating,)):  return float(obj)
        if isinstance(obj, np.ndarray):      return obj.tolist()
        if isinstance(obj, torch.Tensor):    return obj.cpu().numpy().tolist()
        return super().default(obj)

def to_serializable(d: Any) -> Any:
    return json.loads(json.dumps(d, cls=NumpyEncoder))

def decode_audio_bytes(audio_bytes: bytes) -> np.ndarray:
    """Décode webm/opus/ogg/mp4 → float32 16kHz via ffmpeg."""
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    fd_in, in_path = tempfile.mkstemp(suffix=".webm")
    out_path = in_path + ".wav"
    try:
        with os.fdopen(fd_in, "wb") as f:
            f.write(audio_bytes)
        result = subprocess.run(
            [ffmpeg_exe, "-y", "-i", in_path,
             "-ar", str(SAMPLE_RATE), "-ac", "1", "-f", "wav", out_path],
            capture_output=True, timeout=15,
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.decode(errors="replace"))
        audio_np, _ = sf.read(out_path, dtype="float32")
        if audio_np.ndim > 1:
            audio_np = audio_np.mean(axis=1)
        return audio_np
    finally:
        for p in (in_path, out_path):
            try: os.remove(p)
            except OSError: pass