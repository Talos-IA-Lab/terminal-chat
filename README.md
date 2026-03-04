# Talos Terminal Chat

A simple terminal-based chat using Ollama + Rich.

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

## Configuration

Copy `config.toml.example` to `config.toml` to customize settings. Environment variables override config file values:

| Variable | Description |
|----------|-------------|
| `OLLAMA_BASE_URL` | URL of the Ollama server (default: http://localhost:11434) |
| `TALOS_DEFAULT_MODEL` | Model to highlight at the top of the selector |
| `TALOS_LOG_LEVEL` | Logging verbosity: DEBUG, INFO, WARNING (default: INFO) |
| `TALOS_MAX_CONTEXT_CHARS` | Character limit before trimming old messages (~4 chars/token) |

## Logs

To see the logs of the app use `tail -f chat.log`

## Screenshot

![Talos Terminal Chat screenshot](docs/screenshot.png)
