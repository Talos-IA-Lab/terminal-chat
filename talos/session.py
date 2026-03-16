import json
import logging
import time
from pathlib import Path

log = logging.getLogger(__name__)

SESSIONS_DIR = Path.home() / ".local" / "share" / "talos" / "sessions"


def save_session(messages: list[dict], model: str) -> None:
    if not messages:
        return
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    path = SESSIONS_DIR / f"{model.replace(':', '_')}_{timestamp}.json"
    path.write_text(json.dumps(messages, indent=2))
    log.info(f"Session saved to {path}")
