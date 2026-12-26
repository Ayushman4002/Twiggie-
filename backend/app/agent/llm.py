import os

from langchain_groq import ChatGroq
from langchain_google_genai import ChatGoogleGenerativeAI


def create_chat_model(timeout=60):

    provider = os.getenv("LLM_PROVIDER", "groq").strip().lower()

    if provider == "gemini":
        model_name = os.getenv("GEMINI_MODEL", "").strip()
        if not model_name:
            raise ValueError("Set GEMINI_MODEL to a tool-capable model enabled for your API key")
        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=os.getenv("GOOGLE_API_KEY"),
            timeout=timeout,
            max_retries=0
        )

    if provider == "groq":
        return ChatGroq(
            model=os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
            temperature=0,
            timeout=timeout,
            max_retries=0
        )

    raise ValueError(f"Unsupported LLM provider: {provider}")