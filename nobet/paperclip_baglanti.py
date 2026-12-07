#!/usr/bin/env python3
"""Shared connection code for the duty scripts (nobet).

All paths and addresses come from the environment:

  PAPERCLIP_API        Paperclip API base (default http://127.0.0.1:3100/api).
                       The scripts send no credential. Local Paperclip runs in
                       local_trusted mode and treats such calls as the board
                       (SecOps decision, AJA-4268).
  PAPERCLIP_DB_URL     Postgres connection string. Required for database reads.
                       No duty step needs it; the dead-run step reads the API
                       when it is not set (AJA-5024).
                       It is never written to the repository, a log or argv.
  PAPERCLIP_PG_MODULE  Path of the node "pg" module. Required for database reads.
                       No folder is searched (same rule as
                       orkestrator/olu_calisma_kapat.cjs).
  NOBET_DURUM_DIR      Folder for state, lock and log files
                       (default ~/.config/claude-denetim/nobet).
  NOBET_YUK_SINIR      1-minute load at which no request is sent (default 36).

Database access is read only: only one SELECT (or WITH ... SELECT) per call,
values are passed as parameters ($1, $2, ...) and the query runs inside a
READ ONLY transaction that is rolled back. Writes go through the Paperclip API.
"""
import json
import os
import re
import subprocess
import time
import urllib.error
import urllib.request

DEFAULT_API = "http://127.0.0.1:3100/api"
DEFAULT_DURUM = os.path.join("~", ".config", "claude-denetim", "nobet")

# The query text and its parameters travel on stdin; the URL travels in the environment.
_NODE = r"""
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
const { Client } = require(input.module);
(async () => {
  const c = new Client({ connectionString: process.env.PAPERCLIP_DB_URL, statement_timeout: 15000 });
  await c.connect();
  try {
    await c.query('BEGIN READ ONLY');
    const r = await c.query(input.query, input.params);
    console.log(JSON.stringify(r.rows));
    await c.query('ROLLBACK');
  } finally {
    await c.end();
  }
})().catch((e) => { console.error(e.message); process.exit(1); });
"""

_WRITE_WORDS = re.compile(
    r"\b(insert|update|delete|merge|upsert|truncate|drop|alter|create|grant|revoke|copy|call|do|"
    r"vacuum|reindex|cluster|lock|set|reset|notify|listen|prepare|execute|refresh|comment)\b"
    r"|pg_terminate_backend|pg_cancel_backend|pg_reload_conf|set_config|nextval|setval|lo_",
    re.I)


def api_base():
    return os.environ.get("PAPERCLIP_API") or DEFAULT_API


def durum_dir():
    path = os.path.expanduser(os.environ.get("NOBET_DURUM_DIR") or DEFAULT_DURUM)
    os.makedirs(path, mode=0o700, exist_ok=True)
    return path


def load_limit():
    return float(os.environ.get("NOBET_YUK_SINIR") or 36)


def load_average():
    return os.getloadavg()[0]


def wait_for_load(load=None, sleep=None, tries=40, pause=15):
    """True once the 1-minute load is under the limit; False after all tries."""
    load = load or load_average
    sleep = sleep or time.sleep
    limit = load_limit()
    for attempt in range(tries):
        if load() < limit:
            return True
        if attempt + 1 < tries:
            if attempt == 0:
                log("Yük yüksek. Yükün düşmesi bekleniyor.")
            sleep(pause)
    return False


def log(text):
    """Print a line and append it with a time stamp to the duty log."""
    print(text, flush=True)
    path = os.path.join(durum_dir(), "nobet.log")
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(time.strftime("%Y-%m-%d %H:%M:%S ") + text + "\n")


def get(path, timeout=40):
    """GET decoded JSON without logging response bodies or credentials."""
    try:
        with urllib.request.urlopen(api_base() + path, timeout=timeout) as res:
            return res.status, json.load(res)
    except urllib.error.HTTPError as err:
        with err:
            return err.code, None


def _send(method, path, body):
    data = json.dumps(body if body is not None else {}).encode()
    req = urllib.request.Request(api_base() + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=40) as res:
            raw = res.read()
            return res.status, json.loads(raw or b"{}")
    except urllib.error.HTTPError as err:
        return err.code, {"error": err.read()[:200].decode(errors="replace")}


def post(path, body=None):
    """POST to the Paperclip API. Returns (status, decoded JSON body)."""
    return _send("POST", path, body)


def patch(path, body):
    """PATCH a Paperclip record. Returns (status, decoded JSON body)."""
    return _send("PATCH", path, body)


def find_pg_module():
    configured = os.environ.get("PAPERCLIP_PG_MODULE")
    if not configured:
        raise RuntimeError("PAPERCLIP_PG_MODULE is not set; the pg module path is required")
    return configured


def check_read_only(query):
    """Raise ValueError unless the query is a single read-only SELECT."""
    text = query.strip().rstrip(";").strip()
    head = text.split(None, 1)[0].lower() if text else ""
    if head not in ("select", "with"):
        raise ValueError("only SELECT queries are allowed")
    if ";" in text:
        raise ValueError("only one statement is allowed")
    stripped = re.sub(r"'(?:[^']|'')*'", "''", text)  # ignore words inside string literals
    if _WRITE_WORDS.search(stripped):
        raise ValueError("query contains a write keyword")


def sql(query, params=()):
    """Run one read-only query and return its rows as a list of dicts."""
    check_read_only(query)
    if not os.environ.get("PAPERCLIP_DB_URL"):
        raise RuntimeError("PAPERCLIP_DB_URL is not set; the database cannot be read")
    payload = json.dumps({"module": find_pg_module(), "query": query, "params": list(params)})
    out = subprocess.run(["node", "-e", _NODE], input=payload, capture_output=True, text=True, timeout=40)
    if out.returncode != 0:
        raise RuntimeError(out.stderr.strip()[:300] or "database query failed")
    return json.loads(out.stdout or "[]")
