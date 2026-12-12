from langchain_core.language_models.chat_models import BaseChatModel
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_groq import ChatGroq
from pydantic import SecretStr

from app.core.config import Settings, get_settings


def get_chat_model(settings: Settings | None = None) -> BaseChatModel:
    """Instantiate the configured chat model from Groq or Google Gemini."""
    cfg = settings or get_settings()

    if cfg.llm_provider == "groq" or (cfg.llm_provider == "auto" and cfg.groq_api_key):
        if not cfg.groq_api_key:
            raise RuntimeError("GROQ_API_KEY is not configured.")
        return ChatGroq(
            groq_api_key=SecretStr(cfg.groq_api_key),
            model_name=cfg.groq_model,
            temperature=0,
        )

    gemini_key = cfg.resolved_gemini_key
    if cfg.llm_provider == "gemini" or (cfg.llm_provider == "auto" and gemini_key):
        if not gemini_key:
            raise RuntimeError("GEMINI_API_KEY is not configured.")
        return ChatGoogleGenerativeAI(
            google_api_key=SecretStr(gemini_key),
            model=cfg.gemini_model,
            temperature=0,
        )

    raise RuntimeError("No LLM API key configured. Set GROQ_API_KEY or GEMINI_API_KEY.")
