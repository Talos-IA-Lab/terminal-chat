import logging
import time

from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.screen import Screen
from textual.widgets import Footer, Header, Input, Label, Markdown

from talos.client import client
from talos.config import CONFIG
from talos.session import save_session

log = logging.getLogger(__name__)


class ChatScreen(Screen):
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

    .message-error {
        color: red;
        text-style: bold;
        margin: 0 0 1 0;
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

    #user-input:disabled {
        color: $text-muted;
    }

    #model-label {
        color: $text-muted;
        margin-right: 1;
    }
    """

    BINDINGS = [
        Binding("ctrl+q", "app.quit", "Quit"),
        Binding("escape", "app.pop_screen", "Back"),
        Binding("ctrl+l", "clear_chat", "Clear"),
    ]

    COMMANDS = {
        "/clear": "Clears the current conversation history.",
        "/model": "Returns to the model selection screen.",
        "/help": "Lists all available commands.",
    }

    def __init__(self, model: str):
        super().__init__()
        self.model = model
        self.messages: list[dict] = []
        self._current_md: Markdown | None = None

    def compose(self) -> ComposeResult:
        yield Header(show_clock=CONFIG["ui"]["show_clock"])
        with VerticalScroll(id="chat-container"):
            pass
        with Horizontal(id="input-bar"):
            yield Label(f"[{self.model}]", id="model-label")
            yield Input(placeholder=CONFIG["ui"]["placeholder_text"], id="user-input")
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

        if user_input.startswith("/"):
            self._handle_command(user_input)
            return

        self._add_message("You", user_input, role="user")
        self.messages.append({"role": "user", "content": user_input})
        self._stream_response(user_input)

    def _handle_command(self, cmd: str) -> None:
        if cmd == "/clear":
            self.action_clear_chat()
        elif cmd == "/model":
            self.app.pop_screen()
        elif cmd == "/help":
            help_text = "\n".join(f"`{k}` - {v}" for k, v in self.COMMANDS.items())
            self._add_message("System", help_text, role="assistant")
        else:
            self._add_message("System", f"Unknown command: `{cmd}`. Type `/help` for a list.", role="assistant")

    def _add_message(self, speaker: str, content: str, role: str) -> None:
        container = self.query_one("#chat-container", VerticalScroll)
        label_class = "label-user" if role == "user" else "label-assistant"
        container.mount(Label(f"{speaker}", classes=label_class))
        md = Markdown(content, classes=f"message-{role}")
        container.mount(md)
        if role == "assistant":
            self._current_md = md
        self.call_after_refresh(container.scroll_end, animate=False)

    def _show_error(self, message: str) -> None:
        container = self.query_one("#chat-container", VerticalScroll)
        container.mount(Label(f"[ERROR] {message}", classes="message-error"))
        self.call_after_refresh(container.scroll_end, animate=False)

    def _lock_input(self) -> None:
        inp = self.query_one("#user-input", Input)
        inp.disabled = True

    def _unlock_input(self) -> None:
        inp = self.query_one("#user-input", Input)
        inp.disabled = False
        inp.focus()

    def _trim_context(self) -> None:
        max_chars = CONFIG["model"]["max_context_chars"]
        while True:
            total = sum(len(m["content"]) for m in self.messages)
            if total <= max_chars or len(self.messages) < 2:
                break
            self.messages.pop(0)
            if self.messages and self.messages[0]["role"] == "assistant":
                self.messages.pop(0)
            log.info(f"Context trimmed to {len(self.messages)} messages")

    @work(thread=True)
    def _stream_response(self, user_input: str) -> None:
        self.call_from_thread(self._lock_input)
        self._trim_context()
        t_request = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                stream=True,
            )
            log.debug(f"Request sent in {time.perf_counter() - t_request:.3f}s")

            md_ref: list[Markdown | None] = [None]

            def add_and_capture():
                self._add_message("Assistant", "", "assistant")
                md_ref[0] = self._current_md

            self.call_from_thread(add_and_capture)
            current_md = md_ref[0]

            self.call_from_thread(self._update_response_widget, current_md, "_Thinking..._")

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

                self.call_from_thread(self._update_response_widget, current_md, full_response)

            stream_duration = time.perf_counter() - t_stream_start
            tps = token_count / stream_duration if stream_duration > 0 else 0
            log.info(f"Streaming complete: {token_count} chunks in {stream_duration:.3f}s ({tps:.1f} chunks/sec)")
            log.info(f"Total turn time: {time.perf_counter() - t_request:.3f}s")
            log.info("---")

            self.messages.append({"role": "assistant", "content": full_response})

        except Exception as e:
            log.error(f"Stream error: {e}")
            self.call_from_thread(self._show_error, str(e))

        finally:
            self.call_from_thread(self._unlock_input)

    def _update_response_widget(self, md: Markdown, content: str) -> None:
        md.update(content)
        container = self.query_one("#chat-container", VerticalScroll)
        self.call_after_refresh(container.scroll_end, animate=False)

    def on_unmount(self) -> None:
        save_session(self.messages, self.model)

    def action_clear_chat(self) -> None:
        save_session(self.messages, self.model)
        self.messages.clear()
        container = self.query_one("#chat-container", VerticalScroll)
        container.remove_children()
        log.info("Chat history cleared")
