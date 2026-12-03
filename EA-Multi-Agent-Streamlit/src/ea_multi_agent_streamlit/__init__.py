"""EA multi-agent Streamlit application."""

from .config import AGENTS, APP_TITLE, DEFAULT_QUESTION, SNOWFLAKE
from .runtime import detect_runtime

__all__ = ["AGENTS", "APP_TITLE", "DEFAULT_QUESTION", "SNOWFLAKE", "detect_runtime"]
