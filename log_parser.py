#!/usr/bin/env python3
"""Talos log analysis tool.

Usage:
  python log_parser.py             # summary of most recent session
  python log_parser.py list        # list all sessions
  python log_parser.py summary     # session summary
  python log_parser.py perf        # performance metrics per turn
  python log_parser.py errors      # warnings and errors
  python log_parser.py crashes     # crash reports
  python log_parser.py diagnose    # diagnose issues

All commands accept an optional FILE argument and a --json flag.
Use --log-dir to override the log directory.
"""
import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

# ─── Log line patterns ────────────────────────────────────────────────────────
_LINE        = re.compile(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) \[(\w+)\] (.+)$')
_MODEL       = re.compile(r'Chat started with model: (.+)')
_TTFT        = re.compile(r'Time to first token: ([\d.]+)s')
_STREAM      = re.compile(r'Tokens: (\d+) in, (\d+) out, ([\d.]+)s \(([\d.]+) tok/s\)')
_TURN_TIME   = re.compile(r'Total turn time: ([\d.]+)s')
_CTX_TRIM    = re.compile(r'Context trimmed to \d+ messages')
_SAVED       = re.compile(r'Session saved to (.+)')
_RESTART     = re.compile(r'Restart \d+/\d+ after crash')


# ─── Data structures ─────────────────────────────────────────────────────────
@dataclass
class Turn:
    ttft: Optional[float] = None
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None
    stream_duration: Optional[float] = None
    tokens_per_sec: Optional[float] = None
    total_time: Optional[float] = None


@dataclass
class ParsedLog:
    path: Path
    model: Optional[str] = None
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    turns: list[Turn] = field(default_factory=list)
    errors: list[tuple[str, str, str]] = field(default_factory=list)
    warnings: list[tuple[str, str, str]] = field(default_factory=list)
    context_trims: int = 0
    restarts: int = 0
    saved_to: Optional[str] = None


# ─── Parsing ─────────────────────────────────────────────────────────────────
def parse_log(path: Path) -> ParsedLog:
    result = ParsedLog(path=path)
    current_turn = Turn()
    in_turn = False

    with open(path, errors="replace") as f:
        for line in f:
            m = _LINE.match(line.rstrip())
            if not m:
                continue
            ts, level, msg = m.group(1), m.group(2), m.group(3)

            if result.start_time is None:
                result.start_time = ts
            result.end_time = ts

            if mm := _MODEL.match(msg):
                result.model = mm.group(1)
            elif mm := _TTFT.match(msg):
                current_turn.ttft = float(mm.group(1))
                in_turn = True
            elif mm := _STREAM.match(msg):
                current_turn.prompt_tokens = int(mm.group(1))
                current_turn.completion_tokens = int(mm.group(2))
                current_turn.stream_duration = float(mm.group(3))
                current_turn.tokens_per_sec = float(mm.group(4))
            elif mm := _TURN_TIME.match(msg):
                current_turn.total_time = float(mm.group(1))
            elif msg == "---":
                if in_turn:
                    result.turns.append(current_turn)
                    current_turn = Turn()
                    in_turn = False
            elif _CTX_TRIM.match(msg):
                result.context_trims += 1
            elif mm := _SAVED.match(msg):
                result.saved_to = mm.group(1)
            elif _RESTART.match(msg):
                result.restarts += 1

            if level in ("ERROR", "CRITICAL"):
                result.errors.append((ts, level, msg))
            elif level == "WARNING":
                result.warnings.append((ts, level, msg))

    return result


def _parse_crash(path: Path) -> dict:
    text = path.read_text(errors="replace")
    info = {"file": path.name, "time": None, "python": None, "session": None, "exception": None}
    for line in text.splitlines():
        if line.startswith("Time    :"):
            info["time"] = line.split(":", 1)[1].strip()
        elif line.startswith("Python  :"):
            info["python"] = line.split(":", 1)[1].strip()
        elif line.startswith("Session :"):
            info["session"] = line.split(":", 1)[1].strip()
    non_empty = [l for l in text.splitlines() if l.strip()]
    if non_empty:
        info["exception"] = non_empty[-1]
    return info


def _perf_stats(turns: list[Turn]) -> dict:
    def stats(values):
        if not values:
            return None
        return {"min": min(values), "max": max(values), "avg": sum(values) / len(values)}

    return {
        "turn_count":      len(turns),
        "ttft":            stats([t.ttft for t in turns if t.ttft is not None]),
        "tokens_per_sec":  stats([t.tokens_per_sec for t in turns if t.tokens_per_sec is not None]),
        "prompt_tokens":   stats([t.prompt_tokens for t in turns if t.prompt_tokens is not None]),
        "completion_tokens": stats([t.completion_tokens for t in turns if t.completion_tokens is not None]),
        "total_time":      stats([t.total_time for t in turns if t.total_time is not None]),
    }


# ─── Helpers ─────────────────────────────────────────────────────────────────
def _get_log_dir(args) -> Path:
    if getattr(args, "log_dir", None):
        return Path(args.log_dir)
    config_path = Path(__file__).parent / "config.toml"
    if config_path.exists():
        try:
            if sys.version_info >= (3, 11):
                import tomllib
            else:
                import tomli as tomllib
            with open(config_path, "rb") as f:
                cfg = tomllib.load(f)
            return Path(cfg.get("logging", {}).get("dir", "logs"))
        except Exception:
            pass
    return Path("logs")


def _most_recent(log_dir: Path) -> Optional[Path]:
    active = log_dir / "chat.log"
    if active.exists():
        return active
    logs = sorted(log_dir.glob("chat_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    return logs[0] if logs else None


def _resolve(file_arg: Optional[str], log_dir: Path) -> Optional[Path]:
    if file_arg:
        p = Path(file_arg)
        return p if p.exists() else log_dir / file_arg
    return _most_recent(log_dir)


def _fmt_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m{s:02d}s"


def _require_log(path: Optional[Path]) -> Path:
    if not path or not path.exists():
        print("No session log found.", file=sys.stderr)
        sys.exit(1)
    return path


# ─── Commands ────────────────────────────────────────────────────────────────
def cmd_list(args, log_dir: Path) -> None:
    active = log_dir / "chat.log"
    logs = sorted(log_dir.glob("chat_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
    if active.exists():
        logs = [active] + logs
    crashes = list(log_dir.glob("crash_*.log"))

    if not logs and not crashes:
        print(f"No logs found in {log_dir}/")
        return

    if args.json:
        rows = []
        for path in logs:
            p = parse_log(path)
            rows.append({
                "file": path.name, "model": p.model, "start": p.start_time,
                "end": p.end_time, "turns": len(p.turns),
                "errors": len(p.errors), "warnings": len(p.warnings),
            })
        print(json.dumps(rows, indent=2))
        return

    print(f"{'FILE':<36} {'MODEL':<25} {'START':<20} {'TURNS':>5} {'ERR':>4}")
    print("─" * 96)
    for path in logs:
        p = parse_log(path)
        model  = (p.model or "?")[:24]
        start  = p.start_time or "?"
        turns  = str(len(p.turns))
        errors = str(len(p.errors)) if p.errors else "-"
        flag   = " !" if p.errors else ""
        print(f"{path.name:<36} {model:<25} {start:<20} {turns:>5} {errors:>4}{flag}")

    if crashes:
        print(f"\n{len(crashes)} crash report(s) — run 'crashes' to inspect")


def cmd_summary(args, log_dir: Path) -> None:
    path = _require_log(_resolve(getattr(args, "file", None), log_dir))
    p = parse_log(path)

    duration = None
    if p.start_time and p.end_time:
        try:
            fmt = "%Y-%m-%d %H:%M:%S"
            duration = (datetime.strptime(p.end_time, fmt) - datetime.strptime(p.start_time, fmt)).total_seconds()
        except ValueError:
            pass

    if args.json:
        print(json.dumps({
            "file": path.name, "model": p.model,
            "start": p.start_time, "end": p.end_time,
            "duration_seconds": duration, "turns": len(p.turns),
            "errors": len(p.errors), "warnings": len(p.warnings),
            "context_trims": p.context_trims, "restarts": p.restarts,
            "saved_to": p.saved_to,
        }, indent=2))
        return

    print(f"Session : {path.name}")
    print(f"  Model    : {p.model or 'unknown'}")
    print(f"  Start    : {p.start_time or '?'}")
    print(f"  End      : {p.end_time or '?'}")
    if duration is not None:
        print(f"  Duration : {_fmt_duration(duration)}")
    print(f"  Turns    : {len(p.turns)}")
    if p.errors:
        print(f"  Errors   : {len(p.errors)}")
    if p.warnings:
        print(f"  Warnings : {len(p.warnings)}")
    if p.context_trims:
        print(f"  Ctx trims: {p.context_trims}")
    if p.restarts:
        print(f"  Restarts : {p.restarts}")
    if p.saved_to:
        print(f"  Saved to : {p.saved_to}")


def cmd_perf(args, log_dir: Path) -> None:
    path = _require_log(_resolve(getattr(args, "file", None), log_dir))
    p = parse_log(path)

    if not p.turns:
        print(f"No completed turns in {path.name}")
        return

    stats = _perf_stats(p.turns)

    if args.json:
        print(json.dumps(stats, indent=2))
        return

    print(f"Performance — {path.name}")
    print(f"  Turns : {stats['turn_count']}")
    if s := stats["ttft"]:
        print(f"  TTFT          : avg {s['avg']:.3f}s   min {s['min']:.3f}s   max {s['max']:.3f}s")
    if s := stats["tokens_per_sec"]:
        print(f"  Tok/sec       : avg {s['avg']:.1f}   min {s['min']:.1f}   max {s['max']:.1f}")
    if s := stats["prompt_tokens"]:
        print(f"  Prompt tokens : avg {s['avg']:.0f}   min {s['min']:.0f}   max {s['max']:.0f}")
    if s := stats["completion_tokens"]:
        print(f"  Compl. tokens : avg {s['avg']:.0f}   min {s['min']:.0f}   max {s['max']:.0f}")
    if s := stats["total_time"]:
        print(f"  Turn time     : avg {s['avg']:.3f}s   min {s['min']:.3f}s   max {s['max']:.3f}s")

    print()
    print(f"  {'#':>3}  {'TTFT':>8}  {'tok/s':>7}  {'in':>6}  {'out':>6}  {'total':>8}")
    print(f"  {'─'*3}  {'─'*8}  {'─'*7}  {'─'*6}  {'─'*6}  {'─'*8}")
    for i, turn in enumerate(p.turns, 1):
        ttft  = f"{turn.ttft:.3f}s"         if turn.ttft           is not None else "?"
        tps   = f"{turn.tokens_per_sec:.1f}" if turn.tokens_per_sec is not None else "?"
        pin   = str(turn.prompt_tokens)      if turn.prompt_tokens  is not None else "?"
        pout  = str(turn.completion_tokens)  if turn.completion_tokens is not None else "?"
        total = f"{turn.total_time:.3f}s"   if turn.total_time     is not None else "?"
        print(f"  {i:>3}  {ttft:>8}  {tps:>7}  {pin:>6}  {pout:>6}  {total:>8}")


def cmd_errors(args, log_dir: Path) -> None:
    path = _require_log(_resolve(getattr(args, "file", None), log_dir))
    p = parse_log(path)

    issues = sorted(p.errors + p.warnings, key=lambda x: x[0])

    if not issues:
        print(f"No errors or warnings in {path.name}")
        return

    if args.json:
        print(json.dumps([
            {"timestamp": ts, "level": lvl, "message": msg} for ts, lvl, msg in issues
        ], indent=2))
        return

    print(f"Issues in {path.name} ({len(issues)}):")
    print()
    for ts, lvl, msg in issues:
        print(f"  {ts}  [{lvl:<8}]  {msg}")


def cmd_crashes(args, log_dir: Path) -> None:
    crashes = sorted(log_dir.glob("crash_*.log"), key=lambda p: p.stat().st_mtime, reverse=True)

    if not crashes:
        print(f"No crash reports in {log_dir}/")
        return

    if args.json:
        print(json.dumps([_parse_crash(p) for p in crashes], indent=2))
        return

    print(f"Crash reports ({len(crashes)}):")
    print()
    for path in crashes:
        info = _parse_crash(path)
        print(f"  {path.name}")
        print(f"    Time    : {info['time'] or '?'}")
        print(f"    Session : {info['session'] or '?'}")
        print(f"    Error   : {info['exception'] or '?'}")
        print()


def cmd_diagnose(args, log_dir: Path) -> None:
    path = _require_log(_resolve(getattr(args, "file", None), log_dir))
    p = parse_log(path)
    findings = []  # (level, message)  level: ERROR | WARN | INFO

    ollama_errors = [e for e in p.errors if "Ollama not reachable" in e[2] or "Failed to fetch models" in e[2]]
    if ollama_errors:
        findings.append(("ERROR", f"Ollama unreachable ({len(ollama_errors)}x) — is 'ollama serve' running?"))

    stream_errors = [e for e in p.errors if "Stream error" in e[2]]
    if stream_errors:
        findings.append(("ERROR", f"Streaming errors ({len(stream_errors)}x) — check Ollama server logs"))

    worker_errors = [e for e in p.errors if "Worker" in e[2] and "failed" in e[2]]
    if worker_errors:
        findings.append(("ERROR", f"Worker failures ({len(worker_errors)}x) — run 'errors' for details"))

    if p.restarts > 0:
        findings.append(("ERROR", f"App restarted {p.restarts}x after crash — run 'crashes' for details"))

    if p.context_trims > 3:
        findings.append(("WARN", f"Context trimmed {p.context_trims}x — consider raising max_context_chars in config.toml"))
    elif p.context_trims > 0:
        findings.append(("INFO", f"Context trimmed {p.context_trims}x"))

    stats = _perf_stats(p.turns)
    if (s := stats["ttft"]) and s["avg"] > 10:
        findings.append(("WARN", f"High average TTFT ({s['avg']:.1f}s) — model may be loading from disk each turn"))
    if (s := stats["tokens_per_sec"]) and s["avg"] < 5:
        findings.append(("WARN", f"Low throughput ({s['avg']:.1f} tok/s) — system may be resource-constrained"))

    if args.json:
        print(json.dumps([{"level": lvl, "message": msg} for lvl, msg in findings], indent=2))
        return

    print(f"Diagnosis — {path.name}")
    print()
    if not findings:
        print("  No issues detected.")
        return
    tags = {"ERROR": "[!]", "WARN": "[~]", "INFO": "[i]"}
    for level, msg in findings:
        print(f"  {tags.get(level, '[ ]')} {msg}")


# ─── Entry point ─────────────────────────────────────────────────────────────
def main() -> None:
    parser = argparse.ArgumentParser(
        prog="log_parser.py",
        description="Talos log analysis tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--log-dir", metavar="DIR", help="Override log directory")

    sub = parser.add_subparsers(dest="command", metavar="COMMAND")

    def _add(name, help_text, with_file=False):
        p = sub.add_parser(name, help=help_text)
        if with_file:
            p.add_argument("file", nargs="?", metavar="FILE", help="Log file (default: most recent)")
        p.add_argument("--json", action="store_true", help="Output as JSON")
        return p

    _add("list",     "List all session logs")
    _add("summary",  "Session overview",              with_file=True)
    _add("perf",     "Performance metrics per turn",  with_file=True)
    _add("errors",   "Warnings and errors",           with_file=True)
    _add("crashes",  "List crash reports")
    _add("diagnose", "Diagnose issues in a session",  with_file=True)

    args = parser.parse_args()
    log_dir = _get_log_dir(args)

    if not log_dir.exists():
        print(f"Log directory not found: {log_dir}", file=sys.stderr)
        sys.exit(1)

    commands = {
        "list":     cmd_list,
        "summary":  cmd_summary,
        "perf":     cmd_perf,
        "errors":   cmd_errors,
        "crashes":  cmd_crashes,
        "diagnose": cmd_diagnose,
    }

    if args.command is None:
        args.json = False
        args.file = None
        cmd_summary(args, log_dir)
        return

    commands[args.command](args, log_dir)


if __name__ == "__main__":
    main()
