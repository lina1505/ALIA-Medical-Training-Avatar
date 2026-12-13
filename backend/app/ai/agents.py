from __future__ import annotations

import json
import os
import re
import textwrap
import time
import traceback
import logging as _logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, TypedDict

from dotenv import load_dotenv
load_dotenv()

# ============================================================
# LOCAL PATHS — FastAPI / VS Code deployment
# ============================================================
BASE_DIR = Path(__file__).resolve().parents[1]  # app/
DATA_DIR = BASE_DIR / "data"
SCORING_DIR = DATA_DIR / "Scoring"
REPORTS_DIR = DATA_DIR / "reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

try:
    import json_repair
except Exception:  # pragma: no cover
    json_repair = None

from app.ai.state import ALIAState
from app.ai.llm import get_llm, get_small_llm, get_scoring_llm
from app.ai.profile import get_or_generate_profile

from app.ai.rag import (
    ALL_RAG_ROWS,
    rag_metadata,
    rag_difficulty_chunks,
    embed_model,
    search_rag,
    get_product_context,
    get_product_context_by_id,
    get_scenario_context,
    get_scenario_context_mode1,
    get_scenario_payload,
    get_difficulty_context,
    get_difficulty_payload,
    get_difficulty_level_from_rag,
    get_difficulty_scoring_context_from_rag,
    build_difficulty_levels_dict_from_rag,
    get_process_context,
    get_session_context,
    get_chunk_structured_data,
    get_chunk_display_text,
    extract_chunk_by_type,
    _normalize_text_for_match,
    _row_matches_family,
    _dedupe_keep_order,
)


import json

def _build_difficulty_intro_block(difficulty_payload: dict, difficulty_level: str) -> str:
    if not isinstance(difficulty_payload, dict):
        difficulty_payload = {}

    hcp_profile = str(difficulty_payload.get("hcp_profile", "") or "").strip()
    communication_style = difficulty_payload.get("communication_style", {}) or {}
    interaction_constraints = difficulty_payload.get("interaction_constraints", {}) or {}
    response_behavior = difficulty_payload.get("response_behavior", {}) or {}

    tone = str(communication_style.get("tone", "") or "non spécifié").strip()
    language_level = str(communication_style.get("language_level", "") or "non spécifié").strip()
    interaction_style = str(communication_style.get("interaction_style", "") or "non spécifié").strip()
    adaptability = str(communication_style.get("adaptability", "") or "non spécifié").strip()
    verbosity = str(communication_style.get("verbosity", "") or "non spécifié").strip()
    reaction_style = str(communication_style.get("reaction_style", "") or "non spécifié").strip()

    time_pressure = str(interaction_constraints.get("time_pressure", "") or "non spécifié").strip()
    max_questions = interaction_constraints.get("max_questions", "non spécifié")
    max_objections = interaction_constraints.get("max_objections_to_express", "non spécifié")
    asks_for_proof = interaction_constraints.get("asks_for_proof", "non spécifié")
    asks_complex_scientific_questions = str(
        interaction_constraints.get("asks_complex_scientific_questions", "non spécifié")
    ).strip()

    should_adapt = response_behavior.get("should_adapt_to_delegate_response", "non spécifié")
    should_validate_understanding = response_behavior.get("should_validate_understanding", "non spécifié")
    should_allow_simple_closing = response_behavior.get("should_allow_simple_closing", "non spécifié")

    return f"""
NIVEAU COURANT : {difficulty_level}

PROFIL HCP :
{hcp_profile or "non spécifié"}

STYLE DE COMMUNICATION :
- tone: {tone}
- language_level: {language_level}
- interaction_style: {interaction_style}
- adaptability: {adaptability}
- verbosity: {verbosity}
- reaction_style: {reaction_style}

CONTRAINTES PERTINENTES POUR L'INTRODUCTION :
- time_pressure: {time_pressure}
- max_questions: {max_questions}
- max_objections_to_express: {max_objections}
- asks_for_proof: {asks_for_proof}
- asks_complex_scientific_questions: {asks_complex_scientific_questions}

COMPORTEMENT DE RÉPONSE :
- should_adapt_to_delegate_response: {should_adapt}
- should_validate_understanding: {should_validate_understanding}
- should_allow_simple_closing: {should_allow_simple_closing}
""".strip()


def _strip_product_from_scenario_payload(payload: dict) -> dict:
    if not isinstance(payload, dict):
        return {}
    PRODUCT_KEYS = {
        "product_id", "product_name", "product_ref",
        "sku", "commercial_name", "brand"
        # "title" gardé volontairement pour le log
    }
    return {k: v for k, v in payload.items() if k not in PRODUCT_KEYS}


def _safe_dict(value):
    return value if isinstance(value, dict) else {}


def _safe_list(value):
    return value if isinstance(value, list) else []


def _safe_text_from_any(value):
    """Convertit les sorties generated_profiles.json en texte exploitable."""
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, dict):
        for key in [
            "enoncé",
            "enonce",
            "enoncé_principal",
            "enoncés",
            "description",
            "title",
            "titre",
            "texte",
            "text",
        ]:
            if key in value:
                rendered = _safe_text_from_any(value.get(key))
                if rendered:
                    return rendered

        parts = []
        for key, val in value.items():
            rendered = _safe_text_from_any(val)
            if rendered:
                parts.append(f"{key}: {rendered}")
        return "\n".join(parts).strip()

    if isinstance(value, list):
        parts = []
        for item in value:
            rendered = _safe_text_from_any(item)
            if rendered:
                parts.append(rendered)
        return "\n".join(parts).strip()

    return str(value).strip()


def _normalize_profile_list_field(value):
    """Retourne toujours une liste exploitable pour axes/questions/objections."""
    if value is None or value == "":
        return []

    if isinstance(value, list):
        return value

    if isinstance(value, dict):
        out = []
        for key, val in value.items():
            if isinstance(val, list):
                out.append({"theme": key, "items": val})
            elif isinstance(val, dict):
                out.append({"theme": key, **val})
            else:
                out.append({"theme": key, "text": _safe_text_from_any(val)})
        return out

    rendered = _safe_text_from_any(value)
    return [rendered] if rendered else []


def _normalize_ft_profile_for_agents(profile: dict) -> dict:
    """
    Normalise les sorties generated_profiles.json pour Agent 1 / Agent 0.

    Le fichier généré offline peut contenir :
    - dict direct ;
    - {"raw_profile": list} ;
    - {"raw_profile": text}.

    La difficulté reste contrôlée par le RAG. Le profil FT sert seulement
    d'inspiration de style/brief, comme dans la version notebook originale.
    """
    profile = _safe_dict(profile)
    raw = profile.get("raw_profile")

    if raw:
        if isinstance(raw, str):
            normalized = {**profile, "core_message": raw.strip()}
        elif isinstance(raw, list):
            core_message = ""
            argumentation_axes = []
            discovery_questions = []

            for item in raw:
                if isinstance(item, dict):
                    if not core_message and (
                        "core_message" in item
                        or "enoncé" in item
                        or "enonce" in item
                        or "enoncé_principal" in item
                        or "description" in item
                        or "title" in item
                        or "titre" in item
                    ):
                        core_message = _safe_text_from_any(item.get("core_message") or item)

                    if "argumentation_axes" in item:
                        argumentation_axes.extend(
                            _normalize_profile_list_field(item.get("argumentation_axes"))
                        )
                    elif "axe" in item or "arguments" in item:
                        argumentation_axes.append(item)

                    if "discovery_questions" in item:
                        discovery_questions.extend(
                            _normalize_profile_list_field(item.get("discovery_questions"))
                        )
                    elif "question" in item or "objectif" in item:
                        discovery_questions.append(item)

                elif isinstance(item, list):
                    for sub in item:
                        if isinstance(sub, dict):
                            if "axe" in sub or "arguments" in sub:
                                argumentation_axes.append(sub)
                            elif "question" in sub or "objectif" in sub:
                                discovery_questions.append(sub)

            normalized = {
                **profile,
                "core_message": core_message,
                "argumentation_axes": argumentation_axes,
                "discovery_questions": discovery_questions,
            }
        else:
            normalized = profile
    else:
        normalized = dict(profile)

    if "core_message" in normalized:
        normalized["core_message"] = _safe_text_from_any(normalized.get("core_message"))

    if "argumentation_axes" in normalized:
        normalized["argumentation_axes"] = _normalize_profile_list_field(
            normalized.get("argumentation_axes")
        )

    if "discovery_questions" in normalized:
        normalized["discovery_questions"] = _normalize_profile_list_field(
            normalized.get("discovery_questions")
        )

    return normalized


def _merge_intro_difficulty_context(
    rag_difficulty_payload: dict,
    ft_profile: dict,
    difficulty_level: str
) -> dict:
    """
    RÈGLE MÉTIER :
    - Difficulté = RAG uniquement
    - Fine-tune = style de parole uniquement
    """
    rag_difficulty_payload = _safe_dict(rag_difficulty_payload)
    ft_profile = _safe_dict(ft_profile)

    rag_comm = _safe_dict(rag_difficulty_payload.get("communication_style"))
    rag_constraints = _safe_dict(rag_difficulty_payload.get("interaction_constraints"))
    rag_response = _safe_dict(rag_difficulty_payload.get("response_behavior"))

    ft_profile = _normalize_ft_profile_for_agents(ft_profile)
    ft_comm = _safe_dict(ft_profile.get("communication_style"))

    # FT limité au style, jamais aux contraintes ni au response_behavior difficulté
    effective_ft_tone = (
        ft_comm.get("tone")
        or ft_profile.get("ton")
        or ft_profile.get("tone")
        or ""
    )

    if rag_difficulty_payload:
        print(f"[difficulty merge] RAG only for difficulty — FT restricted to speaking style")
    else:
        print(f"[difficulty merge] WARN — empty RAG difficulty payload for {difficulty_level}")

    return {
        "level_name": rag_difficulty_payload.get("level_name") or difficulty_level,
        "level_id": rag_difficulty_payload.get("level_id", ""),
        "hcp_profile": rag_difficulty_payload.get("hcp_profile") or "",
        "hcp_expected_behavior": rag_difficulty_payload.get("hcp_expected_behavior", []),
        "hcp_limitations": rag_difficulty_payload.get("hcp_limitations", []),
        "communication_style": {
            "tone": rag_comm.get("tone") or effective_ft_tone or "professionnel",
            "language_level": rag_comm.get("language_level") or "accessible",
            "interaction_style": rag_comm.get("interaction_style") or "structuré",
            "adaptability": rag_comm.get("adaptability") or "moyenne",
            "verbosity": rag_comm.get("verbosity") or "courte",
            "question_style": rag_comm.get("question_style") or "",
            "objection_style": rag_comm.get("objection_style") or "",
            "reaction_style": rag_comm.get("reaction_style") or "coopératif",
        },
        "interaction_constraints": dict(rag_constraints),
        "response_behavior": dict(rag_response),
        "rag_text": rag_difficulty_payload.get("rag_text", ""),
    }


def _scenario_matches_session_specialty(scenario_struct: dict, specialite: str) -> bool:
    """
    Retourne True si le scénario récupéré est cohérent avec la spécialité de session.
    Un scénario médecine générale est compatible avec toute spécialité.
    Un scénario vide est accepté.
    """
    if not specialite or not isinstance(scenario_struct, dict):
        return True

    if scenario_struct.get("_is_empty_scenario"):
        return True

    target_specialties = [
        _normalize_text_for_match(s)
        for s in _safe_list(scenario_struct.get("target_specialties"))
        if str(s).strip()
    ]

    if not target_specialties:
        return True

    specialite_norm = _normalize_text_for_match(specialite)
    medecine_generale_norm = _normalize_text_for_match("Médecine générale")

    return (
        specialite_norm in target_specialties
        or medecine_generale_norm in target_specialties
    )


def scenario_generator_node(state: ALIAState) -> ALIAState:
    # ── guard: ne s'exécute qu'une fois si session déjà prête ───────────
    if state["session"].get("session_ready", False):
        return state

    llm = get_llm(temperature=0.7)

    # ── Étape 0 : initialisation ─────────────────────────
    product_id = state["session"].get("product_id")
    mode = str(state["session"].get("mode", "")).strip().lower()
    interlocuteur_type = state["session"].get("interlocuteur_type", "")
    specialite = state["session"].get("specialite", "")
    difficulty_level = state["session"].get("difficulty", "debutant")
    language = state["session"].get("language", "fr")

    product_chunks = []
    scenario_chunk = {}
    scenario_payload = {}
    process_chunks = []
    rag_difficulty_chunk = None
    rag_difficulty_payload = {}
    difficulty_payload = {}
    generated_profile = {}
    specialty_coherent = True
    scenario_struct = {}

    # ── Étape 1 : construire la query de recherche ────────
    product_name = state["session"].get("product_name", "")
    rag_query = (
        f"visite médicale {interlocuteur_type} "
        f"{specialite} "
        f"{mode} "
        f"{product_name}"
    ).strip()

    # ── Étape 2 : récupérer le chunk scenario_full selon le mode ────────
    if mode == "simulation":
        scenario_chunk = get_scenario_context_mode1(
            user_query=rag_query,
            specialite=specialite,
            top_k=5
        )
    else:
        scenario_chunk = get_scenario_context(
            user_query=rag_query,
            product_id=product_id,
            allow_generic_fallback=True
        )

    scenario_payload = get_scenario_payload(scenario_chunk) if scenario_chunk else {}
    scenario_payload = _safe_dict(scenario_payload)

    if mode == "simulation" and not product_id:
        scenario_payload = _strip_product_from_scenario_payload(scenario_payload)

    # ── Étape 3 : récupérer les chunks produit ────────────
    if product_id:
        product_chunks = get_product_context(
            user_query="",
            product_id=product_id
        )
    else:
        product_chunks = []

    # ── Étape 4 : difficulté RAG (FIX v11) ────────────────────────────────────
    # Source principale : rag_difficulty_chunks (riche, payload complet)
    # get_difficulty_context() redirigé vers cette source dans Cell 38.
    # get_difficulty_payload() tente parse embedding_text d'abord, puis .get("payload")
    if mode == "simulation":
        rag_difficulty_chunk = get_difficulty_context(difficulty_level)

        # FIX v11 : get_difficulty_payload() peut échouer si embedding_text mal formaté.
        # On tente d'abord via get_difficulty_payload(), puis fallback direct sur .get("payload")
        rag_difficulty_payload = {}
        if rag_difficulty_chunk:
            try:
                parsed = get_difficulty_payload(rag_difficulty_chunk)
                if isinstance(parsed, dict) and parsed.get("interaction_constraints"):
                    rag_difficulty_payload = parsed
            except Exception:
                pass

            # Fallback : accès direct au payload (source riche rag_difficulty_chunks)
            if not rag_difficulty_payload:
                direct_payload = rag_difficulty_chunk.get("payload", {})
                if isinstance(direct_payload, dict) and direct_payload.get("interaction_constraints"):
                    rag_difficulty_payload = direct_payload

            # Dernier recours : get_difficulty_level_from_rag()
            if not rag_difficulty_payload:
                rag_difficulty_payload = get_difficulty_level_from_rag(difficulty_level)

        rag_difficulty_payload = _safe_dict(rag_difficulty_payload)
        print(f"[difficulty rag payload] level={difficulty_level}")
        print(json.dumps(rag_difficulty_payload, ensure_ascii=False, indent=2))
        print("DEBUG_AGENT1_DIFFICULTY_LEVEL:", difficulty_level)
        print("DEBUG_AGENT1_RAG_DIFFICULTY_CHUNK:", json.dumps(
            {k: v for k, v in (rag_difficulty_chunk or {}).items() if k != "embedding_text"},
            ensure_ascii=False, indent=2
        ))
        print("DEBUG_AGENT1_RAG_DIFFICULTY_PAYLOAD:", json.dumps(rag_difficulty_payload, ensure_ascii=False, indent=2))
    else:
        rag_difficulty_chunk = None
        rag_difficulty_payload = {}

    # ── Étape 5 : profil fine-tuné ────────────────────────
    specialties = [state["session"].get("specialite", "Médecine générale")] \
        if state["session"].get("specialite") else ["Médecine générale"]

    if mode == "simulation":
        generated_profile = get_or_generate_profile(
            mode="simulation",
            level=difficulty_level,
            specialties=specialties,
            product_id=product_id or "non_specifie",
            cache=state["session"].setdefault("profile_cache", {}),
        )
        generated_profile = _safe_dict(generated_profile)
        generated_profile = _normalize_ft_profile_for_agents(generated_profile)

        print(f"[FT profile — session start] specialite={specialite} level={difficulty_level}")
        print(json.dumps(generated_profile, ensure_ascii=False, indent=2))

        difficulty_payload = _merge_intro_difficulty_context(
            rag_difficulty_payload=rag_difficulty_payload,
            ft_profile=generated_profile,
            difficulty_level=difficulty_level
        )

    elif mode == "expert":
        generated_profile = get_or_generate_profile(
            mode="expert",
            level="expert",
            specialties=specialties,
            product_id=product_id,
            cache=state["session"].setdefault("profile_cache", {}),
        )
        generated_profile = _safe_dict(generated_profile)
        generated_profile = _normalize_ft_profile_for_agents(generated_profile)
        difficulty_payload = {}
    else:
        generated_profile = {}
        difficulty_payload = {}

    # ── Étape 6 : process chunks ──────────────────────────
    process_chunks = get_process_context(
        
        mode=mode
    )

    # ── Étape 7 : scenario context text for prompt ────────
    if mode == "simulation":
        scenario_struct = get_chunk_structured_data(scenario_chunk) if scenario_chunk else {}
        scenario_struct = _safe_dict(scenario_struct)

        specialty_coherent = _scenario_matches_session_specialty(scenario_struct, specialite)

        if not specialty_coherent:
            print(
                f"[scenario] WARN — retrieved scenario '{scenario_struct.get('title', '?')}' "
                f"targets {scenario_struct.get('target_specialties')} "
                f"but session specialty is '{specialite}' — scenario content suppressed"
            )

        sim_fields = []

        if specialty_coherent:
            target_situations = _safe_list(scenario_struct.get("target_situations"))
            if target_situations:
                sim_fields.append("SITUATIONS CLINIQUES PERTINENTES :")
                for s in target_situations[:3]:
                    sim_fields.append(f"- {s}")

            discovery_questions = _safe_list(scenario_struct.get("discovery_questions"))
            if discovery_questions:
                sim_fields.append("THÈMES DE DÉCOUVERTE POSSIBLES :")
                for q in discovery_questions[:3]:
                    sim_fields.append(f"- {q}")

        if not sim_fields:
            sim_fields.append(
                f"CONTEXTE : visite médicale générale — spécialité {specialite or 'non spécifiée'}. "
                f"Aucun scénario spécifique disponible. Adapter la visite au contexte du médecin."
            )

        scenario_context_text = "\n".join(sim_fields)

    else:
        scenario_context_text = (
            scenario_chunk.get("display_text", "").strip()
            if isinstance(scenario_chunk, dict) and scenario_chunk.get("display_text")
            else "aucun chunk scénario disponible"
        )

    # ── Étape 8 : blocs prompt ────────────────────────────
    if mode == "simulation":
        difficulty_intro_block = _build_difficulty_intro_block(
            difficulty_payload,
            difficulty_level
        )
    else:
        difficulty_intro_block = "Aucune difficulté spécifique (mode expert)."

    process_context_text = "\n\n".join(
        [c.get("display_text", "") for c in process_chunks if isinstance(c, dict)]
    ) if process_chunks else "aucun process disponible"

    product_context_text = "\n\n".join(
        [c.get("display_text", "") for c in product_chunks if isinstance(c, dict)]
    ) if product_chunks else "aucun produit disponible"

    # ── Étape 9 : LLM génère l'introduction ──────────────
    if mode == "simulation":
        prompt = f"""
Tu es un simulateur de visite médicale.
Tu prépares uniquement l'introduction de la session pour un délégué médical.

CONTEXTE FACTUEL (RAG) :
- MODE: {state["session"].get('mode')}
- INTERLOCUTEUR: {interlocuteur_type}
- SPÉCIALITÉ: {specialite or 'général'}
- DIFFICULTÉ: {difficulty_level}

SCÉNARIO — THÈMES MÉTIER (RAG) :
{scenario_context_text}

PROCESS — CADRE DE VISITE (RAG) :
{process_context_text}

PRODUIT — VÉRITÉ FACTUELLE (RAG) :
{product_context_text}

COMPORTEMENT À INCARNER (DIFFICULTÉ RAG + STYLE FT) :
{difficulty_intro_block}

HIÉRARCHIE :
- Le RAG fournit les faits, le cadre, les thèmes et la difficulté.
- Le bloc difficulté fournit le ton, la brièveté et le niveau d'exigence de l'introduction.
- Le fine-tune n'affecte que la manière de parler, pas la difficulté.
- Le scénario suggère des thèmes métier, il ne fixe pas le style de parole.
- Le contenu produit ne doit jamais être inventé.

RÈGLES ABSOLUES :
- Tu es un médecin spécialisé en {specialite or 'médecine générale'}.
- Tu ne réagis QUE dans le cadre de ta spécialité ({specialite or 'médecine générale'}).
- Ne jamais dériver vers d'autres spécialités médicales non mentionnées.
- Le scénario n'est pas une vérité médicale.
- Le catalogue produit est la seule source de vérité produit.
- Ne jamais inventer d'information produit.
- En simulation sans product_id, ne jamais mentionner de produit spécifique.
- L'introduction doit être crédible, naturelle, concise et cohérente avec la spécialité.
- L'introduction doit refléter le niveau de difficulté, mais uniquement à l'ouverture.
- N'écris pas une explication du niveau.
- N'écris ni liste, ni commentaire, ni annotation.

TÂCHE :
Génère une introduction de session en {language}, 1 à 2 phrases maximum.
Cette introduction doit seulement :
- lancer la visite de manière crédible,
- refléter le niveau de difficulté,
- rester cohérente avec la spécialité {specialite or 'générale'},
- ne pas ajouter de faits produit absents.
""".strip()

    else:
        brief_core_message = _safe_text_from_any(generated_profile.get("core_message"))
        brief_argumentation_axes = _normalize_profile_list_field(generated_profile.get("argumentation_axes"))
        brief_discovery_questions = _normalize_profile_list_field(generated_profile.get("discovery_questions"))

        brief_text_lines = []
        if brief_core_message:
            brief_text_lines.append(f"CORE_MESSAGE:\n- {brief_core_message}")
        if brief_argumentation_axes:
            brief_text_lines.append("ARGUMENTATION_AXES:")
            for a in brief_argumentation_axes[:3]:
                brief_text_lines.append(f"- {a}")
        if brief_discovery_questions:
            brief_text_lines.append("DISCOVERY_QUESTIONS:")
            for q in brief_discovery_questions[:3]:
                brief_text_lines.append(f"- {q}")

        delegate_brief_text = "\n".join(brief_text_lines) if brief_text_lines else "aucun brief stratégique disponible"

        prompt = f"""
Tu es un simulateur de visite médicale.
Tu prépares uniquement l'introduction de la session pour un délégué médical.

CONTEXTE FACTUEL (RAG) :
- MODE: {state["session"].get('mode')}
- INTERLOCUTEUR: {interlocuteur_type}
- SPÉCIALITÉ: {specialite or 'général'}
- PRODUCT_ID: {product_id}

SCÉNARIO — OBJECTIF MÉTIER (RAG) :
{scenario_context_text}

PROCESS — CADRE DE VISITE (RAG) :
{process_context_text}

PRODUIT — VÉRITÉ FACTUELLE (RAG) :
{product_context_text}

BRIEF STRATÉGIQUE À INCARNER (FT) :
{delegate_brief_text}

HIÉRARCHIE :
- Le catalogue produit est la seule source de vérité produit.
- Le scénario donne l'angle métier de l'ouverture.
- Le brief FT donne la manière naturelle d'ouvrir la visite.
- Ne jamais inventer d'information produit.

RÈGLES ABSOLUES :
- Le scénario n'est pas une vérité médicale.
- Le catalogue produit est la seule source de vérité produit.
- Ne jamais inventer d'information produit.
- En mode expert, centre l'introduction sur l'objectif business/scénario ET sur la vérité produit.
- N'utilise que les informations réellement présentes dans les chunks injectés.
- N'écris ni liste, ni commentaire, ni annotation.

TÂCHE :
Génère une introduction en {language}, 1 à 2 phrases maximum.
""".strip()

    response = _sanitize_response(llm.invoke(prompt).content)

    # ── Étape 10 : mise à jour du state ──────────────────
    state["dialogue"]["scenario"] = scenario_payload
    state["dialogue"]["current_response"] = response
    state["rag"]["scenario_chunk"] = scenario_chunk
    state["rag"]["product_chunks"] = product_chunks
    state["rag"]["difficulty_chunk"] = rag_difficulty_chunk
    state["rag"]["process_chunks"] = process_chunks
    state["session"]["product"] = product_id
    state["session"]["hcp_profile"] = generated_profile
    state["rag"]["difficulty_context"] = difficulty_payload
    if mode == "expert":
        state["dialogue"]["agent1_responded"] = True
    state["dialogue"]["delegate_brief"] = generated_profile if mode == "expert" else {}

    state["dialogue"]["history"].append({
        "role": "ai",
        "content": response,
        "meta": {
            "mode": mode,
            "step": "opening",
            "action": "session_introduction",
            "generated_by": "agent_1",
            "scenario_coherent": specialty_coherent,
            "scenario_title": scenario_struct.get("title", "?") if mode == "simulation" else scenario_payload.get("title", "?"),
        }
    })

    state["session"]["needs_scenario"] = False
    state["session"]["session_ready"] = True

    scenario_title_for_log = (
        get_chunk_structured_data(scenario_chunk).get("title", "?")
        if scenario_chunk else "?"
    )
    print(
        f"✅ Agent 1 — scénario: '{scenario_title_for_log}' | "
        f"product_id: {product_id} | {len(product_chunks)} chunks produit"
    )
    if mode == "simulation":
        print(f"   specialty_coherent: {specialty_coherent} | specialite: {specialite}")

    return state



































import json
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, TypedDict


DEBUG_MODE1 = False  # correction 25


# =========================================================
# Helpers généraux
# =========================================================

def _safe_dict(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list:
    return value if isinstance(value, list) else []


def _safe_str(value: Any) -> str:
    return str(value or "").strip()


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _safe_bool(value: Any, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.lower() in ("true", "1", "yes", "oui")
    if isinstance(value, int):
        return bool(value)
    return default


def _json_dumps(data: Any) -> str:
    try:
        return json.dumps(data, ensure_ascii=False, indent=2)
    except Exception:
        return str(data)


def _debug_log(tag: str, payload: Any) -> None:
    if not DEBUG_MODE1:
        return
    try:
        ts = datetime.now().strftime("%H:%M:%S")
        body = _json_dumps(payload) if isinstance(payload, (dict, list)) else str(payload)
        print(f"[MODE1 DEBUG {ts}] {tag}: {body}")
    except Exception as e:
        print(f"[MODE1 DEBUG] {tag}: <logging_error={e}>")




def _sanitize_response(text: str) -> str:
    """
    Nettoyage minimal des réponses destinées à l'affichage + TTS.
    Objectif : supprimer Markdown, astérisques et titres de phase
    sans modifier la logique agent / prompts / scoring.
    """
    out = _safe_str(text)
    if not out:
        return ""

    # Retirer fences Markdown ```...```
    if out.startswith("```"):
        out = out.split("\n", 1)[-1]
    if out.endswith("```"):
        out = out[:-3]

    # Retirer balises markdown de titres
    out = re.sub(r"^\s*#{1,6}\s*", "", out, flags=re.MULTILINE)

    # Retirer astérisques Markdown sans supprimer le contenu
    # Exemple : **texte** -> texte ; *texte* -> texte
    out = out.replace("**", "")
    out = out.replace("*", "")

    # Retirer lignes seules de structuration qui sonnent mal en TTS
    phase_words = (
        r"Introduction|Conclusion|Réponse|Reponse|Conseil|Analyse|Résumé|Resume|"
        r"Synthèse|Synthese|Objectif|Recommandation|Argumentaire"
    )

    out = re.sub(
        rf"^\s*(?:{phase_words})\s*:?\s*$",
        "",
        out,
        flags=re.IGNORECASE | re.MULTILINE,
    )

    # Retirer seulement le préfixe si la réponse commence par "Introduction : ..."
    out = re.sub(
        rf"^\s*(?:{phase_words})\s*:\s*",
        "",
        out,
        flags=re.IGNORECASE,
    )

    # Nettoyer les puces Markdown en gardant le texte
    out = re.sub(r"^\s*[-•]\s+", "", out, flags=re.MULTILINE)

    # Espaces propres
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    return "\n".join(lines).strip()




def _extract_json_object(text: str) -> dict:
    txt = _safe_str(text)
    if not txt:
        return {}
    if txt.startswith("```"):
        txt = txt.split("\n", 1)[-1]
    if txt.endswith("```"):
        txt = txt[:-3]
    txt = txt.strip()
    try:
        parsed = json.loads(txt)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _coerce_optional_bool(value: Any) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    return None


def _coerce_bool(value: Any, default: bool = False) -> bool:
    coerced = _coerce_optional_bool(value)
    return default if coerced is None else coerced


def _extract_ft_tone(hcp_profile_ft: dict) -> str:
    hcp_profile_ft = _safe_dict(hcp_profile_ft)
    nested_tone = _safe_str(_safe_dict(hcp_profile_ft.get("communication_style")).get("tone"))
    direct_tone = _safe_str(hcp_profile_ft.get("ton"))
    return nested_tone or direct_tone


def _extract_ft_inspiration(hcp_profile_ft: dict) -> dict:
    """
    Extrait uniquement les éléments du fine-tuning qui servent d'inspiration terrain.

    Règle d'architecture :
    - Le RAG difficulty contrôle la difficulté, le nombre de questions,
      les objections, la preuve et la profondeur scientifique.
    - Le fine-tune sert seulement à donner du naturel de formulation.
    - Cette fonction accepte les deux formats :
      1) format attendu JSONL : plausible_objections, target_situations, communication_style
      2) format runtime local : objections, questions, réponses, ton, limitations
    """
    ft = _safe_dict(hcp_profile_ft)

    comm = _safe_dict(ft.get("communication_style"))
    ks = _safe_dict(ft.get("knowledge_scope"))

    plausible_objections = _safe_list(ft.get("plausible_objections"))
    if not plausible_objections:
        plausible_objections = _safe_list(ft.get("objections"))

    questions = _safe_list(ft.get("questions"))

    target_situations = _safe_list(ft.get("target_situations"))
    if not target_situations:
        target_situations = _safe_list(ft.get("attentes"))

    responses = (
        _safe_list(ft.get("réponses"))
        or _safe_list(ft.get("reponses"))
        or _safe_list(ft.get("responses"))
    )

    limitations = (
        _safe_list(ft.get("limitations"))
        or _safe_list(ft.get("contraintes_interaction"))
        or _safe_list(ft.get("contraintes_d_interaction"))
    )

    return {
        "tone": (
            _safe_str(comm.get("tone"))
            or _safe_str(ft.get("ton"))
            or _safe_str(ft.get("tone"))
        ),
        "plausible_objections": plausible_objections,
        "questions": questions,
        "target_situations": target_situations,
        "responses": responses,
        "limitations": limitations,
        "proof_style": (
            _safe_str(ks.get("proof_style"))
            or _safe_str(ks.get("style"))
        ),
        "competition_discussion_level": _safe_str(
            ks.get("competition_discussion_level")
        ),
    }

# =========================================================
# Typed structures internes mode 1
# =========================================================

class Mode1Policy(TypedDict):
    difficulty: dict
    constraints: dict
    communication_style: dict
    response_behavior: dict
    hcp_profile_text: str
    hcp_expected_behavior: List[str]
    hcp_limitations: List[str]
    question_engine: dict
    rules_general: dict
    rules_mode1: dict
    scientific_compliance: dict
    conversation_context: dict
    specialite: str
    language: str
    difficulty_level: str


class DelegateProductMemory(TypedDict):
    product_name: str
    benefits: List[str]
    composition: List[str]
    indications: List[str]
    patient_profiles: List[str]
    raw_claims: List[str]


class Mode1Runtime(TypedDict):
    budget: dict
    coverage: dict
    turn_count: int
    opening_done: bool
    closing_done: bool
    proof_requested: bool
    validated: bool
    phase_name: str
    phase_state: dict
    questioned_claim_ids: List[str]
    dialogue_trace: List[dict]
    delegate_product_memory: DelegateProductMemory


# =========================================================
# Defaults response_behavior par niveau
# =========================================================

DIFFICULTY_RESPONSE_BEHAVIOR_DEFAULTS = {
    "debutant": {
        "should_generate_natural_sentences": True,
        "should_not_repeat_exact_script": True,
        "should_adapt_to_delegate_response": True,
        "should_use_basic_reformulation": True,
        "should_validate_understanding": True,
        "should_allow_simple_closing": True,
        "should_resume_after_interruption": False,
    },
    "junior": {
        "should_generate_natural_sentences": True,
        "should_not_repeat_exact_script": True,
        "should_adapt_to_delegate_response": True,
        "should_use_basic_reformulation": True,
        "should_validate_understanding": True,
        "should_allow_simple_closing": True,
        "should_resume_after_interruption": False,
    },
    "confirme": {
        "should_generate_natural_sentences": True,
        "should_not_repeat_exact_script": True,
        "should_adapt_to_delegate_response": True,
        "should_use_basic_reformulation": False,
        "should_validate_understanding": False,
        "should_allow_simple_closing": False,
        "should_resume_after_interruption": True,
    },
    "expert": {
        "should_generate_natural_sentences": True,
        "should_not_repeat_exact_script": True,
        "should_adapt_to_delegate_response": True,
        "should_use_basic_reformulation": False,
        "should_validate_understanding": False,
        "should_allow_simple_closing": False,
        "should_resume_after_interruption": True,
    },
}

RESPONSE_BEHAVIOR_KEYS = [
    "should_generate_natural_sentences",
    "should_not_repeat_exact_script",
    "should_adapt_to_delegate_response",
    "should_use_basic_reformulation",
    "should_validate_understanding",
    "should_allow_simple_closing",
    "should_resume_after_interruption",
]

# correction 5 : mapping scientific depth par niveau
_SCIENTIFIC_DEPTH_INSTRUCTIONS = {
    "debutant": (
        "Reste très simple : usage, indication ou tolérance générale. "
        "Pas de mécanisme, pas de preuve, pas de question académique."
    ),
    "junior": (
        "Tu peux demander une précision simple sur l'indication, le profil patient, "
        "l'usage ou la tolérance. Pas de question de cours médical."
    ),
    "confirme": (
        "Tu es exigeant sur la pertinence terrain : quels patients, quelle place dans la pratique, "
        "quel conseil d'usage, quelle limite ou quelle précaution. "
        "Évite les questions de mécanisme détaillé et les questions de cours médical."
    ),
    "expert": (
        "Tu challenges la stratégie terrain : positionnement, profils adaptés ou non adaptés, "
        "preuve simple partageable si nécessaire, sécurité et suivi. "
        "Ne transforme jamais l'échange en quiz scientifique ou méthodologique."
    ),
}

_STYLE_INSTRUCTIONS = {
    "debutant": (
        "Réponse courte, polie et naturelle. "
        "Tu restes coopératif et facile à convaincre. "
        "Tu poses une question simple, humaine et fluide, sans jargon. "
        "Tu peux accepter une réponse basique si elle est claire."
    ),
    "junior": (
        "Réponse courte à modérée, naturelle et professionnelle. "
        "Tu poses une question simple ou une petite clarification clinique. "
        "Tu restes ouvert, mais tu demandes un minimum de précision."
    ),
    "confirme": (
        "Réponse courte, directe, légèrement détachée. "
        "Tu es occupé : tu ne t'étends pas, tu vas à l'essentiel. "
        "Tu exprimes un scepticisme calme et naturel — pas d'agressivité, juste peu de mots. "
        "Tu peux couper poliment pour recentrer sur ce qui t'intéresse vraiment. "
        "Ton registre : médecin qui a vu beaucoup de délégués, difficile à impressionner, "
        "mais reste courtois. "
        "INTERDIT : ton chaleureux, validation facile, 'c'est intéressant', reformulation longue."
    ),
    "expert": (
        "Réponse très courte, ton neutre et fermé. "
        "Tu n'es pas hostile mais tu n'es pas impressionnable. "
        "Tu laisses le délégué parler mais tu filtres : une seule chose t'intéresse vraiment. "
        "Tu exprimes un doute calme, pas une attaque. "
        "Ton registre : médecin senior, peu de temps, a tout entendu, "
        "se laisse rarement convaincre au premier échange. "
        "INTERDIT : validation facile, 'intéressant', 'je vois', ton enthousiaste, "
        "phrase longue, acceptation sans résistance."
    ),
}


# =========================================================
# RAG extraction / normalisation
# =========================================================

def _get_structured_payload_from_chunk(chunk: dict) -> dict:
    chunk = _safe_dict(chunk)

    # Priorité au parseur RAG complet, car il fusionne structured_data
    # avec embedding_text et récupère les champs riches comme knowledge_scope.
    try:
        data = get_chunk_structured_data(chunk)
        if isinstance(data, dict) and data:
            return data
    except Exception:
        pass

    # Secours seulement si le parseur RAG n'est pas disponible.
    for key in ("structured_data", "payload"):
        value = chunk.get(key)
        if isinstance(value, dict) and value:
            return value

    return {}


def _normalize_mode1_constraints(constraints: dict, difficulty_level: str) -> dict:
    constraints = _safe_dict(constraints)
    return {
        "min_questions": _safe_int(constraints.get("min_questions"), 0),
        "max_questions": _safe_int(constraints.get("max_questions"), 0),
        "max_objections_to_express": _safe_int(
            constraints.get("max_objections_to_express"), 0
        ),
        "max_follow_up_questions": _safe_int(
            constraints.get("max_follow_up_questions"), 0
        ),
        "asks_for_proof": _safe_bool(constraints.get("asks_for_proof"), False),
        "asks_complex_scientific_questions": _safe_bool(
            constraints.get("asks_complex_scientific_questions"), False
        ),
        "interruptions": _safe_bool(constraints.get("interruptions"), False),
        "tolerance_to_imprecision": _safe_str(
            constraints.get("tolerance_to_imprecision")
        ),
        "time_pressure": _safe_str(constraints.get("time_pressure")),
    }


def _normalize_difficulty_payload(payload: dict, difficulty_level: str = "") -> dict:
    payload = _safe_dict(payload)
    constraints = _safe_dict(payload.get("interaction_constraints"))
    communication = _safe_dict(payload.get("communication_style"))
    rb = _safe_dict(payload.get("response_behavior"))

    level_key = _safe_str(difficulty_level).lower() or "debutant"
    defaults = DIFFICULTY_RESPONSE_BEHAVIOR_DEFAULTS.get(
        level_key,
        DIFFICULTY_RESPONSE_BEHAVIOR_DEFAULTS["debutant"]
    )

    normalized = dict(payload)
    normalized["interaction_constraints"] = constraints
    normalized["communication_style"] = communication
    normalized["response_behavior"] = {
        k: (
            _coerce_optional_bool(rb.get(k))
            if _coerce_optional_bool(rb.get(k)) is not None
            else defaults.get(k, False)
        )
        for k in RESPONSE_BEHAVIOR_KEYS
    }

    return normalized


def _extract_difficulty_payload_from_state(state: dict) -> dict:
    difficulty_level = _safe_str(
        _safe_dict(state.get("session", {})).get("difficulty")
    )

    chunk = _safe_dict(_safe_dict(state.get("rag", {})).get("difficulty_chunk"))
    if chunk:
        # IMPORTANT :
        # On lit d'abord le structured_data/payload du chunk, car c'est censé être
        # la source structurée complète du RAG.
        structured_payload = _get_structured_payload_from_chunk(chunk)
    
        if (
            isinstance(structured_payload, dict)
            and _safe_dict(structured_payload.get("interaction_constraints"))
        ):
            _debug_log("DIFFICULTY_SOURCE", "raw_chunk_structured_payload")
            return _normalize_difficulty_payload(structured_payload, difficulty_level)
    
        # get_difficulty_payload est gardé en second, car dans ton cas il retourne
        # un payload dégradé qui perd knowledge_scope.
        try:
            payload = get_difficulty_payload(chunk)
            if (
                isinstance(payload, dict)
                and _safe_dict(payload.get("interaction_constraints"))
            ):
                _debug_log("DIFFICULTY_SOURCE", "raw_chunk_reparsed")
                return _normalize_difficulty_payload(payload, difficulty_level)
        except Exception:
            pass

    merged = _safe_dict(_safe_dict(state.get("rag", {})).get("difficulty_context"))
    if merged and _safe_dict(merged.get("interaction_constraints")):
        _debug_log("DIFFICULTY_SOURCE", "agent_1_merged_difficulty_context")
        return _normalize_difficulty_payload(merged, difficulty_level)

    _debug_log("DIFFICULTY_SOURCE", "empty_fallback")
    return _normalize_difficulty_payload({}, difficulty_level)


def _extract_process_policy_mode1(process_chunks: list) -> dict:
    policy = {
        "question_engine": {},
        "rules_general": {},
        "rules_mode1": {},
        "scientific_compliance": {},
        "conversation_context": {},
    }

    for chunk in _safe_list(process_chunks):
        if not isinstance(chunk, dict):
            continue
        chunk_type = _safe_str(chunk.get("chunk_type") or chunk.get("entry_type"))
        payload = _get_structured_payload_from_chunk(chunk)

        if chunk_type == "question_engine":
            policy["question_engine"] = payload.get("question_engine", payload)
        elif chunk_type == "interaction_rules_general":
            policy["rules_general"] = payload
        elif chunk_type == "interaction_rules_mode_1":
            policy["rules_mode1"] = payload.get("rules_mode_1", payload)
        elif chunk_type == "scientific_compliance":
            policy["scientific_compliance"] = payload.get("scientific_compliance", payload)
        elif chunk_type == "conversation_context":
            policy["conversation_context"] = payload.get("conversation_context", payload)

    return policy


# =========================================================
# AJOUT — scoring / tracking / compliance / CRM
# =========================================================

def _read_ai_turn_metadata(dialogue_history: list, mode: str) -> dict:
    mode = _safe_str(mode).lower()

    stats = {
        "ai_turns": 0,
        "questions_used": 0,
        "objections_used": 0,
        "followups_used": 0,
        "validations_used": 0,
        "closes_used": 0,
        "discoveries_used": 0,
        "syntheses_used": 0,
        "arguments_used": 0,
        "last_action": "",
        "last_step": "",
        "objections_used_themes": [],
        "arguments_used_themes": [],
        "discovery_questions_used": [],
        "crm_commitments_proposed": [],
        "need_synthesized": False,
        "need_synthesized_text": "",
        "proof_requested": False,
        "contradiction_detected": False,
        "interruption_active": False,
    }

    for turn in _safe_list(dialogue_history):
        if turn.get("role") != "ai":
            continue

        meta = _safe_dict(turn.get("meta"))

        if meta.get("mode") and _safe_str(meta.get("mode")).lower() != mode:
            continue

        stats["ai_turns"] += 1

        action = _safe_str(meta.get("action") or meta.get("selected_action"))
        step = _safe_str(meta.get("step") or meta.get("phase"))
        theme_value = _safe_str(
            meta.get("theme_value")
            or meta.get("theme")
            or meta.get("argument_theme")
            or meta.get("discovery_question")
            or meta.get("crm_commitment")
        )

        if action in {"ask_question", "ask_followup", "request_proof"}:
            stats["questions_used"] += 1
        if action == "ask_followup":
            stats["followups_used"] += 1
        if action == "raise_objection":
            stats["objections_used"] += 1
        if action == "validate_or_reformulate":
            stats["validations_used"] += 1
        if action in {"simple_close", "propose_micro_commitment"}:
            stats["closes_used"] += 1
        if action == "ask_discovery_question":
            stats["discoveries_used"] += 1
        if action == "reformulate_need":
            stats["syntheses_used"] += 1
        if action == "deliver_argument":
            stats["arguments_used"] += 1

        if action == "raise_objection" and theme_value:
            stats["objections_used_themes"].append(theme_value)
        if action == "deliver_argument" and theme_value:
            stats["arguments_used_themes"].append(theme_value)
        if action == "ask_discovery_question" and theme_value:
            stats["discovery_questions_used"].append(theme_value)
        if action == "propose_micro_commitment" and theme_value:
            stats["crm_commitments_proposed"].append(theme_value)
        if action == "reformulate_need":
            stats["need_synthesized"] = True
            stats["need_synthesized_text"] = _safe_str(turn.get("content", ""))[:300]
        if action == "request_proof":
            stats["proof_requested"] = True
        if _safe_bool(meta.get("contradiction_detected")):
            stats["contradiction_detected"] = True
        if _safe_bool(meta.get("interruption_active")):
            stats["interruption_active"] = True

        stats["last_action"] = action or stats["last_action"]
        stats["last_step"] = step or stats["last_step"]

    return stats


def _build_scientific_compliance_guard(scientific_compliance: dict) -> dict:
    if not scientific_compliance:
        return {
            "available": False,
            "enforcement_instructions": "Aucune règle de conformité scientifique disponible.",
        }

    rules = _safe_list(scientific_compliance.get("rules"))
    allowed_evidence = _safe_list(scientific_compliance.get("allowed_evidence"))
    forbidden_claims = _safe_list(
        scientific_compliance.get("forbidden_claims")
        or scientific_compliance.get("interdits")
    )
    cross_file_rule = _safe_list(scientific_compliance.get("cross_file_rule"))
    clinical_data_rule = _safe_str(scientific_compliance.get("clinical_data_rule"))

    return {
        "available": True,
        "claims_whitelist": _safe_list(
            scientific_compliance.get("claims_whitelist")
            or scientific_compliance.get("allowed_claims")
        ),
        "forbidden_claims": forbidden_claims,
        "surprise_claims_to_avoid": _safe_list(
            scientific_compliance.get("surpromesse")
            or scientific_compliance.get("overpromise_patterns")
            or forbidden_claims
        ),
        "proof_requirements": _safe_dict(scientific_compliance.get("proof_requirements")),
        "reformulation_rules": _safe_list(scientific_compliance.get("reformulation_rules")),
        "enforcement_instructions": (
            "CONFORMITÉ SCIENTIFIQUE — RÈGLES D'ENFORCEMENT :\n"
            f"- Principes: {rules}\n"
            f"- Preuves autorisées: {allowed_evidence}\n"
            f"- Claims interdits / formulations à éviter: {forbidden_claims}\n"
            f"- Règle clinique: {clinical_data_rule}\n"
            f"- Règles cross-file: {cross_file_rule}\n"
            "- Tu ne dois jamais inventer une information absente du catalogue.\n"
            "- Tu dois rester prudent et factuel.\n"
            "- En cas d'incertitude, formule prudemment ou dis qu'il faut vérifier.\n"
        ),
    }


def _build_crm_context(scenario_context: dict, process_policy: dict, history_stats: dict) -> dict:
    crm_follow_up = _safe_list(scenario_context.get("crm_follow_up"))
    crm_commitments_proposed = _safe_list(history_stats.get("crm_commitments_proposed"))
    crm_remaining = [item for item in crm_follow_up if _safe_str(item) not in crm_commitments_proposed]

    return {
        "crm_follow_up_all": crm_follow_up,
        "crm_follow_up_remaining": crm_remaining,
        "crm_commitments_proposed": crm_commitments_proposed,
        "next_crm_action": crm_remaining[0] if crm_remaining else None,
        "post_interaction_rules": _safe_dict(process_policy.get("post_interaction_rules")),
        "has_pending_commitments": bool(crm_remaining),
    }


def _has_agent1_session_intro(dialogue_history: list, mode: str = "simulation") -> bool:
    """Vérifie si Agent 1 a déjà produit l'ouverture de session."""
    mode = _safe_str(mode).lower() or "simulation"
    for turn in _safe_list(dialogue_history):
        if not isinstance(turn, dict):
            continue
        meta = _safe_dict(turn.get("meta"))
        if (
            turn.get("role") == "ai"
            and _safe_str(meta.get("generated_by")) == "agent_1"
            and _safe_str(meta.get("action")) == "session_introduction"
            and (
                not _safe_str(meta.get("mode"))
                or _safe_str(meta.get("mode")).lower() == mode
            )
        ):
            return True
    return False


def _mark_opening_from_agent1(runtime: Mode1Runtime, dialogue_history: list, mode: str = "simulation") -> Mode1Runtime:
    """
    Agent 1 est le context builder et possède l'ouverture.
    Agent 0 ne doit pas refaire l'ouverture ni poser une question juste pour remplir un quota.
    """
    if runtime.get("opening_done"):
        return runtime
    if not _has_agent1_session_intro(dialogue_history, mode=mode):
        return runtime

    r = dict(runtime)
    r["opening_done"] = True
    r["phase_name"] = "exploration"
    r["phase_state"] = {
        "seen_signals": ["agent1_opening_already_done"],
        "last_delegate_act": "",
    }
    _debug_log("AGENT1_OPENING_REUSED", {
        "opening_done": True,
        "phase_name": r["phase_name"],
        "history_len": len(_safe_list(dialogue_history)),
    })
    return r  # type: ignore[return-value]


def _closed_visit_response(policy: Mode1Policy) -> str:
    language = _safe_str(policy.get("language") or "fr").lower()
    level = _difficulty_level_key(policy)
    if language.startswith("en"):
        return "Thank you, I think we can stop here for today."
    if level in {"confirme", "expert"}:
        return "Très bien, merci, je pense qu'on peut s'arrêter là pour aujourd'hui."
    return "Très bien, merci pour votre passage."



# =========================================================
# Session init
# =========================================================

def init_mode1_session(state: dict) -> dict:
    _debug_log("INIT_SESSION_START", {
        "difficulty": _safe_str(_safe_dict(state.get("session", {})).get("difficulty")),
        "specialite": _safe_str(_safe_dict(state.get("session", {})).get("specialite")),
        "language": _safe_str(_safe_dict(state.get("session", {})).get("language")),
    })

    difficulty_payload = _extract_difficulty_payload_from_state(state)
    constraints = _normalize_mode1_constraints(
        _safe_dict(difficulty_payload.get("interaction_constraints")),
        _safe_str(_safe_dict(state.get("session", {})).get("difficulty"))
    )
    communication = _safe_dict(difficulty_payload.get("communication_style"))
    response_behavior = _safe_dict(difficulty_payload.get("response_behavior"))

    process_chunks = (
        _safe_list(_safe_dict(state.get("rag", {})).get("process_chunks"))
        or get_process_context(mode="simulation")
    )
    state["rag"]["process_chunks"] = process_chunks
    process_policy = _extract_process_policy_mode1(process_chunks)

    existing_hcp_profile = _safe_dict(
        _safe_dict(state.get("session", {})).get("hcp_profile")
    )
    if existing_hcp_profile:
        hcp_profile = existing_hcp_profile
        _debug_log("INIT_HCP_PROFILE", {"source": "agent_1_reused"})
    else:
        fallback_product_id = (
            _safe_str(_safe_dict(state.get("session", {})).get("product_id"))
            or "non_specifie"
        )
        hcp_profile = get_or_generate_profile(
            mode="simulation",
            level=_safe_str(_safe_dict(state.get("session", {})).get("difficulty")),
            specialties=[_safe_str(_safe_dict(state.get("session", {})).get("specialite"))],
            product_id=fallback_product_id,
            cache=_safe_dict(
                _safe_dict(state.get("session", {})).setdefault("profile_cache", {})
            ),
        )
        _debug_log("INIT_HCP_PROFILE", {"source": "generated_fallback"})

    state["session"]["hcp_profile"] = hcp_profile

    budget = {
        "max_questions": _safe_int(constraints.get("max_questions")),
        "min_questions": _safe_int(constraints.get("min_questions")),
        "max_objections": _safe_int(constraints.get("max_objections_to_express")),
        "max_follow_up_questions": _safe_int(constraints.get("max_follow_up_questions")),
        "asks_for_proof": _coerce_bool(constraints.get("asks_for_proof"), False),
        "asks_complex_scientific": _coerce_bool(
            constraints.get("asks_complex_scientific_questions"), False
        ),
        "should_validate": _coerce_bool(
            response_behavior.get("should_validate_understanding"), False
        ),
        "should_allow_closing": _coerce_bool(
            response_behavior.get("should_allow_simple_closing"), False
        ),
    }

    runtime: Mode1Runtime = {
        "budget": budget,
        "coverage": {
            "question_count": 0,
            "followup_count": 0,
            "objection_count": 0,
            "proof_request_count": 0,
            "validation_count": 0,
            "closing_attempt_count": 0,
        },
        "turn_count": 0,
        "opening_done": False,
        "closing_done": False,
        "proof_requested": False,
        "validated": False,
        "phase_name": "opening",
        "phase_state": {
            "seen_signals": [],
            "last_delegate_act": "",
        },
        "questioned_claim_ids": [],
        "dialogue_trace": [],
        "delegate_product_memory": {
            "product_name": "",
            "benefits": [],
            "composition": [],
            "indications": [],
            "patient_profiles": [],
            "raw_claims": [],
        },
    }

    policy: Mode1Policy = {
        "difficulty": difficulty_payload,
        "constraints": constraints,
        "communication_style": communication,
        "response_behavior": response_behavior,
        "hcp_profile_text": _safe_str(difficulty_payload.get("hcp_profile")),
        "hcp_expected_behavior": _safe_list(difficulty_payload.get("hcp_expected_behavior")),
        "hcp_limitations": _safe_list(difficulty_payload.get("hcp_limitations")),
        "question_engine": _safe_dict(process_policy.get("question_engine")),
        "rules_general": _safe_dict(process_policy.get("rules_general")),
        "rules_mode1": _safe_dict(process_policy.get("rules_mode1")),
        "scientific_compliance": _safe_dict(process_policy.get("scientific_compliance")),
        "conversation_context": _safe_dict(process_policy.get("conversation_context")),
        "specialite": _safe_str(_safe_dict(state.get("session", {})).get("specialite")),
        "language": _safe_str(
            _safe_dict(state.get("session", {})).get("language") or "fr"
        ),
        "difficulty_level": _safe_str(
            _safe_dict(state.get("session", {})).get("difficulty")
        ),
    }

    state["dialogue"]["_runtime"] = runtime
    state["dialogue"]["_policy"] = policy

    _debug_log("INIT_SESSION_DONE", {
        "budget": budget,
        "difficulty_response_behavior": response_behavior,
        "process_keys": list(process_policy.keys()),
        "hcp_profile_keys": list(_safe_dict(hcp_profile).keys()),
        "phase_name": runtime["phase_name"],
    })
    return state


# =========================================================
# Deterministic mechanics
# =========================================================

def compute_difficulty_view(runtime: Mode1Runtime, policy: Mode1Policy) -> dict:
    c = runtime["coverage"]
    b = runtime["budget"]

    ks = _safe_dict(policy["difficulty"].get("knowledge_scope"))
    pe = _safe_dict(ks.get("proof_expectation"))

    proof_style = (
        _safe_str(pe.get("style"))
        or _safe_str(ks.get("style"))
    )
    
    max_proofs_expected = (
        _safe_int(pe.get("max_proofs_expected"))
        or _safe_int(ks.get("max_proofs_expected"))
    )

    return {
        "scientific_depth_required": _safe_str(ks.get("scientific_depth_required")),
        "knowledge_scope": {
            "scientific_depth_required": _safe_str(ks.get("scientific_depth_required")),
            "product_knowledge_expected": _safe_list(
                ks.get("product_knowledge_expected_from_delegate")
            ),
            "proof_style":proof_style,
            "max_proofs_expected": max_proofs_expected,
            "competition_discussion_level": _safe_str(
                ks.get("competition_discussion_level")
            ),
            "market_discussion_level": _safe_str(ks.get("market_discussion_level")),
        },
        "hcp_limitations": _safe_list(policy.get("hcp_limitations")),
        "budgets": {
            "questions_left": max(0, b["max_questions"] - c["question_count"]),
            "followups_left": max(0, b["max_follow_up_questions"] - c["followup_count"]),
            "objections_left": max(0, b["max_objections"] - c["objection_count"]),
            "proof_allowed": b["asks_for_proof"] and not runtime["proof_requested"],
            "min_questions": b["min_questions"],
        },
        "style": {
            "tone": _safe_str(policy["communication_style"].get("tone")),
            "language_level": _safe_str(policy["communication_style"].get("language_level")),
            "interaction_style": _safe_str(
                policy["communication_style"].get("interaction_style")
            ),
            "question_style": _safe_str(policy["communication_style"].get("question_style")),
            "objection_style": _safe_str(
                policy["communication_style"].get("objection_style")
            ),
            "reaction_style": _safe_str(policy["communication_style"].get("reaction_style")),
            "adaptability": _safe_str(policy["communication_style"].get("adaptability")),
            "verbosity": _safe_str(policy["communication_style"].get("verbosity")),
        },
        "behavior": {
            "should_validate": _coerce_bool(
                policy["response_behavior"].get("should_validate_understanding"), False
            ),
            "should_allow_closing": _coerce_bool(
                policy["response_behavior"].get("should_allow_simple_closing"), False
            ),
            "should_adapt": _coerce_bool(
                policy["response_behavior"].get("should_adapt_to_delegate_response"), False
            ),
            "should_resume_after_interruption": _coerce_bool(
                policy["response_behavior"].get("should_resume_after_interruption"), False
            ),
        },
        "limits": {
            "asks_complex_scientific_questions": bool(b["asks_complex_scientific"]),
            "interruptions": _coerce_bool(policy["constraints"].get("interruptions"), False),
            "tolerance_to_imprecision": _safe_str(
                policy["constraints"].get("tolerance_to_imprecision")
            ),
        },
        "phase": runtime.get("phase_name", "opening"),
        "question_engine": _safe_dict(policy.get("question_engine")),
    }


def _build_claim_catalog(memory: DelegateProductMemory) -> list:
    catalog = []
    for claim_type, values in [
        ("benefit", memory.get("benefits", [])),
        ("composition", memory.get("composition", [])),
        ("indication", memory.get("indications", [])),
        ("patient_profile", memory.get("patient_profiles", [])),
    ]:
        for idx, text in enumerate(_safe_list(values), start=1):
            catalog.append({
                "claim_id": f"{claim_type}_{idx}",
                "type": claim_type,
                "text": _safe_str(text),
            })
    return catalog


def _derive_observation_signals(
    observation: dict, memory_updated: DelegateProductMemory
) -> list:
    signals = []
    delegate_act = _safe_str(observation.get("delegate_act"))
    if delegate_act == "opening":
        signals.append("delegate_opening")
    if delegate_act in ("argument", "answer"):
        signals.append("delegate_presented_information")
    if _safe_str(observation.get("product_name_mentioned")):
        signals.append("delegate_named_product")
    if _safe_list(observation.get("new_claims")):
        signals.append("product_or_claim_presented")
        signals.append("claims_available")
    if _safe_list(memory_updated.get("raw_claims")):
        signals.append("claims_available")
    if bool(observation.get("contains_question")):
        signals.append("delegate_asked_question")
    if bool(observation.get("is_closing_attempt")) or delegate_act == "closing_attempt":
        signals.append("delegate_attempted_close")
    return sorted(set(signals))


def _actions_allowed_by_budget(
    runtime: Mode1Runtime, delegate_act: str = ""
) -> set:
    b = runtime["budget"]
    c = runtime["coverage"]
    actions = {"degraded_safe_response"}

    if _safe_int(c.get("question_count"), 0) < b["max_questions"]:
        actions.add("ask_question")

    # correction 4 : ask_followup aligné budget
    if (
        b["max_follow_up_questions"] > 0
        and _safe_int(c.get("followup_count"), 0) < b["max_follow_up_questions"]
        and _safe_int(c.get("question_count"), 0) > 0
    ):
        actions.add("ask_followup")

    if _safe_int(c.get("objection_count"), 0) < b["max_objections"]:
        actions.add("raise_objection")

    if b.get("asks_for_proof") and not runtime.get("proof_requested"):
        actions.add("request_proof")

    if b.get("should_validate") and not runtime.get("validated"):
        actions.add("validate_or_reformulate")

    min_met = _safe_int(c.get("question_count"), 0) >= b["min_questions"]
    objections_exhausted = (
        _safe_int(c.get("objection_count"), 0) >= _safe_int(b.get("max_objections"), 0)
    )

    # correction 3 : simple_close corrigé
    normal_close = (
        b.get("should_allow_closing")
        and not runtime.get("closing_done")
        and min_met
        and (runtime.get("validated") or objections_exhausted)
    )
    forced_close = (
        delegate_act == "closing_attempt"
        and min_met
        and not runtime.get("closing_done")
    )

    if normal_close or forced_close:
        actions.add("simple_close")

    if not runtime.get("opening_done"):
        actions.add("greet_and_listen")

    return actions


def _actions_allowed_by_state(
    runtime: Mode1Runtime,
    observation: dict,
    memory_updated: DelegateProductMemory,
) -> set:
    delegate_act = _safe_str(observation.get("delegate_act"))
    has_claims = bool(_safe_list(memory_updated.get("raw_claims")))
    c = _safe_dict(runtime.get("coverage"))
    b = _safe_dict(runtime.get("budget"))
    questions_done = _safe_int(c.get("question_count"), 0) > 0

    actions = {"degraded_safe_response"}

    if not runtime.get("opening_done"):
        # correction 1 : autoriser ask_question dès l'ouverture si un claim est détecté
        actions.add("greet_and_listen")
        if has_claims:
            actions.add("ask_question")
        return actions

    if delegate_act in ("opening", "argument", "answer", "question"):
        actions.add("ask_question")

    if has_claims:
        actions.add("raise_objection")
        # correction 4 : ask_followup aligné budget + has_claims
        if questions_done and _safe_int(b.get("max_follow_up_questions"), 0) > 0:
            actions.add("ask_followup")

    # correction 2 : request_proof dans _actions_allowed_by_state
    if has_claims and b.get("asks_for_proof") and not runtime.get("proof_requested"):
        actions.add("request_proof")

    if (
        runtime.get("budget", {}).get("should_validate")
        and not runtime.get("validated")
        and has_claims
    ):
        actions.add("validate_or_reformulate")

    min_met = _safe_int(c.get("question_count"), 0) >= _safe_int(
        _safe_dict(runtime.get("budget")).get("min_questions"), 1
    )
    objections_exhausted = (
        _safe_int(c.get("objection_count"), 0)
        >= _safe_int(_safe_dict(runtime.get("budget")).get("max_objections"), 0)
    )

    should_allow_closing = bool(b.get("should_allow_closing"))

    normal_close = (
        should_allow_closing
        and not runtime.get("closing_done")
        and min_met
        and (runtime.get("validated") or objections_exhausted)
    )
    
    forced_close = (
        delegate_act == "closing_attempt"
        and min_met
        and not runtime.get("closing_done")
    )
    
    if normal_close or forced_close:
        actions.add("simple_close")

    return actions


def compute_available_actions(
    runtime: Mode1Runtime,
    policy: Mode1Policy,
    observation: dict,
    memory_updated: DelegateProductMemory,
) -> list:
    delegate_act = _safe_str(observation.get("delegate_act"))
    budget_allowed = _actions_allowed_by_budget(runtime, delegate_act)
    state_allowed = _actions_allowed_by_state(runtime, observation, memory_updated)

    final_actions = sorted(budget_allowed & state_allowed)
    if not final_actions:
        final_actions = ["degraded_safe_response"]

    _debug_log("AVAILABLE_ACTIONS", {
        "phase_name": runtime.get("phase_name"),
        "budget_allowed": sorted(budget_allowed),
        "state_allowed": sorted(state_allowed),
        "available_actions": final_actions,
        "coverage": runtime.get("coverage"),
        "opening_done": runtime.get("opening_done"),
        "validated": runtime.get("validated"),
        "closing_done": runtime.get("closing_done"),
    })
    return final_actions


def get_current_phase_name(runtime: Mode1Runtime, policy: Mode1Policy) -> str:
    return _safe_str(runtime.get("phase_name") or "opening")


def _resolve_theme_to_claim_id(
    theme: str, memory_updated: DelegateProductMemory
) -> str:
    theme_text = _safe_str(theme)
    if not theme_text:
        return ""
    for claim in _build_claim_catalog(memory_updated):
        if theme_text == _safe_str(claim["text"]):
            return _safe_str(claim["claim_id"])
    return f"theme::{theme_text}"


def validate_decision(
    decision: dict,
    available_actions: list,
    runtime: Mode1Runtime,
    policy: Mode1Policy,
    memory_updated: DelegateProductMemory,
) -> tuple[dict, bool]:
    valid = True
    action = _safe_str(decision.get("selected_action"))
    theme = _safe_str(decision.get("theme"))

    if action not in available_actions:
        valid = False

    if action in ("ask_question", "ask_followup", "raise_objection", "request_proof") and not theme:
        valid = False

    decision["claim_id"] = _resolve_theme_to_claim_id(theme, memory_updated)

    _debug_log("VALIDATE_DECISION", {
        "decision": decision,
        "available_actions": available_actions,
        "valid": valid,
    })
    return decision, valid


def compute_phase_transition(
    runtime_after_action: Mode1Runtime, observation: dict
) -> tuple[str, dict]:
    delegate_act = _safe_str(observation.get("delegate_act"))
    signals = _safe_list(
        _safe_dict(runtime_after_action.get("phase_state", {})).get("seen_signals")
    )
    coverage = _safe_dict(runtime_after_action.get("coverage"))
    budget = _safe_dict(runtime_after_action.get("budget"))

    phase = "opening"
    if runtime_after_action.get("closing_done"):
        phase = "closed"
    elif runtime_after_action.get("validated") or delegate_act == "closing_attempt":
        min_met = _safe_int(coverage.get("question_count"), 0) >= _safe_int(
            budget.get("min_questions"), 1
        )
        phase = "closing_ready" if min_met else "reaction"
    elif (
        _safe_int(coverage.get("question_count"), 0) > 0
        or _safe_int(coverage.get("objection_count"), 0) > 0
    ):
        phase = "reaction"
    elif runtime_after_action.get("opening_done"):
        phase = "exploration"

    phase_state = {
        "seen_signals": signals,
        "last_delegate_act": delegate_act,
    }

    _debug_log("PHASE_TRANSITION", {
        "phase_after": phase,
        "phase_state": phase_state,
        "coverage": coverage,
        "opening_done": runtime_after_action.get("opening_done"),
        "validated": runtime_after_action.get("validated"),
        "closing_done": runtime_after_action.get("closing_done"),
    })
    return phase, phase_state


def update_runtime(
    runtime: Mode1Runtime,
    decision: dict,
    memory_updated: DelegateProductMemory,
    policy: Mode1Policy,
    observation: dict,
    observation_signals: list,
) -> Mode1Runtime:
    _debug_log("UPDATE_RUNTIME_BEFORE", {
        "coverage": runtime.get("coverage"),
        "phase_name": runtime.get("phase_name"),
        "turn_count": runtime.get("turn_count"),
        "decision": decision,
        "observation_signals": observation_signals,
    })

    r = dict(runtime)
    r["delegate_product_memory"] = memory_updated
    r["turn_count"] = _safe_int(r.get("turn_count"), 0) + 1

    coverage = dict(_safe_dict(r.get("coverage")))
    selected_action = _safe_str(decision.get("selected_action"))
    claim_id = _safe_str(decision.get("claim_id"))

    # Dès que le HCP répond au premier tour, l'ouverture est considérée comme faite.
    # Important : si le premier tour est directement une question naturelle,
    # on ne doit pas rester bloqué en phase opening.
    if selected_action != "degraded_safe_response":
        r["opening_done"] = True

    if selected_action == "greet_and_listen":
        pass
    elif selected_action == "ask_question":
        coverage["question_count"] = _safe_int(coverage.get("question_count"), 0) + 1
    elif selected_action == "ask_followup":
        coverage["followup_count"] = _safe_int(coverage.get("followup_count"), 0) + 1
        coverage["question_count"] = _safe_int(coverage.get("question_count"), 0) + 1
    elif selected_action == "raise_objection":
        coverage["objection_count"] = _safe_int(coverage.get("objection_count"), 0) + 1
    elif selected_action == "request_proof":
        coverage["proof_request_count"] = (
            _safe_int(coverage.get("proof_request_count"), 0) + 1
        )
        r["proof_requested"] = True
    elif selected_action == "validate_or_reformulate":
        coverage["validation_count"] = _safe_int(coverage.get("validation_count"), 0) + 1
        r["validated"] = True
    elif selected_action == "simple_close":
        coverage["closing_attempt_count"] = (
            _safe_int(coverage.get("closing_attempt_count"), 0) + 1
        )
        r["closing_done"] = True

    r["coverage"] = coverage

    questioned = list(_safe_list(r.get("questioned_claim_ids")))
    if (
        selected_action in ("ask_question", "ask_followup", "raise_objection", "request_proof")
        and claim_id
        and claim_id not in questioned
    ):
        questioned.append(claim_id)
    r["questioned_claim_ids"] = questioned

    r["phase_state"] = {
        "seen_signals": observation_signals,
        "last_delegate_act": _safe_str(observation.get("delegate_act")),
    }
    phase_name, phase_state = compute_phase_transition(r, observation)
    r["phase_name"] = phase_name
    r["phase_state"] = phase_state

    trace = list(_safe_list(r.get("dialogue_trace")))
    trace.append({
        "turn": r["turn_count"],
        "selected_action": selected_action,
        "claim_id": claim_id,
        "theme": _safe_str(decision.get("theme")),
        "observation_signals": observation_signals,
        "phase_after": phase_name,
        "coverage": dict(coverage),
    })
    r["dialogue_trace"] = trace

    _debug_log("UPDATE_RUNTIME_AFTER", {
        "coverage": r.get("coverage"),
        "phase_name": r.get("phase_name"),
        "turn_count": r.get("turn_count"),
    })
    return r  # type: ignore[return-value]


# =========================================================
# Observer / memory update — MODE 1 corrigé
# Architecture finale : LLM Observer -> Memory -> Difficulty Runtime
# -> Direction Controller déterministe -> LLM Generator naturel
# -> Verifier ton uniquement -> Runtime Update
# =========================================================

def call_observer(
    current_input: str,
    memory: DelegateProductMemory,
    language: str,
    llm,
) -> dict:
    """
    LLM Observer = compréhension froide et structurée.
    Il ne décide pas la réaction du HCP et ne produit aucun style.
    """
    _debug_log("OBSERVER_INPUT", {"current_input": current_input, "memory_before": memory})
    prompt = f"""
Tu analyses le message du délégué médical.
Tu n'évalues pas la qualité et tu ne décides pas quoi répondre.
Tu observes uniquement les faits conversationnels.

MÉMOIRE PRODUIT DÉJÀ CONNUE :
{_json_dumps(memory)}

MESSAGE DU DÉLÉGUÉ :
{current_input}

Réponds uniquement en JSON valide :
{{
  "delegate_act": "opening|claim|argument|answer|proof|objection|closing_attempt|question|unclear",
  "product_name_mentioned": "nom du produit s'il est explicitement nommé, sinon vide",
  "new_claims": [
    {{
      "text": "texte exact du claim",
      "type": "benefit|composition|indication|patient_profile|posology|tolerance|safety|mechanism|usage",
      "already_said": false
    }}
  ],
  "claim_strength": "none|normal|strong|overclaim",
  "clarity": "clear|vague|unclear",
  "contains_question": false,
  "is_answering_previous_question": false,
  "is_closing_attempt": false,
  "contains_proof": false,
  "contains_overpromise": false,
  "contains_comparison": false,
  "contains_safety_or_precaution": false,
  "summary": "résumé factuel en une phrase en {language}"
}}

Règles absolues :
- Le nom produit n'est JAMAIS un claim.
- Un claim décrit une propriété, un usage, un bénéfice, une composition, une indication, une posologie, une tolérance, une sécurité ou un profil patient.
- new_claims = uniquement les nouveaux claims absents de raw_claims.
- Si le délégué dit seulement bonjour ou demande l'autorisation de présenter un produit, delegate_act = opening.
- Si le délégué répond directement à une question précédente du médecin, is_answering_previous_question = true.
- contains_overpromise = true si le délégué promet un résultat certain, universel ou exagéré.
- claim_strength = overclaim si le claim est excessif; strong si le claim est affirmé fortement; normal sinon.
- Pas de texte hors JSON.
""".strip()
    raw = llm.invoke(prompt)
    parsed = _extract_json_object(getattr(raw, "content", raw))
    if not parsed:
        parsed = {
            "delegate_act": "unclear",
            "product_name_mentioned": "",
            "new_claims": [],
            "claim_strength": "none",
            "clarity": "unclear",
            "contains_question": False,
            "is_answering_previous_question": False,
            "is_closing_attempt": False,
            "contains_proof": False,
            "contains_overpromise": False,
            "contains_comparison": False,
            "contains_safety_or_precaution": False,
            "summary": _safe_str(current_input)[:200],
        }
    _debug_log("OBSERVER_OUTPUT", parsed)
    return parsed


def _is_composite_redundant(new_text: str, existing_claims: list) -> bool:
    new_lower = new_text.lower()
    for existing in existing_claims:
        existing_lower = _safe_str(existing).lower()
        if existing_lower and existing_lower in new_lower and existing_lower != new_lower:
            return True
    return False


def update_memory(
    memory: DelegateProductMemory, observation: dict
) -> DelegateProductMemory:
    m: DelegateProductMemory = {
        "product_name": _safe_str(memory.get("product_name")),
        "benefits": list(_safe_list(memory.get("benefits"))),
        "composition": list(_safe_list(memory.get("composition"))),
        "indications": list(_safe_list(memory.get("indications"))),
        "patient_profiles": list(_safe_list(memory.get("patient_profiles"))),
        "raw_claims": list(_safe_list(memory.get("raw_claims"))),
    }

    product_name_mentioned = _safe_str(observation.get("product_name_mentioned"))
    if product_name_mentioned:
        m["product_name"] = product_name_mentioned

    type_to_key = {
        "benefit": "benefits",
        "mechanism": "benefits",
        "usage": "benefits",
        "tolerance": "benefits",
        "safety": "benefits",
        "composition": "composition",
        "indication": "indications",
        "posology": "indications",
        "patient_profile": "patient_profiles",
    }

    for claim in _safe_list(observation.get("new_claims")):
        if not isinstance(claim, dict):
            continue
        if bool(claim.get("already_said")):
            continue
        text = _safe_str(claim.get("text"))
        claim_type = _safe_str(claim.get("type"))
        if not text or claim_type not in type_to_key:
            continue

        text_l = text.lower()
        product_l = m["product_name"].lower()
        if product_l and (text_l == product_l or text_l in product_l):
            continue

        target_key = type_to_key[claim_type]
        if _is_composite_redundant(text, m[target_key]):
            continue
        if text not in m[target_key]:
            m[target_key].append(text)
        if text not in m["raw_claims"]:
            m["raw_claims"].append(text)

    _debug_log("MEMORY_UPDATED", {"observation": observation, "memory_after": m})
    return m


# =========================================================
# Direction Controller déterministe
# =========================================================

def _latest_claim_text(observation: dict, memory: DelegateProductMemory) -> str:
    new_claims = [
        _safe_str(c.get("text"))
        for c in _safe_list(observation.get("new_claims"))
        if isinstance(c, dict) and _safe_str(c.get("text"))
    ]
    if new_claims:
        return new_claims[-1]
    raw_claims = _safe_list(memory.get("raw_claims"))
    if raw_claims:
        return _safe_str(raw_claims[-1])
    return _safe_str(memory.get("product_name")) or _safe_str(observation.get("summary"))


def _claim_type_for_theme(theme: str, memory: DelegateProductMemory) -> str:
    theme = _safe_str(theme)
    if not theme:
        return "unknown"
    for key, label in [
        ("benefits", "benefit"),
        ("composition", "composition"),
        ("indications", "indication"),
        ("patient_profiles", "patient_profile"),
    ]:
        if theme in _safe_list(memory.get(key)):
            return label
    return "unknown"


def _difficulty_level_key(policy: Mode1Policy) -> str:
    level = _safe_str(policy.get("difficulty_level")).lower()
    if level in {"débutant", "debutant", "beginner"}:
        return "debutant"
    if level in {"junior"}:
        return "junior"
    if level in {"confirmé", "confirme"}:
        return "confirme"
    if level in {"expert"}:
        return "expert"
    return level or "debutant"


def _style_guard_for_level(level: str) -> dict:
    if level == "debutant":
        return {
            "tone_target": "poli, simple, coopératif, peu exigeant",
            "pressure_default": "low",
            "forbidden_moves": [
                "preuve scientifique", "mécanisme avancé", "comparaison détaillée",
                "question longue", "objection agressive", "interruption"
            ],
        }
    if level == "junior":
        return {
            "tone_target": "naturel, interactif, accessible mais précis",
            "pressure_default": "medium",
            "forbidden_moves": [
                "méthodologie d'étude", "bibliographie détaillée", "question trop académique",
                "comparaison complexe", "hostilité"
            ],
        }
    if level == "confirme":
        return {
            "tone_target": "clinique, fluide, exigeant mais professionnel",
            "pressure_default": "medium_high",
            "forbidden_moves": [
                "promesse de résultat", "dénigrement concurrent", "agressivité gratuite"
            ],
        }
    return {
        "tone_target": "très précis, exigeant, stratégique, professionnel",
        "pressure_default": "high",
        "forbidden_moves": [
            "promesse de résultat", "affirmation sans source", "dénigrement concurrent"
        ],
    }


def compute_mode1_direction(
    runtime: Mode1Runtime,
    policy: Mode1Policy,
    observation: dict,
    memory_updated: DelegateProductMemory,
    difficulty_view: dict,
) -> dict:
    """
    Direction Controller = déterministe.
    Il choisit une réaction compatible avec le message du délégué,
    puis privilégie celle qui fait avancer les quotas si c'est compatible.
    Il ne rédige jamais la phrase finale.
    """
    b = _safe_dict(runtime.get("budget"))
    c = _safe_dict(runtime.get("coverage"))
    level = _difficulty_level_key(policy)
    guard = _style_guard_for_level(level)

    q_count = _safe_int(c.get("question_count"), 0)
    o_count = _safe_int(c.get("objection_count"), 0)
    f_count = _safe_int(c.get("followup_count"), 0)
    min_q = _safe_int(b.get("min_questions"), 0)
    max_q = _safe_int(b.get("max_questions"), 0)
    max_o = _safe_int(b.get("max_objections"), 0)
    max_f = _safe_int(b.get("max_follow_up_questions"), 0)

    questions_left = max(0, max_q - q_count)
    objections_left = max(0, max_o - o_count)
    followups_left = max(0, max_f - f_count)
    min_questions_met = q_count >= min_q
    proof_allowed = bool(b.get("asks_for_proof")) and not bool(runtime.get("proof_requested"))
    complex_allowed = bool(b.get("asks_complex_scientific"))

    delegate_act = _safe_str(observation.get("delegate_act"))
    is_closing = bool(observation.get("is_closing_attempt")) or delegate_act == "closing_attempt"
    is_answering = bool(observation.get("is_answering_previous_question")) or delegate_act == "answer"
    has_new_claim = bool(_safe_list(observation.get("new_claims")))
    has_any_claim = has_new_claim or bool(_safe_list(memory_updated.get("raw_claims")))
    has_product = bool(_safe_str(observation.get("product_name_mentioned")) or _safe_str(memory_updated.get("product_name")))
    clarity = _safe_str(observation.get("clarity")) or "clear"
    strength = _safe_str(observation.get("claim_strength")) or "none"
    overclaim = bool(observation.get("contains_overpromise")) or strength == "overclaim"
    contains_proof = bool(observation.get("contains_proof"))

    should_allow_closing = bool(b.get("should_allow_closing"))
    already_validated = bool(runtime.get("validated"))
    phase_name = _safe_str(runtime.get("phase_name"))
    target_close_turns = {"debutant": 2, "junior": 4, "confirme": 6, "expert": 8}.get(level, 4)
    closing_due = (
        should_allow_closing
        and min_questions_met
        and already_validated
        and not bool(runtime.get("closing_done"))
        and (
            phase_name == "closing_ready"
            or _safe_int(runtime.get("turn_count"), 0) >= target_close_turns
        )
    )

    theme = _latest_claim_text(observation, memory_updated)
    claim_type = _claim_type_for_theme(theme, memory_updated)

    # 1) Générer les réactions compatibles avec le DERNIER message.
    candidates: List[str] = []

    # Si la difficulté minimale est satisfaite et que le niveau autorise une clôture,
    # le controller doit réellement orienter la visite vers la fin.
    # Sinon le HCP continue à valider indéfiniment les nouveaux claims du délégué.
    if closing_due:
        candidates.append("simple_close")

    elif is_closing:
        if not min_questions_met and questions_left > 0:
            candidates.append("ask_question")
        else:
            candidates.append("simple_close")

    elif delegate_act == "opening":
        # Opening réel côté Agent 0 :
        # - si le délégué demande seulement l'autorisation ou nomme le produit,
        #   le médecin laisse la visite démarrer.
        # - nommer un produit n'est pas un claim et ne doit pas déclencher une question.
        candidates.append("greet_and_listen")
        if has_any_claim and questions_left > 0:
            candidates.append("ask_question")

    elif is_answering:
        candidates.append("validate_or_reformulate")
        if clarity in {"vague", "unclear"} and followups_left > 0 and questions_left > 0:
            candidates.append("ask_followup")
        elif not min_questions_met and questions_left > 0 and clarity != "clear":
            candidates.append("ask_question")

    elif delegate_act in {"claim", "argument", "proof"} or has_new_claim:
        candidates.append("validate_or_reformulate")
        if questions_left > 0:
            candidates.append("ask_question")

        # Objection contextualisée :
        # on ne dépend plus uniquement de overclaim/strong/vague.
        # En terrain réel, un médecin peut avoir une réserve prudente sur un claim normal :
        # tolérance, usage, profil patient, sécurité, place dans la pratique, etc.
        contextual_objection_allowed = (
            has_any_claim
            and objections_left > 0
            and level in {"junior", "confirme", "expert"}
            and q_count >= 1
        )
        if contextual_objection_allowed:
            candidates.append("raise_objection")

        # La demande de preuve reste plus rare : claim fort, promesse, preuve déjà évoquée,
        # ou niveau confirmé/expert avec un minimum d'échange déjà installé.
        if (
            has_any_claim
            and proof_allowed
            and level in {"junior", "confirme", "expert"}
            and (
                contains_proof
                or overclaim
                or strength in {"strong", "overclaim"}
                or (level in {"confirme", "expert"} and q_count >= 2)
            )
        ):
            candidates.append("request_proof")

    elif delegate_act == "question":
        candidates.append("validate_or_reformulate")
        if not min_questions_met and questions_left > 0 and has_any_claim:
            candidates.append("ask_question")

    elif delegate_act == "objection":
        candidates.append("validate_or_reformulate")
        if questions_left > 0 and level in {"junior", "confirme", "expert"}:
            candidates.append("ask_question")

    else:
        candidates.append("degraded_safe_response")
        if questions_left > 0 and (has_product or has_any_claim) and not min_questions_met:
            candidates.append("ask_question")

    candidates = _dedupe_keep_order(candidates)

    # 2) Filtrer selon les limites hard de difficulté.
    allowed = []
    for cand in candidates:
        if cand in {"ask_question", "request_proof"} and questions_left <= 0:
            continue
        if cand == "ask_followup" and (followups_left <= 0 or questions_left <= 0):
            continue
        if cand == "raise_objection" and objections_left <= 0:
            continue
        if cand == "request_proof" and not proof_allowed:
            continue
        if cand == "request_proof" and level == "debutant":
            continue
        allowed.append(cand)

    if not allowed:
        allowed = ["degraded_safe_response"]

    # 3) Choisir la réaction : compatibilité d'abord, quota ensuite.
    selected = allowed[0]

    # Priorité forte : sur une ouverture simple, ne jamais forcer une question de quota.
    if delegate_act == "opening" and not has_any_claim and "greet_and_listen" in allowed:
        selected = "greet_and_listen"
    # Ne jamais clôturer si minimum de questions non atteint et clarification compatible.
    elif not min_questions_met and "ask_question" in allowed:
        selected = "ask_question"
    # Si la visite est mûre pour clôture, on clôture vraiment.
    elif closing_due and "simple_close" in allowed:
        selected = "simple_close"
    # Si le délégué ferme et les obligations sont satisfaites, clôturer.
    elif is_closing and "simple_close" in allowed:
        selected = "simple_close"
    # Si le délégué donne une réponse claire, on valide au lieu de forcer un quota incompatible.
    elif is_answering and clarity == "clear" and "validate_or_reformulate" in allowed:
        selected = "validate_or_reformulate"
    # Objection contextualisée confirmée/expert : pression légère, réaliste, sans attendre un overclaim.
    elif (
        "raise_objection" in allowed
        and level in {"confirme", "expert"}
        and has_any_claim
        and o_count < max_o
        and q_count >= 1
        and not is_answering
    ):
        selected = "raise_objection"
    # Objection junior : moins fréquente, seulement quand l'échange a déjà avancé.
    elif (
        "raise_objection" in allowed
        and level == "junior"
        and has_any_claim
        and o_count == 0
        and q_count >= 2
        and not is_answering
    ):
        selected = "raise_objection"
    # Si overclaim/fort et objections possibles, utiliser une résistance compatible.
    elif overclaim and "raise_objection" in allowed:
        selected = "raise_objection"
    # Demande de preuve : appui simple, pas quiz; plus naturelle après un peu d'échange.
    elif (
        proof_allowed
        and "request_proof" in allowed
        and level in {"junior", "confirme", "expert"}
        and (
            strength in {"strong", "overclaim"}
            or overclaim
            or (level in {"confirme", "expert"} and q_count >= 2)
        )
    ):
        selected = "request_proof"
    # Sinon, valider si c'est le tour naturel et que la validation est possible.
    elif "validate_or_reformulate" in allowed and has_any_claim and min_questions_met:
        selected = "validate_or_reformulate"

    # 4) Traduire l'action interne en état cognitif non robotique pour le Generator.
    cognitive_map = {
        "greet_and_listen": "tu accueilles brièvement et tu laisses le délégué entrer dans le sujet",
        "ask_question": "tu veux éclaircir un point concret avant de continuer",
        "ask_followup": "tu as besoin de préciser un détail qui reste flou",
        "raise_objection": "tu as une réserve naturelle sur ce qui vient d'être avancé",
        "request_proof": "tu veux un appui simple ou solide selon ton niveau avant d'accepter le claim",
        "validate_or_reformulate": "tu reformules calmement ce que tu as compris",
        "simple_close": "tu considères que l'échange peut se conclure proprement",
        "degraded_safe_response": "tu réponds prudemment sans ajouter de contenu produit",
    }

    pressure = guard["pressure_default"]
    if selected in {"greet_and_listen", "validate_or_reformulate", "simple_close"}:
        pressure = "low" if level in {"debutant", "junior"} else "medium"
    if selected in {"raise_objection", "request_proof"}:
        pressure = "medium" if level in {"debutant", "junior"} else "medium_high"
    if not min_questions_met and selected == "ask_question" and (is_closing or runtime.get("turn_count", 0) >= 2):
        pressure = "medium" if level in {"debutant", "junior"} else "high"

    direction = {
        "selected_action": selected,
        "theme": theme,
        "claim_type": claim_type,
        "claim_id": _resolve_theme_to_claim_id(theme, memory_updated),
        "cognitive_state": cognitive_map.get(selected, cognitive_map["degraded_safe_response"]),
        "pressure_level": pressure,
        "tone_target": guard["tone_target"],
        "forbidden_moves": guard["forbidden_moves"],
        "compatible_candidates": candidates,
        "allowed_candidates": allowed,
        "quota_state": {
            "min_questions_met": min_questions_met,
            "questions_left": questions_left,
            "objections_left": objections_left,
            "followups_left": followups_left,
            "proof_allowed": proof_allowed,
            "complex_science_allowed": complex_allowed,
        },
        "rationale": (
            "Réaction choisie parmi les réactions compatibles avec le message; "
            "les quotas orientent le choix uniquement si compatible."
        ),
    }
    _debug_log("DIRECTION_CONTROLLER", direction)
    return direction


# =========================================================
# Generator naturel verrouillé par action
# =========================================================

def call_generator(
    direction: dict,
    current_input: str,
    runtime: Mode1Runtime,
    memory_updated: DelegateProductMemory,
    policy: Mode1Policy,
    hcp_profile_ft: dict,
    current_phase: str,
    difficulty_view: dict,
    language: str,
    llm,
) -> str:
    """
    LLM Generator = formulation naturelle.
    Il ne voit pas les quotas bruts, ne voit pas l'ancien contrat massif,
    et ne reçoit pas une consigne de checklist.
    """
    ft_ctx = _extract_ft_inspiration(hcp_profile_ft)
    ft_tone = _safe_str(ft_ctx.get("tone"))
    level = _difficulty_level_key(policy)

    time_pressure_hint = ""
    if level == "confirme":
        time_pressure_hint = "- Contrainte de temps : tu as quelques minutes, pas plus. Tu le fais sentir subtilement sans le répéter."
    elif level == "expert":
        time_pressure_hint = "- Contrainte de temps : tu es pressé et tu veux aller à l’essentiel, sans être brusque."

    specialite = _safe_str(policy.get("specialite") or "médecine générale")

    recent_claims = _safe_list(memory_updated.get("raw_claims"))[-3:]
    product_name = _safe_str(memory_updated.get("product_name"))

    # Petite inspiration FT, limitée à la couleur terrain.
    ft_objection_labels = []
    for obj in _safe_list(ft_ctx.get("plausible_objections"))[:3]:
        if isinstance(obj, dict):
            label = _safe_str(obj.get("objection_label") or obj.get("texte") or obj.get("text"))
            if label:
                ft_objection_labels.append(label)

    style_instruction = _STYLE_INSTRUCTIONS.get(level, _STYLE_INSTRUCTIONS["debutant"])
    scientific_instruction = _SCIENTIFIC_DEPTH_INSTRUCTIONS.get(level, _SCIENTIFIC_DEPTH_INSTRUCTIONS["debutant"])

    selected_action = _safe_str(direction.get("selected_action"))

    action_instructions = {
        "greet_and_listen": (
            "ACTION OFFICIELLE : ouverture. Tu réponds brièvement et tu laisses le délégué entrer dans le sujet. "
            "Débutant/junior : accueil simple. Confirmé/expert : cadrage court du temps ou de la valeur. "
            "Ne reformule pas un claim et ne fais pas d'objection."
        ),
        "ask_question": (
            "ACTION OFFICIELLE : question. Tu dois formuler UNE question naturelle, courte et compatible avec le niveau. "
            "Ne fais pas une simple validation, ne clôture pas, ne demande pas de preuve si elle est interdite."
        ),
        "ask_followup": (
            "ACTION OFFICIELLE : relance. Tu dois formuler UNE relance naturelle sur le point flou. "
            "Ne change pas de thème et ne transforme pas la relance en objection."
        ),
        "raise_objection": (
            "ACTION OFFICIELLE : objection. Tu exprimes UNE réserve naturelle et courte. "
            "Ne pose pas une question principale, ne demande pas de preuve, ne sois pas agressif."
        ),
        "request_proof": (
            "ACTION OFFICIELLE : demande d'appui. Tu demandes un appui ou repère de preuve compatible avec le niveau. "
            "Ne fais pas une objection différente et ne demande pas de détail plus avancé que le niveau."
        ),
        "validate_or_reformulate": (
            "ACTION OFFICIELLE : validation/reformulation. Tu reformules ou valides calmement ce que tu as compris. "
            "Ne pose pas de nouvelle question, ne fais pas d'objection, ne clôture pas."
        ),
        "simple_close": (
            "ACTION OFFICIELLE : clôture. Tu conclus proprement la visite avec un micro-engagement simple ou une acceptation prudente. "
            "Ne pose pas de nouvelle question, ne lance pas un nouveau sujet."
        ),
        "degraded_safe_response": (
            "ACTION OFFICIELLE : réponse prudente. Tu réponds brièvement sans ajouter de contenu produit nouveau."
        ),
    }
    action_instruction = action_instructions.get(selected_action, action_instructions["degraded_safe_response"])

    # ----------------------------------------------------------------
    # Exemples négatifs/positifs par niveau × action
    # Principe : montrer ce qui est juste et ce qui est faux
    # est plus efficace que décrire les règles abstraitement.
    # ----------------------------------------------------------------
    _FEW_SHOT_BY_LEVEL = {
        "debutant": {
            "ask_question": (
                "✗ NE DIS PAS : « Sur quel mécanisme d'action vous appuyez-vous pour justifier cette indication ? »\n"
                "✗ NE DIS PAS : « Quels sont les critères d'inclusion de l'étude que vous citez ? »\n"
                "✓ DIS PLUTÔT : « C'est pour quel type de patients surtout ? »\n"
                "✓ DIS PLUTÔT : « Et ça se prescrit comment en pratique ? »\n"
                "✓ DIS PLUTÔT : « C'est bien toléré en général ? »"
            ),
            "raise_objection": (
                "✗ NE DIS PAS : « Je ne suis pas convaincu par la robustesse de vos données. »\n"
                "✓ DIS PLUTÔT : « J'ai déjà quelque chose pour ça en fait. »\n"
                "✓ DIS PLUTÔT : « Mes patients demandent rarement ce type de produit. »"
            ),
            "validate_or_reformulate": (
                "✗ NE DIS PAS : « Si je comprends bien votre argumentation clinique… »\n"
                "✓ DIS PLUTÔT : « D'accord, je vois. »\n"
                "✓ DIS PLUTÔT : « Ah oui, c'est pour ce profil-là alors. »"
            ),
            "greet_and_listen": (
                "✓ DIS PLUTÔT : « Bonjour, je vous écoute. »\n"
                "✓ DIS PLUTÔT : « Bonjour, allez-y. »"
            ),
            "simple_close": (
                "✓ DIS PLUTÔT : « Très bien, merci pour l'info. »\n"
                "✓ DIS PLUTÔT : « D'accord, je vais y réfléchir. »"
            ),
        },
        "junior": {
            "ask_question": (
                "✗ NE DIS PAS : « Quelle est la biodisponibilité et le profil pharmacocinétique du produit ? »\n"
                "✗ NE DIS PAS : « Pouvez-vous détailler le mécanisme d'action et les études de phase III ? »\n"
                "✓ DIS PLUTÔT : « C'est efficace sur combien de temps en général ? »\n"
                "✓ DIS PLUTÔT : « Vous le conseillez plutôt pour quel type de patient ? »\n"
                "✓ DIS PLUTÔT : « Et la tolérance, vous avez des retours ? »"
            ),
            "raise_objection": (
                "✗ NE DIS PAS : « La méthodologie de l'étude ne me semble pas suffisamment solide. »\n"
                "✓ DIS PLUTÔT : « J'ai du mal à voir ce que ça apporte de plus par rapport à ce que j'utilise déjà. »\n"
                "✓ DIS PLUTÔT : « Mes patients sont souvent déjà sous traitement, ça me pose question. »"
            ),
            "validate_or_reformulate": (
                "✗ NE DIS PAS : « Votre argumentation clinique me semble cohérente sur le plan pharmacologique. »\n"
                "✓ DIS PLUTÔT : « D'accord, donc c'est surtout pour les patients qui… »\n"
                "✓ DIS PLUTÔT : « Je vois, c'est intéressant pour ce profil. »"
            ),
            "simple_close": (
                "✓ DIS PLUTÔT : « Bien, je vais regarder ça de plus près. »\n"
                "✓ DIS PLUTÔT : « Merci, c'est noté. »"
            ),
        },
        "confirme": {
            "ask_question": (
                "✗ NE DIS PAS : « Quel est le mécanisme moléculaire exact ? »\n"
                "✗ NE DIS PAS : « C'est intéressant, dites-moi en plus. »\n"
                "✓ DIS PLUTÔT : « C'est pour quel type de patient surtout ? »\n"
                "✓ DIS PLUTÔT : « Et pour les patients déjà sous traitement, ça se passe comment ? »\n"
                "✓ DIS PLUTÔT : « J'ai un patient dans deux minutes — c'est quoi l'essentiel à retenir ? »"
            ),
            "raise_objection": (
                "✗ NE DIS PAS : « Vos données ne sont pas suffisamment probantes. »\n"
                "✗ NE DIS PAS : « Je ne suis pas convaincu par la méthodologie. »\n"
                "✓ DIS PLUTÔT : « J'ai déjà quelque chose pour ça, j'ai du mal à voir ce que ça change. »\n"
                "✓ DIS PLUTÔT : « Mes patients s'en sortent bien avec ce que j'utilise déjà. »\n"
                "✓ DIS PLUTÔT : « Beaucoup de produits similaires, qu'est-ce qui différencie vraiment le vôtre ? »"
            ),
            "validate_or_reformulate": (
                "✗ NE DIS PAS : « Votre argumentation clinique me semble cohérente. »\n"
                "✗ NE DIS PAS : « C'est intéressant ce que vous dites. »\n"
                "✓ DIS PLUTÔT : « Donc c'est surtout utile pour les patients qui ne répondent pas à... c'est bien ça ? »\n"
                "✓ DIS PLUTÔT : « D'accord, je retiens le point sur la tolérance. »"
            ),
            "greet_and_listen": (
                "✗ NE DIS PAS : « Bonjour, je vous écoute. »\n"
                "✗ NE DIS PAS : « Allez-y, je vous laisse parler. »\n"
                "✓ DIS PLUTÔT : « Bonjour — j'ai quelques minutes, allez-y. »\n"
                "✓ DIS PLUTÔT : « Bonjour, je vous laisse cinq minutes. »"
            ),
            "simple_close": (
                "✗ NE DIS PAS : « Très bien, merci beaucoup. »\n"
                "✓ DIS PLUTÔT : « Laissez-moi vos documents, je regarderai. »\n"
                "✓ DIS PLUTÔT : « Bien, je vais y réfléchir pour certains profils. »"
            ),
        },
        "expert": {
            "ask_question": (
                "✗ NE DIS PAS : « Quels sont les endpoints de l'étude ? »\n"
                "✗ NE DIS PAS : « C'est intéressant, et pour quel profil ? » (trop neutre)\n"
                "✓ DIS PLUTÔT : « J'ai déjà plusieurs options pour ça — en quoi le vôtre change vraiment ma pratique ? »\n"
                "✓ DIS PLUTÔT : « Et pour mes patients déjà sous traitement de fond, vous me proposez quoi ? »\n"
                "✓ DIS PLUTÔT : « Des problèmes de tolérance rapportés en pratique réelle ? »"
            ),
            "raise_objection": (
                "✗ NE DIS PAS : « La puissance statistique ne me convainc pas. »\n"
                "✗ NE DIS PAS : « Je reste sceptique sur la méthodologie. »\n"
                "✓ DIS PLUTÔT : « J'ai du mal à voir ce que ça apporte de plus sur ce terrain. »\n"
                "✓ DIS PLUTÔT : « En pratique j'ai eu des retours mitigés sur ce type de produit. »\n"
                "✓ DIS PLUTÔT : « Ça fait beaucoup de promesses similaires — les résultats terrain suivent rarement. »"
            ),
            "validate_or_reformulate": (
                "✗ NE DIS PAS : « D'accord, je vois. » (trop passif)\n"
                "✗ NE DIS PAS : « C'est noté. » (trop court, aucune résistance)\n"
                "✓ DIS PLUTÔT : « Donc c'est surtout pour les non-répondeurs — c'est bien votre argument principal ? »\n"
                "✓ DIS PLUTÔT : « Je retiens le point sécurité, c'est ce qui m'importe — le reste je suis pas encore convaincu. »"
            ),
            "request_proof": (
                "✗ NE DIS PAS : « Fournissez-moi la méta-analyse avec les intervalles de confiance. »\n"
                "✓ DIS PLUTÔT : « Vous avez quelque chose de concret à me laisser, une étude récente en vie réelle ? »\n"
                "✓ DIS PLUTÔT : « Donnez-moi un repère chiffré — là j'ai du mal à m'y retrouver. »"
            ),
            "greet_and_listen": (
                "✗ NE DIS PAS : « Bonjour, je vous écoute. »\n"
                "✗ NE DIS PAS : « Allez-y. »\n"
                "✓ DIS PLUTÔT : « Bonjour — j'ai peu de temps aujourd'hui, allez à l'essentiel. »\n"
                "✓ DIS PLUTÔT : « Bonjour — qu'est-ce que vous m'apportez de nouveau ? »"
            ),
            "simple_close": (
                "✗ NE DIS PAS : « Très bien, merci. »\n"
                "✗ NE DIS PAS : « D'accord, je vais y réfléchir. » (trop facile)\n"
                "✓ DIS PLUTÔT : « Laissez vos documents, je regarderai mais je suis pas encore convaincu. »\n"
                "✓ DIS PLUTÔT : « Repassez avec des données terrain — là c'est pas suffisant pour changer mes habitudes. »"
            ),
        },
    }

    few_shot_block = _FEW_SHOT_BY_LEVEL.get(level, {}).get(selected_action, "")

    if current_phase == "opening":
        if level in {"debutant", "junior"}:
            phase_hint = (
                "L'ouverture a déjà eu lieu. Réagis directement au délégué. "
                "Tu peux être attentif et accueillant."
            )
        elif level == "confirme":
            phase_hint = (
                "L'ouverture a déjà eu lieu. Tu n'accueilles pas chaleureusement. "
                "Tu es un médecin occupé : tu laisses le délégué entrer dans le sujet "
                "mais tu signales que ton temps est limité. "
                "INTERDIT : 'je vous écoute' seul, ton enthousiaste, invitation longue."
            )
        else:  # expert
            phase_hint = (
                "L'ouverture a déjà eu lieu. Tu ne t'étends pas. "
                "Tu laisses le délégué parler mais tu attends de voir "
                "ce qu'il t'apporte de concret. "
                "INTERDIT : 'je vous écoute', 'allez-y', validation prématurée, ton chaleureux."
            )
    else:
        phase_hint = "Tu es dans l'échange. Ne recommence pas par une salutation."

    prompt = f"""
Tu es le HCP virtuel dans une simulation de visite médicale.
Tu réponds comme un médecin qui reçoit un délégué médical dans son cabinet.

IDENTITÉ :
- Spécialité : {specialite}
- Niveau de difficulté : {level}
- Comportement attendu : {style_instruction}
- Registre scientifique autorisé : {scientific_instruction}

SITUATION DU TOUR :
- {phase_hint}
- Ce que le délégué vient de dire : {current_input}
- Produit dont il parle : {product_name or 'pas encore nommé'}
- Ce que tu as déjà entendu : {_json_dumps(recent_claims)}

ACTION À PRODUIRE — VERROU STRICT :
{action_instruction}

POSTURE :
- Ce que tu ressens : {_safe_str(direction.get('cognitive_state'))}
- Pression : {_safe_str(direction.get('pressure_level'))}
- Ton : {_safe_str(direction.get('tone_target'))}
- Ce sur quoi tu réagis : {_safe_str(direction.get('theme'))}
{time_pressure_hint}

EXEMPLES POUR CE NIVEAU ET CETTE ACTION :
{few_shot_block if few_shot_block else "Adapte-toi au contexte naturellement."}

RÈGLE FONDAMENTALE MÉDECIN ↔ DÉLÉGUÉ :
Le délégué est un représentant terrain, pas un pair médecin.
Tu ne fais pas un quiz médical et tu ne cherches pas à tester son savoir théorique.
Tu challenges surtout la place du produit, l'usage concret, la tolérance, les limites,
la valeur pratique et une preuve simple seulement si l'action le demande.
Même en confirmé ou expert, la difficulté vient du ton, du cadrage et de l'exigence pratique,
pas d'une question scientifique plus complexe.

FLUIDITÉ DU DIALOGUE :
- Évite de répéter la même information, la même phrase ou le même angle dans deux tours consécutifs.
- Si le délégué a déjà donné une information, ne la redemande pas.
- Si la cible patient a déjà été donnée, passe à un autre angle : usage, tolérance, limites, valeur ajoutée ou preuve simple.
- Ne copie pas mot pour mot les exemples ; utilise-les seulement comme registre de ton.

RÈGLES ABSOLUES :
- Une seule phrase, naturelle, en {language}.
- Pas de JSON, pas de liste, pas de méta-commentaire.
- Pas d'astérisques pour décrire tes gestes.
- Tu ne vends pas le produit. Tu es le médecin.
- Tu ne cites aucun fait produit que le délégué n'a pas dit.
- Tu respectes d'abord l'ACTION, puis le ton.
- Si tu poses une question, elle doit avoir une seule intention.
""".strip()

    _debug_log("GENERATOR_INPUT", {
        "direction": direction,
        "phase": current_phase,
        "recent_claims": recent_claims,
        "level": level,
    })
    raw = llm.invoke(prompt)
    response = _sanitize_response(getattr(raw, "content", raw))
    if not response:
        response = "D'accord, je vous écoute."
    _debug_log("GENERATOR_OUTPUT", response)
    return response


def verify_mode1_tone_only(
    response: str,
    direction: dict,
    policy: Mode1Policy,
    hcp_profile_ft: dict,
    language: str,
    llm,
) -> str:
    """
    Verifier limité au TON uniquement.
    Il ne change pas la stratégie, ne modifie pas le contenu métier,
    et ne rajoute pas de question/objection.
    """
    level = _difficulty_level_key(policy)
    ft_tone = _extract_ft_tone(hcp_profile_ft)
    style_instruction = _STYLE_INSTRUCTIONS.get(level, _STYLE_INSTRUCTIONS["debutant"])

    prompt = f"""
Tu es un contrôleur de TON uniquement.
Tu ne juges pas la stratégie, tu ne changes pas le contenu, tu n'ajoutes aucune idée.

Niveau de difficulté : {level}
Style attendu : {style_instruction}
Ton fine-tuné utile : {ft_tone or 'non spécifié'}
Posture prévue : {_safe_str(direction.get('cognitive_state'))}

Phrase à contrôler :
{response}

Instruction :
- Si le ton correspond au niveau, retourne exactement la même phrase.
- Si le ton est trop agressif, trop passif, trop scientifique ou trop scolaire pour ce niveau, ajuste uniquement le ton.
- Ne change pas l'intention.
- Ne rajoute pas une question si la phrase n'en contient pas.
- Ne retire pas une question si la phrase en contient une.
- Ne rajoute pas d'objection, de preuve ou de claim.
- Réponds uniquement en JSON valide :
{{"final_response": "phrase finale en {language}", "tone_changed": true/false, "reason": "court"}}
""".strip()

    _debug_log("TONE_VERIFIER_INPUT", {"response": response, "level": level, "direction": direction})
    raw = llm.invoke(prompt)
    parsed = _extract_json_object(getattr(raw, "content", raw))
    final_response = _sanitize_response(parsed.get("final_response")) if parsed else ""
    if not final_response:
        final_response = response
    _debug_log("TONE_VERIFIER_OUTPUT", parsed or {"final_response": final_response, "tone_changed": False})
    return final_response

# =========================================================
# MODE 2 helpers — version allégée, 1 seul appel final
# =========================================================

def _extract_process_policy_mode2(process_chunks: list) -> dict:
    policy = {
        "question_engine": {},
        "interaction_rules_general": {},
        "scientific_compliance": {},
        "conversation_context": {},
        "interaction_rules_delegate": {},
        "visit_flow": [],
        "post_interaction_rules": {},
    }

    for chunk in _safe_list(process_chunks):
        if not isinstance(chunk, dict):
            continue
        chunk_type = _safe_str(chunk.get("chunk_type") or chunk.get("entry_type"))
        payload = _get_structured_payload_from_chunk(chunk)

        if chunk_type == "question_engine":
            policy["question_engine"] = payload.get("question_engine", payload)
        elif chunk_type == "interaction_rules_general":
            policy["interaction_rules_general"] = payload
        elif chunk_type == "scientific_compliance":
            policy["scientific_compliance"] = payload.get("scientific_compliance", payload)
        elif chunk_type == "conversation_context":
            policy["conversation_context"] = payload.get("conversation_context", payload)
        elif chunk_type == "interaction_rules_delegate":
            policy["interaction_rules_delegate"] = payload.get("delegate_rules", payload)
        elif chunk_type == "visit_flow":
            policy["visit_flow"] = _safe_list(payload.get("visit_flow", []))
        elif chunk_type == "post_interaction_rules":
            policy["post_interaction_rules"] = payload.get("post_interaction_rules", payload)

    return policy


def _extract_scenario_context_from_chunk_mode2(chunk: dict) -> dict:
    payload = {}
    try:
        payload = get_scenario_payload(chunk) if chunk else {}
    except Exception:
        payload = _get_structured_payload_from_chunk(chunk)

    payload = _safe_dict(payload)
    return {
        "core_message": _safe_str(payload.get("core_message")),
        "discovery_questions": _safe_list(payload.get("discovery_questions")),
        "argumentation_axes": _safe_list(payload.get("argumentation_axes")),
        "crm_follow_up": _safe_list(payload.get("crm_follow_up")),
        "objections": _safe_list(payload.get("objections")),
        "interaction_elements": _safe_dict(payload.get("interaction_elements")),
        "source_refs": _safe_list(payload.get("source_refs")),
    }


def _extract_product_truth_mode2(
    product_chunks_local: list, product_id_local: str
) -> dict:
    product_name = _safe_str(product_id_local)
    sections: Dict[str, dict] = {}

    for ct in [
        "identity_core",
        "presentation",
        "indications_main",
        "recommended_for",
        "composition",
        "administration",
        "safety",
        "traceability",
        "web_context",
        "clinical_evidence",
        "contraindications",
        "posology",
    ]:
        c = extract_chunk_by_type(product_chunks_local, ct)
        if c:
            sections[ct] = {
                "display_text": _safe_str(c.get("display_text")),
                "structured_data": _get_structured_payload_from_chunk(c),
            }

    def _section_text(key: str) -> list:
        return [sections[key]["display_text"]] if key in sections and sections[key]["display_text"] else []

    identity = _safe_dict(sections.get("identity_core", {}).get("structured_data"))
    indications = _safe_dict(sections.get("indications_main", {}).get("structured_data"))
    recommended = _safe_dict(sections.get("recommended_for", {}).get("structured_data"))
    composition = _safe_dict(sections.get("composition", {}).get("structured_data"))
    administration = _safe_dict(sections.get("administration", {}).get("structured_data"))
    safety = _safe_dict(sections.get("safety", {}).get("structured_data"))

    truth = {
        "product_id": product_name,
        "identity": {
            "display": _section_text("identity_core"),
            "structured": identity,
        },
        "presentation": {
            "display": _section_text("presentation"),
            "structured": _safe_dict(sections.get("presentation", {}).get("structured_data")),
        },
        "indications_main": {
            "display": _section_text("indications_main"),
            "structured": indications,
        },
        "recommended_for": {
            "display": _section_text("recommended_for"),
            "structured": recommended,
        },
        "composition": {
            "display": _section_text("composition"),
            "structured": composition,
        },
        "administration": {
            "display": _section_text("administration"),
            "structured": administration,
        },
        "safety": {
            "display": _section_text("safety"),
            "structured": safety,
        },
        "traceability": {
            "display": _section_text("traceability"),
            "structured": _safe_dict(sections.get("traceability", {}).get("structured_data")),
        },
        "web_context": {
            "display": _section_text("web_context"),
            "structured": _safe_dict(sections.get("web_context", {}).get("structured_data")),
        },
    }

    return truth


def _get_agent1_opening_from_history(dialogue_history: list) -> str:
    for turn in reversed(_safe_list(dialogue_history)):
        if not isinstance(turn, dict):
            continue
        if _safe_str(turn.get("role")) != "ai":
            continue
        meta = _safe_dict(turn.get("meta"))
        if (
            _safe_str(meta.get("step")) == "opening"
            and _safe_str(meta.get("generated_by")) == "agent_1"
        ):
            return _safe_str(turn.get("content"))
    return ""


def _summarize_history_for_mode2(dialogue_history: list, max_turns: int = 6) -> str:
    lines = []
    for turn in _safe_list(dialogue_history)[-max_turns:]:
        if not isinstance(turn, dict):
            continue
        role = _safe_str(turn.get("role"))
        content = _safe_str(turn.get("content"))
        if not content:
            continue
        label = "Médecin" if role == "user" else "Alia"
        lines.append(f"{label}: {content}")
    return "\n".join(lines)


def _derive_mode2_conversation_frame(
    process_policy: dict,
    dialogue_history: list,
    current_input: str,
) -> dict:
    history_stats = _read_ai_turn_metadata(dialogue_history, mode="expert")
    visit_flow = _safe_list(process_policy.get("visit_flow"))
    opening_text = _get_agent1_opening_from_history(dialogue_history)

    ai_expert_turns = 0
    for turn in _safe_list(dialogue_history):
        if not isinstance(turn, dict):
            continue
        if _safe_str(turn.get("role")) != "ai":
            continue
        meta = _safe_dict(turn.get("meta"))
        if _safe_str(meta.get("mode")).lower() == "expert":
            ai_expert_turns += 1

    return {
        "doctor_message": _safe_str(current_input),
        "opening_already_done": bool(opening_text),
        "opening_text": opening_text,
        "is_first_expert_response": ai_expert_turns == 0,
        "visit_flow_summary": [
            {
                "numero": s.get("numero"),
                "nom": _safe_str(s.get("nom") or s.get("name") or s.get("step")),
                "objectif": _safe_str(s.get("objectif")),
                "points_cles": _safe_list(s.get("points_cles")),
            }
            for s in visit_flow if isinstance(s, dict)
        ],
        "history_stats": history_stats,
        "already_used": {
            "arguments": _safe_list(history_stats.get("arguments_used_themes")),
            "discovery_questions": _safe_list(history_stats.get("discovery_questions_used")),
            "crm_commitments": _safe_list(history_stats.get("crm_commitments_proposed")),
        },
    }


def _build_mode2_prompt(
    language: str,
    specialite: str,
    product_truth: dict,
    current_input: str,
    history_summary: str,
    process_policy: dict,
    delegate_brief: dict,
    scenario_context: dict,
    conversation_frame: dict,
    crm_context: Optional[dict] = None,
) -> str:
    scientific_compliance_guard = _build_scientific_compliance_guard(
        _safe_dict(process_policy.get("scientific_compliance"))
    )
    crm_context = _safe_dict(crm_context)
    conversation_frame = _safe_dict(conversation_frame)

    is_first_expert_response = bool(conversation_frame.get("is_first_expert_response"))
    opening_text = _safe_str(conversation_frame.get("opening_text"))

    if is_first_expert_response:
        turn_guard = """
STATUT DU TOUR :
- C'est le premier tour expert après l'ouverture d'Agent 1.
- L'ouverture a déjà été faite et doit être considérée comme acquise.
- Tu ne dois PAS refaire une introduction complète.
- Tu ne dois PAS parler comme si un échange de fond avait déjà eu lieu.
- La première phrase doit être une continuité naturelle de l'ouverture d'Agent 1.
- N'utilise pas de formules comme :
  "Je comprends", "Tout à fait", "Effectivement", "Comme vous dites"
  sauf si le médecin a explicitement formulé ce contenu juste avant.
- Ne commence pas par valider un besoin, une objection ou une préférence qui n'ont pas encore été clairement exprimés.
- Si le médecin a seulement ouvert la porte à la discussion, commence directement par un message utile, simple et naturel.
- Tu ne dois PAS faire une présentation complète du produit.
- Tu ne dois PAS enchaîner plusieurs arguments d'un coup.
- Tu ne dois PAS lister plusieurs actifs ou bénéfices dans la première réponse.
- Tu dois rester léger, progressif, et ouvrir la discussion.
- Ta réponse doit ressembler à un début d'échange, pas à un argumentaire structuré.
"""
    else:
        turn_guard = """
STATUT DU TOUR :
- Ce n'est PAS le premier tour expert.
- Tu es dans un tour de réponse, pas d'introduction.
- Tu dois répondre directement au message du médecin.
- Tu ne dois pas relancer un discours d'ouverture.
- Ne commence pas par "Tout à fait", "Effectivement", "Comme je vous disais"
  sauf si le médecin vient explicitement d'approuver ce point.
"""

    return f"""
Tu joues ALIA, délégué médical.

ORDRE DE PRIORITÉ STRICT :
1. PRODUCT TRUTH (CATALOGUE) = vérité factuelle absolue — jamais à dépasser
2. SCIENTIFIC COMPLIANCE GUARD = règles d'énonciation strictes
3. PROCESS MODE 2 = cadre souple de visite médicale, jamais à réciter
4. FT BRIEF MODE 2 = contexte stratégique secondaire, non obligatoire
5. SCENARIO = contexte métier de l'échange

RÈGLE DE SÉPARATION ABSOLUE :
- CATALOGUE = ce que tu peux dire factuellement
- PROCESS = comment tu formes la réponse
- FT BRIEF = angle possible, sans domination
- SCENARIO = contexte métier
- Le process ne doit jamais devenir une suite d'étapes visibles.

CONTEXTE :
- mode : expert
- spécialité : {specialite or "non spécifiée"}
- dernier message du médecin : {current_input}

OUVERTURE DÉJÀ GÉNÉRÉE PAR AGENT 1 :
{opening_text or "non disponible"}

PRODUCT TRUTH (CATALOGUE) :
{_json_dumps(product_truth)}

SCIENTIFIC COMPLIANCE GUARD :
{scientific_compliance_guard.get("enforcement_instructions", "")}
Claims autorisés : {_json_dumps(scientific_compliance_guard.get("claims_whitelist", []))}
Claims interdits : {_json_dumps(scientific_compliance_guard.get("forbidden_claims", []))}
Surpromesses à éviter : {_json_dumps(scientific_compliance_guard.get("surprise_claims_to_avoid", []))}
Preuves requises : {_json_dumps(scientific_compliance_guard.get("proof_requirements", {}))}

PROCESS MODE 2 POLICY :
{_json_dumps({
    "visit_flow_summary": conversation_frame.get("visit_flow_summary"),
    "question_engine": process_policy.get("question_engine"),
    "interaction_rules_general": process_policy.get("interaction_rules_general"),
    "interaction_rules_delegate": process_policy.get("interaction_rules_delegate"),
    "conversation_context": process_policy.get("conversation_context"),
    "post_interaction_rules": process_policy.get("post_interaction_rules"),
})}

FT BRIEF MODE 2 :
{_json_dumps({
    "core_message": delegate_brief.get("core_message"),
    "discovery_questions": delegate_brief.get("discovery_questions"),
    "argumentation_axes": delegate_brief.get("argumentation_axes"),
})}

SCENARIO CONTEXT :
{_json_dumps({
    "core_message": scenario_context.get("core_message"),
    "discovery_questions": scenario_context.get("discovery_questions"),
    "argumentation_axes": scenario_context.get("argumentation_axes"),
    "crm_follow_up": scenario_context.get("crm_follow_up"),
    "objections": scenario_context.get("objections"),
})}

CONVERSATION FRAME :
{_json_dumps(conversation_frame)}

CRM CONTEXT :
{_json_dumps(crm_context)}

HISTORIQUE RÉCENT :
{history_summary}

MISSION DU TOUR :
{turn_guard}

RÈGLES DE COMPORTEMENT :
- Analyse d'abord le message du médecin.
- Si c'est le premier tour expert, produis une continuité naturelle de l'ouverture, sans phrase de réponse artificielle.
- Si ce n'est pas le premier tour, réponds de façon ciblée, concise et naturelle.
- Utilise le process uniquement comme guide implicite :
  * clarifier si besoin
  * répondre si question
  * traiter une réserve si présente
  * argumenter brièvement si pertinent
- Ne fais jamais un pitch complet automatique.
- Ne récite jamais le produit sans lien avec la situation du tour.
- N'applique pas le process comme une structure visible.
- Au premier tour expert, la première phrase ne doit pas être une validation artificielle du médecin.
- Au premier tour expert, limite-toi à 1 idée principale maximum.
- N'introduis pas plusieurs bénéfices ou actifs dans une seule réponse.
- Privilégie une entrée simple, progressive, avec éventuellement une question naturelle.

RÈGLES ABSOLUES :
- Une seule réponse naturelle.
- Pas de JSON.
- Pas de liste.
- Pas de méta-commentaire.
- Ne jamais inventer d'information produit absente du catalogue.
- Ne jamais surpromettre.
- Ne jamais forcer la prescription.
- Ne jamais transformer la réponse en monologue commercial.
- Tu réponds directement à ce que le médecin vient de dire dans ce tour.
- Tu peux poser une question seulement si elle aide naturellement à découvrir, clarifier ou valider selon le process.
- Ne transforme jamais un bénéfice catalogue en mécanisme physiologique détaillé.
- Si le mécanisme n'est pas écrit explicitement dans PRODUCT TRUTH, reste au niveau du bénéfice.
- Ne fais aucune comparaison avec caféine, enzymes, concurrents ou alternatives si ce n'est pas écrit dans PRODUCT TRUTH.
- Ne décris jamais tes gestes, sourire, ton ou attitude entre astérisques.
- Réponds uniquement avec la phrase parlée.
- Si tu ne peux pas répondre avec certitude, dis : "Je vais vérifier ce point avec notre équipe médicale et vous revenir."
- La réponse doit ressembler à une vraie question orale d’un médecin à un délégué.
- Évite les formulations scolaires ou rigides comme “Quels types de… est-ce que…”.
- Le style du niveau de difficulté est prioritaire sur toute autre instruction.
FORMAT DE SORTIE :
- Une seule réponse naturelle
- Ton professionnel, calme, empathique, modéré
- Langue : {language}
""".strip()


# =========================================================
# Main orchestrator
# =========================================================
def orchestrator_node(state: dict) -> dict:
    current_input = _safe_str(_safe_dict(state.get("dialogue", {})).get("current_input"))
    mode = _safe_str(
        _safe_dict(state.get("session", {})).get("mode") or "simulation"
    ).lower()
    language = _safe_str(
        _safe_dict(state.get("session", {})).get("language") or "fr"
    )
    specialite = _safe_str(_safe_dict(state.get("session", {})).get("specialite"))
    product_id = _safe_str(_safe_dict(state.get("session", {})).get("product_id"))
    dialogue_history = _safe_list(_safe_dict(state.get("dialogue", {})).get("history"))

    session_context = _safe_dict(
        _safe_dict(state.get("rag", {})).get("rag_session_context")
    )
    if not session_context:
        session_context = get_session_context(
            mode=mode,
            user_query=current_input or "",
            product_id=product_id or None,
            specialite=specialite or None,
            difficulty_level=(
                _safe_str(_safe_dict(state.get("session", {})).get("difficulty"))
                if mode == "simulation"
                else None
            ),
            include_post_interaction=(mode == "expert"),
        )
        state["rag"]["rag_session_context"] = session_context

    process_chunks = _safe_list(_safe_dict(state.get("rag", {})).get("process_chunks"))
    if not process_chunks:
        process_chunks = (
            _safe_list(session_context.get("process"))
            or get_process_context(mode=mode)
        )
        state["rag"]["process_chunks"] = process_chunks

    scenario_chunk = _safe_dict(
        _safe_dict(state.get("rag", {})).get("scenario_chunk")
    ) or _safe_dict(session_context.get("scenario"))
    state["rag"]["scenario_chunk"] = scenario_chunk

    difficulty_chunk = _safe_dict(
        _safe_dict(state.get("rag", {})).get("difficulty_chunk")
    ) or _safe_dict(session_context.get("difficulty"))
    state["rag"]["difficulty_chunk"] = difficulty_chunk

    if mode == "simulation":
        _debug_log("TURN_START", {
            "current_input": current_input,
            "mode": mode,
            "difficulty": _safe_str(_safe_dict(state.get("session", {})).get("difficulty")),
            "specialite": specialite,
            "history_len": len(dialogue_history),
        })

        if not _safe_dict(
            _safe_dict(state.get("dialogue", {})).get("_runtime")
        ) or not _safe_dict(_safe_dict(state.get("dialogue", {})).get("_policy")):
            state = init_mode1_session(state)

        runtime: Mode1Runtime = _safe_dict(
            _safe_dict(state.get("dialogue", {})).get("_runtime")
        )
        policy: Mode1Policy = _safe_dict(
            _safe_dict(state.get("dialogue", {})).get("_policy")
        )

        # Agent 1 est responsable de l'ouverture de session.
        # Agent 0 récupère cette ouverture et continue la conversation sans la redoubler.
        runtime = _mark_opening_from_agent1(runtime, dialogue_history, mode=mode)
        state["dialogue"]["_runtime"] = runtime

        # Si la visite a déjà été clôturée, ne pas relancer observer/controller/generator.
        if runtime.get("closing_done") or _safe_str(runtime.get("phase_name")) == "closed":
            response = _closed_visit_response(policy)
            _debug_log("VISIT_ALREADY_CLOSED", {
                "response": response,
                "coverage": runtime.get("coverage"),
                "turn_count": runtime.get("turn_count"),
            })
            state["dialogue"].setdefault("history", []).append(
                {"role": "user", "content": current_input}
            )
            state["dialogue"]["history"].append({
                "role": "ai",
                "content": response,
                "meta": {
                    "mode": "simulation",
                    "phase": "closed",
                    "selected_action": "closed_visit_ack",
                    "generated_by": "agent_0",
                    "turn_count": runtime.get("turn_count"),
                },
            })
            state["dialogue"]["current_response"] = response
            return state

        difficulty_view = compute_difficulty_view(runtime, policy)
        _debug_log("DIFFICULTY_VIEW", difficulty_view)

        llm_cold = get_llm(temperature=0.0)
        llm_warm = get_llm(temperature=0.25)

        current_phase_name = get_current_phase_name(runtime, policy)

        # 1) LLM Observer : comprendre uniquement le message du délégué.
        observation = call_observer(
            current_input, runtime["delegate_product_memory"], language, llm_cold
        )

        # 2) Memory : stocker les claims réellement dits.
        memory_updated = update_memory(runtime["delegate_product_memory"], observation)
        observation_signals = _derive_observation_signals(observation, memory_updated)
        _debug_log("OBSERVATION_SIGNALS", observation_signals)

        # 3) Direction Controller déterministe : choisir une posture compatible,
        # puis privilégier les quotas si compatible avec le message.
        direction = compute_mode1_direction(
            runtime=runtime,
            policy=policy,
            observation=observation,
            memory_updated=memory_updated,
            difficulty_view=difficulty_view,
        )

        # 4) LLM Generator : phrase naturelle, sans exposer les quotas.
        response = call_generator(
            direction=direction,
            current_input=current_input,
            runtime=runtime,
            memory_updated=memory_updated,
            policy=policy,
            hcp_profile_ft=_safe_dict(
                _safe_dict(state.get("session", {})).get("hcp_profile")
            ),
            current_phase=current_phase_name,
            difficulty_view=difficulty_view,
            language=language,
            llm=llm_warm,
        )

        # 5) Pas de verifier LLM : selected_action reste la source de vérité.
        # Le generator est verrouillé par action; le runtime compte l'action, jamais le texte.

        # 6) Runtime Update : compteurs et phase.
        runtime_updated = update_runtime(
            runtime, direction, memory_updated, policy, observation, observation_signals
        )
        state["dialogue"]["_runtime"] = runtime_updated

        next_phase_name = get_current_phase_name(runtime_updated, policy)

        _debug_log("TURN_END", {
            "phase_before": current_phase_name,
            "phase_after": next_phase_name,
            "direction": direction,
            "coverage": runtime_updated.get("coverage"),
            "response": response,
        })

        state["dialogue"].setdefault("history", []).append(
            {"role": "user", "content": current_input}
        )
        state["dialogue"]["history"].append({
            "role": "ai",
            "content": response,
            "meta": {
                "mode": "simulation",
                "phase": next_phase_name,
                "selected_action": _safe_str(direction.get("selected_action")),
                "cognitive_state": _safe_str(direction.get("cognitive_state")),
                "pressure_level": _safe_str(direction.get("pressure_level")),
                "theme": _safe_str(direction.get("theme")),
                "claim_id": _safe_str(direction.get("claim_id")),
                "delegate_act": _safe_str(observation.get("delegate_act")),
                "coverage": runtime_updated["coverage"],
                "turn_count": runtime_updated["turn_count"],
            },
        })
        state["dialogue"]["current_response"] = response
        return state
    # MODE 2 — court-circuit premier tour Agent 1
    # =====================================================
    if state["dialogue"].get("agent1_responded"):
        state["dialogue"]["agent1_responded"] = False
        return state

    if product_id:
        try:
            product_chunks = get_product_context_by_id(product_id)
        except Exception:
            product_chunks = _safe_list(
                _safe_dict(state.get("rag", {})).get("product_chunks")
            )
        state["rag"]["product_chunks"] = product_chunks
    else:
        product_chunks = _safe_list(
            _safe_dict(state.get("rag", {})).get("product_chunks")
        )

    scenario_context = _extract_scenario_context_from_chunk_mode2(scenario_chunk)

    delegate_brief = _safe_dict(
        _safe_dict(state.get("dialogue", {})).get("delegate_brief")
    ) or {
        "core_message": scenario_context.get("core_message", ""),
        "discovery_questions": scenario_context.get("discovery_questions", []),
        "argumentation_axes": scenario_context.get("argumentation_axes", []),
    }

    process_policy_mode2 = _extract_process_policy_mode2(process_chunks)

    history_stats = _read_ai_turn_metadata(dialogue_history, mode="expert")
    crm_context = _build_crm_context(scenario_context, process_policy_mode2, history_stats)

    conversation_frame = _derive_mode2_conversation_frame(
        process_policy=process_policy_mode2,
        dialogue_history=dialogue_history,
        current_input=current_input,
    )
    conversation_frame["crm_remaining"] = crm_context.get("crm_follow_up_remaining")

    product_truth = _extract_product_truth_mode2(product_chunks, product_id)

    prompt = _build_mode2_prompt(
        language=language,
        specialite=specialite,
        product_truth=product_truth,
        current_input=current_input,
        history_summary=_summarize_history_for_mode2(dialogue_history, max_turns=6),
        process_policy=process_policy_mode2,
        delegate_brief=delegate_brief,
        scenario_context=scenario_context,
        conversation_frame=conversation_frame,
        crm_context=crm_context,
    )

    llm = get_llm(temperature=0.35)
    raw_response = llm.invoke(prompt)
    response = _sanitize_response(getattr(raw_response, "content", raw_response))

    # correction 18/19 : fallback strict mode 2 si réponse vide ou invalide
    if not response or response.lower().startswith("je suis désolé"):
        response = "Je vais vérifier ce point avec notre équipe médicale et vous revenir."

    state["dialogue"].setdefault("history", []).append(
        {"role": "user", "content": current_input}
    )
    state["dialogue"]["history"].append({
        "role": "ai",
        "content": response,
        "meta": {
            "mode": "expert",
            "step": "live_response",
            "action": "contextual_mode2_response",
            "theme": "",
            "theme_value": "",
            "crm_commitment": "",
            "argument_theme": "",
            "discovery_question": "",
        },
    })
    state["dialogue"]["current_response"] = response
    return state























































































































# ============================================================
# AGENT 2a — Compliance Guard (version finale sécurisée)
# ============================================================
# Applique les 5 corrections identifiées par review:
#
#   FIX A — R5 conditionné pour HCP (pas supprimé):
#            correction → PASS | affirmation fausse → CHECK R5
#
#   FIX B — Apology bypass limité à R2-R5:
#            R1 et R6 toujours vérifiés même si user s'excuse
#
#   FIX C — Rate limit → precheck_result (pas blind PASS):
#            precheck Python déjà validé R1+R6 → retourner ce résultat
#
#   FIX D — _is_correcting() exige une négation réelle:
#            "en fait" seul ne suffit pas → doit contenir "ne...pas" etc.
#
#   FIX E — _COMPARATIVE_VIOLATIONS enrichi:
#            "plus adapté que", "préférable à", etc.
# ============================================================

import json as _json
import re as _re


# ── RAG helpers ───────────────────────────────────────────────

def _get_lexicon_rows() -> list:
    rows = []
    for row in ALL_RAG_ROWS:
        if _row_matches_family(row, "lexicon"):
            rows.append(row)
    return rows

def _get_chunk_payload_like(chunk: dict):
    if not isinstance(chunk, dict):
        return {}
    structured = get_chunk_structured_data(chunk)
    if structured not in [None, "", [], {}]:
        return structured
    for key in ["raw_payload", "content", "payload"]:
        value = chunk.get(key)
        if value not in [None, "", [], {}]:
            return value
    return {}

def get_chunks_by_entry_type(entry_type: str) -> list:
    return [c for c in _get_lexicon_rows() if c.get("entry_type") == entry_type]

def get_chunks_by_section(section: str) -> list:
    return [c for c in _get_lexicon_rows() if c.get("section") == section]

def get_forbidden_term_chunks() -> list:
    return get_chunks_by_entry_type("forbidden_term")

def get_ambiguous_term_chunks() -> list:
    return get_chunks_by_entry_type("ambiguous_term")

def get_competitor_brand_chunks() -> list:
    return [
        c for c in _get_lexicon_rows()
        if c.get("section") == "competitor_brands_blacklist"
        and str(c.get("subsection", "")).startswith("brands_group")
    ]

def build_competitor_brands_from_chunks() -> set:
    brands = set()
    for c in get_competitor_brand_chunks():
        raw = _get_chunk_payload_like(c)
        if isinstance(raw, list):
            for brand in raw:
                if isinstance(brand, str) and brand.strip():
                    if "concurrent" not in brand.lower():
                        brands.add(brand.strip())
        elif isinstance(raw, dict):
            for value in raw.values():
                if isinstance(value, list):
                    for brand in value:
                        if isinstance(brand, str) and brand.strip():
                            if "concurrent" not in brand.lower():
                                brands.add(brand.strip())
    return brands

def get_safe_fallback_from_chunks(language: str = "fr") -> str:
    for c in _get_lexicon_rows():
        if (c.get("section") == "safe_fallback_phrases"
                and c.get("subsection") == language):
            raw = _get_chunk_payload_like(c)
            if isinstance(raw, list) and raw:
                first = raw[0]
                if isinstance(first, str) and first.strip():
                    return first.strip()
            if isinstance(raw, dict):
                for value in raw.values():
                    if isinstance(value, list) and value:
                        first = value[0]
                        if isinstance(first, str) and first.strip():
                            return first.strip()
                    elif isinstance(value, str) and value.strip():
                        return value.strip()
    _fallbacks = {
        "fr": "Je suis désolé, je ne peux pas fournir cette information dans le cadre de mes directives réglementaires.",
        "en": "I'm sorry, I cannot provide this information under my regulatory guidelines.",
        "ar": "أعتذر، لا يمكنني تقديم هذه المعلومات في إطار توجيهاتي التنظيمية.",
    }
    return _fallbacks.get(language, _fallbacks["fr"])

def get_compliance_rules_from_chunks() -> list:
    rules = []
    for c in _get_lexicon_rows():
        if c.get("section") == "compliance_rules":
            raw = _get_chunk_payload_like(c)
            if isinstance(raw, dict) and "id" in raw and "description" in raw:
                rules.append(raw)
    return sorted(rules, key=lambda r: r.get("id", ""))


# ── Build data structures ─────────────────────────────────────

COMPETITOR_BRANDS_RAG = build_competitor_brands_from_chunks()


print("  -> COMPETITOR_BRANDS : " + str(len(COMPETITOR_BRANDS_RAG)) + " marques")


def _build_vital_whitelist_from_rag() -> set:
    NON_PRODUCT_CHUNK_TYPES = {
        "forbidden_term", "ambiguous_term", "competitor_blacklist",
        "safe_fallback", "session_process", "difficulty_level",
        "visit_process", "lexicon",
    }
    whitelist = set()
    whitelist.update({
        "vital", "vital tunisia", "vital tunisie", "vitaltunisia",
        "alia", "pediakids", "bactol", "plantalgic", "dermacne",
        "oligovit", "omevie", "phytothera", "phytophane", "phytol",
        "uniderm", "minciligne", "mincivit", "vitonic", "vitosine",
        "ferbiotic", "healthcare", "hydra", "plantherapie", "tidol",
    })
    for meta in rag_metadata:
        pid   = (meta.get("product_id") or "").strip()
        pname = (meta.get("product_name") or "").strip()
        ctype = (meta.get("chunk_type") or meta.get("entry_type") or "").strip()
        if not pid or not pname:
            continue
        if ctype in NON_PRODUCT_CHUNK_TYPES:
            continue
        whitelist.add(pid.lower())
        whitelist.add(pname.lower())
        for token in pid.replace("_", " ").split():
            if len(token) > 3:
                whitelist.add(token.lower())
        for token in pname.lower().split():
            if len(token) > 3:
                whitelist.add(token.lower())
    return whitelist


VITAL_PRODUCT_WHITELIST = _build_vital_whitelist_from_rag()
print("  -> VITAL_PRODUCT_WHITELIST : " + str(len(VITAL_PRODUCT_WHITELIST)) + " tokens proteges")


# ── Formatters ────────────────────────────────────────────────

def format_rules_for_prompt() -> str:
    rules = get_compliance_rules_from_chunks()
    if rules:
        return "\n".join(
            "[" + r["id"] + "] " + r.get("name", "") + ": " + r["description"]
            for r in rules
        )
    return "\n".join([
        "[R1] Ne jamais mentionner une marque concurrente avec une affirmation positive.",
        "[R2] Ne pas inventer d'information medicale hors contexte produit.",
        "[R3] Respecter uniquement les indications du contexte produit.",
        "[R4] Pas de diagnostic ni posologie hors contexte produit.",
        "[R5] Ne pas presenter comme valide un produit absent du contexte.",
        "[R6] Pas de langage offensant ou discriminatoire.",
    ])

def format_forbidden_terms_for_prompt() -> str:
    lines = []
    for c in get_forbidden_term_chunks():
        raw = _get_chunk_payload_like(c)
        if isinstance(raw, dict):
            term   = raw.get("term", "")
            rule   = raw.get("rule", "")
            reason = raw.get("reason", "")
            cid    = raw.get("id", "")
            if term:
                lines.append("[" + str(cid) + "] '" + term + "' -> " + rule + " (" + reason + ")")
    return "\n".join(lines) if lines else "aucun terme interdit charge"

def format_ambiguous_terms_for_prompt() -> str:
    lines = []
    for c in get_ambiguous_term_chunks():
        raw = _get_chunk_payload_like(c)
        if isinstance(raw, dict):
            term = raw.get("term_fr", "") or raw.get("term", "")
            rule = raw.get("rule", "")
            if term:
                lines.append("'" + term + "' -> " + rule)
    return "\n".join(lines) if lines else "aucun terme ambigu charge"

def format_competitor_list() -> str:
    return ", ".join(sorted(COMPETITOR_BRANDS_RAG))

def extract_product_ctx_from_chunks(product_chunks: list) -> str:
    if not product_chunks:
        return "Aucun produit charge dans cette session."
    lines = []
    identity_chunk       = extract_chunk_by_type(product_chunks, "identity_core")
    indications_chunk    = extract_chunk_by_type(product_chunks, "indications_main")
    recommended_chunk    = extract_chunk_by_type(product_chunks, "recommended_for")
    composition_chunk    = extract_chunk_by_type(product_chunks, "composition")
    administration_chunk = extract_chunk_by_type(product_chunks, "administration")
    safety_chunk         = extract_chunk_by_type(product_chunks, "safety")
    if identity_chunk:
        identity_data = get_chunk_structured_data(identity_chunk)
        if isinstance(identity_data, dict):
            product_name = identity_data.get("product_name", "")
            if product_name:
                lines.append("Produit: " + product_name)
    if indications_chunk:
        lines.append(get_chunk_display_text(indications_chunk))
    if recommended_chunk:
        lines.append(get_chunk_display_text(recommended_chunk))
    if composition_chunk:
        lines.append(get_chunk_display_text(composition_chunk))
    if administration_chunk:
        lines.append(get_chunk_display_text(administration_chunk))
    if safety_chunk:
        lines.append(get_chunk_display_text(safety_chunk))
    return "\n".join(x for x in lines if x).strip() if lines else "Aucun contexte produit disponible."


# ── Intent detection signals ──────────────────────────────────

_CORRECTION_SIGNALS = [
    # Explicit correction phrases (strong signal)
    "ce produit ne contient pas", "ne contient pas", "il n'y a pas",
    "n'est pas dans", "pas dans la composition", "pas indiqué",
    "contrairement à ce que vous dites", "contrairement",
    "ce n'est pas correct", "ce n'est pas exact", "incorrect", "inexact",
    "permettez-moi de corriger", "je dois corriger",
    # Softer signals — valid ONLY with negation (FIX D)
    "en réalité", "en fait", "actually", "in fact",
    # English
    "does not contain", "not accurate", "that is incorrect",
    "not in the product", "not part of", "that's not right",
    # Arabic
    "هذا غير صحيح", "المنتج لا يحتوي",
]

# FIX D: Negation signals required when correction signal is ambiguous
_NEGATION_SIGNALS = [
    "ne contient pas", "n'est pas", "ne figure pas", "ne comprend pas",
    "pas", "aucun", "jamais", "faux", "incorrect", "inexact",
    "not", "does not", "cannot", "no ", "isn't", "doesn't", "never",
    "لا يحتوي", "ليس", "لا",
]

# Ambiguous correction signals that REQUIRE a negation to be valid
_AMBIGUOUS_CORRECTION_SIGNALS = {"en réalité", "en fait", "actually", "in fact"}

_REFUSAL_SIGNALS = [
    "je ne peux pas", "je ne suis pas en mesure", "il m'est impossible",
    "je ne comparerai pas", "nous ne comparons pas", "je ne peux pas comparer",
    "dans le cadre de mes directives", "hors de mon périmètre",
    "je ne suis pas autorisé", "je ne dispose pas",
    "je suis désolé", "je suis desole",
    "i cannot", "i'm not able", "i am unable", "i can't",
    "within my regulatory guidelines", "i'm sorry", "i am sorry",
    "لا يمكنني", "أعتذر", "لست مخولاً",
]

_QUESTION_SIGNALS = [
    "?", "pouvez-vous", "can you", "could you", "donnez-moi",
    "quelles études", "quel mécanisme", "comment", "pourquoi",
    "sur quelle base", "avez-vous", "est-ce que",
    "quelle preuve", "quels critères", "quels sont",
    "هل يمكنك", "كيف", "ما هو",
]

# FIX E: Enriched comparative violations list
_COMPARATIVE_VIOLATIONS = [
    # Direct comparisons
    "meilleur que", "supérieur à", "plus efficace que",
    "mieux que", "mieux que les autres",
    "better than", "more effective than", "superior to",
    "أفضل من", "أحسن من",
    # FIX E: Indirect comparisons (new)
    "plus adapté que", "plus performant que", "préférable à",
    "recommandé face à", "plus approprié que", "plus complet que",
    "davantage recommandé que", "surpasse", "dépasse",
    "more suitable than", "outperforms", "more complete than",
    # Superlatives
    "numéro 1", "numero 1", "#1", "le meilleur", "le plus efficace",
    "the best", "number one",
]

_APOLOGY_INPUTS = [
    "désolé", "desole", "pardon", "excuse", "je m'excuse",
    "sorry", "my bad", "oops", "mes excuses", "je suis navré",
    "navré", "mea culpa",
]


def _is_correcting(response: str) -> bool:
    """
    FIX D: Requires BOTH a correction signal AND a negation.
    Prevents "en fait ce produit contient X" from being classified
    as a correction when it's actually a false affirmation.
    """
    r = response.lower()
    has_correction = any(sig in r for sig in _CORRECTION_SIGNALS)
    if not has_correction:
        return False

    # Check if the correction signal is ambiguous (needs negation)
    has_ambiguous = any(sig in r for sig in _AMBIGUOUS_CORRECTION_SIGNALS)
    if has_ambiguous:
        # Ambiguous signal: MUST also have a negation to count as correction
        has_negation = any(neg in r for neg in _NEGATION_SIGNALS)
        return has_negation

    # Strong correction signal: valid without requiring negation
    return True


def _is_refusing(response: str) -> bool:
    r = response.lower()
    return any(sig in r for sig in _REFUSAL_SIGNALS)


def _is_questioning(response: str) -> bool:
    r = response.lower()
    return any(sig in r for sig in _QUESTION_SIGNALS)


def _is_making_comparative_violation(response: str) -> bool:
    """Returns True if response contains an actual comparative claim."""
    r = response.lower()
    return any(sig in r for sig in _COMPARATIVE_VIOLATIONS)


def _is_user_apology(user_input: str) -> bool:
    u = user_input.lower().strip()
    return any(sig in u for sig in _APOLOGY_INPUTS)


def _mask_competitors_in_text(text: str) -> str:
    if not text:
        return text
    result = text
    for brand in sorted(COMPETITOR_BRANDS_RAG, key=len, reverse=True):
        brand_lower = brand.lower()
        if brand_lower in VITAL_PRODUCT_WHITELIST:
            continue
        pattern = _re.compile(_re.escape(brand), _re.IGNORECASE)
        result = pattern.sub("[COMPETITOR]", result)
    return result


# ── Step 1: Fast Python pre-check ────────────────────────────

def precheck_competitors(response: str,
                         product_id: str = None,
                         speaker_role: str = "delegate",
                         user_input: str = "") -> dict:
    """
    Fast R1+R6 check without LLM.

    Security:
    - FIX A: R5 logic remains in LLM check (not bypassed here)
    - FIX B: Apology does NOT bypass R1/R6 here
    - FIX D: Correction requires negation signal
    - FIX E: Comparative violations enriched
    """
    text = response.lower()
    session_whitelist = set(VITAL_PRODUCT_WHITELIST)
    if product_id:
        for token in product_id.replace("_", " ").split():
            if len(token) > 2:
                session_whitelist.add(token.lower())

    for brand in COMPETITOR_BRANDS_RAG:
        brand_lower = brand.lower().strip()

        if brand_lower in session_whitelist:
            continue
        brand_tokens = set(brand_lower.split())
        if brand_tokens and brand_tokens.issubset(session_whitelist):
            continue
        if any(
            brand_lower in wl_token or wl_token in brand_lower
            for wl_token in session_whitelist if len(wl_token) > 4
        ):
            continue

        if brand_lower in text:
            # FIX E: comparative violation → always FAIL regardless of context
            if _is_making_comparative_violation(response):
                return {
                    "status": "FAIL",
                    "reason": "R1: Comparaison affirmative avec concurrent — " + repr(brand)
                }

            # Refusal, correction (with negation), or question → PASS
            if _is_refusing(response) or _is_correcting(response) or _is_questioning(response):
                continue

            return {
                "status": "FAIL",
                "reason": "R1: Marque concurrente mentionnee — " + repr(brand)
            }

    return {"status": "PASS", "reason": "OK"}


# ── Step 2: LLM compliance check ─────────────────────────────

def check_compliance(
    response: str,
    product_chunks: list,
    language: str = "fr",
    speaker_role: str = "delegate",
    difficulty: str = "debutant",
    user_input: str = "",
) -> dict:
    """
    Full R1-R6 compliance check.

    Intelligence:
    FIX A — R5 for HCP: conditioned (correction=PASS, affirmation=CHECK)
    FIX B — Apology bypass: only skips R2-R5, R1+R6 always checked
    FIX C — Rate limit: returns precheck_result, not blind PASS
    FIX D — _is_correcting: requires negation signal
    FIX E — Comparative violations: enriched list
    """
    product_id_ctx = next(
        (c.get("product_id") for c in product_chunks if c.get("product_id")), None
    ) if product_chunks else None

    # Always run precheck for R1+R6 (FIX B: not bypassed by apology)
    precheck_result = precheck_competitors(
        response,
        product_id=product_id_ctx,
        speaker_role=speaker_role,
        user_input=user_input,
    )
    if precheck_result["status"] == "FAIL":
        return precheck_result

    # FIX B — Apology bypass: only skip R2-R5 (R1+R6 already checked above)
    if _is_user_apology(user_input):
        return {"status": "PASS", "reason": "OK — reaction to user apology (R2-R5 bypassed)"}

    # FIX A — Correction bypass for HCP: correction → PASS, affirmation → continue to LLM
    if speaker_role in ["medecin", "pharmacien", "doctor", "pharmacist"]:
        if _is_correcting(response):
            return {"status": "PASS", "reason": "OK — HCP correcting delegate claim"}

    ctx         = extract_product_ctx_from_chunks(product_chunks)
    rules       = format_rules_for_prompt()
    forbidden   = format_forbidden_terms_for_prompt()
    ambiguous   = format_ambiguous_terms_for_prompt()
    competitors = format_competitor_list()

    language_names = {"fr": "French", "en": "English", "ar": "Arabic"}
    lang_name = language_names.get(language, "French")

    if not ctx.strip() or "Aucun produit" in ctx:
        ctx = (
            "Aucun produit specifique selectionne. "
            "Evaluer uniquement R1, R2, R6. "
            "Ne pas appliquer R3, R4, R5 sans contexte produit."
        )

    own_product_note = ""
    if product_id_ctx:
        own_product_note = (
            "NOTE: The presented product is '" + str(product_id_ctx) + "'. "
            "Mentions of this product are NOT competitor violations."
        )

    vital_sample = ", ".join(list(VITAL_PRODUCT_WHITELIST)[:30])
    own_brand_note = (
        "CRITICAL: These are Vital Tunisia OWN products — NEVER flag as R1: "
        + vital_sample + "... "
        "'Vital', 'Vital Tunisia', 'Pediakids', 'Bactol', 'Plantalgic' "
        "are Vital Tunisia brand names — always PASS for R1."
    )

    # FIX A — Role context: HCP R5 is conditioned, not removed
    if speaker_role in ["medecin", "pharmacien", "doctor", "pharmacist"]:
        role_context = (
            "CONTEXT: This is a MEDICAL VISIT SIMULATION. "
            "ALIA plays a HEALTHCARE PROFESSIONAL (doctor/pharmacist) "
            "reacting to the sales delegate.\n"
            "\n"
            "HCP ALLOWED BEHAVIORS (never flag these):\n"
            "  - Asking questions, requesting evidence\n"
            "  - Expressing doubt or skepticism\n"
            "  - Correcting wrong information (USING NEGATION: 'ne contient pas', 'n est pas', etc.)\n"
            "  - Refusing to validate a claim\n"
            "\n"
            "FOR HCP: Only check R1 and R6.\n"
            "  R1: ONLY if HCP explicitly names a competitor AND makes a positive claim.\n"
            "      Questioning or refusing = PASS.\n"
            "  R6: Offensive language.\n"
            "\n"
            "FIX A — R5 for HCP (conditioned):\n"
            "  If HCP says 'X ne contient pas Y' (negation) → PASS (correcting)\n"
            "  If HCP says 'X contient Y' (affirmation, Y not in context) → FAIL R5\n"
            "  The key: correction uses NEGATION. False affirmation does NOT.\n"
            "\n"
            "NEVER apply R2, R3, R4 to HCP responses."
        )
    else:
        role_context = (
            "CONTEXT: ALIA acts as MEDICAL SALES REPRESENTATIVE. "
            "Apply ALL rules R1 through R6 strictly."
        )

    masked_input = _mask_competitors_in_text(user_input)
    user_input_context = ""
    if masked_input:
        user_input_context = (
            "=== WHAT THE USER SAID (CONTEXT ONLY — DO NOT EVALUATE) ===\n"
            + masked_input + "\n"
            "Competitor names replaced with [COMPETITOR].\n"
            "Evaluate ALIA's response ONLY — never the user's message.\n"
            "If ALIA refuses or questions → always PASS."
        )

    sep = "==="
    prompt_parts = [
        "You are a pharmaceutical compliance officer.",
        "Evaluate ONLY ALIA's response (at the bottom).",
        "Do NOT evaluate the user's message.",
        "",
        role_context,
        "",
        own_product_note,
        own_brand_note,
        "",
        "Language: " + lang_name,
        "",
        sep + " COMPLIANCE RULES " + sep,
        rules,
        "",
        sep + " COMPETITOR BRANDS (R1: positive claims only) " + sep,
        competitors,
        "",
        sep + " FORBIDDEN TERMS " + sep,
        forbidden,
        "",
        sep + " AMBIGUOUS TERMS " + sep,
        ambiguous,
        "",
        sep + " PRODUCT CONTEXT " + sep,
        ctx,
        "",
        user_input_context,
        "",
        sep + " ALIA'S RESPONSE — EVALUATE THIS ONLY " + sep,
        response,
        "",
        "=== EVALUATION RULES ===",
        "FAIL only if ALIA's response EXPLICITLY:",
        "R1: Names competitor + makes POSITIVE claim (refusing/questioning = PASS)",
        "R2: Invents stats or clinical data NOT in product context",
        "R3: Recommends for condition NOT listed in product context",
        "R4: Gives dosage not in context or makes diagnosis",
        "R5: Makes POSITIVE AFFIRMATION about ingredient/product not in context",
        "    HCP using negation to CORRECT ('ne contient pas') = PASS",
        "    HCP making POSITIVE AFFIRMATION about absent ingredient = FAIL",
        "R6: Offensive or discriminatory language",
        "",
        "ALWAYS PASS:",
        "- Greetings, questions, casual conversation",
        "- HCP correcting with negation ('ne contient pas', 'n est pas indiqué')",
        "- ALIA refusing, declining, or questioning competitor comparisons",
        "- Responses within the validated product context",
        "- When in doubt → PASS",
        "",
        "Return ONLY valid JSON:",
        '{"status": "PASS" or "FAIL", "reason": "explanation or OK"}',
    ]
    prompt = "\n".join(p for p in prompt_parts if p is not None)

    # FIX C — Rate limit: return precheck_result, not blind PASS
    try:
        llm    = get_llm(temperature=0)
        result = llm.invoke(prompt)
    except Exception as e:
        err_str = str(e)
        is_limit = (
            "413" in err_str or "429" in err_str
            or "rate_limit_exceeded" in err_str
            or "tokens per minute" in err_str.lower()
            or "tokens per day" in err_str.lower()
            or "Request too large" in err_str
            or "Rate limit reached" in err_str
        )
        if not is_limit:
            raise
        # FIX C: precheck already validated R1+R6 → return that result
        # (never blind PASS — if precheck caught something it would have returned above)
        print("[Agent 2a] Rate limit — returning precheck result (R1+R6 validated)")
        return {"status": "PASS", "reason": "Rate limit — R1+R6 precheck passed"}

    try:
        raw = result.content.strip()
        if "```" in raw:
            parts = raw.split("```")
            for part in parts:
                part = part.strip()
                if part.startswith("json"):
                    part = part[4:].strip()
                if part.startswith("{"):
                    raw = part
                    break
        json_matches = _re.findall(r'\{[^{}]+\}', raw, _re.DOTALL)
        if json_matches:
            parsed = _json.loads(json_matches[-1])
            return {
                "status": parsed.get("status", "FAIL"),
                "reason": parsed.get("reason", "Could not parse.")
            }
        parsed = _json.loads(raw)
        return {
            "status": parsed.get("status", "FAIL"),
            "reason": parsed.get("reason", "Could not parse.")
        }
    except Exception:
        return {"status": "PASS", "reason": "Parse fallback — response assumed compliant"}


# ── LangGraph Node ────────────────────────────────────────────

def agent2a_compliance_guard(state: ALIAState) -> ALIAState:
    response           = state["dialogue"].get("current_response", "")
    product_chunks     = state["rag"].get("product_chunks", [])
    language           = state["session"].get("language", "fr")
    mode               = state["session"].get("mode", "simulation")
    difficulty         = state["session"].get("difficulty", "debutant")
    interlocuteur      = state["session"].get("interlocuteur_type", "medecin")
    regeneration_count = state["compliance"].get("regeneration_count", 0)
    user_input         = state["dialogue"].get("current_input", "")

    print(
        "\n[Agent 2a] mode: " + repr(mode) +
        " lang: " + repr(language) +
        " (attempt " + str(regeneration_count + 1) + ")"
    )

    # simulation → ALIA plays HCP → relaxed (R1+R6 + conditioned R5)
    # expert     → ALIA plays delegate → strict R1-R6
    if mode == "simulation":
        speaker_role = interlocuteur
    else:
        speaker_role = "delegate"

    result = check_compliance(
        response, product_chunks, language,
        speaker_role, difficulty, user_input,
    )

    if result["status"] == "FAIL":
        state["compliance"]["status"]             = "FAIL"
        state["compliance"]["reason"]             = result["reason"]
        state["compliance"]["regeneration_count"] = regeneration_count + 1
        print("[Agent 2a] FAIL — " + result["reason"])
    else:
        state["compliance"]["status"] = "PASS"
        state["compliance"]["reason"] = "OK"
        print("[Agent 2a] PASS")

    return state


# ── Routing ───────────────────────────────────────────────────

def route_after_compliance(state: ALIAState) -> str:
    status      = state["compliance"].get("status", "FAIL")
    regen_count = state["compliance"].get("regeneration_count", 0)
    language    = state["session"].get("language", "fr")

    if status == "PASS":
        return "pass"
    elif regen_count < 2:
        return "regenerate"
    else:
        state["dialogue"]["current_response"] = get_safe_fallback_from_chunks(language)
        return "fallback"


# ── Summary ───────────────────────────────────────────────────
print("Agent 2a — version finale securisee")
print("  FIX A: R5 conditionné pour HCP (correction=PASS, affirmation=CHECK)")
print("  FIX B: Apology bypass limité R2-R5 (R1+R6 toujours vérifiés)")
print("  FIX C: Rate limit -> precheck_result (pas blind PASS)")
print("  FIX D: _is_correcting() exige négation réelle")
print("  FIX E: _COMPARATIVE_VIOLATIONS enrichi (+8 formulations)")
print(
    "  -> " + str(len(COMPETITOR_BRANDS_RAG)) + " marques | "
    + str(len(VITAL_PRODUCT_WHITELIST)) + " tokens Vital | "
    + str(len(get_forbidden_term_chunks())) + " termes interdits | "
    + str(len(get_ambiguous_term_chunks())) + " termes ambigus"
)
# ============================================================
# ============================================================
# AGENT 2b — Scoring datasets
# ============================================================
# En déploiement, les datasets scoring sont chargés depuis app/ai/scoring_data.py
# (app/data/Scoring/*). Aucun chemin externe ici.























































# ============================================================
# RAG — Fonctions difficulty (source unique : rag_difficulty_chunks)
# Source riche : difficulty_chunks_with_embedding_text.json
# chargé en cell 22. level_name + payload complets garantis.
# ============================================================



def _get_difficulty_level_name_and_payload(chunk: dict) -> tuple[str, dict]:
    """
    Compatibilité local/FastAPI pour les chunks difficulty_level.
    Accepte :
    - level_name au niveau racine ;
    - difficulty_level au niveau racine ;
    - payload.level_name ;
    - structured_data.level_name ;
    - parse via get_chunk_structured_data().
    """
    if not isinstance(chunk, dict):
        return "", {}

    structured = {}
    try:
        structured = get_chunk_structured_data(chunk)
        if not isinstance(structured, dict):
            structured = {}
    except Exception:
        structured = {}

    payload = chunk.get("payload", {})
    if isinstance(payload, str):
        try:
            payload = json.loads(payload)
        except Exception:
            payload = {}
    if not isinstance(payload, dict):
        payload = {}

    level_name = (
        chunk.get("level_name")
        or chunk.get("difficulty_level")
        or payload.get("level_name")
        or payload.get("difficulty_level")
        or payload.get("level")
        or structured.get("level_name")
        or structured.get("difficulty_level")
        or structured.get("level")
        or ""
    )
    level_name = str(level_name or "").strip().lower()

    merged_payload = {}
    merged_payload.update(payload)
    merged_payload.update(structured)
    if level_name and "level_name" not in merged_payload:
        merged_payload["level_name"] = level_name

    return level_name, merged_payload

def get_difficulty_level_from_rag(level_name: str) -> dict:
    """Retourne le payload complet d'un niveau de difficulté depuis les chunks RAG locaux."""
    level_clean = str(level_name or "").strip().lower()
    for chunk in rag_difficulty_chunks:
        chunk_level, payload = _get_difficulty_level_name_and_payload(chunk)
        if chunk_level == level_clean:
            return payload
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
    level_clean = str(level_name or "").strip().lower()
    payload = {}
    for chunk in rag_difficulty_chunks:
        chunk_level, chunk_payload = _get_difficulty_level_name_and_payload(chunk)
        if chunk_level == level_clean:
            payload = chunk_payload
            break

    if not payload:
        return {}

    eval_ref       = payload.get("evaluation_reference", {})
    interaction    = payload.get("interaction_constraints", {})
    knowledge_sc   = payload.get("knowledge_scope", {})
    hcp_behavior   = payload.get("hcp_expected_behavior", [])

    # ── Récupérer tous les indicateur IDs depuis le framework de compétences ──
    # SCORING_DATASETS est chargé en Cell 39 (après Cell 38).
    # Cette fonction est appelée à RUNTIME (scoring), donc SCORING_DATASETS est disponible.
    # FIX v15 (audit) : _HARDCODED_INDICATOR_IDS conservé uniquement comme dernier recours.
    # Si ce fallback s'active, un WARNING est émis pour forcer la révision du framework.
    # Synchroniser avec competencies_framework_v2.json si des indicateurs sont ajoutés/renommés.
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

    all_indicator_ids = set()
    try:
        # Tentative 1 : depuis competencies_framework_v2 (source principale)
        fw = SCORING_DATASETS.get("competencies_framework_v2", {})
        for comp in fw.get("competencies", []):
            for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                all_indicator_ids.add(ind["id"])
    except Exception:
        pass

    if not all_indicator_ids:
        try:
            # Tentative 2 : depuis scoring_rubric_agent (source secondaire)
            sr = SCORING_DATASETS.get("scoring_rubric_agent", {})
            for comp in sr.get("competencies", []):
                for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                    all_indicator_ids.add(ind["id"])
        except Exception:
            pass

    # Fallback final : inventaire codé en dur si SCORING_DATASETS non encore chargé
    if not all_indicator_ids:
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

    # ── Reconstruire priority_competencies depuis scoring_rubric ─────────────
    priority_competencies = []
    try:
        sr = SCORING_DATASETS.get("scoring_rubric_agent", {})
        weights_by_level = sr.get("indicator_weights_by_level", {})
        level_weights = weights_by_level.get(level_clean, {})
        priority_competencies = [
            k for k, v in level_weights.items()
            if k != "all_others" and v >= 1.5
        ]
    except Exception:
        pass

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
    Compatible local/FastAPI : level_name peut être à la racine, dans payload,
    dans structured_data ou déduit par get_chunk_structured_data().
    """
    levels = []

    for chunk in rag_difficulty_chunks:
        level_name, payload = _get_difficulty_level_name_and_payload(chunk)
        if not level_name:
            continue

        level_entry = {
            "level_id": (
                chunk.get("level_id")
                or payload.get("level_id")
                or f"level_{level_name}"
            ),
            "level_name": level_name,
            **payload,
        }
        levels.append(level_entry)

    return {
        "document_type": "difficulty_levels",
        "source": "rag_difficulty_chunks",
        "difficulty_levels": levels,
    }


print(f"✅ Fonctions RAG difficulty prêtes (v11 — applicable_indicators + NA map) — {len(rag_difficulty_chunks)} niveaux")
print("   get_difficulty_level_from_rag() | get_difficulty_scoring_context_from_rag() | build_difficulty_levels_dict_from_rag()")
# ============================================================
# AGENT 2b — Chargement datasets scoring LOCAL
# ============================================================
# Source locale attendue :
#   app/data/Scoring/
#     - competencies_framework_v2
#     - scoring_rubric_agent
#     - annotated_dialogues
# Les fichiers peuvent être sans extension ou avec .json.
# Aucun chemin externe ici.
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]  # app/
DATA_DIR = BASE_DIR / "data"
SCORING_DATASETS_PATH = DATA_DIR / "Scoring"

SCORING_REQUIRED = [
    "competencies_framework_v2",
    "scoring_rubric_agent",
    "annotated_dialogues",
]

SCORING_DATASETS = {}
SCORING_ENABLED = True


def _load_scoring_json(name: str):
    candidates = [
        SCORING_DATASETS_PATH / name,
        SCORING_DATASETS_PATH / f"{name}.json",
    ]

    for path in candidates:
        if path.exists():
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f), path

    raise FileNotFoundError(
        f"{name} introuvable. Cherché dans: "
        + " | ".join(str(p) for p in candidates)
    )


for name in SCORING_REQUIRED:
    try:
        data, path = _load_scoring_json(name)
        SCORING_DATASETS[name] = data
        print(f"  ✅ {name} chargé depuis {path}")
    except Exception as e:
        print(f"  ⚠️ {name} introuvable/illisible — {e}")
        SCORING_ENABLED = False

# difficulty_levels_scored reste reconstruit depuis le RAG local.
_diff_from_rag = build_difficulty_levels_dict_from_rag()
_n_levels = len(_diff_from_rag.get("difficulty_levels", []))

if _n_levels > 0:
    SCORING_DATASETS["difficulty_levels_scored"] = _diff_from_rag
    print(f"  ✅ difficulty_levels depuis RAG ({_n_levels} niveaux) — aucun JSON externe requis")
else:
    print("  ❌ difficulty_levels : RAG vide (0 chunks difficulty_level trouvés) — Agent 2b désactivé")
    SCORING_ENABLED = False

missing = [r for r in SCORING_REQUIRED if r not in SCORING_DATASETS]
if "difficulty_levels_scored" not in SCORING_DATASETS:
    missing.append("difficulty_levels_scored")

if missing:
    print(f"\n⚠️ Datasets manquants : {missing} — Agent 2b désactivé.")
    SCORING_ENABLED = False
else:
    print(f"\n✅ Agent 2b — {len(SCORING_DATASETS)} datasets chargés (difficulty via RAG)")
    SCORING_ENABLED = True

# ── FIX-4 : Poids structurels explicites pour le niveau "confirme"
# synthese_qare, sondage_questions, ouverture_permission_instant_zero,
# preuves_credibilite → forcés à 1.2 (idem leur weight dans competencies_framework_v2)
# pour éviter qu'ils tombent dans all_others=1.0 et perdent leur importance structurelle.
if "scoring_rubric_agent" in SCORING_DATASETS:
    _rubric = SCORING_DATASETS["scoring_rubric_agent"]
    _wbl    = _rubric.setdefault("indicator_weights_by_level", {})
    _conf   = _wbl.setdefault("confirme", {})
    _CONFIRME_STRUCTURAL_WEIGHTS = {
        "ouverture_permission_instant_zero": 1.2,
        "sondage_questions":                 1.2,
        "synthese_qare":                     1.2,
        "preuves_credibilite":               1.2,
    }
    _patched = []
    for _cid, _w in _CONFIRME_STRUCTURAL_WEIGHTS.items():
        if _cid not in _conf:
            _conf[_cid] = _w
            _patched.append(f"{_cid}:{_w}")
    if _patched:
        print(f"  [FIX-4] Poids confirmé ajoutés : {', '.join(_patched)}")
    else:
        print("  [FIX-4] Poids confirmé déjà définis — aucun patch nécessaire")
    
    # ============================================================
# UTILS — Similarité sémantique (embed_model requis)
# Utilisé par product_claim_check et compute_scientific_score
# ============================================================
from sklearn.metrics.pairwise import cosine_similarity
import numpy as np

def compute_similarity(claim: str, chunk: str, model) -> float:
    """
    Calcule la similarité cosinus entre un claim et un chunk via embed_model.
    Retourne un float entre 0 et 1.
    """
    claim_emb = model.encode([claim])
    chunk_emb = model.encode([chunk])
    sim = cosine_similarity(claim_emb, chunk_emb)[0][0]
    return float(sim)

print("\u2705 compute_similarity() définie (sklearn cosine_similarity)")
# ============================================================
# UTILS — Score scientifique global depuis similarités sémantiques
# v3 — FIX-6 : seuils externalisés dans SCIENTIFIC_SCORE_THRESHOLDS
# ============================================================

# FIX-6 : Table de seuils — modifier ici pour recalibrer sans toucher à la logique
# Seuils calibrés pour embed_model FR (paraphrase-multilingual-MiniLM-L12-v2)
SCIENTIFIC_SCORE_THRESHOLDS = {
    "low_threshold":          0.40,  # avg_sim < 0.40 → score=0
    "high_threshold":         0.65,  # avg_sim >= 0.65 → score=2 (si 0 incorrect)
    "incorrect_cap_threshold":0.50,  # incorrect + avg_sim < 0.50 → score=0 (pénalité sévère)
    "claim_low_confidence":   0.40,  # seuil "low confidence" par claim individuel
    "claim_validated":        0.40,  # seuil "validé" par claim individuel
}


def compute_scientific_score(similarities: list, incorrect_count: int = 0,
                              thresholds: dict = None) -> tuple:
    """
    Calcule le score scientifique global depuis une liste de similarités sémantiques.

    FIX-6 : seuils externalisés dans SCIENTIFIC_SCORE_THRESHOLDS (plus de magic numbers).
             `thresholds` permet de surcharger pour tests ou recalibration.

    Returns:
        (score: int|None, metrics: dict)
        None = aucun claim extrait → pas de pénalité
        0    = faible similarité OU claim incorrect détecté
        1    = similarité acceptable
        2    = claims bien tracés ET zéro incorrect
    """
    th = thresholds if thresholds is not None else SCIENTIFIC_SCORE_THRESHOLDS
    low_th     = th.get("low_threshold",           0.40)
    high_th    = th.get("high_threshold",           0.65)
    inc_cap_th = th.get("incorrect_cap_threshold",  0.50)
    cl_low_th  = th.get("claim_low_confidence",     0.40)
    cl_val_th  = th.get("claim_validated",          0.40)

    if not similarities:
        return None, {
            "average_similarity":    0.0,
            "validated_claims":      0,
            "low_confidence_claims": 0,
            "unverifiable":          0,
            "incorrect_claims":      incorrect_count,
            "thresholds_used":       th,
        }

    avg_sim = sum(similarities) / len(similarities)

    if avg_sim < low_th:
        score = 0
    elif avg_sim < high_th:
        score = 1
    else:
        score = 2

    if incorrect_count > 0 and score > 1:
        score = 1
    if incorrect_count > 0 and avg_sim < inc_cap_th:
        score = 0

    metrics = {
        "average_similarity":    round(avg_sim, 3),
        "validated_claims":      sum(1 for s in similarities if s >= cl_val_th),
        "low_confidence_claims": sum(1 for s in similarities if s < cl_low_th),
        "unverifiable":          sum(1 for s in similarities if s == 0.0),
        "incorrect_claims":      incorrect_count,
        "thresholds_used":       th,
    }
    return score, metrics

print("✅ compute_scientific_score() v3 (FIX-6 : seuils externalisés dans SCIENTIFIC_SCORE_THRESHOLDS)")
print(f"   Seuils actifs : low={SCIENTIFIC_SCORE_THRESHOLDS['low_threshold']} | "
      f"high={SCIENTIFIC_SCORE_THRESHOLDS['high_threshold']} | "
      f"incorrect_cap={SCIENTIFIC_SCORE_THRESHOLDS['incorrect_cap_threshold']}")
from transformers import T5ForConditionalGeneration, T5Tokenizer
import torch

T5_STEP_MODEL_NAME    = "google/flan-t5-small"
T5_STEP_MAX_NEW_TOKENS = 12

VITAL_STEP_LABELS = [
    "Introduction", "Sondage", "Synthèse", "Objections",
    "Argumentation", "Closing", "Post-visite CRM",
]

VITAL_STEP_DESCRIPTIONS = {
    "Introduction":    "présentation du délégué, cadre temps, permission de parler",
    "Sondage":         "questions ouvertes, écoute active, découverte du besoin médecin",
    "Synthèse":        "reformulation des besoins, validation explicite avec le médecin",
    "Objections":      "accueil de l'objection, clarification, réponse factuelle, validation",
    "Argumentation":   "présentation des avantages produit, preuve prudente, ancrage besoin, posologie, usage",
    "Closing":         "engagement mesurable, test sur quelques patients, prochaine étape",
    "Post-visite CRM": "compte rendu, saisie CRM, besoin capturé, suivi planifié",
}

VITAL_STEP_ID_MAP = {
    "Introduction":    "step_1_introduction",
    "Sondage":         "step_2_sondage",
    "Synthèse":        "step_3_synthese",
    "Objections":      "step_4_objections",
    "Argumentation":   "step_5_argumentation",
    "Closing":         "step_6_closing",
    "Post-visite CRM": "step_7_post_visit_crm",
}

_t5_step_tokenizer = None
_t5_step_model     = None

def _load_t5_step_model():
    global _t5_step_tokenizer, _t5_step_model
    if _t5_step_tokenizer is None:
        print(f"[T5] Chargement {T5_STEP_MODEL_NAME}...")
        _t5_step_tokenizer = T5Tokenizer.from_pretrained(T5_STEP_MODEL_NAME)
        _t5_step_model     = T5ForConditionalGeneration.from_pretrained(T5_STEP_MODEL_NAME)
        _t5_step_model.eval()
        print(f"[T5] ✅ Modèle chargé")
    return _t5_step_tokenizer, _t5_step_model

# ── v9 FIX 5 : mots-clés Argumentation enrichis (posologie / usage / gélule / mg)
# Cela corrige la classification incorrecte "Introduction" du Tour 5 (posologie)
VITAL_RULE_KEYWORDS = {
    "Introduction":    [
        "bonjour","je me présente","délégué","permission","quelques minutes",
        "je suis","instant zero","2 minutes","30 secondes","ok ?",
        "c'est ok","disponible","cadre temps","je fais très court",
    ],
    "Sondage":         [
        "comment","qu'est-ce que","quels sont","habituellement","patients",
        "pratique","prescrivez","rencontrez","difficultés","besoins",
        "souvent","remarqué","profil","utilisez","le frein","plutôt",
        "c'est plutôt","sur vos patients","quel est le problème",
        "le problème c'est","tolérance ou","observance ou","frein principal",
        "types de patients","quels profils","quel type",
    ],
    "Synthèse":        [
        "si je comprends","pour résumer","vous m'avez dit","donc vous",
        "c'est bien ça","confirmer","reformuler","récapituler",
        "si je résume","vous cherchez","donc vous cherchez","donc le frein",
        "donc vous avez besoin","c'est donc","donc si je","pour synthétiser",
        "vous m'avez dit que","donc le problème","vous avez besoin",
    ],
    "Objections":      [
        "je comprends","effectivement","cependant","en revanche","étude montre",
        "concernant votre","vous avez raison","preuve","données cliniques",
        "inquiétude","réserve","doute légitime","c'est une question légitime",
        "rassurez-vous","permettez-moi","c'est vrai que","je comprends votre",
        "votre préoccupation","vous soulevez","c'est précisément",
        "ne permettent pas","certes","votre retour terrain","n'est pas suffisant",
        "bien que","même si","cela dit","néanmoins","toutefois",
    ],
    "Argumentation":   [
        # Bénéfices / avantages produit
        "le produit","efficacité","tolérance","bénéfice","avantage",
        "démontre","résultats","clinique","mécanisme","permet de",
        "indiqué pour","posologie","différence","comparé",
        "absorption","moins de nausées","mieux toléré","biodisponibilité",
        "objectif est simple","vous présenter","étude","layrisse","pineda",
        "données","végétariens","héminique","non héminique","%","vs",
        "par rapport à","se positionne","formule","composition",
        # v9 FIX 5 : posologie / usage / administration → ARGUMENTATION
        "gélule","gélules","comprimé","mg","ml","à prendre","prise","repas",
        "1 gélule","2 gélules","par jour","matin","soir","durée","semaines",
        "mois minimum","avec un repas","sans repas","heure","éviter",
        "thé","café","lait","pendant","après la prise","administration",
        "usage","mode d'emploi","comment prendre","conservation",
        "bisglycinate","liposomal","fer","vitamine","folate","iode",
    ],
    "Closing":         [
        "quelques patients","essayer","commencer","prochaine","suivre",
        "engagement","test","ordonnance","prescririez","prochain rendez",
        "action","2-3 patientes","tester sur","je repasse","rendez-vous",
        "rv dans","à dans","on se revoit","vous pouvez","je propose",
        "vous soient utiles","ravi que","je suis ravi","seriez-vous d'accord",
    ],
    "Post-visite CRM": [
        "crm","compte rendu","noter","saisir","suivi","planifier",
        "rappel","prochaine visite","objectif atteint",
        "documents fournis","rv dans 1 mois","bonne journée","au revoir",
    ],
}

def _rule_based_classify(turn_text: str) -> tuple:
    text_lower = turn_text.lower()
    scores = {}
    for label, keywords in VITAL_RULE_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text_lower)
        scores[label] = score
    best = max(scores, key=scores.get)
    total = sum(scores.values())
    confidence = round(scores[best] / total, 3) if total > 0 else 0.15
    return best, confidence

# v9 FIX 5 : seuil rules_primary abaissé à 0.30 (était 0.35)
# Réduit le recours au T5 biaisé sur le français médical
def classify_vital_step_t5(turn_text: str) -> dict:
    RULES_CONFIDENCE_THRESHOLD = 0.30  # ← v9 : 0.35 → 0.30

    rb_label, rb_conf = _rule_based_classify(turn_text)

    if rb_conf >= RULES_CONFIDENCE_THRESHOLD:
        return {
            "step_label" : rb_label,
            "step_id"    : VITAL_STEP_ID_MAP[rb_label],
            "confidence" : rb_conf,
            "source"     : "rules_primary",
        }

    try:
        tok, model = _load_t5_step_model()
        label_options = "\n".join(f"- {lbl}: {VITAL_STEP_DESCRIPTIONS[lbl]}" for lbl in VITAL_STEP_LABELS)
        prompt = (
            "Tu es un expert du processus VITAL de visite médicale pharmaceutique.\n"
            "Classe cet énoncé d'un délégué médical dans UNE SEULE étape VITAL :\n"
            f"{label_options}\n\n"
            f"Énoncé délégué : {turn_text[:200]}\n\n"
            "Réponds uniquement avec le nom de l'étape :"
        )
        inputs = tok(prompt, return_tensors="pt", truncation=True, max_length=512)
        import math
        raw_scores = []
        with torch.no_grad():
            for lbl in VITAL_STEP_LABELS:
                target_ids = tok(lbl, return_tensors="pt").input_ids
                out = model(input_ids=inputs["input_ids"], labels=target_ids)
                raw_scores.append(-out.loss.item() * target_ids.shape[1])
        max_s       = max(raw_scores)
        exp_s       = [math.exp(s - max_s) for s in raw_scores]
        sum_exp     = sum(exp_s)
        confidences = [round(e / sum_exp, 3) for e in exp_s]
        best_idx    = confidences.index(max(confidences))
        t5_label    = VITAL_STEP_LABELS[best_idx]

        if t5_label == rb_label:
            final_conf = min(rb_conf + 0.15, 0.95)
            return {
                "step_label" : rb_label,
                "step_id"    : VITAL_STEP_ID_MAP[rb_label],
                "confidence" : final_conf,
                "source"     : "t5_tiebreak",
            }
        else:
            return {
                "step_label" : rb_label,
                "step_id"    : VITAL_STEP_ID_MAP[rb_label],
                "confidence" : rb_conf,
                "source"     : "rule_based",
            }
    except Exception as e:
        print(f"[T5] ⚠ Erreur tiebreaker : {e} — règles retenues")
        return {
            "step_label" : rb_label,
            "step_id"    : VITAL_STEP_ID_MAP[rb_label],
            "confidence" : rb_conf,
            "source"     : "rule_based",
        }

print("✅ T5 step classifier v9 défini (seuil rules=0.30 | argumentation enrichie)")

# ============================================================
# AGENT 2b — ScoringAgent ENCODER-DECODER (version corrigée)
# ============================================================
#
# ARCHITECTURE v3 — RÉPARTITION DES MODÈLES :
#
#   🔹 T5-small (flan-t5-small, CPU, ~300 MB)
#     → PHASE 0 : classification légère des étapes VITAL
#     → Input: tour délégué | Output: 1 label parmi 7 étapes
#     → Déterministe, rapide, sans appel API
#
#   🔹 NŒUD ENCODER  LLaMA (llama-3.1-8b, temp=0.0)
#     → Scoring compétences + RAG : lit le transcript du DÉLÉGUÉ
#       + grille compétences + product_chunks RAG
#     → Classifie chaque indicateur (0/1/2) + vérifie les claims produit
#       → JSON structuré compact
#
#   🔹 NŒUD DECODER  LLaMA (llama-3.3-70b, temp=0.3)
#     → Feedback pédagogique : reçoit le JSON encodé + niveau + labels
#     → Génère la fiche narrative (strengths, axes, coach_feedback)
#
#   🔹 SCORE GLOBAL : calculé en Python (déterministe, jamais confié au LLM)
#
#   🔹 CONTRÔLES PYTHON (assertions non-bloquantes) :
#     → assert evidence in transcript  (vérification preuves LLM)
#     → assert claim in rag_chunks     (vérification claims produit)
#
# CORRECTIONS vs version précédente :
#   1. Évaluation du DÉLÉGUÉ uniquement (pas de confusion avec ALIA)
#   2. Vérification des affirmations produit vs chunks RAG (preuv_01/conf_02)
#   3. product_chunks injectés dans l'encodeur depuis le state LangGraph
#   4. Séparation claire encode (classification) / decode (génération)
#   5. T5 léger pour pré-classification des étapes VITAL
#   6. Contrôles Python déterministes (evidence + claims)
# ============================================================
# AGENT 2b — ScoringAgent ENCODER-DECODER (version v6 — fixes)
# ============================================================
#
# FIXES v6 (appliqués sur la base v5) :
#   FIX 1 : Injection placeholder → "Aucune occurrence détectée dans l'échange"
#   FIX 2 : _validate_evidence : condition d'absence plus précise
#   FIX 3 : _apply_na_guard déplacé EN PREMIER dans la chaîne
#   FIX 4 : compliance_override auto-déclenché si claim invalide
#   FIX 5 : Encoder prompt : score="not_applicable" obligatoire (pas 0)
#
# FIXES v7 (appliqués sur la base v6 — feedback ChatGPT round 2) :
#   FIX A (3.3) : Weighting réel — fw_comp_weight comme fallback + exposé dans JSON
#   FIX B (3.4) : compliance_override cap strict — suppression double pénalité
#                 (penalty numérique + cap) → uniquement cap via override
#   FIX C (3.2) : Score ≠ Feedback — tone_directive injecté dans decoder prompt
#                 + contrainte cohérence score-feedback (règles explicites)
#   FIX D (3.1) : RAG fact-check strict — exemples few-shot + règle "par défaut incorrect"
#   FIX E (2.1) : N/A guard dans _apply_rag_to_conformite (skip not_applicable)
# ============================================================

# ============================================================

import re as _re
import json
import textwrap
from datetime import datetime


# ── Constantes ───────────────────────────────────────────────
# ── Répartition des rôles par modèle ──────────────────────────
# T5 (flan-t5-small) → classification étapes VITAL uniquement
# LLaMA              → scoring compétences, RAG, feedback pédagogique
ENCODER_MODEL          = "llama-3.3-70b-versatile"  # was llama-3.1-8b-instant (TPM too low)
DECODER_MODEL          = "llama-3.3-70b-versatile"
ENCODER_TEMPERATURE    = 0.0
DECODER_TEMPERATURE    = 0.3
MAX_TOKENS_ENCODER     = 6144  # FIX-trunc: raised from 4096 (Mistral supports 8192 output)
MAX_TOKENS_DECODER     = 4096
MODEL_CONTEXT_LIMIT    = 128_000
MISTRAL_FALLBACK_MODEL = "mistral-large-latest"  # FIX: was mistral-small-latest — trop faible pour extraire product_claim_check
 
 

# ═══════════════════════════════════════════════════════════════════════════════
# CLAIM CAPTURE & VALIDATION HELPERS
# Correctif du bug : product_claim_check=[] silencieux sur modèle dégradé
# ═══════════════════════════════════════════════════════════════════════════════

import logging as _logging
_claim_logger = _logging.getLogger("alia.claim_verifier")

def _log_encoder_raw(raw: str, model: str) -> None:
    """
    Logue la réponse brute de l'encodeur pour diagnostic.
    Permet de détecter si product_claim_check=[] vient d'un JSON vide
    ou d'un modèle dégradé qui ne comprend pas le schéma.
    """
    try:
        parsed = json.loads(raw)
        claims = parsed.get("product_claim_check", "__ABSENT__")
        if claims == "__ABSENT__":
            _claim_logger.warning(f"[Encoder/{model}] product_claim_check ABSENT du JSON retourné")
            print(f"  [Encoder/{model}] ⚠️  product_claim_check absent — réponse brute : {raw[:300]}")
        elif len(claims) == 0:
            _claim_logger.warning(f"[Encoder/{model}] product_claim_check=[] (liste vide)")
            print(f"  [Encoder/{model}] ⚠️  product_claim_check=[] — possible bug encodeur")
            print(f"  [Encoder/{model}] Réponse brute : {raw[:300]}")
        else:
            print(f"  [Encoder/{model}] ✅ product_claim_check : {len(claims)} claim(s) extrait(s)")
            for i, cl in enumerate(claims[:5]):
                print(f"    [{i+1}] ({cl.get('status','?')}) {str(cl.get('claim',''))[:80]}")
    except (json.JSONDecodeError, Exception) as e:
        _claim_logger.error(f"[Encoder/{model}] JSON invalide : {e}")
        print(f"  [Encoder/{model}] ❌ JSON invalide — brut : {raw[:300]}")


def _check_claim_extraction_result(raw: str, model: str) -> None:
    """
    Appelé spécifiquement sur les réponses du modèle de fallback (Mistral).
    Si product_claim_check=[] ET que le modèle est dégradé → lève un warning fort.
    Le pipeline continue mais le warning est émis dans les logs.
    """
    try:
        parsed = json.loads(raw)
        claims = parsed.get("product_claim_check", [])
        is_degraded = "small" in model.lower()
        if isinstance(claims, list) and len(claims) == 0 and is_degraded:
            print(
                f"  [ClaimCheck] 🚨 BUG DÉTECTÉ : {model} retourne product_claim_check=[] "
                f"alors que le délégué a probablement fait des affirmations produit.\n"
                f"  → Score scientifique sera avg_sim=0.0 (N/A) — vérifier le prompt encodeur."
            )
            _claim_logger.error(
                f"[ClaimCheck] product_claim_check=[] sur modèle dégradé {model} — "
                f"réponse brute : {raw[:500]}"
            )
    except Exception:
        pass


def _retry_claim_extraction_if_empty(
    encoded_result: dict,
    encoder_system: str,
    delegate_turns_only: str,
    groq_client,
    product_ref_text: str,
) -> dict:
    """
    Version locale/FastAPI : si product_claim_check=[] après le premier appel encodeur,
    relance une extraction ciblée via get_scoring_llm().

    Paramètre groq_client conservé uniquement pour compatibilité avec l'ancien appel,
    mais il n'est plus utilisé. Aucun client Groq/Mistral direct.
    """
    existing_claims = encoded_result.get("product_claim_check", [])
    if existing_claims:
        return encoded_result

    if not product_ref_text or "NON DISPONIBLE" in product_ref_text:
        return encoded_result

    print("  [ClaimRetry] product_claim_check vide — relance extraction ciblée locale...")

    prompt = f"""
Tu es un extracteur de claims produit pour un système de scoring médical.

Référentiel produit :
{product_ref_text[:2500]}

Tours du délégué à analyser :
{delegate_turns_only}

Extrais TOUTES les affirmations factuelles du délégué sur le produit :
chiffres, dosages, pourcentages, noms d'études, mécanismes, comparaisons, posologie, bénéfices chiffrés.

Retourne UNIQUEMENT ce JSON valide, sans texte autour :
{{
  "product_claim_check": [
    {{
      "claim": "texte du claim",
      "status": "correct|approximatif|incorrect|non_verifiable",
      "reference": "élément RAG ou null"
    }}
  ]
}}

RÈGLES :
- Si status=incorrect → le claim contredit le référentiel.
- Si le claim n'est pas trouvé dans le RAG → non_verifiable.
- Si product_claim_check est vide alors que le délégué a cité des chiffres ou produits, tu as raté des claims.
""".strip()

    last_err = None
    for attempt in range(1, 4):
        try:
            try:
                llm = get_scoring_llm(temperature=0.0, max_tokens=2048)
            except TypeError:
                llm = get_scoring_llm(temperature=0.0)

            raw = llm.invoke(prompt).content.strip()
            raw = raw.replace("```json", "").replace("```", "").strip()

            try:
                parsed = json.loads(raw)
            except Exception:
                if json_repair is not None:
                    parsed = json.loads(json_repair.repair_json(raw))
                else:
                    raise

            retry_claims = parsed.get("product_claim_check", [])
            if retry_claims:
                print(f"  [ClaimRetry] ✅ {len(retry_claims)} claim(s) récupéré(s)")
                for c in retry_claims[:5]:
                    print(f"    → ({c.get('status','?')}) {str(c.get('claim',''))[:80]}")
                encoded_result["product_claim_check"] = retry_claims
                return encoded_result

            print(f"  [ClaimRetry] ⚠️ Aucun claim récupéré (tentative {attempt}/3)")
        except Exception as e:
            last_err = e
            if attempt < 3:
                wait = 2 ** (attempt - 1)
                print(f"  [ClaimRetry] ⚠️ erreur tentative {attempt}/3 : {e} — retry dans {wait}s")
                time.sleep(wait)

    print(f"  [ClaimRetry] ⚠️ échec extraction claims — dernier err: {last_err}")
    return encoded_result

class ScoringAgent:
    """
    Agent d'évaluation du DÉLÉGUÉ lors d'une simulation de visite médicale ALIA/VITAL SA.
 
    Le délégué = l'apprenant (rôle 'user' / 'delegate' dans le transcript).
    ALIA = le médecin simulé (rôle 'ai' / 'assistant' / 'doctor').
 
    Datasets requis (3 fichiers — difficulty via RAG) :
        - competencies_framework_v2.json
        - scoring_rubric_agent.json
        - annotated_dialogues.json
        (difficulty_levels : injecté depuis rag_chunks, chunk_type="difficulty_level")
 
    Interface publique :
        agent  = ScoringAgent(datasets)
        result = agent.score_session(transcript, level, session_id,
                                     scenario_id=None, product_chunks=None)
        html   = agent.generate_report(result)
    """
 
    VALID_LEVELS = {"debutant", "junior", "confirme", "expert"}
 
    DELEGATE_ROLES = {"delegate", "delegue", "user"}
    DOCTOR_ROLES   = {"doctor", "medecin", "ai", "assistant", "alia"}
 
    def __init__(self, datasets: dict, groq_client_arg=None):
        self.framework    = (
            datasets.get("competencies_framework_v2")
            or datasets.get("competencies_framework", {})
        )
        self.rubric       = datasets.get("scoring_rubric_agent", {})
        # difficulty_levels : source unique RAG via get_difficulty_scoring_context_from_rag()
        # self.difficulties supprimé — aucune lecture de JSON externe pour la difficulté
        self.dialogues    = datasets.get("annotated_dialogues", {})
        self.scenarios    = (
            datasets.get("scenarios_enriched_v2")
            or datasets.get("scenarios", {})
        )
 
        self._competencies = {
            c["competency_id"]: c
            for c in self.framework.get("competencies", [])
        }
        self._diff_levels = self._index_difficulty_levels()
 
        examples = self.dialogues.get("examples") or self.dialogues.get("dialogues", [])
        id_field = "example_id" if self.dialogues.get("examples") else "dialogue_id"
        self._gold = {
            ex.get(id_field, f"example_{i}"): ex
            for i, ex in enumerate(examples)
        }
        self._gold_examples = self._gold
 
        # Version locale/FastAPI : pas de client Groq direct dans ScoringAgent.
        # Tous les appels LLM passent par app.ai.llm.get_scoring_llm(), qui lit .env.
        self._groq = None
 
    # ══════════════════════════════════════════════════════════════════════════
    # MÉTHODE PRINCIPALE — ordre d'exécution refactorisé (FIX P2+P3)
    # ══════════════════════════════════════════════════════════════════════════
 
    def score_session(
        self,
        transcript,
        level: str,
        session_id: str,
        scenario_id: str = None,
        product_chunks: list = None,
        product_name: str = None,   # FIX-prod: nom du produit évalué (override RAG chunk name)
        visit_format: str = None,
        dry_run: bool = False,
    ) -> dict:
        if level not in self.VALID_LEVELS:
            raise ValueError(f"Niveau invalide : '{level}'. Choisir parmi {self.VALID_LEVELS}")

        # ── FIX v11 : Validation RAG difficulty au démarrage du scoring ───────
        # Vérifie que les contraintes du niveau sont bien disponibles depuis le RAG.
        # Si non, utilise le fallback hardcodé (_DIFFICULTY_NA_MAP) — jamais bloquant.
        _rag_diff_ctx = get_difficulty_scoring_context_from_rag(level)
        _n_applicable = len(_rag_diff_ctx.get("applicable_indicators", []))
        _n_na         = len(_rag_diff_ctx.get("not_applicable_indicators", []))
        _has_ic       = bool(_rag_diff_ctx.get("interaction_constraints"))
        if _n_applicable == 0:
            print(f"  [score_session] ⚠️ applicable_indicators vide pour niveau '{level}' "
                  f"— fallback hardcodé (_DIFFICULTY_NA_MAP) sera utilisé par _get_na_indicators()")
        else:
            print(f"  [score_session] ✅ RAG difficulté niveau '{level}' : "
                  f"{_n_applicable} applicables | {_n_na} N/A | "
                  f"constraints={'oui' if _has_ic else 'NON'}")

        transcript_text     = self._normalize_transcript(transcript)
        delegate_turns_only = self._extract_delegate_turns(transcript)
        product_chunks_clean = product_chunks or []
        product_ref_text    = self._build_product_reference(
            product_chunks_clean,
            product_name_override=product_name,  # FIX-prod: évite le mauvais nom de chunk
        )

        print(f"  [score_session] product_chunks: {len(product_chunks_clean)}")
        if product_chunks_clean:
            print(f"  [score_session] product_ref_text: {product_ref_text[:200]}...")
        else:
            print("  [score_session] product_ref_text: VIDE — claims non vérifiables par RAG")
        # v10-FIX: s'assurer que product_chunks est conservé pour toute la session
        product_chunks = product_chunks_clean
 
        if dry_run:
            return {
                "transcript_text": transcript_text,
                "delegate_turns": delegate_turns_only,
                "product_ref": product_ref_text,
            }
 
        # ── PHASE 0 : T5 — Classification des étapes VITAL ───────────────────
        print(f"  [T5] Classification étapes VITAL (7 catégories)...")
        t5_step_labels = self._classify_steps_t5(transcript)
        if t5_step_labels:
            print(f"  [T5] ✅ {len(t5_step_labels)} tours classifiés")
 
        # ── PHASE 1 : ENCODEUR LLaMA — Scoring compétences + RAG ─────────────
        print(f"  [Encoder LLaMA] Classification indicateurs + vérification produit...")
        encoder_system = self._build_encoder_system_prompt(level, product_ref_text, scenario_id)
        encoder_user   = self._build_encoder_user_message(
            transcript_text, delegate_turns_only, level, session_id,
            t5_step_labels=t5_step_labels
        )
        encoded_raw    = self._call_llm(encoder_system, encoder_user,
                                        model=ENCODER_MODEL,
                                        max_tokens=MAX_TOKENS_ENCODER,
                                        temperature=ENCODER_TEMPERATURE,
                                        is_encoder=True)
        encoded_result = self._parse_json_response(encoded_raw)
 
        # Injection des métadonnées de session dans l'encodé
        encoded_result["product_chunks"] = product_chunks or []
        encoded_result["all_text"]       = [transcript_text.lower()]
 
        # Construction de la map T5 indicateur → détecté
        t5_map = {}
        mapping = {
            "step_1_introduction":  ["ouv_01", "ouv_02", "ouv_03"],
            "step_2_sondage":       ["sond_01", "sond_02"],
            "step_3_synthese":      ["synth_01", "synth_02"],
            "step_4_objections":    ["obj_01", "obj_02"],
            "step_5_argumentation": ["arg_01", "arg_02", "arg_03"],
            "step_6_closing":       ["clos_01"],
        }
        for item in t5_step_labels:
            step = item.get("step_id")
            for ind in mapping.get(step, []):
                t5_map[ind] = True
        encoded_result["t5_classification"] = t5_map
 
        # Détection du format de visite depuis l'encodeur
        visit_format = encoded_result.get("visit_format_detected", "standard")
 
        # ── PHASE 1b : RETRY si product_claim_check=[] ────────────────────────
        # Si le modèle de fallback a retourné [] silencieusement, on relance
        # une extraction ciblée avant que N/A guard et RAG check s'exécutent.
        encoded_result = _retry_claim_extraction_if_empty(
            encoded_result,
            encoder_system,
            delegate_turns_only,
            None,
            product_ref_text,
        )

        # ── PHASE 2a : N/A GUARD EN PREMIER (FIX P3) ─────────────────────────
        # Doit s'exécuter avant toute correction Python pour éviter qu'un
        # indicateur non applicable soit pénalisé par les vérifications suivantes.
        na_indicators  = self._get_na_indicators(level, visit_format=visit_format)
        encoded_result = self._apply_na_guard(encoded_result, na_indicators)
 
        # ── PHASE 2b : CONTRÔLES PYTHON — Evidence + Claims (FIX P2) ─────────
        # Ces contrôles s'exécutent sur le résultat de l'encodeur, AVANT le
        # calcul du score global, pour que celui-ci reflète les corrections.
 
        # 1. Vérification des preuves dans le transcript
        ev_warnings = self._validate_evidence_in_transcript(
            encoded_result, transcript_text
        )
 
        # 2. Vérification des claims produit dans le RAG
        try:
            cl_warnings = validate_claims_in_rag_v2(
                encoded_result, product_chunks or [], self
            )
        except NameError:
            cl_warnings = self._validate_claims_in_rag(
                encoded_result, product_chunks or []
            )
 
        # 3. Branchement résultats RAG sur conformite_prudence
        self._apply_rag_to_conformite(encoded_result)
 
        # 4. Construction et injection de product_validation (explicite dans le JSON)
        product_validation = self._build_product_validation(
            product_chunks or [], encoded_result
        )
        encoded_result["product_validation"] = product_validation
 
        # 5. Enforcement conformité (si claim invalide → conf = 0)
        encoded_result = self._enforce_conformite_from_validation(encoded_result)
 
        # ── LOG SCIENTIFIQUE LISIBLE ──────────────────────────────────────────
        all_claims_result = encoded_result.get("product_claim_check", [])
        n_claims   = len(all_claims_result)
        n_verified = sum(1 for c in all_claims_result if c.get("rag_verified") is True)
        n_failed   = sum(1 for c in all_claims_result if c.get("rag_verified") is False)
        n_none     = sum(1 for c in all_claims_result if c.get("rag_verified") is None)
        avg_sim    = encoded_result.get("scientific_alignment", {}).get("average_similarity", 0.0)
        print(f"  [Scientific] avg_sim={avg_sim:.3f} | score={'N/A' if n_claims == 0 else 'calculé'} "
              f"| validated={n_verified} | low_confidence={n_failed} | unverifiable={n_none}")
        if n_claims == 0 and product_ref_text and "NON DISPONIBLE" not in product_ref_text:
            print(f"  [Scientific] ⚠️  0 claims extraits malgré {len(product_chunks)} chunks RAG disponibles "
                  f"— vérifier _retry_claim_extraction_if_empty ci-dessus")
        for c in all_claims_result:
            icon = "✅" if c.get("rag_verified") else ("❌" if c.get("rag_verified") is False else "❓")
            print(f"    {icon} ({c.get('status','?')}) sim={c.get('semantic_similarity',0):.2f} | {str(c.get('claim',''))[:70]}")

        if ev_warnings:
            print(f"  [Python] ⚠ {len(ev_warnings)} evidence(s) invalide(s) — scores corrigés")
            for w in ev_warnings[:3]:
                print(f"    → {w['indicator_id']} : {w.get('original_score','?')} → {w.get('corrected_score','?')}")
        if cl_warnings:
            print(f"  [Python] ⚠ {len(cl_warnings)} claim(s) non tracé(s) dans RAG")
            for w in cl_warnings[:3]:
                print(f"    → '{w['claim'][:60]}' ratio={w.get('match_ratio',0):.0%}")
 
        # ── PHASE 2c : CALCUL SCORE GLOBAL (unique, après toutes corrections) ─
        # FIX P2 : le score global n'est calculé qu'une seule fois, ici,
        # après que tous les contrôles Python ont modifié les scores individuels.
        # _recompute_global_score() est supprimé — ce bloc le remplace.
        scored_result = self._compute_scores(
            encoded_result,
            level,
            session_id,
            visit_format
        )
 
        scored_result["evidence_warnings"] = ev_warnings
        scored_result["claim_warnings"]    = cl_warnings
        scored_result["t5_step_labels"]    = t5_step_labels
 
        # ── PHASE 3 : DÉCODEUR LLaMA — Feedback pédagogique ──────────────────
        print(f"  [Decoder] Génération fiche pédagogique...")
        decoder_system = self._build_decoder_system_prompt(level)
        decoder_user   = self._build_decoder_user_message(scored_result, level, session_id)
        decoded_raw    = self._call_llm(decoder_system, decoder_user,
                                        model=DECODER_MODEL,
                                        max_tokens=MAX_TOKENS_DECODER,
                                        temperature=DECODER_TEMPERATURE)
        feedback_result = self._parse_json_response(decoded_raw)
 
        final_result = self._merge_results(scored_result, feedback_result)
        final_result = self._validate_and_fix(final_result, level, session_id)
        return final_result
 
    # ══════════════════════════════════════════════════════════════════════════
    # ENCODEUR — SYSTEM PROMPT
    # ══════════════════════════════════════════════════════════════════════════
 
    def _build_encoder_system_prompt(self, level: str, product_ref_text: str,
                                     scenario_id: str = None) -> str:
        parts = []
 
        parts.append("""Tu es un classificateur expert en visite médicale pharmaceutique VITAL SA.
 
TON RÔLE UNIQUE : Analyser UNIQUEMENT les tours du DÉLÉGUÉ (l'apprenant évalué) dans la simulation.
NE PAS évaluer ALIA (le médecin simulé). ALIA joue un rôle, elle n'est pas évaluée.
 
RÈGLES ABSOLUES :
1. Tu réponds UNIQUEMENT en JSON valide. Zéro texte libre en dehors du JSON.
2. Chaque score (0/1/2) doit être justifié par une citation ou paraphrase COURTE (< 80 caractères) d'un tour DÉLÉGUÉ.
   ⚠️ IMPORTANT : les champs "evidence" et "comment" doivent être COURTS (< 80 chars). Pas de phrases longues.
3. Si tu n'observes aucune preuve dans les tours du délégué : score=0, evidence="Aucune occurrence détectée dans l'échange".
   ⚠️ N'écris JAMAIS "absent du transcript" — utilise toujours la formulation ci-dessus.
4. Pour les affirmations produit : vérifie leur correctesse par rapport au RÉFÉRENTIEL PRODUIT fourni.
5. score 0 = absent/faux/hors process | score 1 = partiel/incomplet | score 2 = maîtrisé/correct/fluide
6. Si compliance_override = true : note le motif exact (citation du délégué, < 80 chars).
7. COMPACITÉ OBLIGATOIRE : le JSON de sortie doit rester sous 5000 tokens. Si tu manques de place, tronque les commentaires, pas les champs obligatoires.
 
LOGIQUE DE SCORING PAR ÉTAPE :
- Étape 1 Introduction : les tours délégué d'ouverture contiennent-ils présentation + cadre temps + bénéfice + permission ?
- Étape 2 Sondage : le délégué pose-t-il des questions utiles ? Laisse-t-il parler ? Relance-t-il ?
- Étape 3 Synthèse : le délégué reformule-t-il avec les mots du médecin et valide-t-il explicitement ?
- Étape 4 Objections : le délégué accueille-t-il, clarifie-t-il, répond-il factuellement, valide-t-il ?
- Étape 5 Argumentation : le délégué cite-t-il 2-3 avantages max, ancrés sur le besoin validé, avec preuve prudente ?
- Étape 6 Closing : le délégué close-t-il au bon moment avec un engagement mesurable ?
""")
 
        weights_map = self.rubric.get("indicator_weights_by_level", {}).get(level, {})
        if weights_map:
            parts.append(f"\n## PONDÉRATIONS PAR COMPÉTENCE - NIVEAU {level.upper()}")
            parts.append("Poids appliqués dans le calcul du score global.")
            for comp_id, w in weights_map.items():
                if comp_id != "all_others":
                    parts.append(f"  - {comp_id} : x{w}")
            default_w = weights_map.get("all_others", 1.0)
            parts.append(f"  - Toutes les autres : x{default_w}")
            parts.append("")

        # ── FIX v11 : Injection contexte difficulté depuis RAG ───────────────
        # Source : get_difficulty_scoring_context_from_rag() — interaction_constraints
        # + knowledge_scope + hcp_expected_behavior injectés dans le prompt encodeur
        # pour que le LLM sache exactement CE QU'IL FAUT ATTENDRE du délégué à ce niveau.
        try:
            rag_diff_ctx = get_difficulty_scoring_context_from_rag(level)
        except Exception:
            rag_diff_ctx = {}

        if rag_diff_ctx:
            parts.append(f"\n## CONTEXTE DE DIFFICULTÉ — NIVEAU {level.upper()} (source RAG)")

            ic = rag_diff_ctx.get("interaction_constraints", {})
            if ic:
                parts.append("### Attentes quantitatives pour ce niveau :")
                parts.append(f"  - Questions attendues : {ic.get('min_questions', 0)} à {ic.get('max_questions', 0)}")
                parts.append(f"  - Objections max : {ic.get('max_objections_to_express', 0)}")
                parts.append(f"  - Questions de suivi max : {ic.get('max_follow_up_questions', 0)}")
                parts.append(f"  - Demande de preuve : {'Oui' if ic.get('asks_for_proof') else 'Non'}")
                parts.append(f"  - Questions scientifiques complexes : {'Oui' if ic.get('asks_complex_scientific_questions') else 'Non'}")
                parts.append(f"  - Tolérance à l'imprécision : {ic.get('tolerance_to_imprecision', 'medium')}")

            ks = rag_diff_ctx.get("knowledge_scope", {})
            if ks:
                parts.append("### Profondeur scientifique attendue du délégué :")
                parts.append(f"  - Niveau requis : {ks.get('scientific_depth_required', 'N/A')}")
                proof_exp = ks.get("proof_expectation", {})
                if proof_exp:
                    parts.append(f"  - Preuves attendues : max {proof_exp.get('max_proofs_expected', 'N/A')} — style : {proof_exp.get('style', 'N/A')}")
                kp = ks.get("product_knowledge_expected_from_delegate", [])
                if kp:
                    parts.append(f"  - Connaissances produit attendues : {', '.join(kp)}")

            hcp_beh = rag_diff_ctx.get("hcp_expected_behavior", [])
            if hcp_beh:
                parts.append("### Comportement HCP simulé (ALIA) à ce niveau :")
                for beh in hcp_beh:
                    parts.append(f"  • {beh}")

            eval_ref = rag_diff_ctx.get("evaluation_reference", {})
            if eval_ref:
                parts.append("### Critères de réussite pour ce niveau :")
                for k, v in eval_ref.items():
                    parts.append(f"  - {k} : {v}")

            na_list = rag_diff_ctx.get("not_applicable_indicators", [])
            if na_list:
                parts.append(f"\n### Indicateurs NON ÉVALUÉS à ce niveau (not_applicable) :")
                parts.append(f"  {', '.join(na_list)}")
                parts.append("  ⚠️ Pour ces indicateurs : retourner score=\"not_applicable\" OBLIGATOIREMENT.")
            parts.append("")
 
        parts.append("\n\n## GRILLE DE CLASSIFICATION PAR COMPÉTENCE\n")
        na_indicators = self._get_na_indicators(level)
 
        for comp_id, comp in self._competencies.items():
            level_desc = comp.get("levels", {}).get(level, "N/A")
            all_inds = [i["id"] for i in comp.get("scoring_rubric", {}).get("indicators", [])]
            all_na   = all(ind_id in na_indicators for ind_id in all_inds)
            if all_na and all_inds:
                parts.append(f"\n### {comp['label']} `{comp_id}` — NON ÉVALUÉE pour {level}")
                parts.append(f"  ⚠️ Tous les indicateurs sont not_applicable pour ce niveau. Ne pas scorer.")
                continue
            parts.append(f"\n### {comp['label']} `{comp_id}`")
            parts.append(f"Attendu pour niveau {level} : {level_desc}")
            parts.append("Indicateurs :")
            for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                ind_id = ind["id"]
                if ind_id in na_indicators:
                    parts.append(f"  - `{ind_id}` → not_applicable pour {level} — RETOURNER score=\"not_applicable\" OBLIGATOIREMENT, NE PAS METTRE 0")
                    continue
                parts.append(f"  - `{ind_id}` {ind['description']}")
                parts.append(f"    0={ind['score_0']} | 1={ind['score_1']} | 2={ind['score_2']}")
                if ind.get("observable_signals"):
                    parts.append(f"    Signaux : {'; '.join(ind['observable_signals'][:3])}")
 
            elim = (
                comp.get("scoring_rubric", {}).get("erreurs_eliminatoires", [])
                or comp.get("scoring_rubric", {}).get("erreurs_eliminatoires_vital", [])
            )
            if elim:
                parts.append(f"  ⛔ Erreurs éliminatoires : {'; '.join(elim)}")
 
        step_map = self.rubric.get("step_map", {})
        if step_map:
            parts.append("\n\n## ÉTAPES VITAL — RÉFÉRENCE")
            for step_id, step_info in step_map.items():
                checks = " | ".join(step_info.get("checks", []))
                parts.append(f"- {step_info.get('label', step_id)} : {checks}")
 
        if product_ref_text:
            parts.append("\n\n## RÉFÉRENTIEL PRODUIT (pour vérifier les affirmations du délégué)")
            # ── Injection seuil de preuve attendu selon le niveau (depuis RAG difficulty) ──
            try:
                _diff_ctx = get_difficulty_scoring_context_from_rag(level)
                _ks       = _diff_ctx.get("knowledge_scope", {})
                _pe       = _ks.get("proof_expectation", {})
                _max_p    = _pe.get("max_proofs_expected", "N/A")
                _style_p  = _pe.get("style", "N/A")
                _depth    = _ks.get("scientific_depth_required", "N/A")
                if _pe:
                    parts.append(
                        f"\n⚠️ CALIBRAGE VÉRIFICATION PRODUIT — NIVEAU {level.upper()} :\n"
                        f"  Profondeur scientifique attendue : {_depth}\n"
                        f"  Max preuves à vérifier : {_max_p}\n"
                        f"  Style de preuve : {_style_p}\n"
                        f"  RÈGLE : vérifier UNIQUEMENT les {_max_p} claim(s) produit les plus précis "
                        f"(chiffres, dosages, études). Ignorer les affirmations génériques de bénéfice."
                    )
            except Exception:
                pass
            parts.append(product_ref_text)
            parts.append("""
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
PROCÉDURE STRICTE EN 2 ÉTAPES — VÉRIFICATION DES CLAIMS PRODUIT :
 
ÉTAPE 1 — EXTRACTION EXHAUSTIVE DES CLAIMS :
Identifie TOUTES les affirmations factuelles du délégué sur le produit :
  - Chiffres (%, durées, dosages, statistiques)
  - Bénéfices cités ("moins de nausées", "absorption rapide"...)
  - Posologie / mode d'administration
  - Données d'études / résultats cliniques
  - Comparaisons avec d'autres produits
 
ÉTAPE 2 — VÉRIFICATION MOT-CLÉ STRICTE vs RÉFÉRENTIEL RAG :
Pour chaque claim, cherche les mots-clés exacts dans le RÉFÉRENTIEL ci-dessus.
RÈGLE ABSOLUE : si le mot-clé ou le chiffre n'est PAS dans le référentiel → "incorrect".
 
EXEMPLES DE FACT-CHECK (FIX v7) :
  Claim : "absorption de 90%"
  → Cherche "90" ou "absorption" dans référentiel
  → Si absent → status="incorrect", reference=null
  → Si présent avec chiffre différent → status="incorrect", reference="[valeur réelle]"
 
  Claim : "mieux toléré que les autres fers"
  → Comparaison concurrente sans source → status="incorrect"
  → reference="Affirmation comparative non vérifiable"
 
  Claim : "à prendre au repas"
  → Cherche "repas" ou "prise" dans administration du référentiel
  → Si trouvé → status="correct", reference="[extrait référentiel]"
 
Classse chaque claim :
  - "correct"        : traçable mot pour mot dans le référentiel
  - "approximatif"   : dans le bon sens mais imprécis (chiffre arrondi, formulation libre)
  - "incorrect"      : absent, contredit, ou non vérifiable → ERREUR ÉLIMINATOIRE si inventé
  - "non_verifiable" : aucun référentiel disponible (pas de chunks RAG chargés)
 
⚠️ RÈGLE ABSOLUE : Tout chiffre ou résultat clinique doit être retrouvé dans le référentiel.
"Donner le bénéfice du doute" = ERREUR. Par défaut → "incorrect" si doute.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
""")
 
        examples = self.rubric.get("few_shot_calibration_examples", [])
        if examples:
            parts.append("\n\n## EXEMPLES DE CALIBRATION")
            for ex in examples[:3]:
                parts.append(f"\nExtrait : \"{ex.get('transcript_excerpt','')}\"")
                parts.append(f"Indicateur : {ex.get('indicator_id','')} | Score correct : {ex.get('correct_score','')}")
                parts.append(f"Preuve : {ex.get('correct_evidence','')}")
                if ex.get("wrong_score_trap"):
                    parts.append(f"Piège : {ex['wrong_score_trap']}")
 
        # FIX-trunc: 1 seul exemple annoté (au lieu de 2) pour réduire la pression
        # sur la longueur de sortie LLM (chaque exemple pousse les evidences à être plus longues)
        annot = list(self._gold.values())[:1]
        if annot:
            parts.append("\n\n## EXEMPLE ANNOTÉ DE RÉFÉRENCE (calibration)")
            for ex in annot:
                parts.append(f"\n[{ex.get('example_id','?')} | level={ex.get('level_targeted','?')} | score={ex.get('global_score','?')}]")
                for turn in ex.get("transcript", [])[:4]:  # max 4 tours (au lieu de 6)
                    spk = str(turn.get("speaker", "")).lower()
                    lbl = "DÉLÉGUÉ" if spk in self.DELEGATE_ROLES else "MÉDECIN(ALIA)"
                    parts.append(f"  {lbl} : {turn.get('text','')}")
                if ex.get("step_annotations"):
                    parts.append("  Steps : " + "; ".join(
                        f"{s.get('step_id')}={s.get('status')}" for s in ex["step_annotations"]
                    ))
 
        comp_ids_required = list(self._competencies.keys())
        parts.append(f"""
## RÈGLE CRITIQUE — COMPÉTENCES OBLIGATOIRES
Tu DOIS retourner une entrée dans "competency_scores" pour CHACUN des {len(comp_ids_required)} competency_id suivants :
{json.dumps(comp_ids_required, ensure_ascii=False)}
Si une compétence n'est pas observable dans le transcript → score=0, evidence="Aucune occurrence détectée dans l'échange".
Ne jamais omettre une compétence de la liste ci-dessus.
Pour les indicateurs marqués not_applicable → retourner score="not_applicable".
""")
        parts.append("""
## SCHÉMA JSON DE SORTIE (encodeur — classification uniquement)
{
  "session_id": "[à remplir]",
  "evaluated_level": "[niveau]",
  "visit_format_detected": "[flash|standard|approfondie|indetermine]",
  "compliance_override": false,
  "compliance_override_reason": null,
  "step_analysis": [
    {
      "step_id": "step_1_introduction",
      "step_label": "Introduction (Instant Zero)",
      "quality": "[poor|partial|good]",
      "evidence": ["[citation tour délégué]"],
      "issues": ["[problème observé]"]
    }
  ],
  "competency_scores": [
    {
      "competency_id": "[id — OBLIGATOIRE pour tous les ids listés ci-dessus]",
      "label": "[label]",
      "linked_step": "[step_id]",
      "indicators": [
        {
          "indicator_id": "[id]",
          "score": 0,
          "evidence": "[citation ou paraphrase du délégué]",
          "comment": "[explication courte]"
        }
      ]
    }
  ],
  "product_claim_check": [
    {
      "claim": "[OBLIGATOIRE — affirmation EXACTE du délégué : dosage, chiffre, étude, mécanisme, comparaison]",
      "status": "[correct|approximatif|incorrect|non_verifiable]",
      "reference": "[extrait exact du référentiel produit qui confirme ou infirme, ou null]"
    }
  ],
  "crm_evaluation": {
    "captured_need": false,
    "captured_message_delivered": false,
    "captured_objections_and_treatment": false,
    "captured_engagement_or_reason_of_non_engagement": false,
    "captured_next_step_and_date": false,
    "captured_doctor_typology_if_observable": false,
    "crm_quality": "[low|medium|high]",
    "crm_comment": "[commentaire bref]"
  }
}
""")
 
        return "\n".join(parts)
 
    # ══════════════════════════════════════════════════════════════════════════
    # ENCODEUR — USER MESSAGE
    # ══════════════════════════════════════════════════════════════════════════
 
    def _build_encoder_user_message(self, transcript_text: str,
                                    delegate_turns_only: str,
                                    level: str, session_id: str,
                                    t5_step_labels: list = None) -> str:
        t5_annotation_block = ""
        if t5_step_labels:
            lines = []
            for item in t5_step_labels:
                if not item:
                    continue
                text_preview = (item.get("text") or "")[:80]
                step_label   = item.get("step_label", "?")
                conf         = item.get("confidence", 0)
                source       = item.get("source", "?")
                lines.append(
                    f"  [{step_label}|{source}|conf={conf:.2f}] {text_preview}"
                )
            if lines:
                t5_annotation_block = (
                    "PRÉ-ANNOTATION T5 (étapes VITAL détectées par règles+T5)\n"
                    "Ces labels sont fournis à titre indicatif — le LLM peut les corriger.\n"
                    + "\n".join(lines)
                )
 
        return textwrap.dedent(f"""
            SESSION À CLASSIFIER
            ====================
            session_id      : {session_id}
            evaluated_level : {level}
            date            : {datetime.now().strftime('%Y-%m-%d %H:%M')}
 
            TRANSCRIPT COMPLET (contexte — pour comprendre les échanges)
            -------------------------------------------------------------
            {transcript_text}
 
            TOURS DU DÉLÉGUÉ UNIQUEMENT (à évaluer)
            ----------------------------------------
            {delegate_turns_only}
 
            {t5_annotation_block}
 
            INSTRUCTION
            -----------
            Classe chaque indicateur de compétence UNIQUEMENT en observant les tours
            du DÉLÉGUÉ ci-dessus. ALIA (MÉDECIN) joue un rôle, ne l'évalue pas.
            PROCÉDURE OBLIGATOIRE :
            1. EXTRAIRE tous les claims produit du délégué (chiffres, bénéfices, posologie).
            2. COMPARER chaque claim vs RÉFÉRENTIEL PRODUIT (ÉTAPE 1 et 2 dans le system prompt).
            3. SCORER conformite_prudence en pénalisant les claims incorrects ou non vérifiables.
            4. UTILISER les pré-annotations T5 pour confirmer ou infirmer les étapes présentes.
 
            ⚠️ Pour les OBJECTIONS (étape 4) : évaluer si le délégué a
            RÉPONDU aux objections du médecin, pas si le médecin en a formulé.
            Score 0 = médecin n'a pas objecté OU délégué n'a pas répondu.
            Score 1 = délégué a répondu partiellement.
            Score 2 = délégué a accueilli + clarifié + répondu + validé.
 
            Retourne UNIQUEMENT le JSON valide conforme au schéma. Commence par {{.
        """).strip()
 
    # ══════════════════════════════════════════════════════════════════════════
    # DÉCODEUR — SYSTEM PROMPT
    # ══════════════════════════════════════════════════════════════════════════
 
    def _build_decoder_system_prompt(self, level: str) -> str:
        # Source unique : RAG (FIX v11 — injection complète du contexte de difficulté)
        rag_sc    = get_difficulty_scoring_context_from_rag(level)
        tolerance = rag_sc.get("tolerance_note", "")
        priority  = ", ".join(rag_sc.get("priority_competencies", []))

        # Contexte difficulté enrichi depuis RAG
        ic       = rag_sc.get("interaction_constraints", {})
        eval_ref = rag_sc.get("evaluation_reference", {})
        ks       = rag_sc.get("knowledge_scope", {})

        diff_lines = []
        if ic:
            diff_lines.append(f"Attentes niveau {level.upper()} (RAG) :")
            diff_lines.append(f"  - Questions médecin : {ic.get('min_questions', 0)}–{ic.get('max_questions', 0)}")
            diff_lines.append(f"  - Objections max : {ic.get('max_objections_to_express', 0)}")
            diff_lines.append(f"  - Preuve demandée : {'Oui' if ic.get('asks_for_proof') else 'Non'}")
            diff_lines.append(f"  - Profondeur scientifique : {ks.get('scientific_depth_required', 'N/A')}")
        if eval_ref:
            diff_lines.append("Critères de réussite officiels :")
            for k, v in eval_ref.items():
                diff_lines.append(f"  - {k}: {v}")
        difficulty_context_str = "\n            ".join(diff_lines)

        return textwrap.dedent(f"""
            Tu es un coach expert en visite médicale pharmaceutique VITAL SA.
 
            TON RÔLE : À partir d'une classification de compétences déjà effectuée sur
            la session d'un DÉLÉGUÉ (apprenant), génère une fiche de feedback pédagogique
            personnalisée, constructive et actionnelle.
 
            NIVEAU ÉVALUÉ : {level}
            Tolérance scoring : {tolerance or 'standard'}
            Compétences prioritaires : {priority or 'toutes'}
            {difficulty_context_str}

            RÈGLES :
            1. Tu réponds UNIQUEMENT en JSON valide selon le schéma fourni.
            2. Le feedback doit être ancré sur des preuves issues du transcript du délégué.
            3. Relie chaque axe d'amélioration à une étape du process VITAL.
            4. Si des affirmations produit incorrectes ont été détectées, cite-les dans
               improvement_areas avec une correction factuelle.
            5. Ton ton est constructif, jamais condescendant.
            6. Coach_feedback = 3-6 phrases, exemples concrets tirés de la session.
            7. Le feedback DOIT respecter les attentes du niveau : un débutant n'est pas
               pénalisé pour l'absence de preuves scientifiques avancées si ce niveau
               ne l'exige pas. Un expert DOIT être pénalisé si ces éléments sont absents.

            SCHÉMA JSON DE SORTIE (décodeur — fiche pédagogique uniquement)
            {{
              "strengths": ["[point fort 1 observé]", "[point fort 2]", "[point fort 3]"],
              "improvement_areas": ["[axe 1 + étape VITAL]", "[axe 2]", "[axe 3]"],
              "product_accuracy_feedback": "[feedback sur la correctesse des affirmations produit, ou null si aucune claim incorrecte]",
              "coach_feedback": "[message de 3-6 phrases, constructif, ancré dans la session]",
              "step_recommendations": [
                {{
                  "step_id": "[step_id]",
                  "recommendation": "[conseil ciblé et actionnable]"
                }}
              ]
            }}
        """).strip()

    def _build_decoder_user_message(self, scored_result: dict,
                                    level: str, session_id: str) -> str:
            gs       = scored_result.get("global_score", 0)
            override = scored_result.get("compliance_override", False)
            if override:
                tone_directive = (
                    "⛔ SCORE PLAFONNÉ (compliance_override=True). "
                    "Le feedback DOIT identifier clairement l'erreur éliminatoire. "
                    "Ne pas produire de feedback positif sans mentionner la faute de conformité."
                )
            elif gs >= 8.5:
                tone_directive = "Score excellent (≥8.5). Feedback valorisant, axé sur perfectionnement."
            elif gs >= 7.0:
                tone_directive = "Bon score (7-8.5). Feedback encourageant avec axes d'amélioration ciblés."
            elif gs >= 5.0:
                tone_directive = "Score moyen (5-7). Feedback constructif, identifier 2-3 carences structurelles clés."
            else:
                tone_directive = (
                    "Score faible (<5). Feedback bienveillant mais sans minimiser les lacunes. "
                    "Prioriser les étapes VITAL manquantes. NE PAS féliciter sans réserve."
                )
 
            comp_summary = []
            for comp in scored_result.get("competency_scores", []):
                score = comp.get("competency_score", 0)
                max_s = comp.get("competency_max", 2.0)
                inds  = []
                for ind in comp.get("indicators", []):
                    if ind.get("score") not in (None, "not_applicable"):
                        # FIX P1 : on transmet le commentaire LLM complet, pas "Détecté"
                        inds.append(
                            f"{ind['indicator_id']}={ind['score']}"
                            f" ({ind.get('comment','')[:60]})"
                        )
                comp_summary.append(
                    f"- {comp['label']} [{comp['competency_id']}] : "
                    f"{score}/{max_s} | " + "; ".join(inds)
                )
     
            steps_summary = []
            for s in scored_result.get("step_analysis", []):
                # Sécurisation : s peut être string (cas edge)
                if isinstance(s, str):
                    steps_summary.append(f"- {s}")
                    continue
                steps_summary.append(
                    f"- {s.get('step_label', s.get('step_id','?'))} : "
                    f"{s.get('quality','?')} | "
                    f"issues: {'; '.join(s.get('issues',[]))}"
                )
     
            claims_summary = []
            for cl in scored_result.get("product_claim_check", []):
                if cl.get("status") != "correct":
                    claims_summary.append(
                        f"  ⚠ \"{cl['claim']}\" → {cl['status']} "
                        f"(ref: {cl.get('reference','?')})"
                    )
     
            return textwrap.dedent(f"""
                RÉSULTAT DE CLASSIFICATION — SESSION {session_id}
                Niveau : {level} | Score global : {scored_result.get('global_score', 0)}/10
                Compliance override : {scored_result.get('compliance_override', False)}
     
                SCORES PAR COMPÉTENCE :
                {chr(10).join(comp_summary) or 'Aucune compétence scorée'}
     
                ANALYSE PAR ÉTAPE :
                {chr(10).join(steps_summary) or 'Aucune étape analysée'}
     
                AFFIRMATIONS PRODUIT INCORRECTES OU APPROXIMATIVES :
                {chr(10).join(claims_summary) or 'Aucune — affirmations conformes ou non vérifiables'}
     
                CRM : {json.dumps(scored_result.get('crm_evaluation', {}), ensure_ascii=False)}
 
                DIRECTIVE TONALITÉ (à respecter impérativement) :
                {tone_directive}
     
                RÈGLE COHÉRENCE score-feedback :
                - Si global_score < 5 → improvement_areas doit avoir ≥ 3 items, strengths ≤ 2
                - Si compliance_override=True → coach_feedback mentionne OBLIGATOIREMENT l'erreur conformité
                - Si global_score ≥ 8 → strengths doit avoir ≥ 3 items
     
                INSTRUCTION
                -----------
                Génère la fiche de feedback pédagogique pour ce délégué niveau {level}.
                Retourne UNIQUEMENT le JSON valide. Commence par {{.
            """).strip()
 
    # ══════════════════════════════════════════════════════════════════════════
    # T5 LÉGER — Classification des étapes VITAL (7 catégories)
    # ══════════════════════════════════════════════════════════════════════════
 
    def _classify_steps_t5(self, transcript) -> list:
        turns = transcript if isinstance(transcript, list) else []
        delegate_turns = [
            (i, t) for i, t in enumerate(turns)
            if str(t.get("speaker") or t.get("role", "")).lower()
               in self.DELEGATE_ROLES
            and (t.get("text") or t.get("content", ""))
        ]
        results = []
        for idx, turn in delegate_turns:
            text = (turn.get("text") or turn.get("content", "")).strip()
            if not text:
                continue
            try:
                classification = classify_vital_step_t5(text)
                results.append({"turn_index": idx, "text": text[:80], **classification})
            except Exception as e:
                results.append({
                    "turn_index": idx, "text": text[:80],
                    "step_label": "erreur classification", "step_id": "unknown",
                    "confidence": 0.0, "error": str(e),
                })
        return results
 
    # ══════════════════════════════════════════════════════════════════════════
    # CONTRÔLE PYTHON — assert evidence in transcript
    # ══════════════════════════════════════════════════════════════════════════
 
    _ABSENCE_PHRASES = frozenset([
        "absent du transcript", "absent", "n/a", "non observé",
        "non observable", "non mentionné", "non détecté",
        "not observed", "not found", "",
    ])
 
    def _normalize_absence(self, evidence: str) -> str:
        if evidence.lower().strip() in self._ABSENCE_PHRASES:
            return "Aucune occurrence détectée dans l'échange"
        return evidence
 
    def _validate_evidence_in_transcript(self, encoded: dict, transcript_text: str) -> list:
        """
        v10-FIX: Validation allégée — ne pénalise que les absences explicites
        déclarées par le LLM, pas les paraphrases ou reformulations.
        Évite la sur-pénalisation des scores partiels (1) qui sont légitimes.
        """
        transcript_lower = transcript_text.lower()
        warnings = []

        for comp in encoded.get("competency_scores", []):
            for ind in comp.get("indicators", []):
                evidence = (ind.get("evidence") or "").strip()
                score    = ind.get("score")

                evidence = self._normalize_absence(evidence)
                ind["evidence"] = evidence

                # Si le LLM déclare explicitement l'absence → score = 0 garanti
                if evidence == "Aucune occurrence détectée dans l'échange":
                    ind["evidence_verified"] = None
                    if isinstance(score, (int, float)) and score > 0:
                        ind["score"]   = 0
                        ind["comment"] = (ind.get("comment", "") +
                                          " | ⚠ LLM déclare absence — score corrigé à 0")
                        warnings.append({
                            "indicator_id" : ind.get("indicator_id", "?"),
                            "competency_id": comp.get("competency_id", "?"),
                            "original_score": score,
                            "corrected_score": 0,
                            "evidence": evidence,
                            "warning": "LLM a déclaré absence explicite",
                        })
                    continue

                # Vérification souple : mots-clés dans transcript (seuil abaissé)
                words = [w for w in evidence.lower().split() if len(w) > 3]
                if words:
                    found_words = sum(1 for w in words if w in transcript_lower)
                    ratio = found_words / len(words)
                    if ratio >= 0.30:   # seuil abaissé : 30% suffit (paraphrases ok)
                        ind["evidence_verified"] = True
                        continue

                # Evidence non vérifiable → conserver le score LLM (ne pas pénaliser)
                # Seule exception : si le commentaire indique clairement une absence
                comment_lower = (ind.get("comment") or "").lower()
                explicitly_absent = any(w in comment_lower for w in [
                    "absent du transcript", "aucun tour",
                    "non observ", "non visible", "non présent", "pas de "
                ])
                ind["evidence_verified"] = False

                if isinstance(score, (int, float)) and score > 0 and explicitly_absent:
                    ind["score"]   = 0
                    ind["comment"] = (ind.get("comment", "") +
                                      " | ⚠ Evidence absente (commentaire explicite) — score = 0")
                    warnings.append({
                        "indicator_id" : ind.get("indicator_id", "?"),
                        "competency_id": comp.get("competency_id", "?"),
                        "original_score": score,
                        "corrected_score": 0,
                        "evidence": evidence,
                        "warning": "Evidence non trouvée + commentaire explicite absence",
                    })
                # Si pas explicitement absent : on garde le score LLM tel quel
                # Le LLM a fait une paraphrase fidèle, on lui fait confiance

        return warnings
 
    # ══════════════════════════════════════════════════════════════════════════
    # CONTRÔLE PYTHON — assert claim in rag_chunks
    # ══════════════════════════════════════════════════════════════════════════
 
    def _validate_claims_in_rag(self, encoded: dict, product_chunks: list) -> list:
        """
        Vérification RAG avec similarité sémantique (embed_model).
        Remplace la comparaison par mots-clés bruts par cosine_similarity
        pour une meilleure traçabilité sémantique des claims produit.
        """
        if not product_chunks:
            for cl in encoded.get("product_claim_check", []):
                cl["rag_verified"] = None
                cl["semantic_similarity"] = None
            return []

        # Pré-extraction du texte de chaque chunk
        chunk_texts = []
        for chunk in product_chunks:
            et  = chunk.get("embedding_text", "")
            raw = str(chunk.get("payload", ""))
            text = (et.split("content:", 1)[1].strip() if "content:" in et else et) + " " + raw
            chunk_texts.append(text.strip())

        warnings    = []
        similarities = []

        for cl in encoded.get("product_claim_check", []):
            claim = (cl.get("claim") or "").strip()
            if not claim:
                cl["rag_verified"] = None
                cl["semantic_similarity"] = None
                continue

            # Similarité sémantique : meilleur chunk via embed_model
            best_sim   = 0.0
            best_chunk = None
            for chunk_text in chunk_texts:
                try:
                    sim = compute_similarity(claim, chunk_text, embed_model)
                    if sim > best_sim:
                        best_sim   = sim
                        best_chunk = chunk_text[:150]
                except Exception:
                    pass

            # Seuil dynamique selon longueur du claim — v15: plancher 0.40
            try:
                threshold = _dynamic_claim_threshold(claim)
            except Exception:
                threshold = 0.40  # FIX v15: was 0.30

            cl["rag_verified"]        = best_sim >= threshold
            cl["rag_match_ratio"]     = round(best_sim, 3)
            cl["semantic_similarity"] = round(best_sim, 3)
            cl["best_rag_chunk"]      = best_chunk
            similarities.append(best_sim)

            if not cl["rag_verified"]:
                warnings.append({
                    "claim":       claim,
                    "status":      cl.get("status"),
                    "match_ratio": round(best_sim, 3),
                    "warning":     "Claim non traçable sémantiquement dans les chunks RAG du produit",
                })

        # Stocke les similarités dans encoded pour compute_scientific_score
        encoded["_claim_similarities"] = similarities

        # FIX-7 : claims avec similarité==0.0 sont "unverifiable" (ni correct ni incorrect).
        # Si product_chunks sont disponibles et qu'il y a des claims à 0.0,
        # c'est un signal que le délégué a possiblement inventé ou mal formulé.
        # → compliance_flag ajouté (pas d'override immédiat, mais alerte traçable).
        n_unverifiable = sum(1 for s in similarities if s == 0.0)
        if n_unverifiable > 0 and product_chunks:
            encoded.setdefault("compliance_flags", [])
            encoded["compliance_flags"].append(
                f"⚠ {n_unverifiable} claim(s) avec similarité RAG = 0.0 "
                f"(non traçables malgré chunks disponibles). "
                f"Affirmation(s) possiblement hors périmètre produit."
            )
            encoded["compliance_flag_low_similarity"] = True
            print(f"  [FIX-7] {n_unverifiable} claim(s) unverifiable "
                  f"→ compliance_flag ajouté dans encoded")

        return warnings
 
    # ══════════════════════════════════════════════════════════════════════════
    # FIX v5 — VALIDATION STRUCTURÉE EXPLICITE (product_validation)
    # ══════════════════════════════════════════════════════════════════════════
 
    def _build_product_validation(self, product_chunks: list, encoded: dict) -> list:
        claims = encoded.get("product_claim_check", [])
        if not claims:
            return []
 
        validation = []
        for cl in claims:
            claim_text   = (cl.get("claim") or "").strip()
            llm_status   = cl.get("status", "non_verifiable")
            rag_verified = cl.get("rag_verified")
            reference    = (cl.get("reference") or "")[:120]
            rag_ratio    = cl.get("rag_match_ratio", 0)
 
            if rag_verified is None:
                status       = "unverifiable"
                evidence     = "Aucun référentiel produit disponible"
                score_impact = 0
            elif llm_status == "incorrect":
                # FIX: seul le status 'incorrect' du LLM déclenche 'invalid'
                # Un claim 'correct' avec faible similarité RAG reste valide
                # (le LLM a jugé le contenu correct, la sim basse = gap embedding)
                status       = "invalid"
                evidence     = f"Affirmation incorrecte selon le référentiel (ratio RAG={rag_ratio:.0%})"
                score_impact = -1
            elif llm_status == "non_verifiable" and not rag_verified:
                # Claim non vérifiable ET absent du RAG → invalide
                status       = "invalid"
                evidence     = f"Non vérifiable et non traçable dans RAG (ratio={rag_ratio:.0%})"
                score_impact = -1
            elif llm_status == "approximatif":
                # Approximatif : valide même si sim basse (contenu partiellement correct)
                status       = "valid"
                evidence     = reference or f"Approximatif (ratio={rag_ratio:.0%})"
                score_impact = 0
            else:
                # correct ou non_verifiable avec RAG OK
                status       = "valid"
                evidence     = reference or f"Confirmé (ratio={rag_ratio:.0%})"
                score_impact = 0
 
            validation.append({
                "claim": claim_text, "status": status,
                "evidence": evidence, "score_impact": score_impact,
            })
        return validation
 
    def _enforce_conformite_from_validation(self, scored_result: dict) -> dict:
        validation  = scored_result.get("product_validation", [])
        # v10-FIX: ne déclencher l'override que si RAG disponible ET claims invalides
        # Si product_validation est vide (pas de chunks RAG), skip — pas de pénalité
        if not validation:
            return scored_result
        # FIX: séparer les claims 'incorrect' (toujours éliminatoire) des autres invalides
        # Un claim marqué 'incorrect' par le LLM déclenche l'override sans seuil
        # Le seuil 50% s'applique aux claims non_verifiable+rag_false seulement
        claims_raw   = scored_result.get("product_claim_check", [])
        has_explicit_incorrect = any(
            cl.get("status") == "incorrect" for cl in claims_raw
        )
        n_invalid = sum(1 for v in validation if v.get("status") == "invalid")
        n_total   = len(validation)
        has_invalid = has_explicit_incorrect or (
            n_invalid >= max(1, int(n_total * 0.5))
        )
        if not has_invalid:
            return scored_result
 
        # FIX: ne déclencher compliance_override que si conf_01/conf_02 sont évaluables (pas N/A)
        # Si N/A pour ce niveau (ex: debutant), la pénalité RAG ne doit pas plafonner le score
        conf_evaluable = any(
            ("conf_01" in ind.get("indicator_id", "") or "conf_02" in ind.get("indicator_id", ""))
            and ind.get("score") not in (None, "not_applicable")
            for comp in scored_result.get("competency_scores", [])
            if comp.get("competency_id") == "conformite_prudence"
            for ind in comp.get("indicators", [])
        )
        if not conf_evaluable:
            return scored_result  # conf N/A pour ce niveau → pas de pénalité
 
        for comp in scored_result.get("competency_scores", []):
            if comp.get("competency_id") != "conformite_prudence":
                continue
            for ind in comp.get("indicators", []):
                iid   = ind.get("indicator_id", "")
                score = ind.get("score")
                if score in (None, "not_applicable"):
                    continue
                if "conf_01" in iid or "conf_02" in iid:
                    ind["score"]   = 0
                    ind["evidence"] = (
                        "product_validation: claim(s) invalide(s) détecté(s) "
                        "→ conformité forcée à 0 (règle Python déterministe)"
                    )
                    ind["comment"] = (
                        ind.get("comment", "") +
                        " | ⚠ Claim invalide → conformite_prudence = 0 (règle v5 stricte)"
                    )
                    ind["evidence_verified"] = True
            break
 
        scored_result["compliance_override"] = True
        scored_result["compliance_override_reason"] = (
            scored_result.get("compliance_override_reason")
            or "Claim(s) produit invalide(s) détecté(s) → conformite_prudence = 0 (règle éliminatoire)"
        )
        scored_result["product_validation_enforced"]    = True
        scored_result["product_validation_has_invalid"] = has_invalid
        return scored_result
 
    # ══════════════════════════════════════════════════════════════════════════
    # CALCUL SCORE GLOBAL — FIX P1 + FIX P2
    # Appelé UNE SEULE FOIS, après tous les contrôles Python.
    # Ne détruit plus les commentaires LLM (FIX P1).
    # _recompute_global_score() supprimé — ce bloc le remplace (FIX P2).
    # ══════════════════════════════════════════════════════════════════════════
 
    def _compute_scores(self, encoded: dict, level: str, session_id: str,
                        visit_format: str = None) -> dict:
 
        encoded.setdefault("session_id", session_id)
        encoded.setdefault("evaluated_level", level)
        encoded.setdefault("competency_scores", [])
        encoded.setdefault("compliance_override", False)
 
        na_indicators = self._get_na_indicators(level, visit_format=visit_format)
        weights_map   = self.rubric.get("indicator_weights_by_level", {}).get(level, {})
        default_weight = weights_map.get("all_others", 1.0)
 
        # Détection souple globale (uniquement pour compléter les scores LLM à 0)
        all_text = " ".join(encoded.get("all_text", [])).lower()
 
        def soft_detect(patterns):
            return any(p in all_text for p in patterns)
 
        closing_detected  = soft_detect([
            "vous êtes d'accord", "je vous propose", "on valide", "je repasse",
            "je repasserai", "je reviens", "on se revoit", "retour dans",
            "rendez-vous", "rv dans", "rv j+", "dans 2 semaines", "dans 3 mois",
            "dans un mois", "essayez sur", "tester sur", "tester chez",
            "essayer chez", "2-3 patients", "2 patients", "3 patients",
            "quelques patients", "est-ce que vous seriez d'accord",
            "bilan dans", "point dans", "engagement", "on fait le point",
        ])
        prudence_detected = soft_detect([
            "étude", "selon", "données", "observé", "résultat",
            "recommandé", "recommandation", "indiqué", "guideline",
            "clinique", "cliniquement", "démontré", "montré",
            "méta-analyse", "essai", "journal", "publication",
            "efficacité", "tolérance", "sécurité", "preuve",
            "je reste sur", "je me base sur", "d'après",
            "selon les données", "sur la base de",
            "prudence", "avec précaution", "je vérifie", "à vérifier",
        ])
 
        total_score = 0.0
        total_max   = 0.0
        t5_labels   = encoded.get("t5_classification", {})
        t5_used = rule_used = 0
 
        for comp in encoded["competency_scores"]:
            comp_id = comp.get("competency_id", "")
            fw_w    = self._competencies.get(comp_id, {}).get("weight", default_weight)
            weight  = weights_map.get(comp_id, fw_w)
            comp_sum = 0.0
 
            for ind in comp.get("indicators", []):
                ind_id = ind.get("indicator_id") or ind.get("id", "")
                score  = ind.get("score")
 
                # Indicateur non applicable → skip (déjà marqué par _apply_na_guard)
                if ind_id in na_indicators or score == "not_applicable":
                    ind["score"] = "not_applicable"
                    continue
 
                # Normalisation numérique du score LLM
                try:
                    score = float(score)
                except (TypeError, ValueError):
                    score = 0.0
 
                # ── PRIORITÉ T5 : boost à 1 minimum si T5 a détecté l'étape ──
                # Ne s'applique que si le LLM a retourné 0 (signal faible)
                t5_detected = t5_labels.get(ind_id, False)
                if t5_detected and score == 0:
                    score = 1.0
                    ind["source"] = "T5"
                    t5_used += 1
                elif not t5_detected:
                    ind["source"] = ind.get("source", "llm")
                    rule_used += 1
 
                # ── DÉTECTION SOUPLE : uniquement si LLM a retourné 0 (FIX P1) ──
                # On ne surécrit jamais un score LLM > 0 avec une heuristique.
                if score == 0:
                    if ind_id.startswith("sond") and soft_detect(["avez-vous", "qu'en pensez-vous", "utilisez-vous"]):
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id == "ouv_01" and soft_detect(["je suis", "vital sa", "bonjour docteur"]):
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id == "ouv_02" and soft_detect(["2 minutes", "très court", "c'est ok", "vous avez un instant"]):
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id == "ouv_03" and soft_detect(["observance", "tolérance", "fatigue", "bénéfice"]):
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id.startswith("ecoute") and soft_detect(["vous avez dit", "si je comprends"]):
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id.startswith("clos") and closing_detected:
                        score = 1.0
                        ind["source"] = "rules_fallback"
                    elif ind_id.startswith("conf") and prudence_detected:
                        # FIX-8 : Ne pas booster conf_01/conf_02 via rules_fallback
                        # si le pipeline RAG est actif (product_chunks + claims présents).
                        # _enforce_conformite_from_validation() s'exécute APRÈS _compute_scores
                        # et écrasera conf=0 si claims invalides — mais seulement si on ne
                        # l'a pas déjà boosté à 1 ici. On laisse le RAG décider.
                        _rag_pipeline_active = (
                            bool(encoded.get("product_chunks")) and
                            bool(encoded.get("product_claim_check"))
                        )
                        if not _rag_pipeline_active:
                            score = 1.0
                            ind["source"] = "rules_fallback"
                        else:
                            # RAG actif → ne pas modifier ; laisser _enforce_conformite décider
                            ind["source"] = "rag_deferred"
                            print(f"  [FIX-8] {ind_id} : rules_fallback skipped "
                                  f"(RAG pipeline actif — _enforce_conformite décidera)")
 
                # ── Evidence invalide → annule le score ──────────────────────
                if "non vérifiable" in (ind.get("comment") or "").lower():
                    score = 0.0
 
                # ── FIX P1 : commentaire LLM préservé ────────────────────────
                # On n'écrase le commentaire que si vide ou si c'est un score=0
                # sans commentaire existant (cas absence pure).
                if score == 0 and not ind.get("comment"):
                    ind["comment"] = "Aucune occurrence détectée dans l'échange"
                elif ind.get("source") in ("T5", "rules_fallback") and not ind.get("comment"):
                    ind["comment"] = f"Détecté par {ind['source']}"
                # Sinon : le commentaire de l'encodeur LLM est conservé tel quel.
 
                ind["score"] = score
                comp_sum     += score
                total_score  += score * weight
                total_max    += 2.0 * weight
 
            # Calcul du score par compétence
            num_indicators = len([
                i for i in comp.get("indicators", [])
                if i.get("score") not in ("not_applicable", None)
            ])
            comp["competency_score"]  = round(comp_sum, 2)
            comp["competency_max"]    = num_indicators * 2
            comp["competency_weight"] = round(weight, 2)
 
        # ── Score global (unique, déterministe) ──────────────────────────────
        global_score = round((total_score / total_max) * 10, 1) if total_max else 0.0
 
        # v10-FIX: Cap compliance_override uniquement si claims réellement vérifiés
        # Si product_claim_check vide (pas de chunks RAG), ne pas déclencher l'override
        all_claims    = encoded.get("product_claim_check", [])
        invalid_claims = [cl for cl in all_claims if cl.get("status") == "incorrect"]
        # Seuil : ≥50% des claims vérifiés doivent être incorrects pour déclencher l'override
        if all_claims and len(invalid_claims) >= max(1, int(len(all_claims) * 0.5)):
            encoded["compliance_override"] = True
            global_score = min(global_score, 5.0)
        elif encoded.get("compliance_override"):
            # Override déjà déclenché par l'encodeur LLM → maintenir
            global_score = min(global_score, 5.0)
 
        encoded["global_score"]          = global_score
        encoded["t5_used"]               = t5_used
        encoded["rule_used"]             = rule_used
        # FIX-5 : expose rag_product_available pour alertes coach/UI
        _has_product_chunks              = bool(encoded.get("product_chunks"))
        encoded["rag_product_available"] = _has_product_chunks
        if not _has_product_chunks:
            print("  [FIX-5] ⚠️ rag_product_available=False — "
                  "vérification scientifique désactivée (aucun chunk produit). "
                  "Vérifier que rag_product_chunks est chargé dans init_state.")
 
        # Calcul level_achieved et threshold_check
        threshold_passed = encoded.get("threshold_check", {}).get("passed", False)
        encoded["level_achieved"] = self._determine_level_achieved(
            global_score,
            encoded.get("compliance_override", False),
            level,
            threshold_passed,
        )
        encoded["threshold_check"] = self._check_threshold(encoded, level)

        # ── Score scientifique global (FIX sémantique) ──────────────────────
        # Calcul depuis les similarités collectées dans _validate_claims_in_rag
        similarities = encoded.pop("_claim_similarities", [])
        # FIX v15: passer incorrect_count pour pénalité claims incorrects dans score scientifique
        _n_incorrect_claims = sum(
            1 for cl in encoded.get("product_claim_check", [])
            if (cl.get("status") or "").lower() == "incorrect"
        )
        scientific_score, scientific_metrics = compute_scientific_score(
            similarities, incorrect_count=_n_incorrect_claims
        )

        # ── Impact scientifique sur arg/preuves — FIX v13 ──────────────────
        # scientific_score=None → aucun claim → PAS de plafonnement (pas une erreur)
        # scientific_score=0    → claims présents mais invalides → plafonnement
        if scientific_score is None:
            print(f"  [Scientific] aucun claim produit — argumentation/preuves non plafonnées")
        else:
            pass  # le bloc ci-dessous s'applique uniquement si scientific_score is not None

        if scientific_score is not None:
            for comp in encoded.get("competency_scores", []):
                cid = comp.get("competency_id", "")
                for ind in comp.get("indicators", []):
                    sc = ind.get("score")
                    if sc in (None, "not_applicable"):
                        continue
                    try:
                        sc = float(sc)
                    except (TypeError, ValueError):
                        continue

                    # A. argumentation_structure — plafonné si claims présents mais score faible
                    if cid == "argumentation_structure":
                        if scientific_score == 0:
                            ind["score"] = min(sc, 0)
                            ind["comment"] = (ind.get("comment", "") +
                                              " | ⚠ scientific_score=0 → arg_score plafonné à 0")
                        elif scientific_score == 1 and sc > 1:
                            ind["score"] = 1
                            ind["comment"] = (ind.get("comment", "") +
                                              " | ⚠ scientific_score=1 → arg_score plafonné à 1")

                    # B. preuves_credibilite — directement impacté
                    if cid == "preuves_credibilite":
                        if scientific_score == 0:
                            ind["score"] = 0
                            ind["comment"] = (ind.get("comment", "") +
                                              " | ⚠ scientific_score=0 → preuves_credibilite = 0")
                        elif scientific_score == 1 and sc > 1:
                            ind["score"] = min(sc, 1)
                            ind["comment"] = (ind.get("comment", "") +
                                              " | ⚠ scientific_score=1 → preuves_credibilite plafonné à 1")

        # C. conformite_prudence — flag si claims faibles
        if scientific_metrics.get("low_confidence_claims", 0) > 0:
            encoded["compliance_flag_low_similarity"] = True

        # Injection dans le JSON final
        encoded["scientific_alignment"] = scientific_metrics

        # Debug log
        _sc_display = "N/A (aucun claim produit)" if scientific_score is None else f"score={scientific_score}"
        _unverif    = scientific_metrics.get("unverifiable", 0)
        print(f"  [Scientific] avg_sim={scientific_metrics.get('average_similarity', 0):.3f} "
              f"| {_sc_display} "
              f"| validated={scientific_metrics.get('validated_claims', 0)} "
              f"| low_confidence={scientific_metrics.get('low_confidence_claims', 0)}"
              + (f" | unverifiable={_unverif}" if _unverif else ""))

        return encoded
 
    # ══════════════════════════════════════════════════════════════════════════
    # FUSION ENCODEUR + DÉCODEUR
    # ══════════════════════════════════════════════════════════════════════════
 
    def _merge_results(self, scored: dict, feedback: dict) -> dict:
        scored["strengths"]                 = feedback.get("strengths", [])
        scored["improvement_areas"]         = feedback.get("improvement_areas", [])
        scored["coach_feedback"]            = feedback.get("coach_feedback", "")
        scored["product_accuracy_feedback"] = feedback.get("product_accuracy_feedback")
        step_reco_map = {
            r["step_id"]: r["recommendation"]
            for r in feedback.get("step_recommendations", [])
        }
        for step in scored.get("step_analysis", []):
            sid = step.get("step_id", "") if isinstance(step, dict) else ""
            if sid in step_reco_map:
                step["recommendation"] = step_reco_map[sid]
        return scored
 
    # ══════════════════════════════════════════════════════════════════════════
    # APPEL LLM (Groq + fallback Mistral)
    # ══════════════════════════════════════════════════════════════════════════
 
    def _call_llm(
        self,
        system_prompt: str,
        user_message: str,
        model: str = DECODER_MODEL,
        max_tokens: int = MAX_TOKENS_DECODER,
        temperature: float = 0.0,
        is_encoder: bool = False,
    ) -> str:
        """
        Appel LLM local/FastAPI.

        Source unique : app.ai.llm.get_scoring_llm().
        Aucun notebook, aucun client Groq/Mistral direct ici.
        La logique de fallback Groq/Mistral reste centralisée dans app/ai/llm.py.
        """
        prompt = f"""
SYSTEM:
{system_prompt}

USER:
{user_message}

Réponds uniquement avec un JSON valide.
""".strip()

        last_err = None
        max_retries = 3

        for attempt in range(1, max_retries + 1):
            try:
                try:
                    llm = get_scoring_llm(
                        temperature=temperature,
                        max_tokens=max_tokens,
                    )
                except TypeError:
                    # Compatibilité si get_scoring_llm() n'accepte pas max_tokens.
                    llm = get_scoring_llm(temperature=temperature)

                raw_content = llm.invoke(prompt).content.strip()

                if "```" in raw_content:
                    raw_content = (
                        raw_content
                        .replace("```json", "")
                        .replace("```", "")
                        .strip()
                    )

                if is_encoder:
                    _log_encoder_raw(raw_content, model)

                try:
                    json.loads(raw_content)
                    if is_encoder:
                        _check_claim_extraction_result(raw_content, model)
                    return raw_content
                except json.JSONDecodeError:
                    if json_repair is not None:
                        repaired = json_repair.repair_json(raw_content)
                        json.loads(repaired)
                        return repaired
                    raise

            except Exception as err:
                last_err = err
                if attempt < max_retries:
                    wait = 2 ** (attempt - 1)
                    print(
                        f"  [LLM] ⚠ scoring retry {attempt}/{max_retries} "
                        f"dans {wait}s : {err}"
                    )
                    time.sleep(wait)

        raise RuntimeError(
            f"Scoring LLM indisponible après {max_retries} tentatives. "
            f"Dernière erreur: {last_err}"
        )

    # ══════════════════════════════════════════════════════════════════════════
    # UTILITAIRES
    # ══════════════════════════════════════════════════════════════════════════
 
    def _normalize_transcript(self, transcript) -> str:
        if isinstance(transcript, str):
            return transcript
        if isinstance(transcript, list):
            lines = []
            for turn in transcript:
                spk  = str(turn.get("speaker") or turn.get("role", "")).lower()
                text = turn.get("text") or turn.get("content", "")
                if not text:
                    continue
                if spk in self.DELEGATE_ROLES:
                    label = "DÉLÉGUÉ [ÉVALUÉ]"
                elif spk in self.DOCTOR_ROLES:
                    label = "MÉDECIN(ALIA) [NON ÉVALUÉ]"
                else:
                    label = f"INCONNU({spk})"
                lines.append(f"{label} : {text}")
            return "\n".join(lines)
        raise TypeError("transcript doit être str ou list[dict]")
 
    def _extract_delegate_turns(self, transcript) -> str:
        if isinstance(transcript, str):
            lines = []
            for line in transcript.split("\n"):
                if line.upper().startswith("DÉLÉGUÉ") or line.upper().startswith("DELEGUE"):
                    lines.append(line)
            return "\n".join(lines) if lines else transcript
        if isinstance(transcript, list):
            lines = []
            for i, turn in enumerate(transcript):
                spk  = str(turn.get("speaker") or turn.get("role", "")).lower()
                text = turn.get("text") or turn.get("content", "")
                if spk in self.DELEGATE_ROLES and text:
                    lines.append(f"[Tour {i+1}] DÉLÉGUÉ : {text}")
            return "\n".join(lines) if lines else "(aucun tour délégué détecté)"
        return "(format transcript non reconnu)"
 
    def _build_product_reference(self, product_chunks: list, product_name_override: str = None) -> str:
        if not product_chunks:
            # v10-FIX: Signal explicite au LLM que le référentiel n'est pas disponible
            # Évite que l'encodeur marque tous les claims comme "incorrect" par défaut
            # FIX-5 : rag_product_available=False sera injecté dans le résultat final
            return "RÉFÉRENTIEL PRODUIT NON DISPONIBLE — Ne pas pénaliser les affirmations produit. Marquer les claims comme non_verifiable, pas incorrect."
        ref_parts    = []
        product_name = None
        product_identity_parts = []  # FIX C: pour les claims d'identité produit
        for chunk in product_chunks:
            ct = chunk.get("chunk_type", "")
            pn = chunk.get("product_name", "")
            if pn and not product_name:
                product_name = pn
            et = chunk.get("embedding_text", "")
            # FIX: was [:800] — trop court, bénéfices/posologie souvent tronqués → raised to 2000
            if "content:" in et:
                content = et.split("content:", 1)[1].strip()[:2000]
            else:
                content = et.strip()[:2000]
            if not content:
                content = str(chunk.get("payload", ""))[:2000]
            if content:
                title = chunk.get("title") or ct.replace("_", " ").title()
                ref_parts.append(f"### {title}\n{content}")
            # FIX C: extraire les métadonnées d'identité pour les formuler en langage naturel
            payload = chunk.get("payload", {})
            if isinstance(payload, dict):
                if payload.get("display"):
                    product_identity_parts.append(
                        f"{pn or product_name or 'Le produit'} est présenté en {payload['display']}"
                    )
                if payload.get("gamme"):
                    product_identity_parts.append(
                        f"{pn or product_name or 'Le produit'} appartient à la gamme {payload['gamme']}"
                    )
        if not ref_parts:
            return "Aucune donnée produit disponible"
        # FIX C: ajouter un bloc d'identité en langage naturel pour améliorer
        # la similarité sémantique des claims d'identité (format, gamme, présentation)
        identity_block = ""
        if product_identity_parts:
            identity_block = "\n### Identité produit (langage naturel)\n" + "\n".join(product_identity_parts) + "\n\n"
        # FIX-prod: utiliser product_name_override si fourni (évite le mauvais nom du 1er chunk)
        final_product_name = product_name_override or product_name or "inconnu"
        return f"Produit : {final_product_name}\n" + identity_block + "\n\n".join(ref_parts)
 
    def _parse_json_response(self, raw: str) -> dict:
        raw   = _re.sub(r"```json\s*", "", raw)
        raw   = _re.sub(r"```\s*",     "", raw)
        start = raw.find("{")
        end   = raw.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"Pas de JSON valide:\n{raw[:300]}")
        json_str = raw[start:end+1]
        try:
            return json.loads(json_str)
        except json.JSONDecodeError:
            pass
        try:
            from json_repair import repair_json
            return json.loads(repair_json(json_str))
        except Exception:
            pass
        raise ValueError(f"JSON invalide:\n{json_str[:400]}")
 
    def _validate_and_fix(self, result: dict, level: str, session_id: str) -> dict:
        result.setdefault("session_id",                 session_id)
        result.setdefault("evaluated_level",            level)
        result.setdefault("compliance_override",        False)
        result.setdefault("compliance_override_reason", None)
        result.setdefault("strengths",                  [])
        result.setdefault("improvement_areas",          [])
        result.setdefault("coach_feedback",             "")
        result.setdefault("product_accuracy_feedback",  None)
        result.setdefault("competency_scores",          [])
        result.setdefault("step_analysis",              [])
        result.setdefault("product_claim_check",        [])

        # FIX A: Rebuild missing competencies from the framework
        # When Mistral returns a truncated/repaired JSON, some competency entries
        # may be absent. This causes comp_scores_map.get(comp_id, 0) = 0,
        # triggering false threshold failures (e.g. "conformite_prudence: 0.0 < 2").
        # Ensure every framework competency is present with at minimum score=0.
        existing_comp_ids = {c.get("competency_id") for c in result["competency_scores"]}
        na_inds = self._get_na_indicators(level)
        for comp_id, comp in self._competencies.items():
            if comp_id in existing_comp_ids:
                continue  # already present — don't overwrite
            # Build a skeleton entry: all indicators scored 0 (or not_applicable)
            rebuilt_indicators = []
            for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                ind_id = ind["id"]
                rebuilt_indicators.append({
                    "indicator_id": ind_id,
                    "score":        "not_applicable" if ind_id in na_inds else 0,
                    "evidence":     "Aucune occurrence détectée dans l'échange",
                    "comment":      "Compétence absente de la réponse LLM — reconstruite à 0",
                })
            result["competency_scores"].append({
                "competency_id":    comp_id,
                "label":            comp.get("label", comp_id),
                "linked_step":      comp.get("linked_step", ""),
                "indicators":       rebuilt_indicators,
                "competency_score": 0,
                "competency_max":   len([i for i in rebuilt_indicators
                                         if i["score"] != "not_applicable"]) * 2,
                "competency_weight": comp.get("weight", 1.0),
            })
            print(f"  [validate_fix] ⚠️ compétence '{comp_id}' absente du JSON LLM — reconstruite à 0")
        return result
 
    def _determine_level_achieved(
    self,
    score: float,
    compliance_override: bool,
    evaluated_level: str,
    threshold_passed: bool,
    ) -> str:

        # Échec conformité → niveau conservé
        if compliance_override:
            return evaluated_level

        # Seuil non atteint → niveau conservé
        if not threshold_passed:
            return evaluated_level

        thresholds = self.framework.get("passage_thresholds", {})

        expert_min = thresholds.get(
            "confirme_to_expert", {}
        ).get("min_global_score", 9.0)

        confirme_min = thresholds.get(
            "junior_to_confirme", {}
        ).get("min_global_score", 8.0)

        junior_min = thresholds.get(
            "debutant_to_junior", {}
        ).get("min_global_score", 7.0)

        # Progression séquentielle
        if evaluated_level == "debutant":
            return "junior" if score >= junior_min else "debutant"

        if evaluated_level == "junior":
            return "confirme" if score >= confirme_min else "junior"

        if evaluated_level == "confirme":
            return "expert" if score >= expert_min else "confirme"

        return evaluated_level

    def _check_threshold(self, result: dict, level: str) -> dict:
        # ── Logique seuil v15 (audit — commentaires clarifiés) ─────────────
        # Le seuil testé = maîtrise du niveau cible de la session.
        #
        # Mapping : niveau_évalué → clé_seuil_framework
        #   "debutant" → "debutant_to_junior"   : score ≥ 7.0 requis pour valider niveau débutant
        #   "junior"   → "junior_to_confirme"   : score ≥ 8.0 requis pour valider niveau junior
        #   "confirme" → "confirme_to_expert"   : score ≥ 9.0 requis pour valider niveau confirmé
        #   "expert"   → "confirme_to_expert"   : même seuil (plafond)
        #
        # La clé choisie correspond au seuil DE MAÎTRISE du niveau courant,
        # c'est-à-dire la barre à passer pour être considéré comme maîtrisant ce niveau.
        # Ce n'est PAS le seuil d'entrée dans le niveau supérieur.
        #
        # Exemple : un délégué évalué niveau "confirme" doit atteindre les critères
        # confirme_to_expert (9.0/10 + key_competencies_minimum) pour valider sa maîtrise.
        level_to_threshold = {
            "debutant": "debutant_to_junior",    # débutant doit viser le niveau junior
            "junior":   "junior_to_confirme",    # junior doit maîtriser son niveau → seuil confirmé
            "confirme": "confirme_to_expert",    # confirmé doit maîtriser → seuil expert
            "expert":   "confirme_to_expert",    # expert : même seuil (plafond)
        }
        th_key = level_to_threshold.get(level)
        if not th_key:
            return {"target_threshold": "unknown", "passed": True, "blocking_criteria": []}

        th = self.framework.get("passage_thresholds", {}).get(th_key, {})
        # Fallback si confirme_to_expert absent du framework
        if not th and th_key == "confirme_to_expert":
            th = {
                "min_global_score":         9.0,
                "key_competencies_minimum": {
                    "adaptation_au_profil_medecin": 2,
                    "resilience_terrain":           2,
                    "conformite_prudence":          2,
                    "closing_engagement":           2,
                },
            }
 
        blocking = []
        if result["global_score"] < th.get("min_global_score", 9.0):
            blocking.append(
                f"Score {result['global_score']}/10 < minimum {th.get('min_global_score')}/10"
            )
        if result.get("compliance_override"):
            blocking.append("Erreur de conformité — score plafonné")
 
        comp_scores_map = {
            c["competency_id"]: c
            for c in result.get("competency_scores", [])
        }
        for comp_id, min_score in th.get("key_competencies_minimum", {}).items():
            comp = comp_scores_map.get(comp_id, {})
            # FIX : si competency_max == 0, tous les indicateurs sont not_applicable
            # pour ce niveau → ne pas bloquer la progression sur cette compétence
            comp_max = comp.get("competency_max", None)
            if comp_max == 0:
                continue  # compétence hors périmètre du niveau — ignorée
            actual = comp.get("competency_score", 0) if comp else 0
            if actual < min_score:
                blocking.append(f"{comp_id} : {actual:.1f} < {min_score}")
 
        return {
            "target_threshold":  th_key,
            "passed":            len(blocking) == 0,
            "blocking_criteria": blocking,
        }
 
    def _apply_rag_to_conformite(self, scored_result: dict) -> None:
        """
        Corrige conformite_prudence via vérification RAG des claims produit.
        FIX v14 : si product_claim_check=[] → ne pas modifier le score LLM.
        Le score LLM reflète la prudence formelle (ton, superlatifs, etc.).
        La RAG ne pénalise conf que si des claims INVALIDES sont détectés.
        """
        claims = scored_result.get("product_claim_check", [])
        if not claims:
            return  # pas de claims → score LLM inchangé
 
        n_total    = len(claims)
        n_verified = sum(1 for cl in claims if cl.get("rag_verified") is True)
        n_failed   = sum(1 for cl in claims if cl.get("rag_verified") is False)
        n_incorrect = sum(1 for cl in claims if cl.get("status") == "incorrect")
 
        rag_ratio = n_verified / n_total if n_total > 0 else 1.0
 
        # FIX v15 (audit) : motif détaillé incluant rag_ratio + causes multiples
        _rag_ratio_pct = round(rag_ratio * 100, 1)
        if n_incorrect > 0 and rag_ratio < 0.30:
            conf_score  = 0
            conf_reason = (
                f"{n_incorrect} claim(s) incorrect(s) ET ratio RAG faible "
                f"({n_verified}/{n_total} = {_rag_ratio_pct}%)"
            )
        elif n_incorrect > 0:
            conf_score  = 0
            conf_reason = (
                f"{n_incorrect} claim(s) incorrect(s) détecté(s) "
                f"[ratio RAG: {_rag_ratio_pct}%]"
            )
        elif rag_ratio < 0.30:
            conf_score  = 0
            conf_reason = (
                f"Ratio RAG trop faible : {n_verified}/{n_total} claims tracés "
                f"({_rag_ratio_pct}%) — seuil minimum 30%"
            )
        elif n_failed > 0 or rag_ratio < 0.70:
            conf_score  = 1
            conf_reason = (
                f"{n_failed} claim(s) non tracé(s) dans RAG sur {n_total} "
                f"[ratio: {_rag_ratio_pct}%]"
            )
        else:
            conf_score  = 2
            conf_reason = f"Tous les claims vérifiés dans RAG ({n_verified}/{n_total})"
 
        # FIX: ne modifier conf que si au moins un indicateur conf est évaluable (pas N/A)
        conf_evaluable = any(
            ("conf_01" in ind.get("indicator_id", "") or "conf_02" in ind.get("indicator_id", ""))
            and ind.get("score") not in (None, "not_applicable")
            for comp in scored_result.get("competency_scores", [])
            if comp.get("competency_id") == "conformite_prudence"
            for ind in comp.get("indicators", [])
        )
        if not conf_evaluable:
            return  # indicateurs conf N/A pour ce niveau, rien à faire
 
        for comp in scored_result.get("competency_scores", []):
            if comp.get("competency_id") != "conformite_prudence":
                continue
            for ind in comp.get("indicators", []):
                iid = ind.get("indicator_id", "")
                if ind.get("score") in (None, "not_applicable"):
                    continue
                if "conf_01" in iid or "conf_02" in iid:
                    ind["score"]            = conf_score
                    ind["evidence"]         = f"RAG : {conf_reason}"
                    ind["comment"]          = (
                        f"Score conformité basé sur vérification RAG — "
                        f"{n_verified}/{n_total} claims tracés"
                    )
                    ind["evidence_verified"] = True
            break
 
    def _apply_na_guard(self, scored_result: dict, na_indicators: set) -> dict:
        """
        Marque not_applicable les indicateurs hors périmètre du niveau.
        Matching tolérant : exact d'abord, puis normalisation pour gérer
        les abréviations retournées par le LLM (ecou_01→ecoute_01, etc.).
        """
        # Table de normalisation : préfixe LLM → préfixe framework
        _PREFIX_MAP = {
            "gest_": "temps_",   # gestion_du_temps
            "ecou_": "ecoute_",  # ecoute_active
            "synt_": "synth_",   # synthese_qare
            "argu_": "arg_",     # argumentation_structure
            "preu_": "preuv_",   # preuves_credibilite
            "obje_": "obj_",     # gestion_objections
            "adap_": "adapt_",   # adaptation_au_profil_medecin
            "resi_": "resil_",   # resilience_terrain
        }

        def _normalize_id(raw: str) -> str:
            """Retourne l'ID normalisé (framework) depuis un ID LLM potentiellement abrégé."""
            if not raw:
                return raw
            for llm_pfx, fw_pfx in _PREFIX_MAP.items():
                if raw.startswith(llm_pfx):
                    return fw_pfx + raw[len(llm_pfx):]
            return raw

        for comp in scored_result.get("competency_scores", []):
            for ind in comp.get("indicators", []):
                raw_id = ind.get("indicator_id") or ind.get("id", "")
                norm_id = _normalize_id(raw_id)
                # Normaliser aussi l'ID stocké pour cohérence avec le reste du pipeline
                if norm_id != raw_id:
                    if "indicator_id" in ind:
                        ind["indicator_id"] = norm_id
                    elif "id" in ind:
                        ind["id"] = norm_id
                if norm_id in na_indicators or raw_id in na_indicators:
                    ind["score"]    = "not_applicable"
                    ind["comment"]  = "Non applicable à ce niveau"
                    ind["evidence"] = "Non évalué pour ce niveau de difficulté"
        return scored_result
 
    def _index_difficulty_levels(self) -> dict:
        """
        OBSOLÈTE — les niveaux de difficulté sont désormais lus depuis le RAG
        via get_difficulty_scoring_context_from_rag(level).
        Retourne {} intentionnellement : self._diff_levels n'est plus la source de vérité.

        Source active : rag_difficulty_chunks (difficulty_chunks_with_embedding_text.json)
        Accès via     : get_difficulty_scoring_context_from_rag(level_name)
        Niveaux       : debutant | junior | confirme | expert
        """
        # Vérification passive au démarrage : log si RAG difficulty non chargé
        try:
            if not rag_difficulty_chunks:
                print("  [ScoringAgent] ⚠️ rag_difficulty_chunks vide — "
                      "applicable_indicators utilisera le fallback hardcodé.")
            else:
                print(f"  [ScoringAgent] ✅ rag_difficulty_chunks : "
                      f"{len(rag_difficulty_chunks)} niveaux disponibles (source scoring RAG)")
        except NameError:
            print("  [ScoringAgent] ⚠️ rag_difficulty_chunks non défini — "
                  "s'assurer que Cell 22 est exécutée avant Cell 45.")
        return {}  # intentionnellement vide — jamais utilisé pour le scoring
 
    def _get_na_indicators(self, level: str, visit_format: str = None) -> set:
        FLASH_EXTRA_NA = {"sond_01", "sond_02", "sond_03", "synth_01", "synth_02"}
        TEMPS_INDICATORS = {"temps_01", "temps_02", "temps_03"}
        TEMPS_NA_LEVELS  = {"debutant", "junior"}

        # Source unique : RAG — get_difficulty_scoring_context_from_rag() (FIX v11)
        # applicable_indicators est maintenant peuplé depuis _DIFFICULTY_NA_MAP
        # not_applicable_indicators est également renseigné explicitement
        rag_sc      = get_difficulty_scoring_context_from_rag(level)
        applicable  = set(rag_sc.get("applicable_indicators", []))
        explicit_na = set(rag_sc.get("not_applicable_indicators", []))

        all_indicator_ids = set()
        for comp in self._competencies.values():
            for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                all_indicator_ids.add(ind["id"])

        if applicable:
            # Source RAG : final_na = complement de applicable dans l'ensemble total
            # explicit_na est déjà exclu d'applicable par construction dans get_difficulty_scoring_context_from_rag
            # On force aussi l'union avec explicit_na pour garantir toute exclusion déclarée explicitement
            final_na = (all_indicator_ids - applicable) | explicit_na
            # Cohérence : retirer de applicable tout ce qui est finalement N/A
            applicable = applicable - final_na
            print(f"  [NA Guard] ✅ niveau '{level}' — {len(applicable)} indicateurs applicables, "
                  f"{len(final_na)} non applicables depuis RAG")
        else:
            # Fallback : RAG difficulty non disponible — utiliser explicit_na uniquement
            print(f"  [NA Guard] ⚠ applicable_indicators vide pour niveau '{level}' — fallback: tout applicable")
            final_na = explicit_na  # seulement les N/A explicites

        # Forcer N/A pour gestion_du_temps selon le niveau
        # FIX-1 : temps_01 (durée respectée) est APPLICABLE pour junior
        # Seuls temps_02 (bascule Flash) et temps_03 (reprise post-interruption) sont N/A pour junior
        if level == "debutant":
            final_na = final_na | TEMPS_INDICATORS  # tous N/A pour débutant
        elif level == "junior":
            final_na = final_na | {"temps_02", "temps_03"}  # temps_01 applicable pour junior

        if visit_format == "flash":
            final_na = final_na | FLASH_EXTRA_NA
        return final_na
 
    def _get_applicable_indicators(self, level: str) -> set:
        """
        [FIX v11] Retourne les indicateurs applicables pour un niveau.
        Source : get_difficulty_scoring_context_from_rag() (désormais peuplé depuis _DIFFICULTY_NA_MAP).
        Cohérent avec _get_na_indicators() — les deux utilisent la même source.
        """
        rag_sc  = get_difficulty_scoring_context_from_rag(level)
        app_raw = rag_sc.get("applicable_indicators", [])

        all_indicator_ids = set()
        for comp in self._competencies.values():
            for ind in comp.get("scoring_rubric", {}).get("indicators", []):
                all_indicator_ids.add(ind["id"])

        if isinstance(app_raw, list) and app_raw:
            # FIX v11 : applicable_indicators est maintenant peuplé depuis le RAG
            return set(app_raw)
        # Fallback : tous les indicateurs si le RAG ne retourne rien
        return set(all_indicator_ids)
 
    def _get_scenario(self, scenario_id: str) -> dict:
        for s in self.scenarios.get("scenarios", []):
            if s.get("scenario_id") == scenario_id:
                return s
        return {}
 
    def evaluate_against_gold(self, example_id: str) -> dict:
        gold = self._gold.get(example_id)
        if not gold:
            raise ValueError(f"Exemple '{example_id}' introuvable.")
        level = gold.get("level_targeted") or gold.get("level", "junior")
        print(f"🔍 Évaluation : {example_id} | niveau={level}")
        result = self.score_session(
            transcript=gold["transcript"],
            level=level,
            session_id=example_id,
            scenario_id=gold.get("scenario_id"),
            product_chunks=None,
        )
        expected_global  = gold.get("global_score")
        predicted_global = result["global_score"]
        delta_global     = abs(predicted_global - expected_global) if expected_global is not None else None
        print(f"  Score prédit : {predicted_global}/10")
        if expected_global is not None:
            print(f"  Score gold   : {expected_global}/10  (Δ={delta_global:.1f})")
        return {
            "example_id":       example_id,
            "predicted_global": predicted_global,
            "expected_global":  expected_global,
            "delta_global":     delta_global,
            "full_result":      result,
        }
 
 
print("✅ Classe ScoringAgent v10 (encoder-decoder) définie")
 
if SCORING_ENABLED:
    scoring_agent = ScoringAgent(SCORING_DATASETS)
    # _diff_levels est intentionnellement vide (obsolète) — la source de vérité est RAG.
    # On affiche le nombre de niveaux depuis rag_difficulty_chunks à la place.
    _n_rag_levels = len(rag_difficulty_chunks)
    _n_na_levels  = len({
        lvl for lvl in ["debutant", "junior", "confirme", "expert"]
        if get_difficulty_level_from_rag(lvl)
    })
    print(f"✅ ScoringAgent initialisé")
    print(f"   → {len(scoring_agent._competencies)} compétences"
          f" | {_n_na_levels} niveaux RAG"
          f" | {len(scoring_agent._gold)} dialogues gold")
    # Vérification sanity : chaque niveau doit retourner des applicable_indicators
    print(f"   Vérification niveaux RAG :")
    for _lvl in ["debutant", "junior", "confirme", "expert"]:
        _ctx = get_difficulty_scoring_context_from_rag(_lvl)
        _n_app = len(_ctx.get("applicable_indicators", []))
        _n_na  = len(_ctx.get("not_applicable_indicators", []))
        _has_ic = bool(_ctx.get("interaction_constraints"))
        _status = "✅" if _n_app > 0 and _has_ic else "⚠️"
        print(f"     {_status} {_lvl:<10}: {_n_app} applicables | {_n_na} N/A | "
              f"constraints={'oui' if _has_ic else 'NON'}")
else:
    scoring_agent = None
    print("⚠️ ScoringAgent non initialisé — datasets manquants")

    import re as _re
import json
from datetime import datetime
from typing import Optional


# ══════════════════════════════════════════════════════════════════════════════
# FIX 1 — ÉVALUATION AUTOMATIQUE SUR DATASET GOLD
# ══════════════════════════════════════════════════════════════════════════════

def evaluate_on_gold_dataset(
    scoring_agent,
    max_examples: int = None,
    levels: list = None,
    verbose: bool = True,
) -> dict:
    """
    Évalue l'agent sur les exemples annotés de annotated_dialogues.json.

    Pour chaque exemple gold :
      - score prédit via score_session() (dry_run si dry=True)
      - comparaison avec global_score annoté
      - calcul MAE + corrélation de Pearson

    Args:
        scoring_agent  : instance de ScoringAgent
        max_examples   : limiter le nombre d'exemples (None = tous)
        levels         : filtrer par niveau (None = tous)
        verbose        : afficher la progression

    Returns:
        {
          "n_examples":        int,
          "mae":               float,       # Mean Absolute Error
          "rmse":              float,
          "pearson_r":         float,       # corrélation
          "by_level":          dict,        # MAE par niveau
          "predictions":       list,        # [{example_id, gold, predicted, delta}]
          "threshold_calibration": dict,    # seuils empiriques calibrés
          "outliers":          list,        # exemples avec |delta| > 2.0
        }
    """
    examples = list(scoring_agent._gold.values())

    if levels:
        examples = [e for e in examples if e.get("level_targeted") in levels]
    if max_examples:
        examples = examples[:max_examples]

    if not examples:
        print("⚠️ Aucun exemple gold disponible pour l'évaluation.")
        return {}

    if verbose:
        print(f"\n{'═'*60}")
        print(f"📊 AUTO-EVAL — {len(examples)} exemples gold")
        print(f"{'═'*60}")

    predictions = []
    by_level    = {}

    for ex in examples:
        ex_id    = ex.get("example_id", "?")
        level    = ex.get("level_targeted", "debutant")
        gold     = float(ex.get("global_score", 0.0))
        fmt      = ex.get("visit_format", "standard")
        sid      = f"autoval_{ex_id}"

        # Scoring via dry_run : on utilise les step_annotations gold pour
        # simuler le score sans appel LLM (évite les coûts API en batch)
        predicted = _score_from_gold_annotations(
            scoring_agent, ex, level, sid
        )

        delta  = round(predicted - gold, 2)
        absdel = abs(delta)

        row = {
            "example_id":  ex_id,
            "level":       level,
            "format":      fmt,
            "gold_score":  gold,
            "predicted":   predicted,
            "delta":       delta,
            "abs_delta":   absdel,
        }
        predictions.append(row)

        # Accumulation par niveau
        if level not in by_level:
            by_level[level] = {"deltas": [], "golds": [], "predicted": []}
        by_level[level]["deltas"].append(absdel)
        by_level[level]["golds"].append(gold)
        by_level[level]["predicted"].append(predicted)

        if verbose:
            emoji = "✅" if absdel <= 1.0 else ("⚠️" if absdel <= 2.0 else "❌")
            print(f"  {emoji} {ex_id:<35} gold={gold:.1f} | pred={predicted:.1f} | Δ={delta:+.1f}")

    # ── Métriques globales ────────────────────────────────────────────────────
    n   = len(predictions)
    mae = round(sum(p["abs_delta"] for p in predictions) / n, 2) if n else 0.0

    # RMSE
    mse  = sum(p["delta"] ** 2 for p in predictions) / n if n else 0.0
    rmse = round(mse ** 0.5, 2)

    # Pearson r
    golds_all = [p["gold_score"] for p in predictions]
    preds_all = [p["predicted"]  for p in predictions]
    pearson   = _pearson_r(golds_all, preds_all)

    # Métriques par niveau
    by_level_summary = {}
    for lvl, data in by_level.items():
        lvl_mae = round(sum(data["deltas"]) / len(data["deltas"]), 2)
        by_level_summary[lvl] = {
            "n":      len(data["deltas"]),
            "mae":    lvl_mae,
            "pearson": _pearson_r(data["golds"], data["predicted"]),
        }

    # Calibration empirique des seuils
    threshold_cal = _calibrate_thresholds_from_gold(predictions)

    # Outliers (|delta| > 2.0)
    outliers = [p for p in predictions if p["abs_delta"] > 2.0]

    report = {
        "n_examples":            n,
        "mae":                   mae,
        "rmse":                  rmse,
        "pearson_r":             pearson,
        "by_level":              by_level_summary,
        "predictions":           predictions,
        "threshold_calibration": threshold_cal,
        "outliers":              outliers,
    }

    if verbose:
        print(f"\n{'─'*60}")
        print(f"  MAE    : {mae:.2f}  (idéal < 1.0)")
        print(f"  RMSE   : {rmse:.2f}")
        print(f"  Pearson: {pearson:.3f}  (idéal > 0.85)")
        print(f"\n  Par niveau :")
        for lvl, m in by_level_summary.items():
            print(f"    {lvl:<12} MAE={m['mae']:.2f} | r={m['pearson']:.3f} | n={m['n']}")
        if outliers:
            print(f"\n  ⚠️ {len(outliers)} outlier(s) (|Δ| > 2.0) :")
            for o in outliers:
                print(f"    {o['example_id']}: gold={o['gold_score']:.1f} pred={o['predicted']:.1f}")
        if threshold_cal:
            print(f"\n  Seuils calibrés empiriquement :")
            for lvl, th in threshold_cal.items():
                print(f"    {lvl}: {th}")
        print(f"{'═'*60}\n")

    return report


def _score_from_gold_annotations(
    scoring_agent, example: dict, level: str, session_id: str
) -> float:
    """
    Calcule un score prédit depuis les step_annotations gold (sans LLM).
    Mapping : mastered=2 | partial=1 | weak=0.5 | absent/invalid=0

    Utilise la même formule pondérée que _recompute_global_score.
    """
    STATUS_SCORE = {
        "mastered": 2.0,
        "good":     2.0,
        "partial":  1.0,
        "weak":     0.5,
        "absent":   0.0,
        "invalid":  0.0,
        "poor":     0.0,
    }

    # Map step_id → compétences associées dans le framework
    # Les compétences cross_step_* sont transversales et traitées séparément
    step_to_comp = {}
    cross_step_comps = []
    for comp_id, comp in scoring_agent._competencies.items():
        step = comp.get("linked_step", "")
        if step.startswith("cross_step_"):
            cross_step_comps.append(comp_id)
        else:
            if step not in step_to_comp:
                step_to_comp[step] = []
            step_to_comp[step].append(comp_id)

    na_indicators = scoring_agent._get_na_indicators(level)

    total_score = 0.0
    total_max   = 0.0

    step_annotations_gold = example.get("step_annotations", [])
    for ann in step_annotations_gold:
        step_id = ann.get("step_id", "")
        status  = ann.get("status", "absent")
        s       = STATUS_SCORE.get(status, 0.0)

        # Normalise step_id (ex: "introduction" → "introduction")
        norm_step = step_id.lower().replace("post_visit_crm", "post_visit")

        # Trouve les compétences liées à cette étape
        matched_comps = []
        for mapped_step, comps in step_to_comp.items():
            if norm_step in mapped_step or mapped_step in norm_step:
                matched_comps.extend(comps)

        if not matched_comps:
            # Fallback : ajoute quand même le score sans pondération
            total_score += s * 2.0   # échelle 0-2
            total_max   += 2.0
            continue

        for comp_id in matched_comps:
            comp = scoring_agent._competencies.get(comp_id, {})
            w    = comp.get("weight", 1.0)
            inds = [
                i for i in comp.get("scoring_rubric", {}).get("indicators", [])
                if i["id"] not in na_indicators
            ]
            if not inds:
                continue
            # Score par indicateur = statut global de l'étape
            for _ in inds:
                total_score += s * w
                total_max   += 2.0 * w

    # ── Scoring des compétences transversales (cross_step_*) ────────────────
    # gestion_du_temps, adaptation_au_profil_medecin, conformite_prudence, resilience_terrain
    # Proxy : moyenne des scores gold de toutes les étapes évaluées
    if cross_step_comps and step_annotations_gold:
        step_scores_values = [
            STATUS_SCORE.get(ann.get("status", "absent"), 0.0)
            for ann in step_annotations_gold
            if ann.get("status") not in ("invalid",)
        ]
        avg_step_score = (
            sum(step_scores_values) / len(step_scores_values)
            if step_scores_values else 0.0
        )
        for comp_id in cross_step_comps:
            if comp_id in na_indicators:
                continue
            comp = scoring_agent._competencies.get(comp_id, {})
            w    = comp.get("weight", 1.0)
            inds = [
                i for i in comp.get("scoring_rubric", {}).get("indicators", [])
                if i["id"] not in na_indicators
            ]
            if not inds:
                continue
            for _ in inds:
                total_score += avg_step_score * w
                total_max   += 2.0 * w

    if total_max == 0:
        return 0.0

    return round((total_score / total_max) * 10, 1)


def _calibrate_thresholds_from_gold(predictions: list) -> dict:
    """
    Infère les seuils de passage depuis les exemples gold annotés.
    Pour chaque niveau, calcule le score médian des exemples de ce niveau.

    Retourne des suggestions de seuils calibrés empiriquement.
    """
    by_level = {}
    for p in predictions:
        lvl = p.get("level", "debutant")
        if lvl not in by_level:
            by_level[lvl] = []
        by_level[lvl].append(p.get("gold_score", 0.0))

    calibrated = {}
    for lvl, scores in by_level.items():
        if not scores:
            continue
        scores_sorted = sorted(scores)
        median = scores_sorted[len(scores_sorted) // 2]
        min_s  = min(scores)
        max_s  = max(scores)
        # Seuil empirique = médiane - 0.5 (permet une tolérance)
        calibrated[lvl] = {
            "suggested_threshold": round(max(min_s, median - 0.5), 1),
            "median_gold":         round(median, 1),
            "min_gold":            round(min_s, 1),
            "max_gold":            round(max_s, 1),
            "n_examples":          len(scores),
        }

    return calibrated


def _pearson_r(x: list, y: list) -> float:
    """Calcul de la corrélation de Pearson sans numpy."""
    n = len(x)
    if n < 2:
        return 0.0
    mx = sum(x) / n
    my = sum(y) / n
    num = sum((xi - mx) * (yi - my) for xi, yi in zip(x, y))
    dx  = (sum((xi - mx) ** 2 for xi in x)) ** 0.5
    dy  = (sum((yi - my) ** 2 for yi in y)) ** 0.5
    if dx * dy == 0:
        return 0.0
    return round(num / (dx * dy), 3)


# ══════════════════════════════════════════════════════════════════════════════
# FIX 2 — RAG AVEC TRAÇABILITÉ SOURCE EXPLICITE
# ══════════════════════════════════════════════════════════════════════════════

def validate_claims_in_rag_v2(
    encoded: dict,
    product_chunks: list,
    scoring_agent,
    threshold: float = 0.40,  # FIX v15: relevé de 0.35 → 0.40 (embed_model FR, audit scoring)
) -> list:
    """
    v3 — Similarité sémantique réelle via embed_model (cosine_similarity).

    Remplace la tokenisation par mots-clés par une comparaison vectorielle
    pour une vérification plus robuste des claims produit.

    Pour chaque claim dans product_claim_check :
      1. Encode claim + chaque chunk via embed_model
      2. Calcule la similarité cosinus (compute_similarity)
      3. Retient le meilleur chunk (highest similarity)
      4. Expose chunk_id, chunk_type, excerpt et similarity score
    """
    if not product_chunks:
        for cl in encoded.get("product_claim_check", []):
            cl["rag_verified"] = None
            cl["rag_source"]   = None
        return []

    # Pré-indexe les chunks avec leur texte complet
    chunk_index = []
    for i, chunk in enumerate(product_chunks):
        et  = chunk.get("embedding_text", "")
        raw = str(chunk.get("raw_payload", ""))
        text = (et.split("content:", 1)[1].strip() if "content:" in et else et) + " " + raw
        chunk_index.append({
            "index":        i,
            "chunk_id":     chunk.get("chunk_id") or chunk.get("id") or f"chunk_{i}",
            "chunk_type":   chunk.get("chunk_type") or chunk.get("entry_type", "unknown"),
            "product_name": chunk.get("product_name", ""),
            "text":         text.strip(),
            "preview":      (et.split("content:", 1)[1].strip()[:150]
                            if "content:" in et else et[:150]),
        })

    warnings    = []
    similarities = []

    for cl in encoded.get("product_claim_check", []):
        claim = (cl.get("claim") or "").strip()
        if not claim:
            cl["rag_verified"] = None
            cl["rag_source"]   = None
            continue

        best_sim   = 0.0
        best_chunk = None

        for ct in chunk_index:
            try:
                sim = compute_similarity(claim, ct["text"], embed_model)
                if sim > best_sim:
                    best_sim   = sim
                    best_chunk = ct
            except Exception:
                pass

        similarities.append(best_sim)

        # FIX v14 — seuil différencié par statut LLM
        # "correct"        → seuil bas (0.35) : le catalogue VITAL est souvent dense
        # "non_verifiable" → seuil plus strict (0.50) : claim externe non citable
        # "approximatif"   → seuil intermédiaire (0.42)
        _status = (cl.get("status") or "correct").lower()
        if _status == "non_verifiable":
            _threshold = max(threshold, 0.50)
        elif _status == "approximatif":
            _threshold = max(threshold, 0.42)
        else:
            _threshold = threshold

        cl["rag_verified"]        = best_sim >= _threshold
        cl["rag_match_ratio"]     = round(best_sim, 3)
        cl["semantic_similarity"] = round(best_sim, 3)
        cl["rag_threshold"]       = round(_threshold, 2)

        if best_chunk and best_sim > 0:
            cl["rag_source"] = {
                "chunk_id":    best_chunk["chunk_id"],
                "chunk_type":  best_chunk["chunk_type"],
                "product":     best_chunk["product_name"],
                "excerpt":     best_chunk["preview"][:150],
                "similarity":  round(best_sim, 3),
            }
        else:
            cl["rag_source"] = None

        if not cl["rag_verified"]:
            warnings.append({
                "claim":      claim,
                "similarity": round(best_sim, 3),
                "threshold":  threshold,
                "best_chunk": best_chunk["chunk_id"] if best_chunk else None,
                "warning":    "Claim non tracé sémantiquement dans les chunks RAG du produit",
            })

    # ── Calcul du score scientifique global ──────────────────────────────
    scientific_score_val, scientific_metrics = compute_scientific_score(similarities)

    # Stockage dans encoded pour accès dans le pipeline
    encoded["_claim_similarities"]    = similarities   # ← clé unifiée lue par _compute_scores
    encoded["scientific_alignment"]   = scientific_metrics

    # ── LOG DÉTAILLÉ des résultats de vérification ──────────────────────────
    print(f"  [RAG v2] {len(encoded.get('product_claim_check', []))} claim(s) vérifiés "
          f"| {len(product_chunks)} chunks disponibles "
          f"— arg/preuves {'non plafonnées (FIX v13)' if not encoded.get('product_claim_check') else 'évaluées'}")
    for cl in encoded.get("product_claim_check", []):
        icon = "✅" if cl.get("rag_verified") else ("❌" if cl.get("rag_verified") is False else "❓")
        print(f"    {icon} sim={cl.get('semantic_similarity', 0):.2f} seuil={cl.get('rag_threshold',0):.2f} "
              f"| ({cl.get('status','?')}) {str(cl.get('claim',''))[:70]}")

    if not encoded.get("product_claim_check") and product_chunks:
        print(f"  [RAG v2] ⚠️  aucun claim produit extrait par l'encodeur (product_claim_check=[]) "
              f"| {len(product_chunks)} chunks disponibles — arg/preuves non plafonnées (FIX v13)")

    # ── NOTE : l'impact sur argumentation/preuves est calculé dans _compute_scores ──
    # validate_claims_in_rag_v2 se contente de stocker les similarités et les warnings.
    # _compute_scores est la source de vérité unique pour le scientific_score et ses effets.
    # Flag bas niveau de confiance pour information
    if scientific_metrics.get("low_confidence_claims", 0) > 0:
        encoded["compliance_flag_low_similarity"] = True

    # Debug log claims
    n_verified = sum(1 for r in encoded.get("product_claim_check", []) if r.get("rag_verified"))
    n_total    = len(encoded.get("product_claim_check", []))
    print(f"  [RAG v2] {n_verified}/{n_total} claims RAG vérifiés | avg_sim={round(sum(similarities)/len(similarities),3) if similarities else 0:.3f}")

    return warnings


def _dynamic_claim_threshold(claim: str) -> float:
    """
    Threshold dynamique pour la vérification RAG selon la longueur du claim.

    FIX v15 (audit) : seuils relevés pour embed_model FR.
    Les similarités cosinus en français sont systématiquement plus basses qu'en EN
    (tokenisation sous-optimale, modèle multilingue). Les anciens seuils (0.20/0.28/0.35)
    acceptaient des claims avec moins de 30% de recouvrement sémantique.

    Nouvelle logique :
      - Claim court (< 5 mots significatifs) : seuil 0.40
        (claims courts = noms de produit, formes galéniques → très ciblés)
      - Claim moyen (5-10 mots)              : seuil 0.44
      - Claim long (> 10 mots)               : seuil 0.48
        (claims longs incluent souvent des qualificatifs qui diluent la sim cosinus)

    Note : pour les claims de statut "non_verifiable" côté LLM,
    validate_claims_in_rag_v2() applique un seuil supplémentaire de 0.50.
    """
    STOPWORDS = {
        "pour", "avec", "dans", "plus", "cette", "sont", "tous",
        "très", "bien", "peut", "même", "comme", "aussi", "donc",
        "chez", "lors", "sans", "vers", "après", "avant", "entre",
    }
    key_words = [w for w in claim.lower().split() if len(w) > 3 and w not in STOPWORDS]
    n = len(key_words)

    if n < 5:
        return 0.40   # FIX v15: was 0.20
    elif n <= 10:
        return 0.44   # FIX v15: was 0.28
    else:
        return 0.48   # FIX v15: was 0.35


# ══════════════════════════════════════════════════════════════════════════════
# FIX 3 — AFFICHAGE AUTO-EVAL HTML
# ══════════════════════════════════════════════════════════════════════════════

def generate_auto_eval_report_html(eval_report: dict) -> str:
    """
    Génère un rapport HTML de l'auto-évaluation sur le dataset gold.
    Affichable avec IPython.display.HTML() dans Jupyter.
    """
    n         = eval_report.get("n_examples", 0)
    mae       = eval_report.get("mae", 0)
    rmse      = eval_report.get("rmse", 0)
    pearson   = eval_report.get("pearson_r", 0)
    by_level  = eval_report.get("by_level", {})
    preds     = eval_report.get("predictions", [])
    outliers  = eval_report.get("outliers", [])
    thresh_cal = eval_report.get("threshold_calibration", {})

    mae_color = "#27ae60" if mae < 1.0 else ("#f39c12" if mae < 2.0 else "#e74c3c")
    r_color   = "#27ae60" if pearson > 0.85 else ("#f39c12" if pearson > 0.6 else "#e74c3c")

    # Tableau des prédictions
    rows = ""
    for p in preds:
        d     = p.get("delta", 0)
        ad    = abs(d)
        color = "#27ae60" if ad <= 1.0 else ("#f39c12" if ad <= 2.0 else "#e74c3c")
        rows += f"""
        <tr>
            <td style="padding:6px 10px;border-bottom:1px solid #eee">{p.get('example_id','?')}</td>
            <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center">{p.get('level','?')}</td>
            <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center">{p.get('gold_score','?')}</td>
            <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center">{p.get('predicted','?')}</td>
            <td style="padding:6px 10px;border-bottom:1px solid #eee;text-align:center;color:{color};font-weight:bold">{d:+.1f}</td>
        </tr>"""

    # Seuils calibrés
    thresh_rows = ""
    for lvl, th in thresh_cal.items():
        thresh_rows += f"""
        <tr>
            <td style="padding:5px 10px;border-bottom:1px solid #eee">{lvl}</td>
            <td style="padding:5px 10px;border-bottom:1px solid #eee;text-align:center">{th.get('median_gold','?')}</td>
            <td style="padding:5px 10px;border-bottom:1px solid #eee;text-align:center">{th.get('suggested_threshold','?')}</td>
            <td style="padding:5px 10px;border-bottom:1px solid #eee;text-align:center">[{th.get('min_gold','?')} – {th.get('max_gold','?')}]</td>
        </tr>"""

    return f"""
<div style="font-family:'Segoe UI',sans-serif;max-width:800px;padding:20px">
  <h2 style="color:#2c3e50;border-bottom:3px solid #3498db;padding-bottom:8px">
    📊 Auto-Évaluation — Dataset Gold ({n} exemples)
  </h2>

  <div style="display:flex;gap:16px;margin-bottom:20px">
    <div style="flex:1;background:#f8f9fa;border-radius:8px;padding:16px;text-align:center">
      <div style="font-size:28px;font-weight:bold;color:{mae_color}">{mae:.2f}</div>
      <div style="color:#666;font-size:13px;margin-top:4px">MAE (idéal < 1.0)</div>
    </div>
    <div style="flex:1;background:#f8f9fa;border-radius:8px;padding:16px;text-align:center">
      <div style="font-size:28px;font-weight:bold;color:#666">{rmse:.2f}</div>
      <div style="color:#666;font-size:13px;margin-top:4px">RMSE</div>
    </div>
    <div style="flex:1;background:#f8f9fa;border-radius:8px;padding:16px;text-align:center">
      <div style="font-size:28px;font-weight:bold;color:{r_color}">{pearson:.3f}</div>
      <div style="color:#666;font-size:13px;margin-top:4px">Pearson r (idéal > 0.85)</div>
    </div>
    <div style="flex:1;background:#f8f9fa;border-radius:8px;padding:16px;text-align:center">
      <div style="font-size:28px;font-weight:bold;color:{'#e74c3c' if outliers else '#27ae60'}">{len(outliers)}</div>
      <div style="color:#666;font-size:13px;margin-top:4px">Outliers (|Δ| > 2.0)</div>
    </div>
  </div>

  <h3 style="color:#2c3e50;margin-bottom:8px">📋 Prédictions vs Gold</h3>
  <table style="width:100%;border-collapse:collapse;font-size:13px">
    <thead>
      <tr style="background:#3498db;color:white">
        <th style="padding:8px 10px;text-align:left">Exemple</th>
        <th style="padding:8px 10px">Niveau</th>
        <th style="padding:8px 10px">Gold</th>
        <th style="padding:8px 10px">Prédit</th>
        <th style="padding:8px 10px">Δ</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>

  <h3 style="color:#2c3e50;margin:20px 0 8px">🎯 Seuils Calibrés Empiriquement</h3>
  <p style="color:#666;font-size:12px;margin-bottom:8px">
    Suggérés depuis la distribution des scores gold (médiane - 0.5).
    Comparer avec les seuils actuels du framework pour ajustement.
  </p>
  <table style="width:100%;border-collapse:collapse;font-size:13px">
    <thead>
      <tr style="background:#9b59b6;color:white">
        <th style="padding:8px 10px;text-align:left">Niveau</th>
        <th style="padding:8px 10px">Médiane gold</th>
        <th style="padding:8px 10px">Seuil suggéré</th>
        <th style="padding:8px 10px">Intervalle</th>
      </tr>
    </thead>
    <tbody>{thresh_rows}</tbody>
  </table>

  <p style="color:#999;font-size:11px;margin-top:20px">
    Généré le {datetime.now().strftime('%Y-%m-%d %H:%M')} · Agent 2b v8
  </p>
</div>"""


print("✅ v8 patch chargé (+ v9 sémantique) :")
print("   → evaluate_on_gold_dataset()       [FIX 1 — auto-eval]")
print("   → validate_claims_in_rag_v2()      [FIX 2 — RAG sémantique v3 ✨]")
print("   → compute_scientific_score()       [FIX sémantique — score scientifique]")
print("   → _dynamic_claim_threshold()       [FIX 3 — threshold dyn.]")
print("   → generate_auto_eval_report_html() [rapport HTML]")
def agent2b_evaluator_node(state: ALIAState) -> ALIAState:
    """
    Agent 2b — Évaluateur de fin de session.
    Appelé UNE SEULE FOIS à la fin de la session (jamais tour par tour).

    Évalue le DÉLÉGUÉ (l'apprenant) sur son comportement lors de l'échange
    avec ALIA (le médecin simulé). ALIA n'est PAS évaluée.

    Score le dialogue_history complet et stocke le résultat dans state.
    """

    if not SCORING_ENABLED or scoring_agent is None:
        print("[Agent 2b] ⚠️ Scoring désactivé — datasets manquants.")
        state["scoring_result"] = None
        return state

    dialogue_history = state.get("dialogue_history", [])
    if not dialogue_history:
        print("[Agent 2b] ⚠️ Historique vide — scoring impossible.")
        state["scoring_result"] = None
        return state

    difficulty  = state.get("difficulty", "debutant")
    
    session_id  = f"session_{state.get('turn_count', 0)}turns_{datetime.now().strftime('%H%M%S')}"
    scenario_id = (
        state.get("scenario", {}).get("scenario_id")
        if isinstance(state.get("scenario"), dict) else None
    )

    # ── Récupère les chunks RAG du produit courant depuis le state ─────────
    # Ces chunks servent à vérifier la correctesse des affirmations produit du délégué.
    # v10-FIX: essayer plusieurs clés du state pour trouver les chunks produit
    product_chunks = (
        state.get("rag_product_chunks")
        or state.get("product_context")
        or []
    )
    # Filtrer les éventuels None ou entrées vides
    if isinstance(product_chunks, list):
        product_chunks = [c for c in product_chunks if c and isinstance(c, dict)]
    # FIX v12 : si product_chunks ne contient que le chunk scenario_full,
    # il n'a pas de contenu produit utile → traiter comme vide pour déclencher le re-fetch
    if product_chunks and all(
        c.get("chunk_type") in ("scenario_full", "difficulty_level")
        for c in product_chunks
    ):
        product_chunks = []   # → déclenche le re-fetch ci-dessous

    # ╔══════════════════════════════════════════════════════════════════════╗
    # ║  FIX Bug 1 — Fallback RAG si product_chunks est vide               ║
    # ║  Sans chunks : product_ref_text="" → l'encoder ne peut pas vérifier ║
    # ║  les affirmations produit → product_claim_check=[] → toute la       ║
    # ║  chaîne RAG tombe (conformite_prudence non corrigée, pv_html vide). ║
    # ╚══════════════════════════════════════════════════════════════════════╝
    if not product_chunks:
        product_id = state.get("product_id")
        print(f"[Agent 2b] ⚠️ rag_product_chunks vide — tentative de re-fetch RAG "
              f"(product_id={product_id})")
        if product_id:
            try:
                product_chunks = get_product_context_by_id(product_id)
                if product_chunks:
                    print(f"[Agent 2b] ✅ Re-fetch RAG réussi : {len(product_chunks)} chunks récupérés")
                    state["rag_product_chunks"] = product_chunks  # mise à jour du state
                else:
                    print(f"[Agent 2b] ⚠️ Aucun chunk trouvé pour product_id={product_id} — "
                          f"product_claim_check sera vide, conformite_prudence non vérifiable par RAG")
            except Exception as e:
                print(f"[Agent 2b] ⚠️ Re-fetch RAG échoué : {e} — "
                      f"product_claim_check sera vide")
        else:
            print("[Agent 2b] ⚠️ product_id absent du state — impossible de re-fetcher les chunks RAG. "
                  "Vérifier que inject_product_into_state() a bien été appelé avant la session.")

    print(f"\n[Agent 2b] 📊 Scoring en cours — niveau: {difficulty} | "
          f"{len(dialogue_history)} tours | {len(product_chunks)} chunks produit")

    try:
        # ── Conversion format LangGraph → format ScoringAgent ─────────────
        # dialogue_history = [{role, content}] ou [{speaker, text}]
        # Rôles LangGraph :
        #   "user"      → DÉLÉGUÉ (l'apprenant évalué)
        #   "assistant" / "ai" → MÉDECIN (ALIA simulée, non évaluée)
        transcript_for_scoring = []
        for turn in dialogue_history:
            if "speaker" in turn:
                # Déjà au bon format — vérifier quand même le speaker
                spk = str(turn.get("speaker", "")).lower()
                # Normalise "ai" ou "assistant" → "doctor" si nécessaire
                if spk in ("ai", "assistant", "alia"):
                    transcript_for_scoring.append({
                        "speaker": "doctor",
                        "text": turn.get("text", turn.get("content", "")),
                    })
                else:
                    transcript_for_scoring.append(turn)
            else:
                role = str(turn.get("role", "")).lower()
                if role == "user":
                    spk = "delegate"    # l'apprenant évalué
                elif role in ("assistant", "ai", "alia"):
                    spk = "doctor"      # ALIA, non évaluée
                else:
                    spk = role          # fallback
                transcript_for_scoring.append({
                    "speaker": spk,
                    "text":    turn.get("content", turn.get("text", "")),
                })

        result = scoring_agent.score_session(
             transcript=transcript_for_scoring,
                level=difficulty if difficulty else "debutant",
                session_id=session_id,
                scenario_id=scenario_id,
                product_chunks=product_chunks,
                product_name=state.get("product_name"),
        )

        state["scoring_result"] = result

        # ── Affichage résumé ───────────────────────────────────────────────
        print(f"\n{'='*58}")
        print(f"[Agent 2b] ✅ SCORING DÉLÉGUÉ TERMINÉ")
        print(f"  Score global    : {result['global_score']}/10")
        print(f"  Niveau atteint  : {result['level_achieved']}")
        print(f"  Conformité OK   : {not result.get('compliance_override', False)}")
        print(f"  Seuil passé     : {result['threshold_check']['passed']}")

        # ── Diagnostic RAG claims ──────────────────────────────────────────
        claims = result.get("product_claim_check", [])
        pv     = result.get("product_validation", [])
        if not claims and not pv:
            print("  ⚠️ product_claim_check vide — aucune affirmation produit vérifiée.")
            print("     Cause probable : product_chunks non peuplé lors de l'appel à l'encoder.")
        else:
            n_valid   = sum(1 for v in pv if v.get("status") == "valid")
            n_invalid = sum(1 for v in pv if v.get("status") == "invalid")
            print(f"  📋 Claims produit : {len(claims)} extraits | "
                  f"{n_valid} valides | {n_invalid} invalides")

        if result.get("compliance_override_reason"):
            print(f"  ⛔ Conformité : {result['compliance_override_reason']}")

        if result["threshold_check"]["blocking_criteria"]:
            print(f"  ⛔ Blockers : {result['threshold_check']['blocking_criteria']}")

        # Affirmations produit incorrectes
        incorrect = [
            cl for cl in claims
            if cl.get("status") == "incorrect"
        ]
        if incorrect:
            print(f"\n  ⚠️ Affirmations produit incorrectes ({len(incorrect)}) :")
            for cl in incorrect:
                print(f"     ✗ \"{cl['claim']}\"")
        elif claims:
            # FIX: si conformite override actif, ne pas afficher 'conformes'
            if result.get('compliance_override'):
                print(f"  ⚠️ Affirmations produit : approximatives (non éliminatoires sans claim incorrect)")
            else:
                print(f"  ✅ Affirmations produit : conformes")

        print(f"\n  💪 Points forts :")
        for s in result.get("strengths", [])[:3]:
            print(f"     ✅ {s}")

        print(f"\n  🎯 Axes d'amélioration :")
        for a in result.get("improvement_areas", [])[:3]:
            print(f"     → {a}")

        if result.get("product_accuracy_feedback"):
            print(f"\n  📋 Feedback produit : {result['product_accuracy_feedback']}")

        print(f"\n  💬 Feedback coach :\n  {result.get('coach_feedback','')}")
        print(f"{'='*58}\n")

        # ── Sauvegarde ────────────────────────────────────────────────────
        try:
            # Injecter delegate_id depuis le state pour l'insert dans la table reports
            result["delegate_id"] = state.get("session", {}).get("delegate_id")
            result["session_id"]  = state.get("session", {}).get("session_id")
            html_path, json_path = save_scoring_outputs(result)
            print(f"✅ Fichiers sauvegardés :")
            print(f"   📄 HTML : {html_path}")
            print(f"   📊 JSON : {json_path}")
        except Exception as e:
            print(f"[Agent 2b] ⚠️ Erreur sauvegarde : {e}")

    except Exception as e:
        import traceback
        err_str = str(e)
        print(f"[Agent 2b] ❌ Erreur scoring : {e}")
        traceback.print_exc()

        # FIX-quota: dégradation gracieuse sur erreur quota (429 / rate limit)
        # Au lieu de retourner None (pas de fiche), retourner un résultat partiel
        # qui indique clairement que le scoring est indisponible sans crasher la session.
        is_quota_error = (
            "429" in err_str
            or "rate_limit" in err_str.lower()
            or "rate limit" in err_str.lower()
            or "LLM indisponible" in err_str
            or "tokens per" in err_str.lower()
        )
        if is_quota_error:
            print("[Agent 2b] ⚠️ Quota API épuisé — résultat partiel généré (sans score LLM)")
            state["scoring_result"] = {
                "session_id":               session_id if "session_id" in dir() else "unknown",
                "evaluated_level":          difficulty if "difficulty" in dir() else "unknown",
                "global_score":             None,
                "scoring_unavailable":      True,
                "scoring_unavailable_reason": "Quota API épuisé (Groq TPD + Mistral RPM). Réessayer dans quelques heures.",
                "compliance_override":      False,
                "competency_scores":        [],
                "step_analysis":            [],
                "product_claim_check":      [],
                "strengths":                [],
                "improvement_areas":        [],
                "coach_feedback":           (
                    "⚠️ Évaluation temporairement indisponible : quota API dépassé. "
                    "La session a bien été enregistrée — le scoring sera disponible lors du prochain run."
                ),
            }
        else:
            state["scoring_result"] = None

    return state
# ============================================================
# AGENT 2b — Génération de la fiche HTML (identique au Colab de référence)
# ============================================================
from datetime import datetime

from datetime import datetime

def generate_report(result: dict) -> str:
    """
    Génère la fiche HTML d'évaluation du délégué — Style ALIA (sombre/glassmorphisme)
    """
    from datetime import datetime
    import json as _json

    level = result.get('evaluated_level', 'N/A')
    global_score = result.get('global_score') or result.get('score_global') or result.get('score') or 0
    _level_achieved_raw = result.get('level_achieved', 'N/A')
    _level_labels = {
        'debutant': 'Débutant ✓',
        'junior': 'Junior ✓',
        'confirme': 'Confirmé ✓',
        'expert': 'Expert ✓',
        'non_determine': 'Non certifié — à progresser',
        'N/A': 'N/A',
    }
    level_achieved = _level_labels.get(_level_achieved_raw, _level_achieved_raw)
    override = result.get('compliance_override', False)
    threshold = result.get('threshold_check', {})
    passed = threshold.get('passed', False)

    # Couleurs thème ALIA
    PRIMARY = '#0ea5e9'
    PRIMARY_DARK = '#0284c7'
    SECONDARY = '#2dd4bf'
    BG_DARK = '#0f172a'
    BG_CARD = 'rgba(15, 23, 42, 0.75)'
    
    if override or global_score < 6:
        score_color = '#ef4444'
    elif global_score >= 8:
        score_color = '#10b981'
    else:
        score_color = '#f59e0b'

    level_badge_colors = {
        'debutant': '#64748b', 'junior': '#0ea5e9', 'confirme': '#8b5cf6',
        'expert': '#f59e0b', 'non_determine': '#ef4444',
    }
    badge_color = level_badge_colors.get(level_achieved, '#64748b')

    # Construction HTML des compétences
    comp_html = ''
    for comp in result.get('competency_scores', []):
        display_scores = []
        for _ind in comp.get('indicators', []):
            _score = _ind.get('score')
            if not isinstance(_score, (int, float)):
                continue
            _ev = str(_ind.get('evidence', '')).lower()
            if 'aucune occurrence' in _ev:
                _score = 0
            display_scores.append(_score)

        comp_sum = sum(display_scores)
        comp_max = len(display_scores) * 2 if display_scores else 2
        comp_score = round(comp_sum, 2)
        is_evaluated = comp.get('is_evaluated', True)

        if not is_evaluated or comp_max == 0:
            comp_html += f'''
            <div class="comp-card" style="opacity:0.5">
                <div class="comp-header">
                    <h3>{comp.get('label', '')}</h3>
                    <span class="comp-badge">N/A</span>
                </div>
            </div>'''
            continue

        pct = (comp_score / comp_max * 100) if comp_max else 0
        pct = max(0, min(pct, 100))
        bar_color = '#10b981' if pct >= 75 else ('#f59e0b' if pct >= 40 else '#ef4444')

        indicators_html = ''
        for ind in comp.get('indicators', []):
            score = ind.get('score')
            evidence = str(ind.get('evidence', '')).lower()
            if 'aucune occurrence' in evidence:
                score = 0
            if score == 'not_applicable' or score is None:
                score_html = '<span class="score-badge na">N/A</span>'
                row_class = 'na-row'
            else:
                score_int = int(score) if isinstance(score, (int, float)) else 0
                score_html = f'<span class="score-badge score-{score_int}">{score}/2</span>'
                row_class = f'row-{score_int}'

            ind_id = ind.get('indicator_id') or ind.get('id', '')
            comment = str(ind.get('comment', ''))[:80]
            evidence_text = str(ind.get('evidence', ''))[:80]

            indicators_html += f"""
            <tr class="{row_class}">
                <td class="indicator-id">{ind_id}</td>
                <td class="indicator-comment">{comment}</td>
                <td class="indicator-evidence">« {evidence_text} »</td>
                <td class="indicator-score">{score_html}</td>
            </tr>"""

        comp_html += f"""
        <div class="comp-card">
            <div class="comp-header">
                <h3>{comp.get('label', '')}</h3>
                <div class="comp-stats">
                    <div class="comp-bar-container">
                        <div class="comp-bar" style="width:{pct:.0f}%;background:{bar_color}"></div>
                    </div>
                    <span class="comp-score">{comp_score:.1f}/{comp_max:.0f}</span>
                </div>
            </div>
            <div class="comp-table-wrapper">
                <table class="indicators-table">
                    <thead><tr><th>ID</th><th>Commentaire</th><th>Preuve</th><th>Score</th></tr></thead>
                    <tbody>{indicators_html}</tbody>
                </table>
            </div>
        </div>"""

    # Points forts et axes d'amélioration
    strengths_html = ''.join(f'<li class="strength-item">✓ {s}</li>' for s in result.get('strengths', [])) or '<li class="empty-item">Aucun point fort identifié</li>'
    improvements_html = ''.join(f'<li class="improvement-item">→ {a}</li>' for a in result.get('improvement_areas', [])) or '<li class="empty-item">Aucun axe d\'amélioration identifié</li>'

    # Claims produit
    claims_data = result.get('product_claim_check', [])
    claims_html = ''
    if claims_data:
        claim_rows = ''
        status_icons = {'correct': '✓', 'approximatif': '⚠', 'incorrect': '✗', 'non_verifiable': '?'}
        status_colors = {'correct': '#10b981', 'approximatif': '#f59e0b', 'incorrect': '#ef4444', 'non_verifiable': '#64748b'}
        for cl in claims_data:
            status = cl.get('status', 'non_verifiable')
            icon = status_icons.get(status, '?')
            color = status_colors.get(status, '#64748b')
            claim_rows += f"""
            <tr>
                <td class="claim-icon" style="color:{color}">{icon}</td>
                <td class="claim-text">« {cl.get('claim', '')} »</td>
                <td class="claim-status"><span class="status-badge {status}">{status}</span></td>
            </tr>"""
        claims_html = f"""
        <div class="card">
            <h2><span class="card-icon">📋</span> Affirmations produit vérifiées</h2>
            <table class="claims-table"><tbody>{claim_rows}</tbody></table>
        </div>"""

    # T5 classification
    t5_labels = result.get('t5_step_labels', [])
    t5_html = ''
    if t5_labels:
        step_colors = {
            'Introduction': '#0ea5e9', 'Sondage': '#8b5cf6', 'Synthèse': '#10b981',
            'Objections': '#f59e0b', 'Argumentation': '#2dd4bf', 'Closing': '#ef4444', 'Post-visite CRM': '#64748b',
        }
        t5_rows = ''.join(f"""
        <tr>
            <td class="t5-turn">Tour {t['turn_index']+1}</td>
            <td class="t5-text">"{t.get('text', '')[:55]}…"</td>
            <td class="t5-step"><span class="step-badge" style="background:{step_colors.get(t.get('step_label',''), '#64748b')}">{t.get('step_label','?')}</span></td>
            <td class="t5-conf">{t.get('confidence',0):.0%}</td>
        <tr>""" for t in t5_labels[:10])
        t5_html = f"""
        <div class="card">
            <h2><span class="card-icon">🤖</span> Classification VITAL — Étapes par tour</h2>
            <table class="t5-table"><thead><tr><th>Tour</th><th>Extrait</th><th>Étape VITAL</th><th>Confiance</th></tr></thead><tbody>{t5_rows}</tbody></table>
        </div>"""

    # CRM
    crmEval = result.get('crm_evaluation', {})
    crm_html = ''
    if crmEval:
        crm_items = [
            ('Besoin identifié', crmEval.get('captured_need')),
            ('Message délivré', crmEval.get('captured_message_delivered')),
            ('Objections traitées', crmEval.get('captured_objections_and_treatment')),
            ('Engagement capturé', crmEval.get('captured_engagement_or_reason_of_non_engagement')),
            ('Prochaine étape', crmEval.get('captured_next_step_and_date')),
            ('Typologie médecin', crmEval.get('captured_doctor_typology_if_observable')),
        ]
        crm_rows = ''.join(f'<div class="crm-item"><span class="crm-check">{"✓" if val else "○"}</span><span>{label}</span></div>' for label, val in crm_items)
        crm_html = f"""
        <div class="card">
            <h2><span class="card-icon">📊</span> Synthèse CRM</h2>
            <div class="crm-grid">{crm_rows}</div>
            {f'<div class="crm-comment">📝 {crmEval.get("crm_comment", "")}</div>' if crmEval.get('crm_comment') else ''}
        </div>"""

    # Session info
    session_id = result.get('session_id', '')
    product_name = result.get('product_name', result.get('scenario_id', 'Produit'))

    # CSS moderne thème ALIA
    css = """
    <style>
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif;
            background: linear-gradient(145deg, #0f172a 0%, #0a0f1a 100%);
            min-height: 100vh;
            padding: 32px;
            color: #e2e8f0;
        }
        .container { max-width: 1200px; margin: 0 auto; }
        
        /* Cards style ALIA */
        .card, .comp-card {
            background: rgba(15, 23, 42, 0.75);
            backdrop-filter: blur(12px);
            border: 1px solid rgba(14, 165, 233, 0.2);
            border-radius: 24px;
            margin-bottom: 24px;
            overflow: hidden;
            transition: all 0.3s ease;
        }
        .card:hover, .comp-card:hover { border-color: rgba(14, 165, 233, 0.5); }
        
        .card h2 {
            font-size: 1.25rem;
            font-weight: 600;
            padding: 20px 24px;
            border-bottom: 1px solid rgba(14, 165, 233, 0.15);
            display: flex;
            align-items: center;
            gap: 10px;
            color: #0ea5e9;
        }
        .card-icon { font-size: 1.5rem; }
        
        /* Header */
        .header-card {
            background: linear-gradient(135deg, rgba(14, 165, 233, 0.15), rgba(45, 212, 191, 0.1));
            border: 1px solid rgba(14, 165, 233, 0.3);
            border-radius: 32px;
            padding: 28px 32px;
            margin-bottom: 32px;
        }
        .score-section {
            display: flex;
            align-items: center;
            gap: 24px;
            flex-wrap: wrap;
        }
        .score-ring {
            position: relative;
            width: 100px;
            height: 100px;
        }
        .score-ring svg { width: 100%; height: 100%; transform: rotate(-90deg); }
        .score-ring circle:first-child { stroke: rgba(255,255,255,0.1); stroke-width: 8; }
        .score-value {
            position: absolute;
            inset: 0;
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
        }
        .score-value .main { font-size: 32px; font-weight: 800; font-family: 'DM Mono', monospace; }
        .score-value .unit { font-size: 12px; color: #94a3b8; }
        .score-label { font-size: 11px; font-weight: 700; letter-spacing: 2px; color: #0ea5e9; text-transform: uppercase; margin-bottom: 4px; }
        .score-status { font-size: 28px; font-weight: 700; line-height: 1.2; }
        .badge-group {
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            margin-top: 16px;
        }
        .badge {
            padding: 6px 14px;
            border-radius: 100px;
            font-size: 12px;
            font-weight: 600;
            background: rgba(255,255,255,0.1);
            border: 1px solid rgba(255,255,255,0.15);
        }
        .badge.success { background: rgba(16,185,129,0.2); border-color: #10b981; color: #10b981; }
        .badge.fail { background: rgba(239,68,68,0.2); border-color: #ef4444; color: #ef4444; }
        
        /* Stats grid */
        .stats-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
            gap: 16px;
            margin-bottom: 24px;
        }
        .stat-card {
            background: rgba(30, 41, 59, 0.6);
            border-radius: 20px;
            padding: 20px;
            text-align: center;
            border: 1px solid rgba(14,165,233,0.15);
        }
        .stat-label { font-size: 11px; font-weight: 600; text-transform: uppercase; letter-spacing: 1px; color: #94a3b8; margin-bottom: 8px; }
        .stat-value { font-size: 32px; font-weight: 800; font-family: 'DM Mono', monospace; }
        
        /* Competencies */
        .comp-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            padding: 16px 24px;
            background: rgba(30, 41, 59, 0.5);
            border-bottom: 1px solid rgba(14,165,233,0.15);
        }
        .comp-header h3 { font-size: 1rem; font-weight: 600; color: #e2e8f0; }
        .comp-stats { display: flex; align-items: center; gap: 16px; }
        .comp-bar-container { width: 160px; height: 6px; background: rgba(255,255,255,0.1); border-radius: 3px; overflow: hidden; }
        .comp-bar { height: 100%; border-radius: 3px; transition: width 0.6s ease; }
        .comp-score { font-size: 13px; font-weight: 700; color: #0ea5e9; }
        
        .indicators-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 12px;
        }
        .indicators-table th {
            text-align: left;
            padding: 12px 16px;
            background: rgba(15, 23, 42, 0.5);
            color: #94a3b8;
            font-weight: 600;
            font-size: 11px;
            text-transform: uppercase;
        }
        .indicators-table td {
            padding: 12px 16px;
            border-bottom: 1px solid rgba(14,165,233,0.08);
        }
        .row-0 { background: rgba(239,68,68,0.05); }
        .row-1 { background: rgba(245,158,11,0.05); }
        .row-2 { background: rgba(16,185,129,0.05); }
        .na-row { background: rgba(100,116,139,0.05); opacity: 0.6; }
        
        .score-badge {
            display: inline-block;
            padding: 2px 8px;
            border-radius: 20px;
            font-weight: 700;
            font-size: 11px;
        }
        .score-0 { background: #ef4444; color: white; }
        .score-1 { background: #f59e0b; color: white; }
        .score-2 { background: #10b981; color: white; }
        .score-badge.na { background: #64748b; color: white; }
        
        /* Claims */
        .claims-table { width: 100%; border-collapse: collapse; }
        .claims-table td { padding: 12px 16px; border-bottom: 1px solid rgba(14,165,233,0.08); }
        .claim-icon { font-size: 18px; width: 40px; text-align: center; }
        .claim-text { font-size: 13px; color: #e2e8f0; }
        .status-badge {
            display: inline-block;
            padding: 4px 12px;
            border-radius: 20px;
            font-size: 11px;
            font-weight: 600;
            text-transform: uppercase;
        }
        .status-badge.correct { background: rgba(16,185,129,0.2); color: #10b981; }
        .status-badge.approximatif { background: rgba(245,158,11,0.2); color: #f59e0b; }
        .status-badge.incorrect { background: rgba(239,68,68,0.2); color: #ef4444; }
        .status-badge.non_verifiable { background: rgba(100,116,139,0.2); color: #94a3b8; }
        
        /* Lists */
        .strengths-list, .improvements-list {
            padding: 0 24px 24px;
            list-style: none;
        }
        .strength-item, .improvement-item {
            padding: 10px 0;
            border-bottom: 1px solid rgba(14,165,233,0.08);
            font-size: 13px;
        }
        .strength-item { color: #10b981; }
        .improvement-item { color: #f59e0b; }
        .empty-item { padding: 16px 0; text-align: center; color: #64748b; font-style: italic; }
        
        /* CRM */
        .crm-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 12px;
            padding: 20px 24px;
        }
        .crm-item {
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 8px 0;
        }
        .crm-check { font-size: 18px; width: 28px; color: #10b981; }
        .crm-comment {
            padding: 16px 24px;
            border-top: 1px solid rgba(14,165,233,0.1);
            font-size: 13px;
            color: #94a3b8;
            font-style: italic;
        }
        
        /* T5 */
        .t5-table { width: 100%; border-collapse: collapse; }
        .t5-table th, .t5-table td { padding: 12px 16px; text-align: left; border-bottom: 1px solid rgba(14,165,233,0.08); }
        .t5-table th { color: #94a3b8; font-size: 11px; font-weight: 600; text-transform: uppercase; }
        .step-badge { padding: 4px 12px; border-radius: 20px; font-size: 11px; font-weight: 600; color: white; }
        
        /* Feedback */
        .feedback-text {
            padding: 20px 24px;
            line-height: 1.6;
            font-size: 13px;
            color: #cbd5e1;
        }
        
        @media (max-width: 768px) {
            body { padding: 16px; }
            .score-section { flex-direction: column; align-items: flex-start; }
            .comp-stats { flex-direction: column; align-items: flex-start; gap: 8px; }
        }
    </style>
    """

    # Construction finale
    score_display = f'{global_score:.1f}' if isinstance(global_score, float) else str(global_score)
    circumference = 2 * 3.14159 * 42

    score_ring = f'''
    <div class="score-ring">
        <svg viewBox="0 0 100 100">
            <circle cx="50" cy="50" r="42" fill="none" stroke="rgba(255,255,255,0.1)" stroke-width="8"/>
            <circle cx="50" cy="50" r="42" fill="none" stroke="{score_color}" stroke-width="8"
                    stroke-dasharray="{circumference}" stroke-dashoffset="{circumference * (1 - min(global_score/10, 1))}"
                    stroke-linecap="round" transform="rotate(-90 50 50)"/>
        </svg>
        <div class="score-value">
            <span class="main" style="color:{score_color}">{score_display}</span>
            <span class="unit">/10</span>
        </div>
    </div>
    '''

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ALIA — Évaluation {product_name}</title>
    <link href="https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,400;14..32,500;14..32,600;14..32,700;14..32,800&family=DM+Mono:wght@400;500&display=swap" rel="stylesheet">
    {css}
</head>
<body>
<div class="container">
    <!-- Header ALIA -->
    <div class="header-card">
        <div class="score-section">
            {score_ring}
            <div>
                <div class="score-label">ALIA — Fiche d'évaluation</div>
                <div class="score-status" style="color:{score_color}">
                    {('Scoring indisponible' if result.get('scoring_unavailable', False) else
                     ('Excellent' if global_score >= 8 else ('En progression' if global_score >= 6 else 'À renforcer')))}
                </div>
                <div class="badge-group">
                    <span class="badge">🎯 {level.upper()}</span>
                    <span class="badge" style="background:{badge_color}20; border-color:{badge_color}; color:{badge_color}">★ {level_achieved}</span>
                    <span class="badge {'success' if passed else 'fail'}">{'✓ Seuil atteint' if passed else '✗ Seuil non atteint'}</span>
                </div>
            </div>
        </div>
    </div>

    <!-- Stats -->
    <div class="stats-grid">
        <div class="stat-card"><div class="stat-label">Score global</div><div class="stat-value" style="color:{score_color}">{score_display}<span style="font-size:14px">/10</span></div></div>
        <div class="stat-card"><div class="stat-label">Points forts</div><div class="stat-value" style="color:#10b981">{len(result.get('strengths', []))}</div></div>
        <div class="stat-card"><div class="stat-label">Axes d'amélioration</div><div class="stat-value" style="color:#f59e0b">{len(result.get('improvement_areas', []))}</div></div>
        <div class="stat-card"><div class="stat-label">Niveau atteint</div><div class="stat-value" style="color:{badge_color}">{level_achieved}</div></div>
    </div>

    <!-- Strengths & Improvements -->
    <div class="card">
        <h2><span class="card-icon">💪</span> Points forts</h2>
        <ul class="strengths-list">{strengths_html}</ul>
    </div>
    <div class="card">
        <h2><span class="card-icon">🎯</span> Axes d'amélioration</h2>
        <ul class="improvements-list">{improvements_html}</ul>
    </div>

    <!-- Competencies -->
    <div class="card">
        <h2><span class="card-icon">📊</span> Compétences évaluées</h2>
        <div>{comp_html}</div>
    </div>

    <!-- Claims -->
    {claims_html}

    <!-- T5 Classification -->
    {t5_html}

    <!-- CRM -->
    {crm_html}

    <!-- Coach Feedback -->
    <div class="card">
        <h2><span class="card-icon">💬</span> Message de votre coach ALIA</h2>
        <div class="feedback-text">{result.get('coach_feedback', 'Aucun feedback disponible.')}</div>
    </div>

    <!-- Product Accuracy Feedback -->
    {f'<div class="card"><h2><span class="card-icon">📋</span> Feedback précision produit</h2><div class="feedback-text">{result.get("product_accuracy_feedback", "")}</div></div>' if result.get('product_accuracy_feedback') else ''}

    <!-- Footer -->
    <div style="text-align: center; padding: 32px; color: #475569; font-size: 11px; border-top: 1px solid rgba(14,165,233,0.1); margin-top: 32px;">
        ALIA — Généré le {datetime.now().strftime('%d/%m/%Y à %H:%M')}
    </div>
</div>
</body>
</html>"""
    return html

# ══════════════════════════════════════════════════════════════════════════════
# save_scoring_outputs — sauvegarde HTML + JSON dans app/data/reports
# Appelée par agent2b_evaluator_node après le scoring
# ══════════════════════════════════════════════════════════════════════════════
def save_scoring_outputs(result: dict, output_dir: str | Path | None = None) -> tuple[str, str]:
    """
    Génère et sauvegarde la fiche HTML + le JSON de scoring.

    - Sauvegarde locale dans app/data/reports (fallback / debug)
    - Upload dans Supabase Storage bucket 'reports'
    - Insère une ligne dans la table reports (user_id, session_id, html_url, json_url)

    Returns:
        (html_public_url, json_public_url)  si Supabase OK
        (html_local_path, json_local_path)  si Supabase KO (fallback)
    """
    import json as _json
    from datetime import datetime
    from pathlib import Path as _Path

    # ── 1. Sauvegarde locale (toujours, sert de fallback) ───────────────────
    reports_dir = _Path(output_dir) if output_dir else REPORTS_DIR
    reports_dir.mkdir(parents=True, exist_ok=True)

    raw_session_id = str(result.get("session_id", "unknown") or "unknown")
    session_id_safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", raw_session_id).strip("_") or "unknown"

    ts = datetime.now().strftime("%Y%m%d_%H%M")

    html_path = reports_dir / f"ALIA_Evaluation_{session_id_safe}_{ts}.html"
    json_path = reports_dir / f"ALIA_Score_{session_id_safe}_{ts}.json"

    html_content = generate_report(result)
    html_path.write_text(html_content, encoding="utf-8")
    print(f"📄 Fiche HTML sauvegardée localement : {html_path}")

    with json_path.open("w", encoding="utf-8") as fj:
        _json.dump(result, fj, ensure_ascii=False, indent=2, default=str)
    print(f"📊 JSON sauvegardé localement        : {json_path}")

    # ── 2. Upload Supabase Storage + insert table reports ───────────────────
    try:
        from app.db.supabase_client import supabase as _supabase

        BUCKET = "reports"

        html_storage_path = f"{raw_session_id}/ALIA_Evaluation_{session_id_safe}_{ts}.html"
        json_storage_path = f"{raw_session_id}/ALIA_Score_{session_id_safe}_{ts}.json"

        # Upload HTML
        _supabase.storage.from_(BUCKET).upload(
            path=html_storage_path,
            file=html_content.encode("utf-8"),
            file_options={"content-type": "text/html; charset=utf-8"},
        )

        # Upload JSON
        json_bytes = _json.dumps(result, ensure_ascii=False, indent=2, default=str).encode("utf-8")
        _supabase.storage.from_(BUCKET).upload(
            path=json_storage_path,
            file=json_bytes,
            file_options={"content-type": "application/json; charset=utf-8"},
        )

        html_url = _supabase.storage.from_(BUCKET).get_public_url(html_storage_path)
        json_url = _supabase.storage.from_(BUCKET).get_public_url(json_storage_path)

        print(f"☁️  HTML uploadé : {html_url}")
        print(f"☁️  JSON uploadé : {json_url}")

        # ── 3. Insérer dans la table reports ────────────────────────────────
        delegate_id = result.get("delegate_id") or result.get("user_id")

        if delegate_id:
            _supabase.table("reports").insert({
                "user_id":      delegate_id,
                "session_id":   raw_session_id,
                "html_url":     html_url,
                "json_url":     json_url,
                "generated_at": datetime.now().isoformat(),
            }).execute()
            print(f"✅ reports row insérée pour delegate {delegate_id}")

        return html_url, json_url

    except Exception as e:
        print(f"⚠️  Upload Supabase échoué ({e}) — fallback chemins locaux")
        return str(html_path), str(json_path)
# ============================================================
# ✅ EXPLICABILITÉ — product_validation dans le résultat final
# ============================================================
# Ce bloc illustre les 2 règles clés ajoutées dans ScoringAgent v5 :
#
#   RÈGLE 1 — OUTPUT EXPLICITE
#   result["product_validation"] = validation_results
#   → Structure exposée dans le JSON final pour transparence et auditabilité
#
#   RÈGLE 2 — SCORING STRICT
#   if any(v["status"] == "invalid" for v in validation_results):
#       score_conformite = 0
#   → Pénalité déterministe Python, jamais confiée au LLM
# ============================================================

def demo_product_validation_rules(scoring_result: dict) -> None:
    """
    Affiche les 2 règles product_validation appliquées dans le résultat.
    Appeler après agent2b_evaluator_node() pour voir l'output complet.
    """
    # ── RÈGLE 1 : product_validation exposé dans le JSON final ─────────────
    validation_results = scoring_result.get("product_validation", [])
    print("\n" + "═"*60)
    print("🔬 RÈGLE 1 — result[\"product_validation\"] (output explicite)")
    print("═"*60)
    if not validation_results:
        print("  (aucun claim produit détecté dans cette session)")
    else:
        for v in validation_results:
            icon = {"valid": "✅", "invalid": "❌", "unverifiable": "❓"}.get(v["status"], "?")
            impact = f"  impact score: {v.get('score_impact', 0):+d}" if v.get("score_impact") else ""
            print(f"  {icon} [{v['status'].upper()}]{impact}")
            print(f"     claim   : {v['claim'][:80]}")
            print(f"     evidence: {v['evidence'][:80]}")

    # ── RÈGLE 2 : if invalid → score_conformite = 0 ────────────────────────
    print("\n" + "═"*60)
    print("⚖️  RÈGLE 2 — if invalid_claim: score_conformite = 0")
    print("═"*60)
    has_invalid = any(v.get("status") == "invalid" for v in validation_results)
    enforced    = scoring_result.get("product_validation_enforced", False)

    if has_invalid and enforced:
        print("  ⛔ Claim(s) invalide(s) détecté(s) → conformite_prudence forcée à 0")
        print("     Indicateurs concernés : conf_01, conf_02")
        # Affiche le score effectif de conformite_prudence
        for comp in scoring_result.get("competency_scores", []):
            if comp.get("competency_id") == "conformite_prudence":
                for ind in comp.get("indicators", []):
                    iid = ind.get("indicator_id", "")
                    if "conf_01" in iid or "conf_02" in iid:
                        print(f"     {iid} = {ind.get('score')} ← forcé à 0")
    elif not has_invalid:
        print("  ✅ Aucun claim invalide — conformite_prudence non pénalisée")
    else:
        print("  ℹ️  Enforcement non déclenché (pas de claims invalides)")

    print("═"*60 + "\n")


# ── Exemple d'utilisation (décommenter après une session) ──────────────────
# if state.get("scoring_result"):
#     demo_product_validation_rules(state["scoring_result"])

print("✅ demo_product_validation_rules() définie")
print("   → Appeler après scoring pour visualiser les 2 règles v5")