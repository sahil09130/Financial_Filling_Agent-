"""The chat model, chosen by config."""

from langchain.chat_models import init_chat_model
from langchain_core.language_models import BaseChatModel

from filing_agent.config import Settings


def make_llm(settings: Settings) -> BaseChatModel:
    kwargs: dict[str, object] = {"temperature": 0, "max_retries": 3}
    if settings.llm_provider == "groq":
        if settings.groq_api_key is None:
            raise RuntimeError("GROQ_API_KEY is not set. Add it to .env (see .env.example).")
        kwargs["api_key"] = settings.groq_api_key
    return init_chat_model(settings.llm_model, model_provider=settings.llm_provider, **kwargs)
