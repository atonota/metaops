#!/usr/bin/env python3
"""Fake Claude CLI for pool tests. Behaviour comes from FAKE_SCENARIO."""
import json, os, sys, time

rec = os.environ.get("FAKE_RECORD")
if rec:
    with open(rec, "a") as fh:
        fh.write(json.dumps({
            "config_dir": os.environ.get("CLAUDE_CONFIG_DIR"),
            "args": sys.argv[1:],
            "memory_key_in_env": "MEMORY_API_KEY" in os.environ,
        }) + "\n")

if sys.argv[1:2] in (["--version"], ["-v"]):
    print("9.9.9 (Claude Code)")
    sys.exit(0)

scenario = os.environ.get("FAKE_SCENARIO", "ok")
delay = float(os.environ.get("FAKE_SLEEP", "0"))

def emit(obj):
    sys.stdout.write(json.dumps(obj) + "\n")
    sys.stdout.flush()

emit({"type": "system", "subtype": "init", "session_id": "s1"})
if delay:
    time.sleep(delay)

if scenario == "ok":
    emit({"type": "result", "subtype": "success", "is_error": False, "result": "tamam"})
    sys.exit(0)
if scenario == "text_mentions_limit":
    emit({"type": "assistant", "message": {"content": [{"type": "text", "text": "Note: usage limit reached on the vendor API."}]}})
    emit({"type": "result", "subtype": "success", "is_error": False, "result": "done"})
    sys.exit(0)
if scenario.startswith("limit:"):
    emit({"type": "result", "subtype": "success", "is_error": True, "result": scenario[len("limit:"):]})
    sys.exit(1)
if scenario == "auth":
    emit({"type": "result", "subtype": "success", "is_error": True, "result": "Invalid API key · Please run /login"})
    sys.exit(1)
if scenario == "hang":
    time.sleep(60)
    sys.exit(0)
sys.exit(2)
