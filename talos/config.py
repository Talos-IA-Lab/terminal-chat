import os
import sys
from pathlib import Path
from typing import Any

if sys.version_info >= (3, 11):
    import tomllib
else:
    try:
        import tomli as tomllib
    except ImportError:
        tomllib = None

DEFAULT_CONFIG: dict[str, Any] = {
    "server": {"base_url": "http://localhost:11434", "timeout": 5},
    "model": {"default": "", "max_context_chars": 12000},
    "logging": {"level": "INFO", "file": "chat.log"},
    "ui": {"show_clock": True, "scroll_animate": False, "placeholder_text": "Type a message..."},
}


def load_config() -> dict[str, Any]:
    config = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
    path = Path(__file__).parent.parent / "config.toml"
    if path.exists() and tomllib is not None:
        with open(path, "rb") as f:
            user_config = tomllib.load(f)
        for section, values in user_config.items():
            if section in config:
                config[section].update(values)
    return config


CONFIG = load_config()

if base_url := os.environ.get("OLLAMA_BASE_URL"):
    CONFIG["server"]["base_url"] = base_url
if default_model := os.environ.get("TALOS_DEFAULT_MODEL"):
    CONFIG["model"]["default"] = default_model
if log_level := os.environ.get("TALOS_LOG_LEVEL"):
    CONFIG["logging"]["level"] = log_level.upper()
if max_context := os.environ.get("TALOS_MAX_CONTEXT_CHARS"):
    try:
        CONFIG["model"]["max_context_chars"] = int(max_context)
    except ValueError:
        pass

OLLAMA_BASE_URL = CONFIG["server"]["base_url"]
OLLAMA_TAGS_URL = f"{OLLAMA_BASE_URL}/api/tags"
