from __future__ import annotations

import json
import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

logger = logging.getLogger("alia.rag")

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

RAG_CHUNKS_PATH = DATA_DIR / "rag_chunks_with_embedding_text.jsonl"
RAG_METADATA_PATH = DATA_DIR / "rag_metadata.json"
EMBEDDINGS_PATH = DATA_DIR / "rag_embeddings.npy"

EMBEDDING_MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"


# ------------------------------------------------------------
# File loading helpers
# ------------------------------------------------------------
def _assert_exists(path: Path, label: str) -> None:
    if not path.exists():
        raise FileNotFoundError(f"Fichier {label} introuvable: {path}")


def _load_json_or_jsonl(path: Path) -> Any:
    """Charge JSON classique ou JSONL, même si le fichier n'a pas d'extension."""
    _assert_exists(path, path.name)
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []

    # JSON classique: liste
    if text[0] == "[":
        return json.loads(text)

    # JSON classique: objet, ou JSONL commençant par un objet
    if text[0] == "{":
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

    # JSONL: une ligne = un objet JSON
    rows = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSONL invalide dans {path}, ligne {line_no}: {exc}") from exc
    return rows


def _ensure_list_of_dicts(value: Any, label: str) -> list[dict]:
    """Normalise un JSON chargé en list[dict]."""
    if isinstance(value, list):
        return [x for x in value if isinstance(x, dict)]

    if isinstance(value, dict):
        for key in ["data", "chunks", "metadata", "items", "rows"]:
            if isinstance(value.get(key), list):
                return [x for x in value[key] if isinstance(x, dict)]

        vals = list(value.values())
        if vals and all(isinstance(v, dict) for v in vals):
            return vals

    raise ValueError(f"{label} doit être une liste de dictionnaires ou un dict contenant une liste.")


rag_chunks = _ensure_list_of_dicts(_load_json_or_jsonl(RAG_CHUNKS_PATH), "rag_chunks")
rag_metadata = _ensure_list_of_dicts(_load_json_or_jsonl(RAG_METADATA_PATH), "rag_metadata")

_assert_exists(EMBEDDINGS_PATH, "rag_embeddings.npy")

# Modèle d'embedding chargé une seule fois au démarrage de l'API.
# Sur Render gratuit, cela peut prendre quelques secondes au cold start.
embed_model = SentenceTransformer(EMBEDDING_MODEL_NAME)

# ============================================================
# FONCTION : get_selected_product()
# ============================================================
# Permet au délégué de choisir son produit AVANT le début
# d'une session simulation.
#
# SOURCES :
#   - rag_metadata : liste tous les produits disponibles
#   - get_product_context() : charge les chunks RAG du produit choisi
#
# RETOUR : dict {product_id, product_name, product_chunks}
#   → injecté dans ALIAState pour Agent 0, Agent 2a, Agent 2b
#
# UTILISÉ PAR :
#   - orchestrator_node (Agent 0)   → product_id + rag_product_chunks
#   - agent2a_compliance_guard      → rag_product_chunks (vérif claims)
#   - agent2b_evaluator_node        → rag_product_chunks (scoring)
#   - scenario_generator_node       → product_id (contexte scénario)
# ============================================================

def _build_product_catalog() -> dict:
    """
    Construit le catalogue produits depuis rag_metadata.
    Retourne un dict {product_id: product_name} dédupliqué et trié.
    Exclut les entrées sans product_id ou liées à des chunks non-produit
    (forbidden_terms, session_process, difficulty_level…).
    """
    NON_PRODUCT_CHUNK_TYPES = {
        "forbidden_term", "ambiguous_term", "competitor_blacklist",
        "safe_fallback", "session_process", "difficulty_level",
        "visit_process", "lexicon",
    }
    catalog = {}
    for meta in rag_metadata:  # rag_metadata chargé dans la cellule RAG
        pid   = (meta.get("product_id") or "").strip()
        pname = (meta.get("product_name") or "").strip()
        ctype = (meta.get("chunk_type") or meta.get("entry_type") or "").strip()
        if not pid or not pname:
            continue
        if ctype in NON_PRODUCT_CHUNK_TYPES:
            continue
        if pid not in catalog:
            catalog[pid] = pname
    return dict(sorted(catalog.items(), key=lambda x: x[1].lower()))



def get_selected_product(
    product_id_override: str | None = None,
    verbose: bool = False,
) -> dict:
    """
    Version API / FastAPI : sélection NON interactive.

    Dans le notebook, cette fonction pouvait demander input().
    En déploiement, le frontend ou Swagger envoie directement product_id.

    Retourne:
        {
            "product_id": str,
            "product_name": str,
            "product_chunks": list,
        }
    """
    if not product_id_override:
        raise ValueError(
            "product_id_override est obligatoire en mode API. "
            "Envoyez product_id dans /sessions/start."
        )

    catalog = {
        normalize_product_id(k): v
        for k, v in _build_product_catalog().items()
    }
    if not catalog:
        raise ValueError("Catalogue RAG vide — rag_metadata non chargé ou invalide.")

    requested = normalize_product_id(product_id_override)
    pid = requested
    pname = catalog.get(pid)

    if not pname:
        matches = [
            (k, v) for k, v in catalog.items()
            if requested.lower() in k.lower() or requested.lower() in v.lower()
        ]
        if len(matches) == 1:
            pid, pname = matches[0]
        elif len(matches) > 1:
            raise ValueError(
                f"product_id '{requested}' ambigu : {len(matches)} produits trouvés. "
                f"Utilisez un identifiant exact. Exemples: {[m[0] for m in matches[:5]]}"
            )
        else:
            raise ValueError(f"product_id '{requested}' introuvable dans le catalogue RAG.")
    print("REQUESTED PID =", requested)
    print("FINAL PID =", pid)
    print("CATALOG SAMPLE =", list(catalog.keys())[:10])
    chunks = get_product_context(user_query="", product_id=pid)

    if verbose:
        logger.info("Produit sélectionné: %s (%s), chunks=%s", pname, pid, len(chunks))
    print("FOUND CHUNKS =", len(chunks))
    return {
        "product_id": pid,
        "product_name": pname,
        "product_chunks": chunks,
    }


def inject_product_into_state(state: dict, product_selection: dict | str) -> dict:
    """
    Injecte un produit dans ALIAState.

    Accepte soit :
      - un dict retourné par get_selected_product()
      - un product_id str directement, pratique pour FastAPI
    """
    if isinstance(product_selection, str):
        product_selection = get_selected_product(product_selection, verbose=False)

    if not isinstance(product_selection, dict):
        raise TypeError("product_selection doit être un dict ou un product_id str.")

    product_id = product_selection.get("product_id")
    product_name = product_selection.get("product_name")
    product_chunks = product_selection.get("product_chunks", [])

    if not product_id:
        raise ValueError("product_selection ne contient pas product_id.")

    # Compatibilité avec ton notebook : champs racine
    state["product_id"] = product_id
    state["product"] = product_name
    state["rag_product_chunks"] = product_chunks
    state["product_context"] = product_chunks

    # Compatibilité avec l'architecture ALIAState modulaire : state['session'] / state['rag']
    if isinstance(state.get("session"), dict):
        state["session"]["product_id"] = product_id
        state["session"]["product"] = product_name

    if isinstance(state.get("rag"), dict):
        state["rag"]["product_id"] = product_id
        state["rag"]["product_name"] = product_name
        state["rag"]["product_chunks"] = product_chunks
        state["rag"]["product_context"] = product_chunks

    return state


# ============================================================
# FINAL RAG — corrigé v3
# fixes:
# 1) difficulty interaction_constraints réellement extraites
# 2) visit_flow disponible en simulation
# 3) session coherence réellement validée
# 4) scénario mode1 plus robuste
# ============================================================

# ------------------------------------------------------------
# STEP 0 — Base rows
# ------------------------------------------------------------
ALL_RAG_ROWS = [row for row in rag_chunks if isinstance(row, dict)]

# Chunks difficulté dérivés directement du RAG unifié.
rag_difficulty_chunks = [
    row for row in ALL_RAG_ROWS
    if str(row.get("chunk_type") or "").strip().lower() == "difficulty_level"
]


# ------------------------------------------------------------
# STEP 1 — Normalization helpers
# ------------------------------------------------------------
def normalize_source_name(value):
    if value is None:
        return ""
    return str(value).strip().lower()


def normalize_chunk_type(value):
    if value is None:
        return ""
    return str(value).strip().lower()


def normalize_product_id(value):
    if value is None:
        return ""
    return str(value).strip().lower()


def _normalize_text_for_match(value):
    if value is None:
        return ""

    value = str(value).strip().lower()

    replacements = {
        "é": "e", "è": "e", "ê": "e", "ë": "e",
        "à": "a", "â": "a", "ä": "a",
        "î": "i", "ï": "i",
        "ô": "o", "ö": "o",
        "ù": "u", "û": "u", "ü": "u",
        "ç": "c",
        "œ": "oe",
        "’": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "°": "",
    }

    for src, dst in replacements.items():
        value = value.replace(src, dst)

    value = re.sub(r"[_/|]+", " ", value)
    value = re.sub(r"[^a-z0-9'\-\+\s]", " ", value)
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _clean_text(value):
    if value is None:
        return ""
    txt = str(value).strip()
    txt = re.sub(r"\r\n?", "\n", txt)
    txt = re.sub(r"[ \t]+", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def _safe_json_loads(value):
    if not isinstance(value, str):
        return None
    txt = value.strip()
    if not txt:
        return None
    if not ((txt.startswith("{") and txt.endswith("}")) or (txt.startswith("[") and txt.endswith("]"))):
        return None
    try:
        return json.loads(txt)
    except Exception:
        return None


def _to_bool_or_number_or_text(value):
    if value is None:
        return None

    txt = str(value).strip()
    low = txt.lower()

    if low in ["true", "yes"]:
        return True
    if low in ["false", "no"]:
        return False

    if re.fullmatch(r"-?\d+", txt):
        try:
            return int(txt)
        except Exception:
            pass

    if re.fullmatch(r"-?\d+\.\d+", txt):
        try:
            return float(txt)
        except Exception:
            pass

    return txt


# ------------------------------------------------------------
# STEP 2 — embedding_text parsing helpers
# ------------------------------------------------------------
def _extract_embedding_content_block(text: str) -> str:
    txt = _clean_text(text)
    if not txt:
        return ""

    match = re.search(r"(?ms)^content:\s*\n(.*)$", txt)
    if match:
        return match.group(1).strip()

    return txt


def _extract_scalar_field(block: str, key: str):
    if not block:
        return None

    pattern = rf"(?m)^\s*{re.escape(key)}:\s*(.+?)\s*$"
    m = re.search(pattern, block)
    if not m:
        return None

    value = m.group(1).strip()
    if value in ["", "None", "null", "[]", "{}"]:
        return None
    return value


def _extract_list_block(block: str, key: str):
    if not block:
        return []

    lines = block.splitlines()
    start_idx = None
    key_pattern = re.compile(rf"^\s*{re.escape(key)}:\s*$")

    for i, line in enumerate(lines):
        if key_pattern.match(line):
            start_idx = i + 1
            break

    if start_idx is None:
        return []

    out = []
    for j in range(start_idx, len(lines)):
        line = lines[j]

        if re.match(r"^\s{0,2}[A-Za-z0-9_]+:\s*", line):
            break

        m = re.match(r"^\s*-\s+(.*)$", line)
        if m:
            item = m.group(1).strip()
            if item:
                out.append(item)

    return out


def _extract_indented_mapping(block: str, key: str):
    """
    Parse blocks like:
    interaction_constraints:
        min_questions: 1
        max_questions: 2
        interruptions: False
    """
    if not block:
        return {}

    lines = block.splitlines()
    start_idx = None
    key_line_indent = None
    key_pattern = re.compile(rf"^(\s*){re.escape(key)}:\s*$")

    for i, line in enumerate(lines):
        m = key_pattern.match(line)
        if m:
            start_idx = i + 1
            key_line_indent = len(m.group(1))
            break

    if start_idx is None:
        return {}

    out = {}
    started = False

    for j in range(start_idx, len(lines)):
        raw = lines[j]

        if not raw.strip():
            if started:
                continue
            else:
                continue

        indent = len(raw) - len(raw.lstrip(" "))
        stripped = raw.strip()

        # stop if dedent to root or another root-level field
        if indent <= key_line_indent and re.match(r"^[A-Za-z0-9_]+:\s*", stripped):
            break

        m = re.match(r"^\s*([A-Za-z0-9_]+):\s*(.*?)\s*$", raw)
        if m:
            started = True
            k = m.group(1).strip()
            v = m.group(2).strip()
            if v not in ["", "None", "null", "[]", "{}"]:
                out[k] = _to_bool_or_number_or_text(v)

    return out


def _infer_level_name_from_text(text: str):
    txt = _normalize_text_for_match(text)
    if "debutant" in txt:
        return "debutant"
    if "junior" in txt:
        return "junior"
    if "confirme" in txt:
        return "confirme"
    if "expert" in txt:
        return "expert"
    return None


def _parse_scenario_from_embedding_text(text: str) -> dict:
    block = _extract_embedding_content_block(text)
    if not block:
        return {}

    data = {
        "title": _extract_scalar_field(block, "title"),
        "category": _extract_scalar_field(block, "category"),
        "core_message": _extract_scalar_field(block, "core_message"),
        "target_specialties": _extract_list_block(block, "target_specialties"),
        "target_situations": _extract_list_block(block, "target_situations"),
        "discovery_questions": _extract_list_block(block, "discovery_questions"),
        "argumentation_axes": _extract_list_block(block, "argumentation_axes"),
        "available_formats": _extract_list_block(block, "available_formats"),
        "crm_follow_up": _extract_list_block(block, "crm_follow_up"),
        "source_refs": _extract_list_block(block, "source_refs"),
    }

    objections = []
    obj_match = re.search(r"(?ms)^\s*objections:\s*\n(.*?)(?:^\s*[A-Za-z_][A-Za-z0-9_]*:\s*|\Z)", block)
    if obj_match:
        obj_block = obj_match.group(1)
        chunks = re.split(r"(?m)^\s*-\s+", obj_block)
        for ch in chunks:
            ch = ch.strip()
            if not ch:
                continue

            label = None
            clarify = None
            direction = None

            m1 = re.search(r"objection_label:\s*(.+)", ch)
            m2 = re.search(r"clarify_question:\s*(.+)", ch)
            m3 = re.search(r"response_direction:\s*(.+)", ch)

            if m1:
                label = m1.group(1).strip()
            if m2:
                clarify = m2.group(1).strip()
            if m3:
                direction = m3.group(1).strip()

            if label or clarify or direction:
                objections.append({
                    "objection_label": label or "",
                    "clarify_question": clarify or "",
                    "response_direction": direction or "",
                })

    if objections:
        data["objections"] = objections

    return {k: v for k, v in data.items() if v not in [None, "", [], {}]}


def _parse_difficulty_from_embedding_text(text: str, chunk: dict = None) -> dict:
    block = _extract_embedding_content_block(text)
    raw = _clean_text(text)

    level_name = (
        (chunk or {}).get("level_name")
        or (chunk or {}).get("difficulty_level")
        or _infer_level_name_from_text((chunk or {}).get("level_id"))
        or _infer_level_name_from_text(raw)
    )

    knowledge_scope = _extract_indented_mapping(block, "knowledge_scope")

    # Sous-bloc proof_expectation à l'intérieur de knowledge_scope
    proof_expectation = _extract_indented_mapping(block, "proof_expectation")
    if proof_expectation:
        knowledge_scope["proof_expectation"] = proof_expectation

    # Listes imbriquées dans knowledge_scope
    product_knowledge = _extract_list_block(
        block,
        "product_knowledge_expected_from_delegate"
    )
    if product_knowledge:
        knowledge_scope["product_knowledge_expected_from_delegate"] = product_knowledge

    transversal_expectations = _extract_list_block(
        block,
        "transversal_expectations"
    )
    if transversal_expectations:
        knowledge_scope["transversal_expectations"] = transversal_expectations

    data = {
        "level_name": level_name,
        "level_id": (chunk or {}).get("level_id"),
        "hcp_profile": _extract_scalar_field(block, "hcp_profile"),
        "rag_text": _extract_scalar_field(block, "rag_text"),
        "hcp_expected_behavior": _extract_list_block(block, "hcp_expected_behavior"),
        "hcp_limitations": _extract_list_block(block, "hcp_limitations"),

        "knowledge_scope": knowledge_scope,

        "interaction_constraints": _extract_indented_mapping(
            block,
            "interaction_constraints"
        ),
        "communication_style": _extract_indented_mapping(
            block,
            "communication_style"
        ),
        "response_behavior": _extract_indented_mapping(
            block,
            "response_behavior"
        ),
        "evaluation_reference": _extract_indented_mapping(
            block,
            "evaluation_reference"
        ),
    }

    return {k: v for k, v in data.items() if v not in [None, "", [], {}]}

def _parse_visit_flow_from_embedding_text(text: str) -> dict:
    raw = _clean_text(text)
    if not raw:
        return {}

    steps = []
    matches = re.finditer(
        r"(?ms)-\s+numero:\s*(\d+)\s*"
        r"(?:\n\s*nom:\s*(.+?))?"
        r"(?:\n\s*description:\s*(.+?))?"
        r"(?:\n\s*objectif:\s*(.+?))?"
        r"(?:\n\s*duree_estimee:\s*(.+?))?"
        r"(.*?)(?=\n\s*-\s+numero:|\Z)",
        raw
    )

    for m in matches:
        numero = m.group(1)
        nom = (m.group(2) or "").strip()
        description = (m.group(3) or "").strip()
        objectif = (m.group(4) or "").strip()
        duree = (m.group(5) or "").strip()
        tail = m.group(6) or ""

        points = []
        for p in re.finditer(r"(?m)^\s*-\s+(.+)$", tail):
            val = p.group(1).strip()
            if val and not any(val.startswith(prefix) for prefix in ["numero:", "nom:", "description:", "objectif:", "duree_estimee:"]):
                points.append(val)

        step = {
            "numero": int(numero) if numero and str(numero).isdigit() else numero,
            "nom": nom,
            "description": description,
            "objectif": objectif,
            "duree_estimee": duree,
            "points_cles": points,
        }
        steps.append({k: v for k, v in step.items() if v not in [None, "", [], {}]})

    if steps:
        return {"visit_flow": steps}

    return {}


def _parse_process_generic_from_embedding_text(text: str, root_key: str = None) -> dict:
    block = _extract_embedding_content_block(text)
    if not block:
        return {}

    keys = [
        "description",
        "delegate_talk_ratio",
        "relance_template",
        "clinical_data_rule",
        "cross_file_rule",
        "duration",
        "tone",
    ]

    data = {}
    for k in keys:
        val = _extract_scalar_field(block, k)
        if val not in [None, "", [], {}]:
            data[k] = val

    list_keys = [
        "rules",
        "general_rules",
        "allowed_behaviors",
        "forbidden_behaviors",
        "follow_up",
        "exit_rules",
        "environment",
        "constraints",
        "interest_signals",
        "steps",
        "allowed_evidence",
        "forbidden_claims",
    ]
    for k in list_keys:
        vals = _extract_list_block(block, k)
        if vals:
            data[k] = vals

    if root_key and data:
        return {root_key: data}

    return data


def _parse_embedding_text_by_chunk_type(chunk: dict) -> dict:
    if not isinstance(chunk, dict):
        return {}

    text = chunk.get("embedding_text")
    if not isinstance(text, str) or not text.strip():
        return {}

    chunk_type = normalize_chunk_type(chunk.get("chunk_type"))

    if chunk_type == "scenario_full":
        return _parse_scenario_from_embedding_text(text)

    if chunk_type == "difficulty_level":
        return _parse_difficulty_from_embedding_text(text, chunk=chunk)

    if chunk_type == "visit_flow":
        return _parse_visit_flow_from_embedding_text(text)

    if chunk_type == "question_engine":
        return _parse_process_generic_from_embedding_text(text, root_key="question_engine")

    if chunk_type == "interaction_rules_general":
        return _parse_process_generic_from_embedding_text(text)

    if chunk_type == "interaction_rules_delegate":
        return _parse_process_generic_from_embedding_text(text, root_key="delegate_rules")

    if chunk_type == "interaction_rules_mode_1":
        return _parse_process_generic_from_embedding_text(text, root_key="rules_mode_1")

    if chunk_type == "scientific_compliance":
        return _parse_process_generic_from_embedding_text(text, root_key="scientific_compliance")

    if chunk_type == "conversation_context":
        return _parse_process_generic_from_embedding_text(text, root_key="conversation_context")

    if chunk_type == "post_interaction_rules":
        return _parse_process_generic_from_embedding_text(text, root_key="post_interaction_rules")

    return {}


def _merge_dicts_prefer_richer(primary: dict, fallback: dict) -> dict:
    if not isinstance(primary, dict):
        primary = {}
    if not isinstance(fallback, dict):
        fallback = {}

    merged = dict(fallback)
    for k, v in primary.items():
        if v not in [None, "", [], {}]:
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k] = _merge_dicts_prefer_richer(v, merged.get(k))
            else:
                merged[k] = v
    return merged


# ------------------------------------------------------------
# STEP 3 — Structured content helpers
# ------------------------------------------------------------
def _unwrap_known_nested_payload(chunk_type: str, data: dict) -> dict:
    if not isinstance(data, dict):
        return {}

    nested_key_by_type = {
        "question_engine": "question_engine",
        "conversation_context": "conversation_context",
        "post_interaction_rules": "post_interaction_rules",
        "scientific_compliance": "scientific_compliance",
        "interaction_rules_delegate": "delegate_rules",
        "interaction_rules_mode_1": "rules_mode_1",
    }

    nested_key = nested_key_by_type.get(normalize_chunk_type(chunk_type))
    if nested_key and isinstance(data.get(nested_key), dict):
        return data[nested_key]

    return data


def get_chunk_structured_data(chunk: dict) -> dict:
    if not isinstance(chunk, dict):
        return {}

    chunk_type = normalize_chunk_type(chunk.get("chunk_type"))

    for key in ["structured_data", "payload", "content", "raw_payload"]:
        value = chunk.get(key)

        if isinstance(value, dict) and value:
            primary = _unwrap_known_nested_payload(chunk_type, value)
            parsed_from_embed = _parse_embedding_text_by_chunk_type(chunk)
            return _merge_dicts_prefer_richer(primary, parsed_from_embed)

        if isinstance(value, str):
            parsed = _safe_json_loads(value)
            if isinstance(parsed, dict) and parsed:
                primary = _unwrap_known_nested_payload(chunk_type, parsed)
                parsed_from_embed = _parse_embedding_text_by_chunk_type(chunk)
                return _merge_dicts_prefer_richer(primary, parsed_from_embed)

    parsed_from_embed = _parse_embedding_text_by_chunk_type(chunk)
    if parsed_from_embed:
        fallback_top = {}
        for key in [
            "title",
            "product_name",
            "product_id",
            "scenario_id",
            "difficulty_level",
            "level_name",
            "level_id",
            "chunk_type",
            "mode_usage",
            "section",
            "subsection",
            "entry_type",
            "lexicon_term",
            "text",
        ]:
            val = chunk.get(key)
            if val not in [None, "", [], {}]:
                fallback_top[key] = val
        return _merge_dicts_prefer_richer(parsed_from_embed, fallback_top)

    fallback = {}
    for key in [
        "title",
        "product_name",
        "product_id",
        "scenario_id",
        "difficulty_level",
        "level_name",
        "level_id",
        "chunk_type",
        "mode_usage",
        "section",
        "subsection",
        "entry_type",
        "lexicon_term",
        "text",
    ]:
        val = chunk.get(key)
        if val not in [None, "", [], {}]:
            fallback[key] = val

    return fallback


def get_chunk_embedding_support_text(chunk: dict) -> str:
    if not isinstance(chunk, dict):
        return ""

    raw = chunk.get("embedding_text")
    if raw in [None, "", [], {}]:
        return ""

    if isinstance(raw, list):
        raw = "\n".join(str(x) for x in raw if str(x).strip())

    txt = _clean_text(raw)
    txt = re.sub(r"\bembedding[_ ]?text\b\s*:\s*", "", txt, flags=re.I).strip()
    return txt


def _flatten_text_parts(value):
    if value is None:
        return []

    if isinstance(value, str):
        txt = value.strip()
        return [txt] if txt else []

    if isinstance(value, list):
        parts = []
        for item in value:
            parts.extend(_flatten_text_parts(item))
        return parts

    if isinstance(value, dict):
        parts = []
        for v in value.values():
            parts.extend(_flatten_text_parts(v))
        return parts

    txt = str(value).strip()
    return [txt] if txt else []


def _dedupe_keep_order(items):
    seen = set()
    out = []

    for item in items:
        if not isinstance(item, str):
            continue
        clean = item.strip()
        if not clean:
            continue
        norm = re.sub(r"\s+", " ", clean.lower())
        if norm not in seen:
            seen.add(norm)
            out.append(clean)

    return out


def _render_bullets(title: str, parts: list, fallback: str) -> str:
    clean_parts = _dedupe_keep_order(_flatten_text_parts(parts))
    if clean_parts:
        return f"{title} :\n" + "\n".join(f"- {p}" for p in clean_parts)
    return fallback


def _render_identity_text(data: dict) -> str:
    lines = []
    if data.get("product_name"):
        lines.append(f"Produit : {data['product_name']}")
    if data.get("product_id"):
        lines.append(f"Product ID : {data['product_id']}")
    if data.get("gamme"):
        lines.append(f"Gamme : {data['gamme']}")
    if data.get("target"):
        target_parts = _flatten_text_parts(data.get("target"))
        if target_parts:
            lines.append("Cible : " + " | ".join(target_parts))
    return "\n".join(lines) if lines else "Identité produit : non spécifiée"


def _render_presentation_text(data: dict) -> str:
    lines = []
    for key, label in [
        ("display", "Présentation"),
        ("dosage_form", "Forme"),
        ("pack_count", "Conditionnement"),
        ("packaging_display_text", "Packaging"),
        ("quantity_unit", "Unité"),
    ]:
        value = data.get(key)
        if value not in [None, "", [], {}]:
            lines.append(f"{label} : {value}")
    return "\n".join(lines) if lines else "Présentation : non spécifiée"


def _render_indications_text(data: dict) -> str:
    parts = []
    parts.extend(_flatten_text_parts(data.get("items")))
    parts.extend(_flatten_text_parts(data.get("raw_fragments")))
    return _render_bullets(
        "Indications / bénéfices",
        parts,
        "Indications / bénéfices : non spécifiés"
    )


def _render_recommended_text(data: dict) -> str:
    lines = []

    block_intro = data.get("block_intro")
    if block_intro:
        lines.append(f"Introduction : {block_intro}")

    profiles = _dedupe_keep_order(_flatten_text_parts(data.get("profiles_or_use_cases")))
    if profiles:
        lines.append("Profils / cas d'usage :")
        lines.extend(f"- {p}" for p in profiles)

    return "\n".join(lines) if lines else "Recommandé pour : non spécifié"


def _render_composition_text(data: dict) -> str:
    items = []

    for b in _flatten_text_parts(data.get("basis")):
        items.append(b)

    parsed_items = data.get("parsed_items", [])
    if isinstance(parsed_items, list):
        for item in parsed_items:
            if isinstance(item, dict):
                substance = item.get("substance")
                amount = item.get("amount")
                botanical = item.get("botanical_name")
                raw_segment = item.get("raw_segment")
                raw_text = item.get("raw_text")

                if substance and amount and botanical:
                    items.append(f"{substance} — {amount} ({botanical})")
                elif substance and amount:
                    items.append(f"{substance} — {amount}")
                elif substance and botanical:
                    items.append(f"{substance} ({botanical})")
                elif substance:
                    items.append(substance)
                elif raw_segment:
                    items.append(raw_segment)
                elif raw_text:
                    items.append(raw_text)
            elif isinstance(item, str) and item.strip():
                items.append(item.strip())

    for line in _flatten_text_parts(data.get("raw_lines")):
        items.append(line)

    return _render_bullets(
        "Composition",
        items,
        "Composition : non spécifiée"
    )


def _render_administration_text(data: dict) -> str:
    lines = []

    how_to_use = _dedupe_keep_order(_flatten_text_parts(data.get("how_to_use")))
    if how_to_use:
        lines.append("Conseils de prise :")
        lines.extend(f"- {x}" for x in how_to_use)

    dose_schedule = _dedupe_keep_order(_flatten_text_parts(data.get("dose_schedule")))
    if dose_schedule:
        lines.append("Schéma de prise :")
        lines.extend(f"- {x}" for x in dose_schedule)

    return "\n".join(lines) if lines else "Posologie / administration : non spécifiée"


def _render_safety_text(data: dict) -> str:
    lines = []

    contraindications = _dedupe_keep_order(_flatten_text_parts(data.get("contraindications")))
    precautions = _dedupe_keep_order(_flatten_text_parts(data.get("precautions")))
    status = data.get("status")

    if contraindications:
        lines.append("Contre-indications :")
        lines.extend(f"- {x}" for x in contraindications)

    if precautions:
        lines.append("Précautions :")
        lines.extend(f"- {x}" for x in precautions)

    if not contraindications and not precautions and status:
        lines.append(f"Statut sécurité : {status}")

    return "\n".join(lines) if lines else "Sécurité : non spécifiée"


def _render_web_context_text(data: dict) -> str:
    lines = []

    domains = _dedupe_keep_order(_flatten_text_parts(data.get("medical_domains")))
    if domains:
        lines.append("Domaines médicaux :")
        lines.extend(f"- {x}" for x in domains)

    description = _dedupe_keep_order(_flatten_text_parts(data.get("description")))
    if description:
        lines.append("Description :")
        lines.extend(f"- {x}" for x in description)

    benefits = _dedupe_keep_order(_flatten_text_parts(data.get("benefits")))
    if benefits:
        lines.append("Bénéfices mentionnés :")
        lines.extend(f"- {x}" for x in benefits)

    conclusion = _dedupe_keep_order(_flatten_text_parts(data.get("conclusion")))
    if conclusion:
        lines.append("Conclusion :")
        lines.extend(f"- {x}" for x in conclusion)

    source = _dedupe_keep_order(_flatten_text_parts(data.get("source")))
    if source:
        lines.append("Source :")
        lines.extend(f"- {x}" for x in source)

    return "\n".join(lines) if lines else "Contexte web : non spécifié"


def _render_traceability_text(data: dict) -> str:
    lines = []
    for key, label in [
        ("official_source_file", "Fichier source"),
        ("official_slide_index", "Index slide"),
        ("official_slide_label", "Label slide"),
        ("extraction_method", "Méthode d'extraction"),
    ]:
        value = data.get(key)
        if value not in [None, "", [], {}]:
            lines.append(f"{label} : {value}")
    return "\n".join(lines) if lines else "Traçabilité : non spécifiée"


def _render_scenario_text(data: dict) -> str:
    lines = []

    if data.get("title"):
        lines.append(f"Titre : {data['title']}")
    if data.get("category"):
        lines.append(f"Catégorie : {data['category']}")

    target_specialties = _dedupe_keep_order(_flatten_text_parts(data.get("target_specialties")))
    if target_specialties:
        lines.append("Spécialités cibles :")
        lines.extend(f"- {x}" for x in target_specialties)

    if data.get("core_message"):
        lines.append(f"Core message : {data['core_message']}")

    target_situations = _dedupe_keep_order(_flatten_text_parts(data.get("target_situations")))
    if target_situations:
        lines.append("Situations cibles :")
        lines.extend(f"- {x}" for x in target_situations)

    discovery_questions = _dedupe_keep_order(_flatten_text_parts(data.get("discovery_questions")))
    if discovery_questions:
        lines.append("Questions de découverte :")
        lines.extend(f"- {x}" for x in discovery_questions)

    argumentation_axes = _dedupe_keep_order(_flatten_text_parts(data.get("argumentation_axes")))
    if argumentation_axes:
        lines.append("Axes d'argumentation :")
        lines.extend(f"- {x}" for x in argumentation_axes)

    objections = data.get("objections", [])
    if isinstance(objections, list) and objections:
        lines.append("Objections :")
        for obj in objections:
            if isinstance(obj, dict):
                label = str(obj.get("objection_label") or "").strip()
                clarify = str(obj.get("clarify_question") or "").strip()
                direction = str(obj.get("response_direction") or "").strip()

                block = []
                if label:
                    block.append(f"- {label}")
                else:
                    block.append("- objection")
                if clarify:
                    block.append(f"  • Clarification : {clarify}")
                if direction:
                    block.append(f"  • Direction : {direction}")

                lines.extend(block)
            elif isinstance(obj, str) and obj.strip():
                lines.append(f"- {obj.strip()}")

    available_formats = _dedupe_keep_order(_flatten_text_parts(data.get("available_formats")))
    if available_formats:
        lines.append("Formats disponibles :")
        lines.extend(f"- {x}" for x in available_formats)

    crm_follow_up = _dedupe_keep_order(_flatten_text_parts(data.get("crm_follow_up")))
    if crm_follow_up:
        lines.append("CRM / follow-up :")
        lines.extend(f"- {x}" for x in crm_follow_up)

    return "\n".join(lines) if lines else "Scénario : non spécifié"


def _render_difficulty_text(data: dict, chunk: dict = None) -> str:
    lines = []

    level_name = (
        data.get("level_name")
        or data.get("level")
        or (chunk or {}).get("level_name")
        or (chunk or {}).get("difficulty_level")
    )
    level_id = data.get("level_id") or (chunk or {}).get("level_id")

    if level_name:
        lines.append(f"Niveau : {level_name}")
    if level_id:
        lines.append(f"Level ID : {level_id}")

    if data.get("hcp_profile"):
        lines.append(f"Profil HCP : {data['hcp_profile']}")

    hcp_expected_behavior = _dedupe_keep_order(_flatten_text_parts(data.get("hcp_expected_behavior")))
    if hcp_expected_behavior:
        lines.append("Comportement attendu :")
        lines.extend(f"- {x}" for x in hcp_expected_behavior)

    hcp_limitations = _dedupe_keep_order(_flatten_text_parts(data.get("hcp_limitations")))
    if hcp_limitations:
        lines.append("Limitations :")
        lines.extend(f"- {x}" for x in hcp_limitations)

    comm = data.get("communication_style", {}) if isinstance(data.get("communication_style"), dict) else {}
    if comm:
        lines.append("Style de communication :")
        for key, label in [
            ("tone", "Ton"),
            ("language_level", "Niveau de langage"),
            ("interaction_style", "Style d'interaction"),
            ("adaptability", "Adaptabilité"),
            ("verbosity", "Verbosity"),
            ("question_style", "Style de questions"),
            ("objection_style", "Style d'objections"),
            ("reaction_style", "Style de réaction"),
        ]:
            value = comm.get(key)
            if value not in [None, "", [], {}]:
                lines.append(f"- {label} : {value}")

    constraints = data.get("interaction_constraints", {}) if isinstance(data.get("interaction_constraints"), dict) else {}
    if constraints:
        lines.append("Contraintes d'interaction :")
        for key, label in [
            ("min_questions", "Min questions"),
            ("max_questions", "Max questions"),
            ("max_objections_to_express", "Max objections"),
            ("max_follow_up_questions", "Max follow-up"),
            ("interruptions", "Interruptions"),
            ("time_pressure", "Pression temps"),
            ("tolerance_to_imprecision", "Tolérance à l'imprécision"),
            ("requires_precise_patient_segmentation", "Segmentation précise requise"),
            ("asks_for_proof", "Demande des preuves"),
            ("asks_complex_scientific_questions", "Questions scientifiques complexes"),
        ]:
            value = constraints.get(key)
            if value not in [None, "", [], {}]:
                lines.append(f"- {label} : {value}")

    if data.get("rag_text"):
        lines.append(f"Résumé RAG : {data['rag_text']}")

    return "\n".join(lines) if lines else "Difficulté : non spécifiée"


def _render_visit_flow_text(data: dict) -> str:
    flow = data.get("visit_flow", [])
    if not isinstance(flow, list) or not flow:
        return "Visit flow : non spécifié"

    lines = ["Visit flow :"]
    for step in flow:
        if not isinstance(step, dict):
            continue
        numero = step.get("numero")
        nom = step.get("nom")
        description = step.get("description")
        objectif = step.get("objectif")
        duree = step.get("duree_estimee")
        points = _dedupe_keep_order(_flatten_text_parts(step.get("points_cles")))

        header = f"- Étape {numero} : {nom}" if numero is not None and nom else f"- {nom or 'Étape'}"
        lines.append(header)
        if description:
            lines.append(f"  • Description : {description}")
        if objectif:
            lines.append(f"  • Objectif : {objectif}")
        if duree:
            lines.append(f"  • Durée estimée : {duree}")
        for p in points:
            lines.append(f"  • Point clé : {p}")

    return "\n".join(lines)


def _render_question_engine_text(data: dict) -> str:
    qe = data.get("question_engine", {}) if isinstance(data.get("question_engine"), dict) else data
    lines = []

    if qe.get("description"):
        lines.append(f"Description : {qe['description']}")

    rules = _dedupe_keep_order(_flatten_text_parts(qe.get("rules")))
    if rules:
        lines.append("Règles :")
        lines.extend(f"- {x}" for x in rules)

    if qe.get("delegate_talk_ratio"):
        lines.append(f"Delegate talk ratio : {qe['delegate_talk_ratio']}")

    if qe.get("relance_template"):
        lines.append(f"Relance template : {qe['relance_template']}")

    return "\n".join(lines) if lines else "Question engine : non spécifié"


def _render_interaction_rules_general_text(data: dict) -> str:
    rules = data.get("general_rules", data)
    return _render_bullets(
        "Règles générales",
        rules,
        "Règles générales : non spécifiées"
    )


def _render_interaction_rules_delegate_text(data: dict) -> str:
    rules = data.get("delegate_rules", {}) if isinstance(data.get("delegate_rules"), dict) else data
    lines = []

    if rules.get("tone"):
        lines.append(f"Ton : {rules['tone']}")

    objection_handling = rules.get("objection_handling", {})
    if isinstance(objection_handling, dict) and objection_handling:
        if objection_handling.get("method"):
            lines.append(f"Méthode objection handling : {objection_handling['method']}")

        steps = _dedupe_keep_order(_flatten_text_parts(objection_handling.get("steps")))
        if steps:
            lines.append("Étapes :")
            lines.extend(f"- {x}" for x in steps)

        oh_rules = _dedupe_keep_order(_flatten_text_parts(objection_handling.get("rules")))
        if oh_rules:
            lines.append("Règles objection handling :")
            lines.extend(f"- {x}" for x in oh_rules)

    interest_signals = _dedupe_keep_order(_flatten_text_parts(rules.get("interest_signals")))
    if interest_signals:
        lines.append("Signaux d'intérêt :")
        lines.extend(f"- {x}" for x in interest_signals)

    forbidden = _dedupe_keep_order(_flatten_text_parts(rules.get("forbidden_behaviors")))
    if forbidden:
        lines.append("Comportements interdits :")
        lines.extend(f"- {x}" for x in forbidden)

    return "\n".join(lines) if lines else "Delegate rules : non spécifiées"


def _render_interaction_rules_mode1_text(data: dict) -> str:
    rules = data.get("rules_mode_1", {}) if isinstance(data.get("rules_mode_1"), dict) else data
    lines = []

    if rules.get("description"):
        lines.append(f"Description : {rules['description']}")

    allowed = _dedupe_keep_order(_flatten_text_parts(rules.get("allowed_behaviors")))
    if allowed:
        lines.append("Comportements autorisés :")
        lines.extend(f"- {x}" for x in allowed)

    forbidden = _dedupe_keep_order(_flatten_text_parts(rules.get("forbidden_behaviors")))
    if forbidden:
        lines.append("Comportements interdits :")
        lines.extend(f"- {x}" for x in forbidden)

    return "\n".join(lines) if lines else "Rules mode 1 : non spécifiées"


def _render_scientific_compliance_text(data: dict) -> str:
    ruleset = data.get("scientific_compliance", data)
    lines = []

    for key, label in [
        ("clinical_data_rule", "Règle données cliniques"),
        ("cross_file_rule", "Règle cross-file"),
    ]:
        value = ruleset.get(key) if isinstance(ruleset, dict) else None
        if value not in [None, "", [], {}]:
            lines.append(f"{label} : {value}")

    for key, label in [
        ("rules", "Règles"),
        ("allowed_evidence", "Preuves autorisées"),
        ("forbidden_claims", "Claims interdits"),
    ]:
        vals = _dedupe_keep_order(_flatten_text_parts(ruleset.get(key) if isinstance(ruleset, dict) else None))
        if vals:
            lines.append(f"{label} :")
            lines.extend(f"- {x}" for x in vals)

    return "\n".join(lines) if lines else "Scientific compliance : non spécifié"


def _render_conversation_context_text(data: dict) -> str:
    ctx = data.get("conversation_context", {}) if isinstance(data.get("conversation_context"), dict) else data
    lines = []

    if ctx.get("duration"):
        lines.append(f"Durée : {ctx['duration']}")

    for key, label in [
        ("environment", "Environnement"),
        ("constraints", "Contraintes"),
        ("rules", "Règles"),
    ]:
        vals = _dedupe_keep_order(_flatten_text_parts(ctx.get(key)))
        if vals:
            lines.append(f"{label} :")
            lines.extend(f"- {x}" for x in vals)

    return "\n".join(lines) if lines else "Conversation context : non spécifié"


def _render_post_interaction_rules_text(data: dict) -> str:
    rules = data.get("post_interaction_rules", {}) if isinstance(data.get("post_interaction_rules"), dict) else data
    lines = []

    if rules.get("mode_2_only") not in [None, "", [], {}]:
        lines.append(f"Mode 2 only : {rules['mode_2_only']}")

    follow_up = _dedupe_keep_order(_flatten_text_parts(rules.get("follow_up")))
    if follow_up:
        lines.append("Follow-up :")
        lines.extend(f"- {x}" for x in follow_up)

    exit_rules = _dedupe_keep_order(_flatten_text_parts(rules.get("exit_rules")))
    if exit_rules:
        lines.append("Exit rules :")
        lines.extend(f"- {x}" for x in exit_rules)

    return "\n".join(lines) if lines else "Post interaction rules : non spécifiées"


def _append_embedding_support(rendered_text: str, embedding_support: str, chunk_type: str) -> str:
    rendered_text = _clean_text(rendered_text)
    embedding_support = _clean_text(embedding_support)

    if not embedding_support:
        return rendered_text

    weak_markers = [
        "non spécifié",
        "non spécifiée",
        "non spécifiés",
        "non spécifiées",
    ]

    rendered_lower = rendered_text.lower()
    is_weak = any(marker in rendered_lower for marker in weak_markers)

    if embedding_support.lower() in rendered_lower:
        return rendered_text

    if is_weak:
        return (
            f"{rendered_text}\n\n"
            f"Texte source utile ({chunk_type}) :\n"
            f"{embedding_support}"
        )

    return rendered_text


def get_chunk_display_text(chunk: dict) -> str:
    if not isinstance(chunk, dict):
        return "chunk invalide"

    existing_display = chunk.get("display_text")
    if isinstance(existing_display, str) and existing_display.strip():
        return existing_display.strip()

    data = get_chunk_structured_data(chunk)
    chunk_type = normalize_chunk_type(chunk.get("chunk_type", "") or "chunk")

    if not data:
        base_text = f"{chunk_type} : non spécifié"
    elif chunk_type == "identity_core":
        base_text = _render_identity_text(data)
    elif chunk_type == "presentation":
        base_text = _render_presentation_text(data)
    elif chunk_type == "indications_main":
        base_text = _render_indications_text(data)
    elif chunk_type == "recommended_for":
        base_text = _render_recommended_text(data)
    elif chunk_type == "composition":
        base_text = _render_composition_text(data)
    elif chunk_type == "administration":
        base_text = _render_administration_text(data)
    elif chunk_type == "safety":
        base_text = _render_safety_text(data)
    elif chunk_type == "web_context":
        base_text = _render_web_context_text(data)
    elif chunk_type == "traceability":
        base_text = _render_traceability_text(data)
    elif chunk_type == "scenario_full":
        base_text = _render_scenario_text(data)
    elif chunk_type == "difficulty_level":
        base_text = _render_difficulty_text(data, chunk=chunk)
    elif chunk_type == "visit_flow":
        base_text = _render_visit_flow_text(data)
    elif chunk_type == "question_engine":
        base_text = _render_question_engine_text(data)
    elif chunk_type == "interaction_rules_general":
        base_text = _render_interaction_rules_general_text(data)
    elif chunk_type == "interaction_rules_delegate":
        base_text = _render_interaction_rules_delegate_text(data)
    elif chunk_type == "interaction_rules_mode_1":
        base_text = _render_interaction_rules_mode1_text(data)
    elif chunk_type == "scientific_compliance":
        base_text = _render_scientific_compliance_text(data)
    elif chunk_type == "conversation_context":
        base_text = _render_conversation_context_text(data)
    elif chunk_type == "post_interaction_rules":
        base_text = _render_post_interaction_rules_text(data)
    else:
        try:
            base_text = json.dumps(data, ensure_ascii=False, indent=2)
        except Exception:
            base_text = str(data)

    embedding_support = get_chunk_embedding_support_text(chunk)
    return _append_embedding_support(base_text, embedding_support, chunk_type)


def enrich_rag_chunk(chunk: dict) -> dict:
    if not isinstance(chunk, dict):
        return {}

    result = dict(chunk)
    result["structured_data"] = get_chunk_structured_data(chunk)
    result["embedding_support_text"] = get_chunk_embedding_support_text(chunk)
    result["display_text"] = get_chunk_display_text(result)
    return result


def enrich_rag_chunks(chunks: list) -> list:
    return [enrich_rag_chunk(c) for c in (chunks or []) if isinstance(c, dict)]


def extract_chunk_by_type(product_chunks: list, chunk_type: str) -> dict:
    target = normalize_chunk_type(chunk_type)
    for chunk in product_chunks or []:
        if normalize_chunk_type(chunk.get("chunk_type")) == target:
            return enrich_rag_chunk(chunk)
    return {}


def format_process_chunks(process_chunks: list) -> str:
    lines = []

    for c in process_chunks or []:
        if not isinstance(c, dict):
            continue

        c = enrich_rag_chunk(c)
        ct = c.get("chunk_type", "") or c.get("entry_type", "") or "chunk"
        rendered = c.get("display_text", "").strip()

        if not rendered:
            structured = c.get("structured_data", {}) or {}
            if structured:
                try:
                    rendered = json.dumps(structured, ensure_ascii=False, indent=2)
                except Exception:
                    rendered = str(structured)
            else:
                rendered = "non spécifié"

        lines.append(f"[{ct}]\n{rendered[:1800]}")

    return "\n\n".join(lines) if lines else "aucun chunk process disponible"


def get_scenario_payload(chunk: dict) -> dict:
    data = get_chunk_structured_data(chunk)
    return data if isinstance(data, dict) else {}


def get_difficulty_payload(chunk: dict) -> dict:
    data = get_chunk_structured_data(chunk)
    return data if isinstance(data, dict) else {}


def _extract_difficulty_constraints(chunk: dict) -> dict:
    if not isinstance(chunk, dict):
        return {}

    data = get_chunk_structured_data(chunk)
    if isinstance(data, dict):
        constraints = data.get("interaction_constraints")
        if isinstance(constraints, dict) and constraints:
            return constraints

        payload = data.get("payload")
        if isinstance(payload, dict):
            constraints = payload.get("interaction_constraints")
            if isinstance(constraints, dict) and constraints:
                return constraints

    raw_payload = chunk.get("payload")
    if isinstance(raw_payload, dict):
        constraints = raw_payload.get("interaction_constraints")
        if isinstance(constraints, dict) and constraints:
            return constraints

    embed_parsed = _parse_difficulty_from_embedding_text(chunk.get("embedding_text", ""), chunk=chunk)
    constraints = embed_parsed.get("interaction_constraints")
    if isinstance(constraints, dict) and constraints:
        return constraints

    return {}


# ------------------------------------------------------------
# STEP 4 — Build row-level lookup indexes
# ------------------------------------------------------------
ROWS_BY_SOURCE = defaultdict(list)
ROWS_BY_CHUNK_TYPE = defaultdict(list)
ROWS_BY_PRODUCT_ID = defaultdict(list)

for idx, row in enumerate(ALL_RAG_ROWS):
    source_file = normalize_source_name(row.get("source_file"))
    chunk_type = normalize_chunk_type(row.get("chunk_type"))
    product_id = normalize_product_id(row.get("product_id"))

    if source_file:
        ROWS_BY_SOURCE[source_file].append(idx)

    if chunk_type:
        ROWS_BY_CHUNK_TYPE[chunk_type].append(idx)

    if product_id:
        ROWS_BY_PRODUCT_ID[product_id].append(idx)


# ------------------------------------------------------------
# STEP 5 — Logical RAG families
# ------------------------------------------------------------
RAG_FAMILY_TO_SOURCES = {
    "catalogue": {
        "official_vita_data_enriched.json",
        "official_vita_data.json",
        "catalogue_chunked.json",
        "catalogue_chunked",
        "catalogue_chunked_with_embedding_text",
    },
    "scenario": {
        "scenario_data.json",
        "scenario_chunked.json",
        "scenarios_chunks",
        "scenarios_chunks_with_embedding_text",
        "scenarios.json",
        "scenarios.json.json",
    },
    "process": {
        "session_process.json",
        "session_process_chunked.json",
        "session_process",
        "session_process_chunks",
        "session_process_chunks_with_embedding_text",
    },
    "difficulty": {
        "difficulty_levels.json",
        "difficulty_chunked.json",
        "difficulty_levels",
        "difficulty_chunks",
        "difficulty_chunks_with_embedding_text",
    },
    "lexicon": {
        "medical_lexicon",
        "medical_lexicon_chunks",
        "medical_lexicon_chunks_with_embedding_text",
        "medical_lexicon_glossary_v2_cleaned.json",
    },
}

RAG_FAMILY_TO_CHUNK_TYPES = {
    "catalogue": {
        "identity_core",
        "presentation",
        "indications_main",
        "recommended_for",
        "composition",
        "administration",
        "safety",
        "web_context",
        "traceability",
    },
    "scenario": {
        "scenario_full",
    },
    "process": {
        "visit_flow",
        "question_engine",
        "interaction_rules_general",
        "interaction_rules_delegate",
        "interaction_rules_mode_1",
        "scientific_compliance",
        "conversation_context",
        "post_interaction_rules",
    },
    "difficulty": {
        "difficulty_level",
    },
    "lexicon": {
        "metadata",
        "medical_term",
        "abbreviation",
        "forbidden_term",
        "ambiguous_term",
        "difficulty_vocabulary",
        "safe_fallback",
        "competitor_blacklist",
        "generic_dict_subsection",
    },
}


# ------------------------------------------------------------
# STEP 6 — Candidate resolution by family
# ------------------------------------------------------------
def _row_matches_family(row, family):
    if not family:
        return True

    family = str(family).strip().lower()
    source_file = normalize_source_name(row.get("source_file"))
    chunk_type = normalize_chunk_type(row.get("chunk_type"))

    allowed_sources = {normalize_source_name(x) for x in RAG_FAMILY_TO_SOURCES.get(family, set())}
    allowed_chunk_types = {normalize_chunk_type(x) for x in RAG_FAMILY_TO_CHUNK_TYPES.get(family, set())}

    return (source_file in allowed_sources) or (chunk_type in allowed_chunk_types)


def _resolve_family_candidate_ids(family=None):
    if not family:
        return list(range(len(ALL_RAG_ROWS)))

    candidate_ids = []
    for idx, row in enumerate(ALL_RAG_ROWS):
        if _row_matches_family(row, family):
            candidate_ids.append(idx)

    return candidate_ids


# ------------------------------------------------------------
# STEP 7 — Dense vectors cache
# ------------------------------------------------------------
rag_embeddings = np.load(EMBEDDINGS_PATH).astype("float32")

if len(rag_embeddings) != len(ALL_RAG_ROWS):
    raise ValueError(
        f"Mismatch: rag_embeddings has {len(rag_embeddings)} rows "
        f"but rag_chunks has {len(ALL_RAG_ROWS)} rows."
    )


# ------------------------------------------------------------
# STEP 8 — Restricted dense search
# ------------------------------------------------------------
def _search_in_subset(user_query, candidate_ids, top_k=5, min_score=None):
    if not candidate_ids:
        return []

    query_text = str(user_query or "").strip()
    if not query_text:
        return []

    query_vec = embed_model.encode(
        [query_text],
        convert_to_numpy=True,
        normalize_embeddings=True
    ).astype("float32")

    subset_matrix = rag_embeddings[candidate_ids]
    scores = np.dot(subset_matrix, query_vec[0])
    order = np.argsort(-scores)

    results = []
    for pos in order:
        score = float(scores[pos])

        if min_score is not None and score < min_score:
            continue

        row_idx = candidate_ids[pos]
        row = dict(ALL_RAG_ROWS[row_idx])
        row["_score"] = score
        row["_row_idx"] = int(row_idx)
        results.append(row)

        if len(results) >= top_k:
            break

    return results


# ------------------------------------------------------------
# STEP 9 — Main search
# ------------------------------------------------------------
def search_rag(
    user_query,
    family=None,
    chunk_type=None,
    product_id=None,
    top_k=5,
    min_score=None
):
    candidate_ids = set(_resolve_family_candidate_ids(family))

    if product_id:
        candidate_ids &= set(ROWS_BY_PRODUCT_ID.get(normalize_product_id(product_id), []))

    if chunk_type:
        if isinstance(chunk_type, str):
            allowed_chunk_types = {normalize_chunk_type(chunk_type)}
        else:
            allowed_chunk_types = {normalize_chunk_type(ct) for ct in chunk_type}

        chunk_ids = set()
        for ct in allowed_chunk_types:
            chunk_ids.update(ROWS_BY_CHUNK_TYPE.get(ct, []))

        candidate_ids &= chunk_ids

    candidate_ids = sorted(candidate_ids)

    return _search_in_subset(
        user_query=user_query,
        candidate_ids=candidate_ids,
        top_k=top_k,
        min_score=min_score
    )


# ------------------------------------------------------------
# STEP 10 — Product helpers
# ------------------------------------------------------------
PRIMARY_PRODUCT_CHUNK_TYPES = [
    "identity_core",
    "presentation",
    "indications_main",
    "recommended_for",
    "composition",
    "administration",
    "safety",
    "traceability",
]

SECONDARY_PRODUCT_CHUNK_TYPES = [
    "web_context",
]


def _sort_rows_by_chunk_type_priority(rows, priority_order):
    order = {normalize_chunk_type(ct): i for i, ct in enumerate(priority_order)}
    return sorted(
        rows,
        key=lambda r: (
            order.get(normalize_chunk_type(r.get("chunk_type")), 999),
            normalize_chunk_type(r.get("chunk_type")),
            str(r.get("title") or "")
        )
    )


def _filter_catalogue_rows(rows, allowed_chunk_types=None):
    allowed = {
        normalize_chunk_type(ct)
        for ct in (allowed_chunk_types or RAG_FAMILY_TO_CHUNK_TYPES["catalogue"])
    }

    filtered = []
    for row in rows:
        if not _row_matches_family(row, "catalogue"):
            continue
        if normalize_chunk_type(row.get("chunk_type")) in allowed:
            filtered.append(dict(row))

    return filtered


def get_product_context_by_id(product_id, include_secondary=True):
    ids = ROWS_BY_PRODUCT_ID.get(normalize_product_id(product_id), [])
    rows = [dict(ALL_RAG_ROWS[i]) for i in ids]
    rows = _filter_catalogue_rows(rows)

    if not include_secondary:
        rows = [
            r for r in rows
            if normalize_chunk_type(r.get("chunk_type")) in set(PRIMARY_PRODUCT_CHUNK_TYPES)
        ]

    rows = _sort_rows_by_chunk_type_priority(
        rows,
        PRIMARY_PRODUCT_CHUNK_TYPES + SECONDARY_PRODUCT_CHUNK_TYPES
    )
    return enrich_rag_chunks(rows)


def get_product_context_grouped_by_type(product_id, include_secondary=True):
    rows = get_product_context_by_id(product_id, include_secondary=include_secondary)
    grouped = defaultdict(list)

    for row in rows:
        grouped[normalize_chunk_type(row.get("chunk_type"))].append(row)

    return dict(grouped)


def get_primary_product_context_by_id(product_id):
    return get_product_context_by_id(product_id, include_secondary=False)


def get_product_context(user_query, product_id=None):
    if product_id:
        return get_product_context_by_id(product_id)

    rows = search_rag(
        user_query=user_query,
        family="catalogue",
        top_k=15
    )
    rows = _sort_rows_by_chunk_type_priority(
        rows,
        PRIMARY_PRODUCT_CHUNK_TYPES + SECONDARY_PRODUCT_CHUNK_TYPES
    )
    return enrich_rag_chunks(rows)


# ------------------------------------------------------------
# STEP 11 — Scenario helpers
# ------------------------------------------------------------
def _is_scenario_row(row):
    return _row_matches_family(row, "scenario") and normalize_chunk_type(row.get("chunk_type")) == "scenario_full"


def _get_identity_chunk_from_product_id(product_id):
    if not product_id:
        return None

    rows = get_primary_product_context_by_id(product_id)
    for row in rows:
        if normalize_chunk_type(row.get("chunk_type")) == "identity_core":
            return row
    return None


def _extract_product_name_from_identity(identity_chunk):
    if not identity_chunk:
        return None

    data = get_chunk_structured_data(identity_chunk)
    if isinstance(data, dict):
        return (
            data.get("product_name")
            or identity_chunk.get("product_name")
            or data.get("title")
        )

    return identity_chunk.get("product_name")


def _scenario_payload_title(row):
    data = get_chunk_structured_data(row)
    if isinstance(data, dict):
        return data.get("title")
    return None


def _find_scenario_rows_by_exact_product_id(product_id, candidate_ids=None):
    if not product_id:
        return []

    allowed_ids = set(candidate_ids) if candidate_ids is not None else None
    matched = []
    for idx in _resolve_family_candidate_ids("scenario"):
        if allowed_ids is not None and idx not in allowed_ids:
            continue

        row = ALL_RAG_ROWS[idx]

        if not _is_scenario_row(row):
            continue
        if normalize_product_id(row.get("product_id")) != normalize_product_id(product_id):
            continue

        result = dict(row)
        result["_row_idx"] = int(idx)
        result["_score"] = None
        result["_scenario_match_reason"] = "exact_product_id"
        matched.append(result)

    return matched


def _find_scenario_rows_by_product_name(product_name, candidate_ids=None):
    if not product_name:
        return []

    target = _normalize_text_for_match(product_name)
    allowed_ids = set(candidate_ids) if candidate_ids is not None else None
    matched = []

    for idx in _resolve_family_candidate_ids("scenario"):
        if allowed_ids is not None and idx not in allowed_ids:
            continue

        row = ALL_RAG_ROWS[idx]

        if not _is_scenario_row(row):
            continue

        row_name = row.get("product_name") or _scenario_payload_title(row)
        row_name_norm = _normalize_text_for_match(row_name)

        if not row_name_norm:
            continue

        exact = row_name_norm == target
        containment = target in row_name_norm or row_name_norm in target

        if exact or containment:
            result = dict(row)
            result["_row_idx"] = int(idx)
            result["_score"] = None
            result["_scenario_match_reason"] = "fallback_product_name_match"
            matched.append(result)

    return matched


def _score_scenario_name_match(row, target_product_name):
    target = _normalize_text_for_match(target_product_name)
    row_name = row.get("product_name") or _scenario_payload_title(row)
    row_name = _normalize_text_for_match(row_name)

    if not target or not row_name:
        return 0

    if row_name == target:
        return 100

    score = 0
    target_tokens = set(target.split())
    row_tokens = set(row_name.split())
    overlap = len(target_tokens & row_tokens)
    score += overlap * 10

    if target in row_name or row_name in target:
        score += 20

    return score


def _pick_best_name_matched_scenario(rows, target_product_name):
    if not rows:
        return {}

    ranked = sorted(
        rows,
        key=lambda r: _score_scenario_name_match(r, target_product_name),
        reverse=True
    )
    return ranked[0]


def _build_empty_scenario(product_id=None, product_name=None, reason="no_scenario_found", confidence="none"):
    return enrich_rag_chunk({
        "_scenario_match_reason": reason,
        "_scenario_match_confidence": confidence,
        "_requested_product_id": product_id,
        "_requested_product_name": product_name,
        "payload": {
            "title": product_name or product_id or "Scénario non trouvé",
            "core_message": "",
            "target_specialties": [],
            "target_situations": [],
            "discovery_questions": [],
            "argumentation_axes": [],
            "objections": [],
            "available_formats": [],
            "crm_follow_up": [],
            "interaction_elements": [],
            "source_refs": [],
        },
        "chunk_type": "scenario_full",
        "mode_usage": ["mode_1_context", "mode_2_strategy"],
        "_is_empty_scenario": True,
    })


def get_scenario_context(user_query, product_id=None, min_score=None, allow_generic_fallback=None):
    product_name = None

    if allow_generic_fallback is None:
        allow_generic_fallback = not bool(product_id)

    if product_id:
        identity_chunk = _get_identity_chunk_from_product_id(product_id)
        product_name = _extract_product_name_from_identity(identity_chunk)

        exact_rows = _find_scenario_rows_by_exact_product_id(product_id)
        if exact_rows:
            best = dict(exact_rows[0])
            best["_scenario_match_reason"] = "exact_product_id"
            best["_scenario_match_confidence"] = "high"
            best["_requested_product_id"] = product_id
            best["_requested_product_name"] = product_name
            return enrich_rag_chunk(best)

        name_rows = _find_scenario_rows_by_product_name(product_name)
        if name_rows:
            best = dict(_pick_best_name_matched_scenario(name_rows, product_name))
            best["_scenario_match_reason"] = "fallback_product_name_match"
            best["_scenario_match_confidence"] = "medium"
            best["_requested_product_id"] = product_id
            best["_requested_product_name"] = product_name
            return enrich_rag_chunk(best)

        if not allow_generic_fallback:
            return _build_empty_scenario(
                product_id=product_id,
                product_name=product_name,
                reason="no_product_linked_scenario_found",
                confidence="none"
            )

    chunks = search_rag(
        user_query=user_query,
        family="scenario",
        chunk_type="scenario_full",
        top_k=3,
        min_score=min_score
    )
    if chunks:
        best = dict(chunks[0])
        best["_scenario_match_reason"] = "generic_nearest_scenario"
        best["_scenario_match_confidence"] = "low" if product_id else "medium"
        best["_requested_product_id"] = product_id
        best["_requested_product_name"] = product_name
        return enrich_rag_chunk(best)

    return _build_empty_scenario(
        product_id=product_id,
        product_name=product_name,
        reason="no_scenario_found",
        confidence="none"
    )


# ------------------------------------------------------------
# STEP 12 — Difficulty helper
# ------------------------------------------------------------
DIFFICULTY_ALIASES = {
    "débutant": "debutant",
    "debutant": "debutant",
    "junior": "junior",
    "confirmé": "confirme",
    "confirme": "confirme",
    "expert": "expert",
}


def _normalize_difficulty_label(value):
    raw = _normalize_text_for_match(value)
    return DIFFICULTY_ALIASES.get(raw, raw)


def _get_all_difficulty_rows():
    ids = _resolve_family_candidate_ids("difficulty")
    rows = []
    for idx in ids:
        row = ALL_RAG_ROWS[idx]
        if normalize_chunk_type(row.get("chunk_type")) != "difficulty_level":
            continue
        result = dict(row)
        result["_row_idx"] = int(idx)
        result["_score"] = None
        rows.append(result)
    return rows


def _derive_row_difficulty_level(row):
    structured = get_chunk_structured_data(row)

    candidates = [
        row.get("difficulty_level"),
        row.get("level_name"),
        row.get("level_id"),
        structured.get("difficulty_level") if isinstance(structured, dict) else None,
        structured.get("level_name") if isinstance(structured, dict) else None,
        structured.get("level") if isinstance(structured, dict) else None,
        structured.get("rag_text") if isinstance(structured, dict) else None,
        structured.get("hcp_profile") if isinstance(structured, dict) else None,
        row.get("embedding_text"),
        row.get("display_text"),
    ]

    for cand in candidates:
        norm = _normalize_difficulty_label(cand)
        if norm in {"debutant", "junior", "confirme", "expert"}:
            return norm

        inferred = _infer_level_name_from_text(cand)
        if inferred:
            return inferred

    return ""


def get_difficulty_context(difficulty_level, fallback_level="debutant"):
    target = _normalize_difficulty_label(difficulty_level)
    fallback_level = _normalize_difficulty_label(fallback_level)
    rows = _get_all_difficulty_rows()

    exact = []
    fallback = []

    for row in rows:
        row_level = _derive_row_difficulty_level(row)

        if row_level == target:
            exact.append(row)
        else:
            fallback.append((row_level, row))

    if exact:
        best = dict(exact[0])
        best["_difficulty_match_reason"] = "exact_label"
        best["_difficulty_match_confidence"] = "high"
        return enrich_rag_chunk(best)

    fallback_sorted = sorted(
        fallback,
        key=lambda x: 0 if x[0] == fallback_level else 1
    )
    if fallback_sorted:
        best = dict(fallback_sorted[0][1])
        best["_difficulty_match_reason"] = "fallback_default"
        best["_difficulty_match_confidence"] = "low"
        return enrich_rag_chunk(best)

    return enrich_rag_chunk({
        "chunk_type": "difficulty_level",
        "difficulty_level": target or fallback_level,
        "level_name": target or fallback_level,
        "level_id": f"level_{target or fallback_level}",
        "mode_usage": ["mode_1_only"],
        "payload": {
            "level_name": target or fallback_level,
            "interaction_constraints": {},
        },
        "_difficulty_match_reason": "no_difficulty_found",
        "_difficulty_match_confidence": "none",
    })


# ------------------------------------------------------------
# STEP 13 — Deterministic process retrieval
# ------------------------------------------------------------
PROCESS_CHUNK_TYPES_MODE1 = [
    "question_engine",
    "interaction_rules_general",
    "interaction_rules_mode_1",
    "scientific_compliance",
    "conversation_context",
]

PROCESS_CHUNK_TYPES_MODE2 = [
    "visit_flow",
    "question_engine",
    "interaction_rules_general",
    "interaction_rules_delegate",
    "scientific_compliance",
    "conversation_context",
]


def _is_process_row(row):
    return _row_matches_family(row, "process")


def _mode_to_usage(mode):
    mode_norm = _normalize_text_for_match(mode)
    if mode_norm == "simulation":
        return "mode_1"
    return "mode_2"


def _canonical_mode_token(token: str) -> str:
    t = _normalize_text_for_match(token)
    t = t.replace(" ", "").replace("-", "_")

    aliases = {
        "mode1": "mode_1",
        "mode_1": "mode_1",
        "mode2": "mode_2",
        "mode_2": "mode_2",
        "mode1only": "mode_1_only",
        "mode_1_only": "mode_1_only",
        "mode2only": "mode_2_only",
        "mode_2_only": "mode_2_only",
        "mode1context": "mode_1_context",
        "mode_1_context": "mode_1_context",
        "mode2strategy": "mode_2_strategy",
        "mode_2_strategy": "mode_2_strategy",
        "mode2endonly": "mode_2_end_only",
        "mode_2_end_only": "mode_2_end_only",
    }
    return aliases.get(t, t)


def _normalize_mode_usage(mode_usage):
    if isinstance(mode_usage, str):
        mode_usage = [mode_usage]
    if not isinstance(mode_usage, list):
        return set()

    normalized = set()
    for item in mode_usage:
        token = _canonical_mode_token(item)
        if token:
            normalized.add(token)
    return normalized


def _is_mode_compatible(row, mode, include_post_interaction=False):
    current = _mode_to_usage(mode)
    chunk_type = normalize_chunk_type(row.get("chunk_type"))
    normalized = _normalize_mode_usage(row.get("mode_usage"))

    if chunk_type == "post_interaction_rules":
        return (
            current == "mode_2"
            and include_post_interaction
            and (
                "mode_2_end_only" in normalized
                or "mode_2_only" in normalized
                or "mode_2" in normalized
                or not normalized
            )
        )

    # FIX IMPORTANT: shared backbone chunks are allowed in both modes
    if chunk_type in {
    "question_engine",
    "interaction_rules_general",
    "scientific_compliance",
    "conversation_context",
    }:
        return True
    

    if chunk_type == "visit_flow":
        return current == "mode_2"

    if current in normalized:
        return True

    if current == "mode_1" and (
        "mode_1_only" in normalized or
        "mode_1_context" in normalized
    ):
        return True

    if current == "mode_2" and (
        "mode_2_only" in normalized or
        "mode_2_strategy" in normalized
    ):
        return True

    return False


def _get_first_process_chunk_by_type(chunk_type, mode, include_post_interaction=False):
    ids = ROWS_BY_CHUNK_TYPE.get(normalize_chunk_type(chunk_type), [])
    for idx in ids:
        row = ALL_RAG_ROWS[idx]
        if not _is_process_row(row):
            continue
        if not _is_mode_compatible(row, mode, include_post_interaction=include_post_interaction):
            continue

        result = dict(row)
        result["_row_idx"] = int(idx)
        result["_score"] = None
        return result
    return None


def _normalize_specialty(value: str) -> str:
    return _normalize_text_for_match(value)


RAW_DOMAIN_TO_SCENARIO_SPECIALTIES = {
    "cardiologie": ["Médecine générale"],
    "dentaire": ["Médecine générale"],
    "dermatologie": ["Médecine générale"],
    "gastro-entérologie": ["Médecine générale"],
    "gastro enterologie": ["Médecine générale"],
    "gastro-enterologie": ["Médecine générale"],
    "gastro entérologie": ["Médecine générale"],
    "gynécologie": ["Gynécologie", "Médecine générale"],
    "gynecologie": ["Gynécologie", "Médecine générale"],
    "gériatrie": ["Médecine générale"],
    "geriatrie": ["Médecine générale"],
    "médecine générale": ["Médecine générale"],
    "medecine generale": ["Médecine générale"],
    "nutritionniste": ["Médecine générale"],
    "pédiatrie": ["Pédiatrie", "Médecine générale"],
    "pediatrie": ["Pédiatrie", "Médecine générale"],
    "respiratoire / orl": ["ORL", "Pédiatrie", "Médecine générale"],
    "respiratoire orl": ["ORL", "Pédiatrie", "Médecine générale"],
    "orl": ["ORL", "Médecine générale"],
}

DOMAIN_TO_SCENARIO_SPECIALTIES = {
    _normalize_specialty(k): [_normalize_specialty(v) for v in vals]
    for k, vals in RAW_DOMAIN_TO_SCENARIO_SPECIALTIES.items()
}


def _get_scenario_rows_for_mode1_by_specialty(specialite: str = None) -> list:
    specialite_norm = _normalize_specialty(specialite)
    medecine_generale_norm = _normalize_specialty("Médecine générale")

    candidate_specialties = DOMAIN_TO_SCENARIO_SPECIALTIES.get(
        specialite_norm,
        [medecine_generale_norm]
    )

    scenario_ids = []

    for idx in _resolve_family_candidate_ids("scenario"):
        row = ALL_RAG_ROWS[idx]
        if normalize_chunk_type(row.get("chunk_type")) != "scenario_full":
            continue

        payload = get_chunk_structured_data(row)
        target_specialties = payload.get("target_specialties", []) if isinstance(payload, dict) else []

        target_specialties_norm = {
            _normalize_specialty(x)
            for x in target_specialties
            if str(x).strip()
        }

        if any(cs in target_specialties_norm for cs in candidate_specialties):
            scenario_ids.append(idx)

    if not scenario_ids:
        for idx in _resolve_family_candidate_ids("scenario"):
            row = ALL_RAG_ROWS[idx]
            if normalize_chunk_type(row.get("chunk_type")) != "scenario_full":
                continue

            payload = get_chunk_structured_data(row)
            target_specialties = payload.get("target_specialties", []) if isinstance(payload, dict) else []

            target_specialties_norm = {
                _normalize_specialty(x)
                for x in target_specialties
                if str(x).strip()
            }

            if medecine_generale_norm in target_specialties_norm:
                scenario_ids.append(idx)

    if not scenario_ids:
        for idx in _resolve_family_candidate_ids("scenario"):
            row = ALL_RAG_ROWS[idx]
            if normalize_chunk_type(row.get("chunk_type")) == "scenario_full":
                scenario_ids.append(idx)

    return sorted(set(scenario_ids))


def _query_mentions_product_id(query_text: str):
    q = _normalize_text_for_match(query_text)
    if not q:
        return ""

    for pid in ROWS_BY_PRODUCT_ID.keys():
        pid_norm = _normalize_text_for_match(pid)
        if pid_norm and pid_norm in q:
            return pid
    return ""


def _score_mode1_scenario_candidate(row, query_text: str, specialite: str = None):
    payload = get_chunk_structured_data(row)
    title = _normalize_text_for_match(
        row.get("product_name")
        or row.get("title")
        or payload.get("title")
    )
    product_id = _normalize_text_for_match(row.get("product_id"))
    q = _normalize_text_for_match(query_text)
    sp = _normalize_specialty(specialite)

    score = 0

    if product_id and product_id in q:
        score += 120

    if title:
        title_tokens = set(title.split())
        q_tokens = set(q.split())
        overlap = len(title_tokens & q_tokens)
        score += overlap * 12

        if title in q or q in title:
            score += 25

    target_specialties = {_normalize_specialty(x) for x in payload.get("target_specialties", [])}
    if sp and sp in target_specialties:
        score += 20

    qs = payload.get("discovery_questions", [])
    objs = payload.get("objections", [])
    if isinstance(qs, list):
        score += min(len(qs), 3) * 3
    if isinstance(objs, list):
        score += min(len(objs), 3) * 2

    return score


def _filter_by_medical_context(rows, query_text):
    q = _normalize_text_for_match(query_text)
    if not q or not rows:
        return rows

    keyword_groups = {
        "toux": ["toux", "gorge", "respiratoire", "sirop", "irritation"],
        "peau": ["creme", "peau", "mamelon", "allaitement", "derm", "irrites"],
        "allaitement": ["allaitement", "post partum", "lactation"],
        "grossesse": ["grossesse", "enceinte", "trimestre", "preconception"],
        "fatigue": ["fatigue", "energie", "tonus"],
    }

    active_terms = set()
    for _, vals in keyword_groups.items():
        if any(v in q for v in vals):
            active_terms.update(vals)

    if not active_terms:
        return rows

    filtered = []
    for row in rows:
        blob = " ".join([
            str(row.get("product_name") or ""),
            str(row.get("product_id") or ""),
            str(row.get("title") or ""),
            str(get_chunk_display_text(row) or ""),
            str(get_chunk_embedding_support_text(row) or ""),
        ]).lower()

        if any(term in blob for term in active_terms):
            filtered.append(row)

    return filtered if filtered else rows


def get_scenario_context_mode1(user_query: str, specialite: str = None, top_k: int = 3):
    candidate_ids = _get_scenario_rows_for_mode1_by_specialty(specialite)

    if not candidate_ids:
        return _build_empty_scenario(
            product_id=None,
            product_name=None,
            reason="no_mode1_candidate_found",
            confidence="none"
        )

    query_text = str(user_query or "").strip()

    if not query_text:
        first_row = dict(ALL_RAG_ROWS[candidate_ids[0]])
        first_row["_row_idx"] = int(candidate_ids[0])
        first_row["_score"] = None
        first_row["_scenario_match_reason"] = "specialty_fallback_no_query"
        first_row["_scenario_match_confidence"] = "medium"
        return enrich_rag_chunk(first_row)

    mentioned_pid = _query_mentions_product_id(query_text)
    if mentioned_pid:
        exact_rows = _find_scenario_rows_by_exact_product_id(mentioned_pid, candidate_ids=candidate_ids)
        if exact_rows:
            best = dict(exact_rows[0])
            best["_scenario_match_reason"] = "mode1_exact_product_id_in_query"
            best["_scenario_match_confidence"] = "high"
            return enrich_rag_chunk(best)

    candidate_rows = []
    for idx in candidate_ids:
        row = dict(ALL_RAG_ROWS[idx])
        row["_row_idx"] = int(idx)
        row["_score"] = None
        row["_heuristic_score"] = _score_mode1_scenario_candidate(row, query_text, specialite=specialite)
        candidate_rows.append(row)

    candidate_rows = _filter_by_medical_context(candidate_rows, query_text)

    heuristic_sorted = sorted(candidate_rows, key=lambda r: r.get("_heuristic_score", 0), reverse=True)
    if heuristic_sorted and heuristic_sorted[0].get("_heuristic_score", 0) >= 40:
        best = dict(heuristic_sorted[0])
        best["_scenario_match_reason"] = "mode1_heuristic_product_context"
        best["_scenario_match_confidence"] = "medium_high"
        return enrich_rag_chunk(best)

    enriched_query = f"{query_text} {specialite or ''} simulation medecin".strip()

    chunks = _search_in_subset(
        user_query=enriched_query,
        candidate_ids=[r["_row_idx"] for r in candidate_rows] if candidate_rows else candidate_ids,
        top_k=top_k,
        min_score=None
    )

    chunks = _filter_by_medical_context(chunks, query_text)

    if chunks:
        rescored = []
        for c in chunks:
            cc = dict(c)
            cc["_heuristic_score"] = _score_mode1_scenario_candidate(cc, query_text, specialite=specialite)
            combined = float(cc.get("_score") or 0.0) + (cc["_heuristic_score"] / 100.0)
            cc["_combined_score"] = combined
            rescored.append(cc)

        rescored = sorted(rescored, key=lambda x: x["_combined_score"], reverse=True)
        best = dict(rescored[0])
        best["_scenario_match_reason"] = "specialty_then_dense_plus_heuristic"
        best["_scenario_match_confidence"] = "medium"
        return enrich_rag_chunk(best)

    first_row = dict(ALL_RAG_ROWS[candidate_ids[0]])
    first_row["_row_idx"] = int(candidate_ids[0])
    first_row["_score"] = None
    first_row["_scenario_match_reason"] = "specialty_candidate_fallback"
    first_row["_scenario_match_confidence"] = "low"
    return enrich_rag_chunk(first_row)


def get_process_context(mode, include_post_interaction=False):
    if str(mode).strip().lower() == "simulation":
        allowed = list(PROCESS_CHUNK_TYPES_MODE1)
    else:
        allowed = list(PROCESS_CHUNK_TYPES_MODE2)

    if include_post_interaction and "post_interaction_rules" not in allowed:
        allowed.append("post_interaction_rules")

    results = []
    for ct in allowed:
        chunk = _get_first_process_chunk_by_type(
            ct,
            mode=mode,
            include_post_interaction=include_post_interaction,
        )
        if chunk:
            results.append(enrich_rag_chunk(chunk))

    return results


# ------------------------------------------------------------
# STEP 14 — Session assembler
# ------------------------------------------------------------
def _scenario_has_business_content(scenario_chunk):
    payload = get_scenario_payload(scenario_chunk)
    if not isinstance(payload, dict):
        return False

    return bool(
        payload.get("core_message")
        or payload.get("discovery_questions")
        or payload.get("objections")
        or payload.get("argumentation_axes")
    )


def _enrich_session_coherence(scenario, difficulty, process_chunks):
    scenario_data = get_chunk_structured_data(scenario)
    constraints = _extract_difficulty_constraints(difficulty)

    chunk_types = [normalize_chunk_type(c.get("chunk_type")) for c in (process_chunks or [])]

    return {
        "has_visit_flow": "visit_flow" in chunk_types,
        "scenario_has_business_content": bool(
            isinstance(scenario_data, dict) and (
                scenario_data.get("discovery_questions")
                or scenario_data.get("objections")
                or scenario_data.get("core_message")
            )
        ),
        "difficulty_has_constraints": bool(constraints),
        "coupled_by_rag": bool(
            constraints and
            isinstance(scenario_data, dict) and
            scenario_data.get("discovery_questions") and
            "visit_flow" in chunk_types
        )
    }


def get_session_context(
    mode,
    user_query="",
    product_id=None,
    specialite=None,
    difficulty_level=None,
    include_post_interaction=False
):
    if str(mode).strip().lower() == "simulation":
        scenario = get_scenario_context_mode1(user_query=user_query, specialite=specialite, top_k=5)
        difficulty = get_difficulty_context(difficulty_level or "debutant")
    else:
        scenario = get_scenario_context(
            user_query=user_query,
            product_id=product_id,
            allow_generic_fallback=True,
        )
        difficulty = None

    process = get_process_context(mode=mode, include_post_interaction=include_post_interaction)

    coherence = _enrich_session_coherence(scenario, difficulty, process) if difficulty else {
        "has_visit_flow": any(normalize_chunk_type(x.get("chunk_type")) == "visit_flow" for x in process),
        "scenario_has_business_content": _scenario_has_business_content(scenario),
        "difficulty_has_constraints": None,
        "coupled_by_rag": None,
    }

    session = {
        "mode": mode,
        "specialite": specialite,
        "user_query": user_query,
        "product_id": product_id,
        "scenario": scenario,
        "difficulty": difficulty,
        "process": process,
        "coherence": coherence,
    }

    return session





# ============================================================
# RAG — Fonctions difficulty (source unique : rag_difficulty_chunks)
# Source riche : difficulty_chunks_with_embedding_text.json
# chargé en cell 22. level_name + payload complets garantis.
# ============================================================

def get_difficulty_level_from_rag(level_name: str) -> dict:
    """
    Retourne le payload complet d'un niveau de difficulté.
    Source : rag_difficulty_chunks (difficulty_chunks_with_embedding_text.json).

    Args:
        level_name: "debutant" | "junior" | "confirme" | "expert"
    Returns:
        payload dict (hcp_profile, evaluation_reference, etc.) ou {}.
    """
    level_clean = (level_name or "").strip().lower()
    for chunk in rag_difficulty_chunks:
        if chunk.get("level_name", "").lower() == level_clean:
            return chunk.get("payload", {})
    return {}


# ── Mapping interaction_constraints → indicateurs NA par niveau ────────────
# Règle métier VITAL SA :
#   debutant : pas de gestion du temps, pas d'objections complexes, pas de preuves avancées
#   junior   : pas de gestion du temps, pas de questions scientifiques complexes
#   confirme : tous indicateurs applicables (objections complexes, gestion temps)
#   expert   : idem confirme + indicators de résilience terrain
#
# Cette table est le MAPPING OFFICIEL entre les interaction_constraints du RAG
# et les indicateurs du competencies_framework_v2.json.
# Elle est utilisée par _get_na_indicators() via get_difficulty_scoring_context_from_rag().
_DIFFICULTY_NA_MAP = {
    # ══════════════════════════════════════════════════════════════════════
    # Table complète des indicateurs N/A par niveau VITAL SA
    # Source : competencies_framework_v2.json — marqueurs (Junior+), (Confirmé+), (Expert)
    # Règle : un indicateur est N/A si le niveau cible est inférieur au prérequis
    # ══════════════════════════════════════════════════════════════════════
    "debutant": {
        # ── Indicateurs (Junior+) → N/A pour débutant ──────────────────
        "not_applicable": [
            # ouverture : gestion refus/urgence = Junior+
            "ouv_04",
            # gestion_du_temps : bascule Flash = Junior+, reprise post-interruption = Confirmé+
            "temps_01", "temps_02", "temps_03",
            # sondage : relance = Junior+, questions structurées S→P→C = Confirmé+
            "sond_03", "sond_04",
            # écoute active : reformulation = Junior+, adaptation = Confirmé+, implicite = Expert
            "ecoute_02", "ecoute_03", "ecoute_04",
            # synthèse : anticipation objections = Confirmé+
            "synth_03",
            # argumentation : conseil usage/posologie évolué = évalué mais allégé ; limites = Confirmé+
            "arg_05",
            # preuves : prudence formulée = basique OK mais volume limité
            "preuv_03",   # partage source = Expert
            # objections : clarification = Junior+ (A-C-R-V complet) ; réponse factuellement complète, validation, différenciation = Junior+/Confirmé+
            "obj_02", "obj_03", "obj_04", "obj_05",
            # adaptation :
            # adapt_01 : FIX-3 retiré de débutant — APPLICABLE (framework: "Faible adaptation" → score 0)
            # adapt_02 = SONCAS = Junior+
            # adapt_03 = choix args selon profil = Confirmé+
            "adapt_02", "adapt_03",
            # closing : engagement mesurable = Junior+ ; signal BIP = Junior+ ; plan suivi = Expert
            "clos_02", "clos_03", "clos_04",
            # CRM : objections dans CRM = Junior+ ; typology = Confirmé+
            "crm_02", "crm_03",
            # conformite : "je vérifie" proprement = Junior+
            "conf_03",
            # résilience :
            # resil_01 : FIX-2 retiré de débutant — APPLICABLE (framework: "Perturbé par interruption" → score 0)
            # resil_02 = reprise post-interruption = Junior+
            # resil_03 = retournement = Expert
            "resil_02", "resil_03",
        ],
    },
    "junior": {
        # ── Indicateurs (Confirmé+) ou (Expert) → N/A pour junior ──────
        "not_applicable": [
            # gestion_du_temps : tous N/A pour junior
            # temps_01 = durée respectée : junior commence à gérer le temps → N/A (évalué confirmé+)
            # temps_02 = bascule Flash : Confirmé+
            # temps_03 = reprise post-interruption : Confirmé+
            # FIX-1 : temps_01 retiré de junior — APPLICABLE (framework: "Bascule Flash/Standard")
            "temps_02", "temps_03",
            # sondage : questions structurées S→P→C = Confirmé+
            "sond_04",
            # écoute : adaptation selon réponses = Confirmé+ ; implicite = Expert
            "ecoute_03", "ecoute_04",
            # synthèse : anticipation objections = Confirmé+
            "synth_03",
            # argumentation : limites/cas non-indiqués = Confirmé+
            "arg_05",
            # preuves : partage source = Expert
            "preuv_03",
            # objections : différenciation type = Confirmé+
            "obj_05",
            # adaptation : choix args selon profil = Confirmé+
            "adapt_03",
            # closing : plan suivi cycle long = Expert
            "clos_04",
            # CRM : typology médecin = Confirmé+
            "crm_03",
            # résilience : retournement situation hostile = Expert
            "resil_02", "resil_03",
        ],
    },
    "confirme": {
        # ── Indicateurs (Expert) → N/A pour confirmé ───────────────────
        "not_applicable": [
            # écoute : captation signaux implicites = Expert
            "ecoute_04",
            # preuves : partage source/référence = Expert
            "preuv_03",
            # closing : plan suivi cycle long = Expert
            "clos_04",
            # résilience : retournement situation hostile = Expert
            "resil_03",
        ],
    },
    "expert": {
        # ── Tout est évaluable — aucun indicateur N/A pour expert ──────
        "not_applicable": [],
    },
}


def get_difficulty_scoring_context_from_rag(level_name: str) -> dict:
    """
    [FIX v11] Reconstruit le scoring_context d'un niveau depuis le RAG.

    CORRECTIONS vs version précédente :
      - applicable_indicators : maintenant calculé depuis le framework complet
        MOINS les indicateurs not_applicable du niveau (via _DIFFICULTY_NA_MAP)
      - not_applicable_indicators : rempli depuis _DIFFICULTY_NA_MAP[level]
      - interaction_constraints : exposé complet pour injection dans le prompt encodeur
      - knowledge_scope : exposé pour contexte depth attendu
      - Tolérance et priorités calculées depuis evaluation_reference + rubric

    Args:
        level_name: "debutant" | "junior" | "confirme" | "expert"
    Returns:
        {
          "applicable_indicators"     : [list of applicable indicator ids],
          "not_applicable_indicators" : [list of N/A indicator ids for this level],
          "priority_competencies"     : [...],
          "tolerance_note"            : "...",
          "evaluation_reference"      : {...},
          "interaction_constraints"   : {...},   # ← min/max questions, objections, preuves
          "knowledge_scope"           : {...},   # ← profondeur scientifique attendue
          "hcp_expected_behavior"     : [...],   # ← comportement HCP simulé attendu
        }
    ou {} si niveau non trouvé.
    """
    level_clean = (level_name or "").strip().lower()
    payload = {}
    for chunk in rag_difficulty_chunks:
        if chunk.get("level_name", "").lower() == level_clean:
            payload = chunk.get("payload", {})
            break

    if not payload:
        return {}

    eval_ref       = payload.get("evaluation_reference", {})
    interaction    = payload.get("interaction_constraints", {})
    knowledge_sc   = payload.get("knowledge_scope", {})
    hcp_behavior   = payload.get("hcp_expected_behavior", [])

    # ── Indicateurs connus pour dériver applicable / not_applicable sans charger Agent 2b ──
    _HARDCODED_INDICATOR_IDS = {
        # ── Inventaire COMPLET des 50 indicateurs de competencies_framework_v2 ──
        # Source : competencies_framework_v2.json — mise à jour si le framework évolue.
        # preparation_objectif_plan
        "prep_01", "prep_02", "prep_03",
        # ouverture_permission_instant_zero
        "ouv_01", "ouv_02", "ouv_03", "ouv_04",
        # gestion_du_temps
        "temps_01", "temps_02", "temps_03",
        # sondage_questions
        "sond_01", "sond_02", "sond_03", "sond_04",
        # ecoute_active
        "ecoute_01", "ecoute_02", "ecoute_03", "ecoute_04",
        # synthese_qare
        "synth_01", "synth_02", "synth_03",
        # argumentation_structure
        "arg_01", "arg_02", "arg_03", "arg_04", "arg_05",
        # preuves_credibilite
        "preuv_01", "preuv_02", "preuv_03",
        # gestion_objections
        "obj_01", "obj_02", "obj_03", "obj_04", "obj_05",
        # adaptation_au_profil_medecin
        "adapt_01", "adapt_02", "adapt_03",
        # closing_engagement
        "clos_01", "clos_02", "clos_03", "clos_04",
        # crm_tracabilite
        "crm_01", "crm_02", "crm_03",
        # conformite_prudence
        "conf_01", "conf_02", "conf_03",
        # resilience_terrain
        "resil_01", "resil_02", "resil_03",
    }

    # RAG pur : aucun chargement des datasets Agent 2b ici.
    # L'inventaire ci-dessous sert uniquement de fallback structurel pour exposer
    # le contexte de difficulté si un agent en a besoin.
    all_indicator_ids = set(_HARDCODED_INDICATOR_IDS)

    # ── Calculer not_applicable depuis la table métier ───────────────────────
    na_from_map = set(_DIFFICULTY_NA_MAP.get(level_clean, {}).get("not_applicable", []))

    # ── Calculer applicable = tous - not_applicable ──────────────────────────
    if all_indicator_ids:
        applicable = sorted(all_indicator_ids - na_from_map)
    else:
        # Fallback si framework non encore chargé : retourner [] 
        # ScoringAgent._get_na_indicators utilisera explicit_na uniquement
        applicable = []

    # Agent 2b calculera les vraies priorités depuis app/data/Scoring.
    # Ici on garde RAG pur, donc pas de lecture scoring_rubric_agent.json.
    priority_competencies = []

    # ── Construire tolerance_note depuis evaluation_reference ─────────────────
    tolerance_parts = []
    for k, v in eval_ref.items():
        tolerance_parts.append(f"{k}: {v}")
    tolerance_note = " | ".join(tolerance_parts) if tolerance_parts else ""

    return {
        "applicable_indicators"     : applicable,
        "not_applicable_indicators" : sorted(na_from_map),
        "priority_competencies"     : priority_competencies,
        "tolerance_note"            : tolerance_note,
        "evaluation_reference"      : eval_ref,
        "interaction_constraints"   : interaction,    # ← FIX : exposé pour encodeur
        "knowledge_scope"           : knowledge_sc,   # ← FIX : profondeur scientifique
        "hcp_expected_behavior"     : hcp_behavior,   # ← FIX : comportement HCP attendu
    }


def build_difficulty_levels_dict_from_rag() -> dict:
    """
    Reconstruit {difficulty_levels: [...]} depuis rag_difficulty_chunks.
    Source : difficulty_chunks_with_embedding_text.json (chargé en cell 22).
    Garantit level_name + payload complets.
    """
    levels = []
    for chunk in rag_difficulty_chunks:
        level_name = chunk.get("level_name", "")
        if not level_name:
            continue
        payload = chunk.get("payload", {})
        level_entry = {
            "level_id"  : chunk.get("level_id", f"level_{level_name}"),
            "level_name": level_name,
            **payload,
        }
        levels.append(level_entry)
    return {
        "document_type"    : "difficulty_levels",
        "source"           : "rag_difficulty_chunks",
        "difficulty_levels": levels,
    }


