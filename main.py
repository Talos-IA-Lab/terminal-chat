import logging
import sys

from talos.config import CONFIG, OLLAMA_BASE_URL
from talos.client import check_ollama
from talos.app import TalosApp

logging.basicConfig(
    filename=CONFIG["logging"]["file"],
    level=getattr(logging, CONFIG["logging"]["level"], logging.INFO),
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)

if __name__ == "__main__":
    if not check_ollama():
        print(f"[ERROR] Cannot reach Ollama at {OLLAMA_BASE_URL}", file=sys.stderr)
        print("        Make sure Ollama is running: ollama serve", file=sys.stderr)
        raise SystemExit(1)

    TalosApp().run()
