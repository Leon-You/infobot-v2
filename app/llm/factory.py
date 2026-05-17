from __future__ import annotations

from langchain_openai import ChatOpenAI

from app.config import Settings


def create_chat_model(settings: Settings) -> ChatOpenAI:
    kwargs = {
        "model": settings.model,
    }

    if settings.api_key:
        kwargs["api_key"] = settings.api_key

    if settings.base_url:
        kwargs["base_url"] = settings.base_url

    if settings.proxy_url:
        kwargs["openai_proxy"] = settings.proxy_url

    return ChatOpenAI(**kwargs)
