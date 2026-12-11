#!/usr/bin/env python3
"""Tests for paperclip/run.sh, the supervisor entry point for the Paperclip server.

A fake `npx` stands in for the real server. It records its arguments and
environment, then listens on the port like the server would.
Run: python3 -I -m unittest discover -s paperclip/tests
"""
import json
import os
import socket
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RUN_SH = os.path.join(os.path.dirname(HERE), "run.sh")

FAKE_NPX = """#!/bin/sh
exec python3 -I - "$@" <<'PY'
import json, os, sys, http.server
with open(os.environ["FAKE_RECORD"], "w") as fh:
    json.dump({"args": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd()}, fh)
port = int(os.environ["PAPERCLIP_PORT"])

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        self.send_response(200 if self.path == "/api/health" else 404)
        self.end_headers()

    def do_POST(self):
        status = int(os.environ.get("FAKE_CANCEL_STATUS", "200"))
        with open(os.environ["FAKE_RECORD"] + ".cancels", "a") as fh:
            fh.write(self.path + "\\n")
        self.send_response(status)
        self.end_headers()

http.server.HTTPServer(("127.0.0.1", port), Handler).serve_forever()
PY
"""


# Stands in for the `pg` package. The dead-run query (heartbeat_runs) gets
# FAKE_RUNS; the stuck-pausing query (agents) gets FAKE_PAUSING. Both default to
# an empty list, so a test that sets only one is not disturbed by the other.
FAKE_PG = """
const fs = require('fs');
class Client {
  async connect() { if (process.env.FAKE_PG_FAIL) throw new Error('database is down'); }
  async query(text) {
    if (text && text.indexOf('heartbeat_runs') !== -1)
      return { rows: JSON.parse(process.env.FAKE_RUNS || '[]') };
    if (text && text.indexOf('update agents') !== -1) {
      fs.appendFileSync(process.env.FAKE_PAUSING_LOG || '/dev/null', 'UPDATE\\n');
      return { rows: JSON.parse(process.env.FAKE_PAUSING || '[]') };
    }
    if (text && text.indexOf('from agents') !== -1)
      return { rows: JSON.parse(process.env.FAKE_PAUSING || '[]') };
    return { rows: [] };
  }
  async end() {}
}
module.exports = { Client };
"""


def dead_pid():
    proc = subprocess.Popen(["true"])
    proc.wait()
    return proc.pid


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for(predicate, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(0.1)
    return False


class RunScript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.record = os.path.join(self.tmp.name, "record.json")
        self.npx = os.path.join(self.tmp.name, "npx")
        with open(self.npx, "w") as fh:
            fh.write(FAKE_NPX)
        os.chmod(self.npx, 0o755)
        self.port = free_port()
        self.procs = []
        self.fake_pg = os.path.join(self.tmp.name, "fakepg")
        os.mkdir(self.fake_pg)
        with open(os.path.join(self.fake_pg, "index.js"), "w") as fh:
            fh.write(FAKE_PG)
        self.cancels = self.record + ".cancels"

    def tearDown(self):
        for proc in self.procs:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        self.tmp.cleanup()

    def env(self, **extra):
        env = {
            "PATH": os.environ["PATH"],
            "HOME": self.tmp.name,
            "PAPERCLIP_PORT": str(self.port),
            "PAPERCLIP_VERSION": "9.9.9",
            "PAPERCLIP_NPX": self.npx,
            "PAPERCLIP_WAIT_SECONDS": "1",
            "FAKE_RECORD": self.record,
            # Keep every test away from the live database.
            "PAPERCLIP_DB_URL": "postgres://fake.invalid:%d/db" % free_port(),
            "PAPERCLIP_PG_MODULE": self.fake_pg,
        }
        env.update(extra)
        return env

    def start(self, env):
        proc = subprocess.Popen(["/bin/sh", RUN_SH], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.procs.append(proc)
        return proc

    def recorded(self):
        with open(self.record) as fh:
            return json.load(fh)

    def test_01_starts_pinned_version_when_port_is_free(self):
        self.start(self.env())
        self.assertTrue(wait_for(lambda: os.path.exists(self.record), 8), "server command was not started")
        self.assertEqual(self.recorded()["args"], ["-y", "--prefer-offline", "paperclipai@9.9.9", "run"])

    def test_02_waits_while_another_server_holds_the_port(self):
        holder = socket.socket()
        holder.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        holder.bind(("127.0.0.1", self.port))
        holder.listen(5)
        try:
            self.start(self.env())
            time.sleep(2.5)
            self.assertFalse(os.path.exists(self.record), "second server started while the port was in use")
        finally:
            holder.close()
        self.assertTrue(wait_for(lambda: os.path.exists(self.record), 8), "server did not start after the port was freed")

    def test_03_loads_settings_from_env_file_and_does_not_leak_session_variables(self):
        env_file = os.path.join(self.tmp.name, "paperclip.env")
        with open(env_file, "w") as fh:
            fh.write("PAPERCLIP_TELEMETRY_DISABLED=1\nGIT_EDITOR=true\n")
        env = self.env(PAPERCLIP_ENV_FILE=env_file, CLAUDE_CODE_SESSION_ID="leak", CLAUDECODE="1",
                       CLAUDE_CODE_SDK_HAS_HOST_AUTH_REFRESH="1", CLAUDE_EFFORT="xhigh")
        self.start(env)
        self.assertTrue(wait_for(lambda: os.path.exists(self.record), 8))
        seen = self.recorded()["env"]
        self.assertEqual(seen.get("PAPERCLIP_TELEMETRY_DISABLED"), "1")
        self.assertEqual(seen.get("GIT_EDITOR"), "true")
        leaked = sorted(k for k in seen if k == "CLAUDECODE" or k.startswith("CLAUDE_CODE_"))
        self.assertEqual(leaked, [], "session variables reached the server")
        self.assertEqual(seen.get("CLAUDE_EFFORT"), "xhigh", "an explicit effort setting must be kept")

    def test_04_runs_from_the_configured_working_directory(self):
        workdir = os.path.join(self.tmp.name, "work")
        os.mkdir(workdir)
        self.start(self.env(PAPERCLIP_WORKDIR=workdir))
        self.assertTrue(wait_for(lambda: os.path.exists(self.record), 8))
        self.assertEqual(os.path.realpath(self.recorded()["cwd"]), os.path.realpath(workdir))

    def test_05_fails_clearly_without_a_version(self):
        env = self.env()
        del env["PAPERCLIP_VERSION"]
        proc = self.start(env)
        out, _ = proc.communicate(timeout=10)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("PAPERCLIP_VERSION", out.decode())
        self.assertFalse(os.path.exists(self.record))

    def cancelled(self):
        if not os.path.exists(self.cancels):
            return []
        with open(self.cancels) as fh:
            return fh.read().split()

    def test_06_closes_runs_without_a_process_and_keeps_live_ones(self):
        runs = [
            {"id": "dead-1", "name": "Ajan A", "pid": dead_pid(), "age": 5},
            {"id": "live-1", "name": "Ajan B", "pid": os.getpid(), "age": 99999},
        ]
        self.start(self.env(FAKE_RUNS=json.dumps(runs)))
        self.assertTrue(wait_for(lambda: self.cancelled(), 15), "dead run was not cancelled")
        time.sleep(1)
        self.assertEqual(self.cancelled(), ["/api/heartbeat-runs/dead-1/cancel"])

    def assert_server_survives(self, proc):
        self.assertTrue(wait_for(lambda: os.path.exists(self.record), 8), "server did not start")
        time.sleep(3)
        self.assertIsNone(proc.poll(), "server stopped after a failed recovery")

    def test_07_failed_cancel_does_not_stop_the_server_and_is_logged(self):
        runs = [{"id": "dead-2", "name": "Ajan C", "pid": dead_pid(), "age": 5}]
        proc = self.start(self.env(FAKE_RUNS=json.dumps(runs), FAKE_CANCEL_STATUS="500"))
        self.assert_server_survives(proc)
        self.assertEqual(self.cancelled(), ["/api/heartbeat-runs/dead-2/cancel"])
        proc.terminate()
        out, _ = proc.communicate(timeout=10)
        self.assertIn("recovery failed", out.decode())

    def test_08_unreachable_database_does_not_stop_the_server(self):
        proc = self.start(self.env(FAKE_PG_FAIL="1"))
        self.assert_server_survives(proc)
        proc.terminate()
        out, _ = proc.communicate(timeout=10)
        self.assertIn("database is down", out.decode())

    def test_10_keeps_runs_started_by_the_new_server(self):
        runs = [
            {"id": "old-dead", "name": "Ajan D", "pid": dead_pid(), "age": 5, "started": int(time.time()) - 60},
            {"id": "new-dead", "name": "Ajan E", "pid": dead_pid(), "age": 0, "started": int(time.time()) + 3600},
        ]
        self.start(self.env(FAKE_RUNS=json.dumps(runs)))
        self.assertTrue(wait_for(lambda: self.cancelled(), 15), "old dead run was not cancelled")
        time.sleep(1)
        self.assertEqual(self.cancelled(), ["/api/heartbeat-runs/old-dead/cancel"])

    def test_09_missing_recovery_script_does_not_stop_the_server(self):
        proc = self.start(self.env(PAPERCLIP_RECOVER_SCRIPT=os.path.join(self.tmp.name, "yok.cjs")))
        self.assert_server_survives(proc)

    def test_11_recovers_an_agent_stuck_in_pausing(self):
        # Rule L-2: once the server answers, run.sh runs the pausing recovery,
        # which issues the lifecycle reset UPDATE against the database.
        pausing_log = os.path.join(self.tmp.name, "pausing.log")
        agents = [{"name": "Team B PO", "attempts": 5000}]
        self.start(self.env(FAKE_PAUSING=json.dumps(agents),
                            FAKE_PAUSING_LOG=pausing_log))
        self.assertTrue(
            wait_for(lambda: os.path.exists(pausing_log), 15),
            "stuck pausing agent was not recovered",
        )

    def test_12_missing_pausing_script_does_not_stop_the_server(self):
        proc = self.start(self.env(PAPERCLIP_PAUSING_SCRIPT=os.path.join(self.tmp.name, "yok.cjs")))
        self.assert_server_survives(proc)


if __name__ == "__main__":
    unittest.main()
