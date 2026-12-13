import os
import re
import logging
from typing import Literal, Optional

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_mistralai import ChatMistralAI

# ============================================================
# ENV
# ============================================================

load_dotenv()

logger = logging.getLogger("alia.llm")
logging.basicConfig(level=logging.INFO, format="[%(name)s] %(levelname)s — %(message)s")


# ============================================================
# ALIA — Unified LLM abstraction layer
# API ONLY — no local fine-tuned model
# ============================================================

_ROLE_CHAINS: dict[str, list[dict]] = {
    "orchestrator": [
        {"provider": "mistral", "model": "mistral-large-latest"},
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"provider": "groq", "model": "llama-3.1-8b-instant"},
    ],
    "compliance": [
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"provider": "groq", "model": "llama-3.1-8b-instant"},
    ],
    "scoring": [
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"provider": "groq", "model": "llama-3.1-8b-instant"},
        {"provider": "mistral", "model": "mistral-large-latest"},
    ],
    "profile": [
        {"provider": "mistral", "model": "mistral-large-latest"},
        {"provider": "groq", "model": "llama-3.3-70b-versatile"},
        {"provider": "groq", "model": "llama-3.1-8b-instant"},
    ],
}

_clients: dict[str, object] = {}


def _require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(
            f"Missing environment variable: {name}. "
            f"Add it to .env locally or Render Environment Variables."
        )
    return value


def _get_client(provider: str, model: str, temperature: float):
    key = f"{provider}:{model}:{temperature}"

    if key in _clients:
        return _clients[key]

    if provider == "mistral":
        client = ChatMistralAI(
            model=model,
            temperature=temperature,
            mistral_api_key=_require_env("MISTRAL_API_KEY"),
        )

    elif provider == "groq":
        client = ChatGroq(
            model=model,
            temperature=temperature,
            groq_api_key=_require_env("GROQ_API_KEY"),
        )

    else:
        raise ValueError(f"Unknown provider: {provider}")

    _clients[key] = client
    logger.info("LLM client created — %s/%s temp=%s", provider, model, temperature)
    return client


def _extract_http_code(e: Exception) -> Optional[int]:
    code = getattr(e, "status_code", None) or getattr(e, "http_status", None)

    if code:
        return int(code)

    match = re.search(r"\b(429|413|503|502|401|403)\b", str(e))
    return int(match.group(1)) if match else None


def _call_one(client, prompt: str) -> str:
    result = client.invoke(prompt)
    return result.content


def call_llm(
    prompt: str,
    role: Literal["orchestrator", "compliance", "scoring", "profile"] = "orchestrator",
    temperature: float = 0.7,
) -> str:
    chain = _ROLE_CHAINS.get(role)

    if not chain:
        raise ValueError(f"Unknown role '{role}'. Valid roles: {list(_ROLE_CHAINS)}")

    last_error = None

    for step in chain:
        provider = step["provider"]
        model = step["model"]

        try:
            client = _get_client(provider, model, temperature)
            logger.info("call_llm role=%s → %s/%s", role, provider, model)
            return _call_one(client, prompt)

        except Exception as e:
            code = _extract_http_code(e)
            logger.warning(
                "%s/%s failed code=%s — trying next. Error: %s",
                provider,
                model,
                code,
                str(e)[:150],
            )
            last_error = e
            continue

    raise RuntimeError(
        f"All LLM providers exhausted for role='{role}'. Last error: {last_error}"
    )


class _LLMWrapper:
    def __init__(self, role: str, temperature: float):
        self._role = role
        self._temperature = temperature

    def invoke(self, prompt: str):
        content = call_llm(
            prompt=prompt,
            role=self._role,
            temperature=self._temperature,
        )

        class _Msg:
            def __init__(self, text: str):
                self.content = text

        return _Msg(content)


def get_llm(temperature: float = 0.7) -> _LLMWrapper:
    return _LLMWrapper(role="orchestrator", temperature=temperature)


def get_small_llm(temperature: float = 0.0) -> _LLMWrapper:
    return _LLMWrapper(role="compliance", temperature=temperature)


def get_scoring_llm(temperature: float = 0.0) -> _LLMWrapper:
    return _LLMWrapper(role="scoring", temperature=temperature)


def get_profile_llm(temperature: float = 0.7) -> _LLMWrapper:
    return _LLMWrapper(role="profile", temperature=temperature)


class LocalLLM(_LLMWrapper):
    """
    Compatibility shim.
    Ne charge plus le modèle fine-tuned local.
    Redirige les anciens appels LocalLLM vers le modèle API profile.
    """
    def __init__(self, temperature: float = 0.7):
        super().__init__(role="profile", temperature=temperature)


def smoke_test():
    results = {}

    for role in ["orchestrator", "compliance", "scoring", "profile"]:
        try:
            response = call_llm("Réponds uniquement par OK.", role=role, temperature=0.0)
            results[role] = {"status": "ok", "response": response[:80]}
        except Exception as e:
            results[role] = {"status": "failed", "error": str(e)}

    return results


if __name__ == "__main__":
    print(smoke_test())