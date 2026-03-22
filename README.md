# Talos Terminal Chat

A terminal-based chat interface for Ollama models, built with Textual.

## Requirements

- Python 3.10+
- [Ollama](https://ollama.com) running locally with at least one model pulled

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python main.py
```

On startup, the app fetches available models from Ollama and shows a selection screen. Use arrow keys to navigate and Enter to start chatting.

## Configuration

Copy `config.toml.example` to `config.toml` to customize settings:

```bash
cp config.toml.example config.toml
```

| Section | Key | Default | Description |
|---------|-----|---------|-------------|
| `server` | `base_url` | `http://localhost:11434` | Ollama server URL |
| `server` | `timeout` | `5` | Connection timeout in seconds |
| `model` | `default` | _(first available)_ | Model to pin at the top of the selector |
| `model` | `max_context_chars` | `12000` | Character limit before trimming old messages (~4 chars/token) |
| `logging` | `level` | `INFO` | Verbosity: `DEBUG`, `INFO`, `WARNING` |
| `logging` | `dir` | `logs` | Directory for session log files |
| `logging` | `max_bytes` | `1048576` | Max log file size before rotation (bytes) |
| `logging` | `backup_count` | `3` | Number of rotated backups to keep per session |
| `ui` | `show_clock` | `true` | Show clock in the header |
| `ui` | `placeholder_text` | `Type a message...` | Input bar placeholder |

Environment variables override config file values:

| Variable | Description |
|----------|-------------|
| `OLLAMA_BASE_URL` | Ollama server URL |
| `TALOS_DEFAULT_MODEL` | Model to pin at the top of the selector |
| `TALOS_LOG_LEVEL` | Logging verbosity |
| `TALOS_MAX_CONTEXT_CHARS` | Character limit before trimming old messages |

## Logs

Each run creates a timestamped log file in the configured `logs/` directory:

```
logs/
  chat_20260322_042817.log
  chat_20260321_183045.log
  ...
```

To follow the current session's log:

```bash
tail -f logs/$(ls -t logs/ | head -1)
```

Log files rotate automatically when they reach `max_bytes`. Old rotated files are named `chat_<timestamp>.log.1`, `.log.2`, etc.

## In-app Commands

| Command | Description |
|---------|-------------|
| `/clear` | Clear the current conversation |
| `/model` | Return to the model selection screen |
| `/help` | List all available commands |

| Keybinding | Action |
|------------|--------|
| `Ctrl+Q` | Quit |
| `Escape` | Back to model selection |
| `Ctrl+L` | Clear chat |

## Screenshot

![Talos Terminal Chat screenshot](docs/screenshot.png)
