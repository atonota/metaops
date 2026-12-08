"""Run the Claude pool for a Codex caller and translate its stream to Codex JSONL.

Paperclip's codex_local adapter reads only Codex events (parse.js, 2026.1117.0):
item.completed/agent_message for the summary and turn.completed/turn.failed for
the end and the usage. The Claude pool writes Claude stream-json, also when it
runs Gemini. This bridge translates the agent messages, the final result and the
usage. It never writes thread.started: the Claude session must not be saved as a
Codex thread, so every fallback run starts a new session.
"""
import json
import os
import re
import signal
import subprocess
import sys

# Limit texts of the pool (Claude) and of the Gemini bridge.
QUOTA = re.compile(r"hit your (?:[\w-]+ )?limit|usage limit|out of (?:extra )?usage"
                   r"|quota (?:reached|exceeded)|resource_exhausted", re.I)
ALL_FULL_EXIT = 75  # claude-havuz: every Claude account is full
BYPASS = "--dangerously-bypass-approvals-and-sandbox"
FLAGS = {"--json", "--search", "--skip-git-repo-check", BYPASS}
VALUE_FLAGS = {"-c", "--config", "-m", "--model"}


class UnsupportedCodexOptions(ValueError):
    """Codex options whose meaning the bridge does not know."""


def claude_args(codex_args):
    """Claude options for the Codex options the codex_local adapter passes.

    The Codex model, config overrides and "resume <thread>" are dropped. The
    prompt must come on stdin ("-" or nothing), as the adapter sends it.
    """
    args = [a for a in codex_args if a != "--search"]
    if args[:1] != ["exec"]:
        raise UnsupportedCodexOptions("only 'codex exec' is supported")
    out = ["--print", "--output-format", "stream-json", "--verbose"]
    values = iter(args[1:])
    for arg in values:
        flag, equals, _ = arg.partition("=")
        if arg == BYPASS:
            out.append("--dangerously-skip-permissions")
        elif arg in FLAGS or arg == "-" or (equals and flag in VALUE_FLAGS):
            continue
        elif arg in VALUE_FLAGS or arg == "resume":
            if next(values, None) is None:
                raise UnsupportedCodexOptions("%s needs a value" % arg)
        else:
            raise UnsupportedCodexOptions("unknown Codex option: %s" % arg)
    return out


def _count(value):
    return value if type(value) is int and value >= 0 else 0


def _message(number, text):
    return {"type": "item.completed",
            "item": {"id": "item_%d" % number, "type": "agent_message", "text": text}}


def translate(lines, emit):
    """Write Codex events for Claude stream-json lines. Returns what the result said."""
    durum = {"sonuc": False, "hata": False, "kota": False}
    count = 0
    last = None
    started = False
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if not started:
            started = True
            emit({"type": "turn.started"})
        kind = event.get("type")
        if kind == "assistant":
            message = event.get("message")
            blocks = message.get("content") if isinstance(message, dict) else None
            for block in blocks if isinstance(blocks, list) else []:
                text = block.get("text") if isinstance(block, dict) and block.get("type") == "text" else None
                if isinstance(text, str) and text.strip():
                    last = text
                    emit(_message(count, text))
                    count += 1
        elif kind == "result":
            durum["sonuc"] = True
            text = event.get("result") if isinstance(event.get("result"), str) else ""
            raw = event.get("usage") if isinstance(event.get("usage"), dict) else {}
            cached = _count(raw.get("cache_read_input_tokens"))
            usage = {
                # Codex counts cache hits inside input_tokens.
                "input_tokens": _count(raw.get("input_tokens")) + cached
                + _count(raw.get("cache_creation_input_tokens")),
                "cached_input_tokens": cached,
                "output_tokens": _count(raw.get("output_tokens")),
            }
            if event.get("is_error"):
                durum["hata"] = True
                durum["kota"] = bool(QUOTA.search(text))
                emit({"type": "turn.failed", "usage": usage,
                      "error": {"message": text or "Claude failed"}})
            else:
                if text.strip() and text != last:
                    emit(_message(count, text))
                    count += 1
                emit({"type": "turn.completed", "usage": usage})
    return durum


def run(pool, codex_args, env=None):
    """Run the pool with the caller's stdin. Returns (exit code, every provider is full)."""
    env = dict(os.environ if env is None else env)
    env["CLAUDE_HAVUZ_GEMINI"] = "1"  # a full Claude pool continues on Gemini
    child = subprocess.Popen([pool, *claude_args(codex_args)], env=env,
                             stdout=subprocess.PIPE, text=True, encoding="utf-8")

    def forward(signum, _frame):
        try:
            child.send_signal(signum)
        except OSError:
            pass

    old = {s: signal.signal(s, forward) for s in (signal.SIGTERM, signal.SIGINT)}

    def emit(event):
        sys.stdout.write(json.dumps(event, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    try:
        durum = translate(child.stdout, emit)
        code = child.wait()
    finally:
        for signum, handler in old.items():
            signal.signal(signum, handler)
    if code < 0:
        code = 128 - code
    if code == 0 and (durum["hata"] or not durum["sonuc"]):
        code = 1
    return code, code == ALL_FULL_EXIT or durum["kota"]
