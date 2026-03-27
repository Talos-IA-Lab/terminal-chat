import faulthandler
import getpass
import json
import logging
import os
import sys
import tarfile
import threading
import time
import traceback
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

SESSIONS_DIR = Path.home() / ".local" / "share" / "talos" / "sessions"
CHATS_DIR = Path.home() / ".local" / "share" / "talos" / "chats"

import requests
from openai import OpenAI
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.screen import Screen
from textual.containers import VerticalScroll, Vertical, Horizontal
from textual.widgets import Header, Footer, Input, Markdown, Label, ListView, ListItem

# --- Config ---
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
    "logging": {"level": "INFO", "dir": "logs", "max_bytes": 1048576, "backup_count": 3},
    "ui": {"show_clock": True, "scroll_animate": False, "placeholder_text": "Type a message..."},
    "recovery": {"max_restarts": 3, "restart_delay": 2},
}


def load_config() -> dict[str, Any]:
    config = {k: dict(v) for k, v in DEFAULT_CONFIG.items()}
    path = Path(__file__).parent / "config.toml"
    if path.exists() and tomllib is not None:
        with open(path, "rb") as f:
            user_config = tomllib.load(f)
        for section, values in user_config.items():
            if section in config:
                config[section].update(values)
    return config


CONFIG = load_config()

# Environment variable overrides (highest priority)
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
client = OpenAI(base_url=f"{OLLAMA_BASE_URL}/v1", api_key="ollama")

# --- Logging ---
_log_dir = Path(CONFIG["logging"]["dir"])
_log_dir.mkdir(parents=True, exist_ok=True)


def _archive_old_logs(log_dir: Path) -> None:
    """Move chat logs older than 2 days into monthly tar.gz bundles."""
    cutoff = datetime.now() - timedelta(days=2)
    username = getpass.getuser()

    to_archive: dict[tuple[int, int], list[Path]] = {}
    for log_file in log_dir.glob("chat_*.log"):
        mtime = datetime.fromtimestamp(log_file.stat().st_mtime)
        if mtime < cutoff:
            key = (mtime.year, mtime.month)
            to_archive.setdefault(key, []).append(log_file)

    for (year, month), files in to_archive.items():
        month_name = datetime(year, month, 1).strftime("%B").lower()
        archive_path = log_dir / f"chats-{username}-{month_name}-{year}.tar.gz"

        existing_names: set[str] = set()
        if archive_path.exists():
            with tarfile.open(archive_path, "r:gz") as t:
                existing_names = {m.name for m in t.getmembers()}

        new_files = [f for f in files if f.name not in existing_names]
        if new_files:
            tmp = log_dir / f".{archive_path.name}.tmp"
            with tarfile.open(tmp, "w:gz") as new_tar:
                if archive_path.exists():
                    with tarfile.open(archive_path, "r:gz") as old_tar:
                        for member in old_tar.getmembers():
                            fobj = old_tar.extractfile(member)
                            if fobj is not None:
                                new_tar.addfile(member, fobj)
                for log_file in new_files:
                    new_tar.add(log_file, arcname=log_file.name)
            tmp.replace(archive_path)

        for log_file in files:
            log_file.unlink()


# Rename the previous session's chat.log to a timestamped name, then archive old logs.
_prev_log = _log_dir / "chat.log"
if _prev_log.exists():
    _prev_ts = time.strftime("%Y%m%d_%H%M%S", time.localtime(_prev_log.stat().st_mtime))
    _prev_log.rename(_log_dir / f"chat_{_prev_ts}.log")

_archive_old_logs(_log_dir)

_session_log = _log_dir / "chat.log"
_handler = logging.FileHandler(_session_log)
_handler.setFormatter(logging.Formatter(
    "%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logging.getLogger().setLevel(getattr(logging, CONFIG["logging"]["level"], logging.INFO))
logging.getLogger().addHandler(_handler)
log = logging.getLogger(__name__)

# Direct faulthandler output to the session log so low-level crashes (segfault,
# SIGABRT from a C extension) produce a native traceback there too.
faulthandler.enable(file=open(_session_log, "a"), all_threads=True)


# ─────────────────────────────────────────────
# Crash reporting
# ─────────────────────────────────────────────
def _write_crash_report(exc_type: type, exc_value: BaseException, exc_tb) -> Path:
    crash_file = _log_dir / f"crash_{time.strftime('%Y%m%d_%H%M%S')}.log"
    with open(crash_file, "w") as f:
        f.write(f"Talos Crash Report\n")
        f.write(f"Time    : {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Python  : {sys.version}\n")
        f.write(f"Session : {_session_log.name}\n")
        f.write("\n--- Traceback ---\n")
        traceback.print_exception(exc_type, exc_value, exc_tb, file=f)
    log.critical(f"Unhandled exception — crash report written to {crash_file}", exc_info=(exc_type, exc_value, exc_tb))
    return crash_file


def _excepthook(exc_type: type, exc_value: BaseException, exc_tb) -> None:
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_tb)
        return
    crash_file = _write_crash_report(exc_type, exc_value, exc_tb)
    print(f"\n[CRASH] {exc_type.__name__}: {exc_value}", file=sys.stderr)
    print(f"        Report saved to: {crash_file}", file=sys.stderr)


sys.excepthook = _excepthook


def save_session(messages: list[dict], model: str) -> None:
    if not messages:
        return
    SESSIONS_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = time.strftime("%Y%m%d_%H%M%S")
    path = SESSIONS_DIR / f"{model.replace(':', '_')}_{timestamp}.json"
    path.write_text(json.dumps(messages, indent=2))
    log.info(f"Session saved to {path}")


# ─────────────────────────────────────────────
# Model selection screen
# ─────────────────────────────────────────────
class ModelSelectScreen(Screen):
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
        self.selected_model = models[0] if models else None

    def compose(self) -> ComposeResult:
        with Vertical(id="container"):
            yield Label("🤖 💬  Talos Terminal Chat", id="title")
            yield Label("Select a model to start chatting", id="subtitle")
            yield ListView(
                *[
                    ListItem(Label(
                        f"{'★ ' if m == self.selected_model else '  '}{m}"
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
        self.app.push_screen(ChatScreen(self.selected_model))

    def action_select(self) -> None:
        lv = self.query_one(ListView)
        if lv.highlighted_child is not None:
            index = int(lv.highlighted_child.id.split("-")[1])
            self.selected_model = self.models[index]
        if self.selected_model:
            self.app.push_screen(ChatScreen(self.selected_model))

    def action_quit(self) -> None:
        self.app.exit()


# ─────────────────────────────────────────────
# Chat screen
# ─────────────────────────────────────────────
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

    #token-stats {
        height: 1;
        padding: 0 1;
        color: $text-muted;
        text-style: italic;
    }
    """

    BINDINGS = [
        Binding("ctrl+q", "app.quit", "Quit"),
        Binding("escape", "app.pop_screen", "Back"),
        Binding("ctrl+l", "clear_chat", "Clear"),
        Binding("ctrl+p", "screenshot", "Screenshot"),
    ]

    _DOTS_FRAMES = ["●○○", "○●○", "○○●"]

    def __init__(self, model: str):
        super().__init__()
        self.model = model
        self.messages: list[dict] = []
        self._current_md: Markdown | None = None
        self._thinking_timer = None
        self._md_save_path: Path | None = None
        self._md_saved_count: int = 0

    def compose(self) -> ComposeResult:
        yield Header(show_clock=CONFIG["ui"]["show_clock"])
        with VerticalScroll(id="chat-container"):
            pass
        yield Label("", id="token-stats")
        with Horizontal(id="input-bar"):
            yield Label(f"[{self.model}]", id="model-label")
            yield Input(placeholder=CONFIG["ui"]["placeholder_text"], id="user-input")
        yield Footer()

    def on_mount(self) -> None:
        self.title = "🤖💬  Talos Chat"
        self.sub_title = self.model
        self.query_one("#user-input", Input).focus()
        log.info(f"Chat started with model: {self.model}")

    _COMMANDS = {
        "/clear": "Clears the current conversation history.",
        "/model": "Returns to the model selection screen.",
        "/save": "Saves the current chat as Markdown (updates if previously saved).",
        "/help": "Lists all available commands.",
    }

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
        elif cmd == "/save":
            self._save_chat_markdown()
        elif cmd == "/help":
            help_text = "\n".join(f"`{k}` - {v}" for k, v in self._COMMANDS.items())
            self._add_message("System", help_text, role="assistant")
        else:
            self._add_message("System", f"Unknown command: `{cmd}`. Type `/help` for a list.", role="assistant")

    def _save_chat_markdown(self) -> None:
        new_messages = self.messages[self._md_saved_count:]
        if not new_messages and self._md_save_path is not None:
            self._add_message("System", "No new messages to save.", role="assistant")
            return
        if not self.messages:
            self._add_message("System", "Nothing to save yet.", role="assistant")
            return

        CHATS_DIR.mkdir(parents=True, exist_ok=True)

        if self._md_save_path is None:
            timestamp = time.strftime("%Y%m%d_%H%M%S")
            filename = f"{self.model.replace(':', '_')}_{timestamp}.md"
            self._md_save_path = CHATS_DIR / filename
            lines = [f"# Chat with {self.model}\n", f"*Started: {time.strftime('%Y-%m-%d %H:%M:%S')}*\n\n"]
            messages_to_write = self.messages
        else:
            lines = []
            messages_to_write = new_messages

        for msg in messages_to_write:
            if msg["role"] == "user":
                lines.append(f"## You\n\n{msg['content']}\n\n")
            elif msg["role"] == "assistant":
                lines.append(f"## Assistant\n\n{msg['content']}\n\n---\n\n")

        with open(self._md_save_path, "a") as f:
            f.writelines(lines)

        self._md_saved_count = len(self.messages)
        log.info(f"Chat saved to {self._md_save_path}")
        self._add_message("System", f"Chat saved to `{self._md_save_path}`", role="assistant")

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

    def _start_thinking_animation(self, md: Markdown) -> None:
        frame_idx = [0]
        def tick():
            md.update(self._DOTS_FRAMES[frame_idx[0] % len(self._DOTS_FRAMES)])
            frame_idx[0] += 1
        self._thinking_timer = self.set_interval(0.35, tick)

    def _stop_thinking_animation(self) -> None:
        if self._thinking_timer is not None:
            self._thinking_timer.stop()
            self._thinking_timer = None

    def _lock_input(self) -> None:
        inp = self.query_one("#user-input", Input)
        inp.disabled = True

    def _unlock_input(self) -> None:
        inp = self.query_one("#user-input", Input)
        inp.disabled = False
        inp.focus()

    def _trim_context(self) -> None:
        """Remove oldest user/assistant pairs if context is too large."""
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
        self.app.call_from_thread(self._lock_input)
        self._trim_context()
        t_request = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=self.model,
                messages=self.messages,
                stream=True,
                stream_options={"include_usage": True},
            )
            log.debug(f"Request sent in {time.perf_counter() - t_request:.3f}s")

            # Mount an empty assistant markdown block to stream into
            md_ref: list[Markdown | None] = [None]
            ready = threading.Event()

            def add_and_capture():
                self._add_message("Assistant", "", "assistant")
                md_ref[0] = self._current_md
                ready.set()

            self.app.call_from_thread(add_and_capture)
            ready.wait()
            current_md = md_ref[0]

            self.app.call_from_thread(self._start_thinking_animation, current_md)

            full_response = ""
            first_token = True
            prompt_tokens = 0
            completion_tokens = 0
            t_stream_start = time.perf_counter()

            for chunk in response:
                if chunk.usage is not None:
                    prompt_tokens = chunk.usage.prompt_tokens
                    completion_tokens = chunk.usage.completion_tokens
                    continue

                if not chunk.choices:
                    continue

                delta = chunk.choices[0].delta.content or ""
                if not delta:
                    continue

                if first_token:
                    self.app.call_from_thread(self._stop_thinking_animation)
                    log.info(f"Time to first token: {time.perf_counter() - t_request:.3f}s")
                    first_token = False

                full_response += delta

                self.app.call_from_thread(self._update_response_widget, current_md, full_response)

            stream_duration = time.perf_counter() - t_stream_start
            tps = completion_tokens / stream_duration if stream_duration > 0 else 0
            log.info(f"Tokens: {prompt_tokens} in, {completion_tokens} out, {stream_duration:.3f}s ({tps:.1f} tok/s)")
            log.info(f"Total turn time: {time.perf_counter() - t_request:.3f}s")
            log.info("---")
            stats_text = f"{prompt_tokens} in  {completion_tokens} out  {tps:.1f} tok/s"
            self.app.call_from_thread(self._update_token_stats, stats_text)

            self.messages.append({"role": "assistant", "content": full_response})

        except Exception as e:
            log.error(f"Stream error: {e}")
            self.app.call_from_thread(self._show_error, str(e))

        finally:
            self.app.call_from_thread(self._stop_thinking_animation)
            self.app.call_from_thread(self._unlock_input)

    def _update_token_stats(self, text: str) -> None:
        self.query_one("#token-stats", Label).update(text)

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

    def action_screenshot(self) -> None:
        path = Path(f"screenshot_{time.strftime('%Y%m%d_%H%M%S')}.svg")
        self.app.save_screenshot(str(path))
        self.notify(f"Screenshot saved: {path}", title="Screenshot")


# ─────────────────────────────────────────────
# Root app
# ─────────────────────────────────────────────
class TalosApp(App):
    def on_mount(self) -> None:
        models = fetch_models()
        if not models:
            print("[ERROR] No models available. Is Ollama running with at least one model pulled?", file=sys.stderr)
            self.exit()
            return
        self.push_screen(ModelSelectScreen(models))

    def on_worker_state_changed(self, event) -> None:
        from textual.worker import WorkerState
        if event.state == WorkerState.ERROR:
            exc = event.worker.error
            log.error(
                f"Worker '{event.worker.name}' failed: {exc}",
                exc_info=(type(exc), exc, exc.__traceback__) if exc else None,
            )


# ─────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────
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


if __name__ == "__main__":
    if not check_ollama():
        print(f"[ERROR] Cannot reach Ollama at {OLLAMA_BASE_URL}", file=sys.stderr)
        print("        Make sure Ollama is running: ollama serve", file=sys.stderr)
        raise SystemExit(1)

    max_restarts = CONFIG["recovery"]["max_restarts"]
    restart_delay = CONFIG["recovery"]["restart_delay"]
    attempt = 0

    while True:
        try:
            TalosApp().run()
            break  # clean exit
        except (KeyboardInterrupt, SystemExit):
            break
        except Exception as exc:
            attempt += 1
            crash_file = _write_crash_report(type(exc), exc, exc.__traceback__)
            if attempt <= max_restarts:
                print(f"\n[CRASH] {type(exc).__name__}: {exc}", file=sys.stderr)
                print(f"        Report: {crash_file}", file=sys.stderr)
                print(f"        Restarting ({attempt}/{max_restarts}) in {restart_delay}s...", file=sys.stderr)
                log.warning(f"Restart {attempt}/{max_restarts} after crash")
                time.sleep(restart_delay)
            else:
                print(f"\n[CRASH] Max restarts ({max_restarts}) reached. Giving up.", file=sys.stderr)
                print(f"        Report: {crash_file}", file=sys.stderr)
                log.critical(f"Max restarts reached — exiting")
                raise SystemExit(1)

