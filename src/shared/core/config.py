import os
from dotenv import load_dotenv

load_dotenv()

def _split_csv

class Settings:
    """LLM 모델 설정"""
    # VOICE MODEL (google Gemini)
    GENAI_API_KEY: str = os.getenv("GOOGLE_API_KEY")
    LLM_AUDIO_PROVIDER: str = os.getenv("LLM_AUDIO_PROVIDER", "google_genai")
    LLM_AUDIO_MODEL: str = os.getenv("LLM_AUDIO_MODEL", "gemini-3.5-flash-lite")

    # TEXT MODEL (openai GPT)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY")
    LLM_PROVIDER: str = os.getenv("LLM_PROVIDER", "openai")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-6-luna")
    LLM_REASONING_EFFORT: str = os.getenv("LLM_REASONING_EFFORT", "medium")

    # PostgreSQL
    DATABAE_URL: str = os.getenv("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/voicemail_db")

    # SENDING
    SEND_MODE: str = os.getenv("SEND_MODE", "console")
    SEND_ALLOWLIST: list[str] = _split_csv(os.getenv("SEND_ALLOWLIST",""))

settings = Settings()