from typing import TypedDict, Optional, Any


class SessionConfig(TypedDict, total=False):
    mode: str
    language: str
    difficulty: str
    interlocuteur_type: str
    specialite: Optional[str]
    product: Optional[str]
    product_id: Optional[str]
    hcp_id: Optional[str]
    delegate_id: Optional[str]
    needs_scenario: bool
    session_ready: bool
    profile_cache: dict


class RAGContext(TypedDict, total=False):
    product_id: Optional[str]
    product_name: Optional[str]
    product_chunks: list
    product_context: list
    scenario_chunk: dict
    difficulty_chunk: dict
    process_chunks: list
    difficulty_context: dict
    rag_session_context: dict


class DialogueState(TypedDict, total=False):
    history: list
    current_input: str
    current_response: str
    response: str
    opening: str
    turn_count: int
    scenario: Optional[dict]
    phase: Optional[str]
    asked_questions: list
    delegate_brief: dict
    presented_product_name: str
    interaction_state: dict


class ComplianceState(TypedDict, total=False):
    status: str
    reason: str
    violations: list
    regeneration_count: int


class ScoringState(TypedDict, total=False):
    result: Any
    global_score: Optional[float]
    feedback: Optional[str]
    revision_sheet: Optional[str]
    feedback_level: Optional[str]


class ALIAState(TypedDict, total=False):
    session: SessionConfig
    rag: RAGContext
    dialogue: DialogueState
    compliance: ComplianceState
    scoring: ScoringState

    # Compatibilité ancien notebook
    dialogue_history: list
    scoring_result: Any
    product_id: Optional[str]
    product: Optional[str]
    rag_product_chunks: list
    product_context: list
    turn_count: int
    difficulty: str
    scenario: Optional[dict]


def init_state(
    mode: str = "simulation",
    language: str = "fr",
    difficulty: str = "debutant",
    interlocuteur_type: str = "medecin",
    product_id: Optional[str] = None,
    specialite: Optional[str] = None,
) -> ALIAState:
    return {
        "session": {
            "mode": mode,
            "language": language,
            "difficulty": difficulty,
            "interlocuteur_type": interlocuteur_type,
            "specialite": specialite,
            "product": None,
            "product_id": product_id,
            "hcp_id": None,
            "delegate_id": None,

            # Agent 1 doit toujours tourner au démarrage,
            # en simulation ET en expert, comme dans le notebook Kaggle.
            "needs_scenario": True,
            "session_ready": False,

            "profile_cache": {},
        },

        "rag": {
            "product_id": product_id,
            "product_name": None,
            "product_chunks": [],
            "product_context": [],
            "scenario_chunk": {},
            "difficulty_chunk": {},
            "process_chunks": [],
            "difficulty_context": {},
            "rag_session_context": {},
        },

        "dialogue": {
            "history": [],
            "current_input": "",
            "current_response": "",
            "response": "",
            "opening": "",
            "turn_count": 0,
            "scenario": None,
            "phase": None,
            "asked_questions": [],
            "delegate_brief": {},
            "presented_product_name": "",
            "interaction_state": {
                "questions_asked": 0,
                "max_questions": 0,
                "pitch_done": False,
                "objection_handled": False,
            },
        },

        "compliance": {
            "status": "",
            "reason": "",
            "violations": [],
            "regeneration_count": 0,
        },

        "scoring": {
            "result": None,
            "global_score": None,
            "feedback": None,
            "revision_sheet": None,
            "feedback_level": None,
        },

        # Compatibilité ancien notebook / Agent2b / CRM
        "dialogue_history": [],
        "scoring_result": None,
        "product_id": product_id,
        "product": None,
        "rag_product_chunks": [],
        "product_context": [],
        "turn_count": 0,
        "difficulty": difficulty,
        "scenario": None,
    }