#!/usr/bin/env python3
"""Offline fixture for the Gemini CLI contract."""
import json
import os
import sys

with open(os.environ["FAKE_AGY_RECORD"], "a") as record:
    record.write(json.dumps({"args": sys.argv[1:], "cwd": os.getcwd()}) + "\n")
print(json.dumps({"type": "init", "session_id": "12345678-1234-4234-8234-123456789abc"}))
scenario = os.environ.get("FAKE_AGY_SCENARIO", "success")
if scenario == "quota":
    print("Individual quota reached. Resets in 0h10m0s", file=sys.stderr)
elif scenario == "error":
    print(json.dumps({"type": "result", "status": "error", "error": {"message": "fixture failure"}}))
else:
    print(json.dumps({"type": "step_update", "text": "fixture answer"}))
    print(json.dumps({"type": "tool_use", "tool_name": "fixture", "tool_id": "tool-1", "parameters": {}}))
    print(json.dumps({"type": "result", "status": "success", "usage": {"input_tokens": 7, "output_tokens": 3}}))
