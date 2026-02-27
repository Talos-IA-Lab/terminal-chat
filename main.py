import logging
import time
import requests
from openai import OpenAI
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll, Vertical, Horizontal
from textual.widgets import Header, Footer, Input, Markdown, Label, ListView, ListItem

# --- Logging ---
logging.basicConfig(
    filename="chat.log",
    level=logging.DEBUG,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

DEFAULT_MODEL = "zeus0.1:27"
OLLAMA_TAGS_URL = "http://localhost:11434/api/tags"
client = OpenAI(base_url="http://localhost:11434/v1", api_key="ollama")


# ─────────────────────────────────────────────
# Model selection screen
# ─────────────────────────────────────────────
class ModelSelectScreen(App):
    CSS = """
    Screen {
        align: center middle;
    }

    #container {
        width: 60;
        height: auto;
        border: round $primary;
        padding: 1 2;
    }

    #title {
        text-align: center;
        text-style: bold;
        color: $accent;
        margin-bottom: 1;
    }

    #subtitle {
        text-align: center;
        color: $text-muted;
        margin-bottom: 1;
    }

    ListView {
        height: auto;
        max-height: 20;
        border: solid $surface;
    }

    ListItem {
        padding: 0 1;
    }

    ListItem:hover, ListItem.--highlight {
        background: $accent 20%;
        color: $text;
    }

    #hint {
        text-align: center;
        color: $text-muted;
        margin-top: 1;
    }
    """

    BINDINGS = [
        Binding("enter", "select", "Select model"),
        Binding("q", "quit", "Quit"),
    ]

    def __init__(self, models: list[str]):
        super().__init__()
        self.models = models
        self.selected_model = DEFAULT_MODEL

    def compose(self) -> ComposeResult:
        with Vertical(id="container"):
            yield Label("🤖 💬  Talos Terminal Chat", id="title")
            yield Label("Select a model to start chatting", id="subtitle")
            yield ListView(
                *[
                    ListItem(Label(
                        f"{'★ ' if m == DEFAULT_MODEL else '  '}{m}"
                    ), id=f"model-{i}")
                    for i, m in enumerate(self.models)
                ],
                id="model-list"
            )
            yield Label("↑↓ Navigate   Enter Select   Q Quit", id="hint")

    def on_mount(self) -> None:
        self.query_one(ListView).focus()

    def on_list_view_selected(self, event: ListView.Selected) -> None:
        index = int(event.item.id.split("-")[1])
        self.selected_model = self.models[index]
        self.exit(self.selected_model)

    def action_select(self) -> None:
        lv = self.query_one(ListView)
        if lv.highlighted_child is not None:
            index = int(lv.highlighted_child.id.split("-")[1])
            self.selected_model = self.models[index]
        self.exit(self.selected_model)

    def action_quit(self) -> None:
        self.exit(None)


# ─────────────────────────────────────────────
# Chat screen
# ─────────────────────────────────────────────
class ChatApp(App):
    CSS = """
    Screen {
        layers: base overlay;
    }

    #chat-container {
        height: 1fr;
        overflow-y: auto;
        padding: 0 1;
    }

    .message-user {
        margin: 1 0 0 0;
        color: $accent;
        text-style: bold;
    }

    .message-assistant {
        margin: 0 0 1 0;
    }

    .label-user {
        color: cyan;
        text-style: bold;
    }

    .label-assistant {
        color: green;
        text-style: bold;
    }

    #input-bar {
        height: 3;
        border-top: solid $surface;
        padding: 0 1;
        align: left middle;
    }

    #user-input {
        width: 1fr;
        border: none;
        background: transparent;
    }

    #model-label {
        color: $text-muted;
        margin-right: 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("ctrl+l", "clear_chat", "Clear"),
    ]

    def __init__(self, model: str):
        super().__init__()
        self.model = model
        self.messages: list[dict] = []
        self._current_md: Markdown | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with VerticalScroll(id="chat-container"):
            pass
        with Horizontal(id="input-bar"):
            yield Label(f"[{self.model}]", id="model-label")
            yield Input(placeholder="Type a message...", id="user-input")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "🤖💬  Talos Chat"
        self.sub_title = self.model
        self.query_one("#user-input", Input).focus()
        log.info(f"Chat started with model: {self.model}")

    def on_input_submitted(self, event: Input.Submitted) -> None:
        user_input = event.value.strip()
        if not user_input:
            return

        event.input.clear()
        self._add_message("You", user_input, role="user")
        self.messages.append({"role": "user", "content": user_input})
        self._stream_response(user_input)

    def _add_message(self, speaker: str, content: str, role: str) -> None:
        container = self.query_one("#chat-container", VerticalScroll)
        label_class = "label-user" if role == "user" else "label-assistant"
        container.mount(Label(f"{speaker}", classes=label_class))
        md = Markdown(content, classes=f"message-{role}")
        container.mount(md)
        if role == "assistant":
            self._current_md = md
        self.call_after_refresh(container.scroll_end, animate=False)

    @work(thread=True)
    def _stream_response(self, user_input: str) -> None:
        t_request = time.perf_counter()

        response = client.chat.completions.create(
            model=self.model,
            messages=self.messages,
            stream=True,
        )
        log.debug(f"Request sent in {time.perf_counter() - t_request:.3f}s")

        # Mount an empty assistant markdown block to stream into
        self.call_from_thread(self._add_message, "Assistant", "", "assistant")

        full_response = ""
        first_token = True
        token_count = 0
        t_stream_start = time.perf_counter()

        for chunk in response:
            delta = chunk.choices[0].delta.content or ""
            if not delta:
                continue

            if first_token:
                log.info(f"Time to first token: {time.perf_counter() - t_request:.3f}s")
                first_token = False

            full_response += delta
            token_count += 1

            # Update the markdown widget in-place
            self.call_from_thread(self._update_response, full_response)

        stream_duration = time.perf_counter() - t_stream_start
        tps = token_count / stream_duration if stream_duration > 0 else 0
        log.info(f"Streaming complete: {token_count} chunks in {stream_duration:.3f}s ({tps:.1f} chunks/sec)")
        log.info(f"Total turn time: {time.perf_counter() - t_request:.3f}s")
        log.info("---")

        self.messages.append({"role": "assistant", "content": full_response})

    def _update_response(self, content: str) -> None:
        if self._current_md:
            self._current_md.update(content)
            container = self.query_one("#chat-container", VerticalScroll)
            self.call_after_refresh(container.scroll_end, animate=False)

    def action_clear_chat(self) -> None:
        self.messages.clear()
        container = self.query_one("#chat-container", VerticalScroll)
        container.remove_children()
        log.info("Chat history cleared")


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────
def fetch_models() -> list[str]:
    try:
        response = requests.get(OLLAMA_TAGS_URL, timeout=5)
        response.raise_for_status()
        models = [m["name"] for m in response.json().get("models", [])]
        if DEFAULT_MODEL in models:
            models.remove(DEFAULT_MODEL)
        models.insert(0, DEFAULT_MODEL)
        log.info(f"Fetched models: {models}")
        return models
    except Exception as e:
        log.warning(f"Failed to fetch models: {e}")
        return [DEFAULT_MODEL]


if __name__ == "__main__":
    models = fetch_models()
    selector = ModelSelectScreen(models)
    selected = selector.run()

    if selected is None:
        print("No model selected. Exiting.")
    else:
        log.info(f"Starting chat with model: {selected}")
        ChatApp(selected).run()

