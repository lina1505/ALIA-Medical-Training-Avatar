import sys, joblib
import torch
import pathlib
from pathlib import Path
from core.config import MODELS_DIR
from core import models_def
from core.models_def import (
    BaseVocalStressModel, OpenSmileEGeMAPSModel,
    SpeechBrainECAPAModel, LibrosaBaselineModel,
    BaseFacialStressModel, MediaPipeFaceMeshModel,
    DeepFaceStressModel, PyFeatFACSModel,
)

BEST_VOCAL_MODEL  = None
BEST_FACIAL_MODEL = None
BEST_FUSION_MODEL = None


def _patch_speechbrain_modules():
    import types

    # ── run_opts ──────────────────────────────────────────────────
    if "speechbrain.utils.run_opts" not in sys.modules:
        try:
            import speechbrain.utils as sb_utils

            class RunOptions:
                def __init__(self, *args, **kwargs):
                    for k, v in kwargs.items():
                        setattr(self, k, v)
                def __repr__(self):
                    return f"RunOptions({self.__dict__})"

            fake_run_opts = types.ModuleType("speechbrain.utils.run_opts")
            fake_run_opts.RunOptions = RunOptions
            fake_run_opts.parse_arguments = lambda *a, **kw: ({}, {})
            sys.modules["speechbrain.utils.run_opts"] = fake_run_opts
            print("✅ Patch speechbrain.utils.run_opts appliqué")
        except Exception as e:
            print(f"⚠  Patch speechbrain.utils.run_opts échoué : {e}")

    # ── autocast (TorchAutocast manquant dans 1.0.0) ──────────────
    try:
        import speechbrain.utils.autocast as sb_autocast
        if not hasattr(sb_autocast, "TorchAutocast"):
            class TorchAutocast:
                def __init__(self, *args, **kwargs): pass
                def __enter__(self): return self
                def __exit__(self, *args): pass

            sb_autocast.TorchAutocast = TorchAutocast
            sys.modules["speechbrain.utils.autocast"] = sb_autocast
            print("✅ Patch TorchAutocast appliqué")
    except Exception as e:
        print(f"⚠  Patch TorchAutocast échoué : {e}")

    # ── data_utils ────────────────────────────────────────────────
    if "speechbrain.utils.data_utils" not in sys.modules:
        try:
            fake_data_utils = types.ModuleType("speechbrain.utils.data_utils")
            sys.modules["speechbrain.utils.data_utils"] = fake_data_utils
            print("✅ Patch speechbrain.utils.data_utils appliqué")
        except Exception as e:
            print(f"⚠  Patch speechbrain.utils.data_utils échoué : {e}")


def _patch_main():
    main = sys.modules["__main__"]
    for cls in [
        BaseVocalStressModel, OpenSmileEGeMAPSModel,
        SpeechBrainECAPAModel, LibrosaBaselineModel,
        BaseFacialStressModel, MediaPipeFaceMeshModel,
        DeepFaceStressModel, PyFeatFACSModel,
    ]:
        setattr(main, cls.__name__, cls)


def _patch_torch_and_pathlib():
    _original_torch_load = torch.load
    def _cpu_torch_load(*args, **kwargs):
        kwargs.setdefault("map_location", "cpu")
        kwargs.setdefault("weights_only", False)
        return _original_torch_load(*args, **kwargs)
    torch.load = _cpu_torch_load
    pathlib.PosixPath = pathlib.WindowsPath


def load_models():
    global BEST_VOCAL_MODEL, BEST_FACIAL_MODEL, BEST_FUSION_MODEL

    _patch_speechbrain_modules()
    _patch_main()
    _patch_torch_and_pathlib()

    # ── Vocal ─────────────────────────────────────────────────────
    vocal_path = Path(MODELS_DIR) / "best_vocal_model.pkl"
    if vocal_path.exists():
        try:
            BEST_VOCAL_MODEL = joblib.load(str(vocal_path))
            print(f"✅ Vocal model chargé — {BEST_VOCAL_MODEL.name}")
        except Exception as e:
            print(f"⚠  Vocal model échec chargement : {e}")
            BEST_VOCAL_MODEL = None
    else:
        print(f"⚠  Vocal model introuvable : {vocal_path}")

    # ── Facial ────────────────────────────────────────────────────
    facial_path = Path(MODELS_DIR) / "best_facial_model.pkl"
    if facial_path.exists():
        try:
            BEST_FACIAL_MODEL = joblib.load(str(facial_path))
            print(f"✅ Facial model chargé — {BEST_FACIAL_MODEL.name}")
        except Exception as e:
            print(f"⚠  Facial model échec chargement : {e}")
            BEST_FACIAL_MODEL = None
    else:
        print(f"⚠  Facial model introuvable : {facial_path}")

    # ── SpeechBrain encoder ───────────────────────────────────────
    from speechbrain.inference.classifiers import EncoderClassifier
    if BEST_VOCAL_MODEL is not None and hasattr(BEST_VOCAL_MODEL, "encoder"):
        try:
            BEST_VOCAL_MODEL.encoder = EncoderClassifier.from_hparams(
                source="speechbrain/spkrec-ecapa-voxceleb",
                savedir="models/ecapa_model",
                run_opts={"device": "cpu"}
            )
            print("✅ Encodeur SpeechBrain recréé")
        except Exception as e:
            print(f"⚠  SpeechBrain encodeur non chargé : {e}")

    # ── Fusion XGBoost ────────────────────────────────────────────
    fusion_path = Path(MODELS_DIR) / "fusion_model.pkl"
    if fusion_path.exists():
        try:
            BEST_FUSION_MODEL = joblib.load(str(fusion_path))
            print("✅ Fusion XGBoost chargé")
        except Exception as e:
            print(f"⚠  Fusion model échec chargement : {e}")
            BEST_FUSION_MODEL = None
    else:
        print("⚠  Fusion model introuvable → weighted_heuristic actif")