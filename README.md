# Talos Terminal Chat

A terminal-based chat interface for [Ollama](https://ollama.com) models, built with [Textual](https://github.com/Textualize/textual).

[![CI](https://github.com/Talos-IA-Lab/terminal-chat/actions/workflows/ci.yml/badge.svg)](https://github.com/Talos-IA-Lab/terminal-chat/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)

![Talos Terminal Chat screenshot](docs/screenshot.png)

## Features

- Model selection from your running Ollama instance
- Configurable context window with automatic trimming
- Crash recovery with auto-restart
- Session logging with rotation and a CLI log parser
- In-app commands and keyboard shortcuts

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

On startup the app fetches available models from Ollama and shows a selection screen. Use arrow keys to navigate and Enter to start chatting.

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
| `recovery` | `max_restarts` | `3` | Auto-restart attempts after a crash (`0` to disable) |
| `recovery` | `restart_delay` | `2` | Seconds to wait between restart attempts |

Environment variables override config file values:

| Variable | Description |
|----------|-------------|
| `OLLAMA_BASE_URL` | Ollama server URL |
| `TALOS_DEFAULT_MODEL` | Model to pin at the top of the selector |
| `TALOS_LOG_LEVEL` | Logging verbosity |
| `TALOS_MAX_CONTEXT_CHARS` | Character limit before trimming old messages |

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

## Crash Recovery

When the app crashes unexpectedly it will:

1. Write a `logs/crash_<timestamp>.log` with the full traceback, Python version, and which session log was active
2. Print the crash reason and report path to stderr
3. Automatically restart up to `max_restarts` times, waiting `restart_delay` seconds between attempts

Low-level crashes (segfaults, C extension failures) are also captured via `faulthandler` and written to the session log.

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

Log files rotate automatically when they reach `max_bytes`. Rotated files are named `chat_<timestamp>.log.1`, `.log.2`, etc.

### Log Parser

`log_parser.py` analyses session logs without running the app:

```bash
python log_parser.py                        # summary of most recent session
python log_parser.py list                   # all sessions with turn/error counts
python log_parser.py summary [FILE]         # session overview
python log_parser.py perf    [FILE]         # TTFT, chunks/sec, turn times
python log_parser.py errors  [FILE]         # warnings and errors
python log_parser.py crashes                # crash reports
python log_parser.py diagnose [FILE]        # detect common issues
```

`FILE` is optional — omitting it uses the most recent session log. All commands support `--json` for machine-readable output.

```bash
python log_parser.py --log-dir /path/to/logs list
python log_parser.py perf --json | jq '.ttft'
```

The `diagnose` command checks for Ollama connectivity errors, stream failures, worker crashes, excessive context trimming, and performance regressions, tagging each finding with a severity (`[!]` error, `[~]` warning, `[i]` info).

## Contributing

Contributions are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

## License

[MIT](LICENSE) © Talos AI Laboratory of Research LLC
