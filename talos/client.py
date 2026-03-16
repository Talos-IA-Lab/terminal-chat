import logging
import os

import requests
from openai import OpenAI

from talos.config import CONFIG, OLLAMA_BASE_URL, OLLAMA_TAGS_URL

log = logging.getLogger(__name__)

client = OpenAI(base_url=f"{OLLAMA_BASE_URL}/v1", api_key="ollama")


def fetch_models() -> list[str]:
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=CONFIG["server"]["timeout"])
        response.raise_for_status()
        models = [m["name"] for m in response.json().get("models", [])]
        preferred = CONFIG["model"]["default"] or os.environ.get("TALOS_DEFAULT_MODEL")
        if preferred and preferred in models:
            models.remove(preferred)
            models.insert(0, preferred)
        log.info(f"Fetched models: {models}")
        return models if models else []
    except Exception as e:
        log.warning(f"Failed to fetch models: {e}")
        return []


def check_ollama() -> bool:
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=3)
        response.raise_for_status()
        return True
    except Exception as e:
        log.error(f"Ollama not reachable: {e}")
        return False
