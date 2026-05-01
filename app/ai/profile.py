from __future__ import annotations
import json
from pathlib import Path
from typing import Any


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
PROFILES_PATH = DATA_DIR / "generated_profiles.json"
EXPERT_PROFILES_PATH = DATA_DIR / "generated_expert_profiles.json"


SPECIALTY_ALIASES = {
    "cardiologie": "Médecine générale",
    "dentaire": "Médecine générale",
    "dermatologie": "Médecine générale",
    "gastro-entérologie": "Médecine générale",
    "gastro enterologie": "Médecine générale",
    "gastro-enterologie": "Médecine générale",
    "gastro entérologie": "Médecine générale",
    "gynécologie": "Gynécologie",
    "gynecologie": "Gynécologie",
    "gériatrie": "Médecine générale",
    "geriatrie": "Médecine générale",
    "médecine générale": "Médecine générale",
    "medecine generale": "Médecine générale",
    "nutritionniste": "Médecine générale",
    "pédiatrie": "Pédiatrie",
    "pediatrie": "Pédiatrie",
    "respiratoire / orl": "ORL",
    "respiratoire orl": "ORL",
    "orl": "ORL",
}

DEFAULT_SPECIALTY = "Médecine générale"
DEFAULT_LEVEL = "debutant"


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)

        return data if isinstance(data, dict) else {}

    except Exception as exc:
        print(f"[profile] ⚠️ Could not load {path}: {exc}")
        return {}


def _load_profiles() -> dict[str, Any]:
    profiles: dict[str, Any] = {}

    profiles.update(_load_json(PROFILES_PATH))

    # Optionnel : si tu génères l'expert dans un fichier séparé, il est fusionné.
    profiles.update(_load_json(EXPERT_PROFILES_PATH))

    print(f"[profile] loaded {len(profiles)} generated profiles")
    return profiles


GENERATED_PROFILES = _load_profiles()


def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def normalize_specialty(value: str | None) -> str:
    raw = _safe_str(value)

    if not raw:
        return DEFAULT_SPECIALTY

    return SPECIALTY_ALIASES.get(raw.lower(), raw)


def normalize_level(value: str | None) -> str:
    raw = _safe_str(value).lower()

    if raw in {"debutant", "débutant", "beginner"}:
        return "debutant"

    if raw in {"junior"}:
        return "junior"

    if raw in {"confirme", "confirmé", "confirmed"}:
        return "confirme"

    if raw in {"expert"}:
        return "expert"

    return DEFAULT_LEVEL


def _first_specialty(specialties: list | None) -> str:
    if specialties and isinstance(specialties, list):
        for sp in specialties:
            if _safe_str(sp):
                return normalize_specialty(_safe_str(sp))

    return DEFAULT_SPECIALTY


def _candidate_keys(
    mode: str,
    level: str,
    specialty: str,
    product_id: str,
) -> list[str]:
    mode = _safe_str(mode).lower() or "simulation"
    level = normalize_level(level)
    specialty = normalize_specialty(specialty)
    product_id = _safe_str(product_id)

    if mode == "simulation":
        return [
            f"simulation|{level}|{specialty}|",
            f"simulation|{level}|{DEFAULT_SPECIALTY}|",
        ]

    if mode == "expert":
        return [
            f"expert|expert|{specialty}|{product_id}",
            f"expert|{specialty}|{product_id}",
            f"expert|expert|{DEFAULT_SPECIALTY}|{product_id}",
            f"expert|{DEFAULT_SPECIALTY}|{product_id}",
        ]

    return []


def _normalize_generated_profile(profile: Any) -> dict:
    """
    Normalise les sorties generated_profiles.json.

    Le fichier offline peut contenir :
    - dict : profil directement exploitable
    - list : brief expert ou génération structurée en plusieurs blocs
    - ""   : profil absent
    """

    if isinstance(profile, dict):
        return profile

    if isinstance(profile, list):
        if not profile:
            return {}

        return {
            "raw_profile": profile,
            "raw_profile_type": "list",
        }

    if isinstance(profile, str):
        if not profile.strip():
            return {}

        return {
            "raw_profile": profile.strip(),
            "raw_profile_type": "text",
        }

    return {}


def get_profile(
    mode: str,
    level: str,
    specialties: list | None = None,
    product_id: str | None = None,
) -> dict:
    specialty = _first_specialty(specialties)
    product_id = _safe_str(product_id)

    for key in _candidate_keys(mode, level, specialty, product_id):
        raw_profile = GENERATED_PROFILES.get(key)
        profile = _normalize_generated_profile(raw_profile)

        if profile:
            print(f"[profile] HIT — {key}")
            return profile

    print(
        "[profile] MISS — "
        f"mode={mode} level={level} specialty={specialty} product_id={product_id}"
    )
    return {}


def get_or_generate_profile(
    mode: str,
    level: str,
    specialties: list,
    product_id: str,
    cache: dict | None = None,
) -> dict:
    """
    Drop-in replacement de l'ancien get_or_generate_profile Kaggle.

    Avant : chargeait le modèle fine-tuned et générait à la volée.
    Maintenant : lit le profil déjà généré offline dans generated_profiles.json.
    Aucun GPU, aucun modèle local, aucun appel LLM.
    """

    specialty = _first_specialty(specialties)
    mode_norm = _safe_str(mode).lower() or "simulation"
    level_norm = "expert" if mode_norm == "expert" else normalize_level(level)
    product_norm = _safe_str(product_id)

    cache_key = f"{mode_norm}|{level_norm}|{specialty}|{product_norm}"

    if cache is not None and cache_key in cache:
        print(f"[profile cache] HIT — {cache_key}")
        return cache[cache_key]

    profile = get_profile(
        mode=mode_norm,
        level=level_norm,
        specialties=[specialty],
        product_id=product_norm,
    )

    if cache is not None:
        cache[cache_key] = profile

    return profile