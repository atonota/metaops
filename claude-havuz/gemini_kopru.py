"""Translate the Gemini CLI stream to Claude stream-json for Paperclip."""
import json
import re
import sys
import tempfile
from contextlib import contextmanager

MODEL = "gemini-4-carbon-high"
QUOTA = re.compile(r"individual quota reached|resource_exhausted|quota (?:exceeded|reached)", re.I)
RESET = re.compile(r"resets? in\s+(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?", re.I)


class UnsupportedClaudeOptions(ValueError):
    """Claude options whose behavior the Gemini bridge cannot preserve."""


@contextmanager
def command(binary, args, memory_config, state_dir, gemini_session=None):
    split = args.index("--") if "--" in args else len(args)
    options = args[:split]
    prompt = " ".join(args[split + 1:]) if split < len(args) else None
    instructions = []
    argv = [binary, "--model", MODEL, "--output-format", "stream-json", "--sandbox"]
    mcp_configs = [memory_config] if memory_config else []
    values = iter(options)
    for raw in values:
        flag, equals, value = raw.partition("=")
        if flag in ("--print", "-p", "--verbose") and not equals:
            continue
        if flag == "--dangerously-skip-permissions" and not equals:
            argv.append(flag)
            continue
        if flag == "--strict-mcp-config" and not equals:
            print("Gemini has no --strict-mcp-config equivalent; provider MCP settings still apply.",
                  file=sys.stderr)
            continue
        if flag not in ("--model", "--output-format", "--append-system-prompt-file",
                        "--append-system-prompt", "--mcp-config", "--add-dir",
                        "--max-turns", "--resume", "-r"):
            raise UnsupportedClaudeOptions
        value = value if equals else next(values, "")
        if not value or (not equals and value.startswith("-")):
            raise UnsupportedClaudeOptions
        if flag == "--output-format" and value != "stream-json":
            raise UnsupportedClaudeOptions
        if flag == "--add-dir":
            argv.extend((flag, value))
        elif flag == "--max-turns":
            if not re.fullmatch(r"[1-9][0-9]*", value):
                raise UnsupportedClaudeOptions
            print("Gemini has no --max-turns equivalent; the Claude turn limit does not apply.",
                  file=sys.stderr)
        elif flag in ("--resume", "-r"):
            if value == gemini_session:
                argv.extend(("--conversation", value))
            else:
                print("Claude history is unavailable; starting a new Gemini session.",
                      file=sys.stderr)
        elif flag == "--mcp-config":
            mcp_configs.append(value)
        elif flag == "--append-system-prompt-file":
            with open(value, encoding="utf-8") as file:
                instructions.append(file.read())
        elif flag == "--append-system-prompt":
            instructions.append(value)

    servers = {}
    for config in mcp_configs:
        if config.lstrip().startswith("{"):
            data = json.loads(config)
        else:
            with open(config, encoding="utf-8") as file:
                data = json.load(file)
        servers.update(data["mcpServers"])

    if prompt is None:
        prompt = sys.stdin.read()
    # Keep the cwd, inherited Git guard, and terminal sandbox.
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", dir=state_dir) as stdin:
        stdin.write("\n\n".join(instructions + [prompt]))
        stdin.seek(0)
        if not servers:
            yield argv, stdin
            return
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", dir=state_dir) as settings:
            json.dump({"mcpServers": servers}, settings)
            settings.flush()
            yield argv + ["--settings", settings.name], stdin


def result(message, error, session="", usage=None):
    event = {"type": "result", "subtype": "success", "is_error": error, "result": message}
    if session:
        event["session_id"] = session
    if usage is not None:
        event["usage"] = usage
    return event


def token_count(value):
    return value if type(value) is int and value >= 0 else 0


def translate(lines, emit, remember_session):
    session = ""
    error = ""
    terminal = False
    quota = False
    reset_seconds = None
    usage = None
    summary = []
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if not isinstance(event, dict):
            if QUOTA.search(line):
                quota = True
                reset_seconds = relative_reset(line) or reset_seconds
            elif re.match(r"^\s*(?:fatal|error)\s*:", line, re.I):
                error = "Gemini reported a command error"
            continue

        kind = event.get("type")
        if kind == "init" and isinstance(event.get("session_id"), str):
            session = event["session_id"]
            remember_session(session)
            emit({"type": "system", "subtype": "init", "session_id": session, "model": MODEL})
        elif kind in ("step_update", "message") and event.get("role", "assistant") == "assistant":
            text = event.get("text") or event.get("content")
            if isinstance(text, str) and text:
                summary.append(text)
                emit(assistant(session, {"type": "text", "text": text}))
        elif kind == "tool_use":
            emit(assistant(session, {"type": "tool_use", "id": event.get("tool_id"),
                                     "name": event.get("tool_name"), "input": event.get("parameters", {})}))
        elif kind == "tool_result":
            emit({"type": "user", "session_id": session, "message": {"role": "user", "content": [{
                "type": "tool_result", "tool_use_id": event.get("tool_id"),
                "content": event.get("output", ""), "is_error": event.get("status") == "error",
            }]}})
        elif kind in ("error", "result"):
            terminal = terminal or kind == "result"
            detail = event.get("error")
            status = event.get("status")
            if kind == "error" or detail or event.get("is_error") or status not in (None, "success", "ok"):
                error = str(detail.get("message") if isinstance(detail, dict) else detail or event.get("message")
                            or "Gemini failed")
                if QUOTA.search(error):
                    quota = True
                    reset_seconds = relative_reset(error) or reset_seconds
            raw = event.get("usage") or event.get("stats")
            if isinstance(raw, dict):
                cached = token_count(raw.get("cached_input_tokens", raw.get("cached")))
                usage = {
                    "input_tokens": max(0, token_count(raw.get("input_tokens")) - cached),
                    "output_tokens": token_count(raw.get("output_tokens")),
                    "cache_read_input_tokens": cached,
                }

    if not terminal and not error:
        error = "Gemini did not produce a result"
    return result(error or "".join(summary), bool(error or quota), session, usage), quota, reset_seconds


def assistant(session, content):
    return {"type": "assistant", "session_id": session, "message": {"role": "assistant", "content": [content]}}


def relative_reset(message):
    match = RESET.search(message)
    if not match:
        return None
    hours, minutes, seconds = (int(value or 0) for value in match.groups())
    return hours * 3600 + minutes * 60 + seconds
