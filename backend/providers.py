import os
from functools import lru_cache


@lru_cache(maxsize=1)
def chat_model():
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash",
            api_key=os.environ["GEMINI_API_KEY"].strip(),
            timeout=45,
            max_retries=1,
        )
    if provider == "openai":
        from langchain_openai import ChatOpenAI

        return ChatOpenAI(
            model=os.getenv("OPENAI_MODEL") or "gpt-6.2-sol",
            api_key=os.environ["OPENAI_API_KEY"].strip(),
            timeout=45,
            max_retries=1,
        )
    raise ValueError("Unsupported LLM_PROVIDER")


@lru_cache(maxsize=1)
def embeddings():
    from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

    return ONNXMiniLM_L6_V2()
