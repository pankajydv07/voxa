"""Voxa configuration — loaded from environment variables."""

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env FIRST so GOOGLE_APPLICATION_CREDENTIALS is available as an OS env var
# before any Google Cloud SDK code tries to use Application Default Credentials.
_env_path = Path(__file__).parent.parent / ".env"
load_dotenv(_env_path, override=False)

# Resolve relative GOOGLE_APPLICATION_CREDENTIALS to absolute path
_gcp_creds = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", "")
if _gcp_creds and not Path(_gcp_creds).is_absolute():
    _resolved = (Path(__file__).parent.parent / _gcp_creds).resolve()
    if _resolved.exists():
        os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(_resolved)

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # API Keys
    deepgram_api_key: str = ""
    gemini_api_key: str = ""
    nebius_api_key: str = ""

    # Model configuration
    nebius_base_url: str = "https://api.tokenfactory.nebius.com/v1/"
    nebius_model: str = "google/gemma-3-27b-it-fast"
    gemini_model: str = "gemini-2.0-flash"
    gemini_embedding_model: str = "text-embedding-004"

    # Server
    host: str = "127.0.0.1"
    port: int = 8765

    # Memory
    data_dir: Path = Path("./data")
    sqlite_db: str = "voxa.db"
    max_memory_results: int = 5
    recent_turns: int = 5

    # Audio
    sample_rate: int = 24000
    channels: int = 1
    tts_voice: str = "aura-asteria-en"
    tts_language_code: str = "en-US"

    # Screen capture
    screenshot_interval_ms: int = 3000
    screenshot_quality: int = 80

    # Google Cloud credentials path (for TTS)
    google_credentials: str = ""

    # Assistant persona
    system_prompt: str = (
        "You are Voxa, an intelligent desktop assistant. "
        "You can see the user's screen and hear their voice. "
        "Be concise, helpful, and context-aware. "
        "When describing what you see on screen, be specific and actionable. "
        "For code-related questions, provide precise, working solutions."
    )

    model_config = {
        "env_file": ".env",
        "env_prefix": "VOXA_",
        "extra": "ignore",
    }


settings = Settings()
