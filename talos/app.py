import sys

from textual.app import App

from talos.client import fetch_models
from talos.screens.model_select import ModelSelectScreen


class TalosApp(App):
    def on_mount(self) -> None:
        models = fetch_models()
        if not models:
            print("[ERROR] No models available. Is Ollama running with at least one model pulled?", file=sys.stderr)
            self.exit()
            return
        self.push_screen(ModelSelectScreen(models))
