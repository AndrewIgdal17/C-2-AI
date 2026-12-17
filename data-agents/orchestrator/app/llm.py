import re

from openai import AsyncOpenAI

from app.config import (
    LLM_API_BASE,
    LLM_API_KEY,
    LLM_MAX_TOKENS,
    LLM_MODEL,
    LLM_REASONING_EFFORT,
)

client = AsyncOpenAI(base_url=LLM_API_BASE, api_key=LLM_API_KEY or "not-set")

_THINK_RE = re.compile(r"<think>[\s\S]*?</think>", re.IGNORECASE)


def _request_kwargs(messages: list[dict], temperature: float) -> dict:
    kwargs = {
        "model": LLM_MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": LLM_MAX_TOKENS,
    }
    extra: dict = {}
    if LLM_REASONING_EFFORT:
        extra["reasoning_effort"] = LLM_REASONING_EFFORT
    # Qwen chat templates honor this flag. gpt-oss returns the answer in
    # message.content and should not receive Qwen-only template kwargs.
    if "qwen" in LLM_MODEL.lower():
        extra["chat_template_kwargs"] = {"enable_thinking": False}
    if extra:
        kwargs["extra_body"] = extra
    return kwargs


async def chat(messages: list[dict], temperature: float = 0.0) -> str:
    kwargs = _request_kwargs(messages, temperature)
    try:
        response = await client.chat.completions.create(**kwargs)
    except Exception:
        kwargs.pop("extra_body", None)
        response = await client.chat.completions.create(**kwargs)
    text = response.choices[0].message.content or ""
    text = _THINK_RE.sub("", text).strip()
    if "<think>" in text.lower() and "</think>" not in text.lower():
        text = re.sub(r"<think>[\s\S]*", "", text, flags=re.IGNORECASE).strip()
    return text
