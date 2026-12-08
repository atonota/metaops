"""Translate the Gemini CLI stream to Claude stream-json for Paperclip."""
import json
import re
import sys
import tempfile
from contextlib import contextmanager

import os
import time

# The Antigravity CLI serves Claude Opus 5.5 and Gemini 4 Carbon under separate
# quotas. Owner's decisions, 4 December 2026: when every Claude subscription is
# full, agents use both. Coordination roles try Gemini first and the other roles
# try Claude first, so the load is shared. A model whose quota is reached gets a
# "kopru-<model>.dolu" stamp and the next model is used until that time.
# CLAUDE_HAVUZ_KOPRU_MODEL forces one model.
MODELS = ("claude-opus-5-5-high", "gemini-4-carbon-high")
# Owner decision 2026-12-05: default personal account is forbidden.
# The second account (turksab.yonetim@gmail.com, Ultra) lives in its own HOME.
# Only the explicitly allowed account may be selected.
ACCOUNTS = (("yonetim", "/Users/w6x/.config/claude-denetim/agy-hesaplar/yonetim"),)
MODEL = MODELS[0]
ACCOUNT = ACCOUNTS[0][0]
ACCOUNT_HOME = ACCOUNTS[0][1]


def quota_stamp(state_dir, model, account=None):
    return os.path.join(state_dir, "kopru-%s-%s.dolu" % (account or ACCOUNT, model))


def _open(state_dir, account, model, now):
    try:
        with open(quota_stamp(state_dir, model, account)) as fh:
            return float(fh.read().strip() or 0) <= now
    except (OSError, ValueError):
        return True


def session_account(state_dir, gemini_session):
    """Account that created a resumable bridge session. Older markers are empty: karacai."""
    try:
        with open(os.path.join(state_dir, "gemini-oturumlar", gemini_session)) as fh:
            name = fh.read().strip()
    except (OSError, TypeError):
        name = ""
    return name or "karacai"


def choose(state_dir, role=None, only_account=None):
    """(account, home, model) for the next bridge run.

    Coordination roles try Gemini first, the other roles Claude first. Within a
    model the accounts are shuffled so the load is shared. A pair whose quota is
    stamped as reached is skipped until that time.
    """
    import random
    forced = os.environ.get("CLAUDE_HAVUZ_KOPRU_MODEL")
    models = [forced] if forced else (
        list(reversed(MODELS)) if role == "koordinasyon" else list(MODELS))
    if only_account is not None and only_account not in {a[0] for a in ACCOUNTS}:
        raise DisabledAccountSession("Account removed by owner policy; session cannot resume")
    accounts = [acc for acc in ACCOUNTS if only_account in (None, acc[0])]
    random.shuffle(accounts)
    now = time.time()
    for model in models:
        for name, home in accounts:
            if _open(state_dir, name, model, now):
                return name, home, model
    return accounts[0][0], accounts[0][1], models[0]


def any_open(state_dir):
    now = time.time()
    return any(_open(state_dir, name, model, now) for name, _ in ACCOUNTS for model in MODELS)


def choose_model(state_dir, role=None):
    return choose(state_dir, role)[2]


QUOTA = re.compile(r"individual quota reached|resource_exhausted|quota (?:exceeded|reached)", re.I)
RESET = re.compile(r"resets? in\s+(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?", re.I)


class DisabledAccountSession(ValueError):
    """An old session belongs to an account the owner disabled."""


class UnsupportedClaudeOptions(ValueError):
    """Claude options whose behavior the Gemini bridge cannot preserve."""


@contextmanager
def command(binary, args, state_dir, gemini_session=None, role=None, read_prompt=None):
    """read_prompt returns the stdin prompt when the caller already consumed stdin."""
    global MODEL, ACCOUNT, ACCOUNT_HOME
    # A resumed conversation only exists in the account that started it.
    only = session_account(state_dir, gemini_session) if gemini_session else None
    ACCOUNT, ACCOUNT_HOME, MODEL = choose(state_dir, role, only)
    split = args.index("--") if "--" in args else len(args)
    options = args[:split]
    prompt = " ".join(args[split + 1:]) if split < len(args) else None
    instructions = []
    argv = [binary, "--model", MODEL, "--input-format", "stream-json",
            "--output-format", "stream-json", "--sandbox"]
    settings_data = {}
    values = iter(options)
    for raw in values:
        flag, equals, value = raw.partition("=")
        if flag in ("--print", "-p", "--verbose") and not equals:
            continue
        if flag == "--dangerously-skip-permissions" and not equals:
            argv.extend(("--mode", "auto"))
            settings_data["toolPermission"] = "request-review"
            print("Gemini uses sandboxed auto mode instead of unrestricted tool approval.",
                  file=sys.stderr)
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
            print("Gemini cannot load per-run Claude MCP config; provider MCP settings still apply.",
                  file=sys.stderr)
        elif flag == "--append-system-prompt-file":
            with open(value, encoding="utf-8") as file:
                instructions.append(file.read())
        elif flag == "--append-system-prompt":
            instructions.append(value)

    if prompt is None:
        prompt = read_prompt() if read_prompt else sys.stdin.read()
    # Keep the cwd, inherited Git guard, and terminal sandbox.
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", dir=state_dir) as stdin:
        message = {"event": "user", "message": {"content": "\n\n".join(instructions + [prompt])}}
        stdin.write(json.dumps(message) + "\n")
        stdin.seek(0)
        if not settings_data:
            yield argv, stdin
            return
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", dir=state_dir) as settings:
            json.dump(settings_data, settings)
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


def stream_events(event):
    """Normalize Antigravity envelopes and retain support for flat events."""
    kind = event.get("event")
    if kind == "init":
        yield {"type": "init", "session_id": event.get("conversation_id")}
    elif kind == "result" and isinstance(event.get("result"), dict):
        result = event["result"]
        status = result.get("status")
        yield {**result, "type": kind, "status": status.lower() if isinstance(status, str) else status}
    elif kind == "step_update" and isinstance(event.get("step_update"), dict):
        step = event["step_update"]
        if step.get("step_type") == "agent_response":
            yield {"type": kind, "text": step.get("text_delta")}
        if step.get("step_type") == "tool" and step.get("state") == "DONE":
            info = step.get("tool_info")
            if isinstance(info, dict):
                tool_id = "agy-step-%s" % step.get("step_index")
                yield {"type": "tool_use", "tool_id": tool_id, "tool_name": info.get("name"),
                       "parameters": info.get("parameters", {})}
                yield {"type": "tool_result", "tool_id": tool_id,
                       "status": "error" if info.get("error") else "success",
                       "output": info.get("output") or info.get("error") or ""}
    elif not kind:
        yield event


def decoded_events(lines):
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            event = None
        if isinstance(event, dict):
            yield from stream_events(event)
        else:
            yield line


def translate(lines, emit, remember_session):
    session = ""
    error = ""
    terminal = False
    quota = False
    reset_seconds = None
    usage = None
    summary = []
    response = ""
    for event in decoded_events(lines):
        if isinstance(event, str):
            if QUOTA.search(event):
                quota = True
                reset_seconds = relative_reset(event) or reset_seconds
            elif re.match(r"^\s*(?:fatal|error)\s*:", event, re.I):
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
            if kind == "result" and isinstance(event.get("response"), str):
                response = event["response"]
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
                cached = token_count(raw.get("cached_input_tokens", raw.get("cache_read_tokens", raw.get("cached"))))
                input_tokens = token_count(raw.get("input_tokens"))
                if "cache_read_tokens" not in raw:
                    input_tokens = max(0, input_tokens - cached)
                usage = {
                    "input_tokens": input_tokens,
                    "output_tokens": token_count(raw.get("output_tokens")),
                    "cache_read_input_tokens": cached,
                }

    if not terminal and not error:
        error = "Gemini did not produce a result"
    return result(error or response or "".join(summary), bool(error or quota), session, usage), quota, reset_seconds


def assistant(session, content):
    return {"type": "assistant", "session_id": session, "message": {"role": "assistant", "content": [content]}}


def relative_reset(message):
    match = RESET.search(message)
    if not match:
        return None
    hours, minutes, seconds = (int(value or 0) for value in match.groups())
    return hours * 3600 + minutes * 60 + seconds
