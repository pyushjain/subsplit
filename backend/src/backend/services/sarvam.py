from functools import lru_cache

import httpx
from sarvamai import SarvamAI
from sarvamai.core.api_error import ApiError

from backend.core.config import get_settings

SARVAM_MODEL = "sarvam-105b"


@lru_cache
def get_sarvam() -> SarvamAI:
    settings = get_settings()
    if not settings.sarvam_api_key:
        raise RuntimeError("SARVAM_API_KEY must be set")
    return SarvamAI(api_subscription_key=settings.sarvam_api_key)


def chat(
    prompt: str,
    *,
    system_prompt: str | None = None,
    max_tokens: int = 512,
    temperature: float = 0.2,
) -> str:
    messages: list[dict[str, str]] = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
    response = get_sarvam().chat.completions(
        model=SARVAM_MODEL,
        messages=messages,
        max_tokens=max_tokens,
        temperature=temperature,
    )
    return response.choices[0].message.content or ""


def check_sarvam() -> bool:
    try:
        reply = chat(
            "Reply with the single word: ok",
            max_tokens=256,
            temperature=0.0,
        )
    except (ApiError, httpx.HTTPError, RuntimeError):
        return False
    return bool(reply.strip())
