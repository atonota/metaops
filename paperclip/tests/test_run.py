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
python3 -I - "$@" <<'PY'
import json, os, sys, http.server
with open(os.environ["FAKE_RECORD"], "w") as fh:
    json.dump({"args": sys.argv[1:], "env": dict(os.environ), "cwd": os.getcwd()}, fh)
port = int(os.environ["PAPERCLIP_PORT"])
http.server.HTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler).serve_forever()
PY
"""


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


if __name__ == "__main__":
    unittest.main()
