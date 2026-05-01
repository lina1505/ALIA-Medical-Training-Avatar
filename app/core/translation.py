import json
from pathlib import Path

from app.ai.state import ALIAState
from app.ai.llm import get_llm


SUPPORTED_LANGUAGES = {
    "fr": "French",
    "en": "English",
    "ar": "Arabic",
}

MODE_MAP = {
    "simulation": "simulation",
    "محاكاة": "simulation",
    "simul": "simulation",
    "expert": "expert",
    "خبير": "expert",
}

INTERLO_MAP = {
    "medecin": "medecin",
    "médecin": "medecin",
    "doctor": "medecin",
    "طبيب": "medecin",
    "pharmacien": "pharmacien",
    "pharmacist": "pharmacien",
    "صيدلاني": "pharmacien",
}

DIFFICULTY_MAP = {
    "debutant": "debutant",
    "débutant": "debutant",
    "مبتدئ": "debutant",
    "beginner": "debutant",
    "junior": "junior",
    "جونيور": "junior",
    "confirme": "confirme",
    "confirmé": "confirme",
    "متمكن": "confirme",
    "confirmed": "confirme",
    "expert": "expert",
    "خبير": "expert",
}


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
UI_LABELS_PATH = DATA_DIR / "ui_labels"


def load_ui_labels() -> dict:
    if not UI_LABELS_PATH.exists():
        return {}

    with open(UI_LABELS_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


UI_LABELS = load_ui_labels()


def get_ui_labels(language: str = "fr") -> dict:
    return UI_LABELS.get(language, UI_LABELS.get("fr", {}))


def normalize_language(language: str) -> str:
    language = str(language or "fr").strip().lower()
    return language if language in SUPPORTED_LANGUAGES else "fr"


def normalize_mode(mode: str) -> str:
    return MODE_MAP.get(str(mode or "").strip().lower(), "simulation")


def normalize_interlocuteur(value: str) -> str:
    return INTERLO_MAP.get(str(value or "").strip().lower(), "medecin")


def normalize_difficulty(value: str) -> str:
    return DIFFICULTY_MAP.get(str(value or "").strip().lower(), "debutant")


def translate_text(text: str, source_lang: str, target_lang: str) -> str:
    text = str(text or "")

    source_lang = normalize_language(source_lang)
    target_lang = normalize_language(target_lang)

    if source_lang == target_lang or not text.strip():
        return text

    src_name = SUPPORTED_LANGUAGES.get(source_lang, source_lang)
    tgt_name = SUPPORTED_LANGUAGES.get(target_lang, target_lang)

    llm = get_llm(temperature=0.0)

    prompt = f"""
You are a professional translator.
Translate from {src_name} to {tgt_name}.
Return ONLY the translated text, no explanation.

Text:
{text}
""".strip()

    return llm.invoke(prompt).content.strip()


def node_translate_input(state: ALIAState) -> ALIAState:
    user_lang = normalize_language(state["session"].get("language", "fr"))
    raw = state["dialogue"].get("current_input", "")

    if user_lang != "fr" and str(raw).strip():
        state["dialogue"]["original_input"] = raw
        state["dialogue"]["current_input"] = translate_text(raw, user_lang, "fr")

    return state


def node_translate_output(state: ALIAState) -> ALIAState:
    user_lang = normalize_language(state["session"].get("language", "fr"))
    response_fr = state["dialogue"].get("current_response", "")

    if user_lang != "fr" and str(response_fr).strip():
        state["dialogue"]["response_fr"] = response_fr
        state["dialogue"]["current_response"] = translate_text(response_fr, "fr", user_lang)

    return state