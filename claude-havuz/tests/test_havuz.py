"""Tests for the Claude account pool (claude-havuz).

Run: python3 -m unittest discover -s tests
HAVUZ_BIN selects the implementation under test (default: ../claude).
"""
import json
import os
import select
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover
    ZoneInfo = None

HERE = os.path.dirname(os.path.abspath(__file__))
HAVUZ = os.environ.get("HAVUZ_BIN", os.path.join(HERE, "..", "claude"))
FAKE = os.path.join(HERE, "sahte_claude.py")
TZ = "Europe/Istanbul"
PAPERCLIP_PARSE = os.environ.get("PAPERCLIP_CLAUDE_PARSE_JS", "")


class Pool(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="havuz-test-")
        self.dir = os.path.join(self.root, "havuz")
        self.accounts = os.path.join(self.root, "accounts")
        self.tmp = os.path.join(self.root, "tmp")
        os.makedirs(os.path.join(self.dir, "durum"))
        os.makedirs(self.tmp)
        for n in ("02", "03", "04", "05", "06"):
            os.makedirs(os.path.join(self.accounts, n, "projects", "p"))
        self.record = os.path.join(self.root, "record.jsonl")
        self.env = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": self.root,
            "TMPDIR": self.tmp,
            "TZ": TZ,
            "CLAUDE_HAVUZ_TZ": TZ,
            "CLAUDE_HAVUZ_DIR": self.dir,
            "CLAUDE_GERCEK_BIN": FAKE,
            "CLAUDE_HESAP_KOK": self.accounts,
            "CLAUDE_HAVUZ_HESAPLAR": "02 03 04",
            "MEMORY_HOME": os.path.join(self.root, "bellek-yok"),
            "FAKE_RECORD": self.record,
        }

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    # helpers
    def run_pool(self, *args, scenario="ok", extra=None, timeout=30):
        env = dict(self.env, FAKE_SCENARIO=scenario)
        env.update(extra or {})
        return subprocess.run([HAVUZ, *args], env=env, capture_output=True, text=True, timeout=timeout)

    def records(self):
        if not os.path.exists(self.record):
            return []
        with open(self.record) as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def used_accounts(self):
        return [os.path.basename(r["config_dir"] or "01") for r in self.records()]

    def mark(self, name, seconds=3600):
        with open(os.path.join(self.dir, "durum", name + ".dolu"), "w") as fh:
            fh.write(str(int(time.time()) + seconds))

    def marker(self, name):
        p = os.path.join(self.dir, "durum", name)
        if not os.path.exists(p):
            return None
        with open(p) as fh:
            return int(fh.read().strip())

    def next_clock(self, hour, days=0):
        now = datetime.now(ZoneInfo(TZ))
        t = now.replace(hour=hour, minute=0, second=0, microsecond=0) + timedelta(days=days)
        if days == 0 and t <= now:
            t += timedelta(days=1)
        return t

    # tests
    def test_01_all_blocked_emits_claude_style_limit_result(self):
        for n in ("02", "03", "04"):
            self.mark(n)
        p = self.run_pool("--print", "--output-format", "stream-json", "--model", "claude-fable-5-2", "--", "x")
        self.assertNotEqual(p.returncode, 0)
        last = json.loads(p.stdout.strip().splitlines()[-1])
        self.assertEqual(last.get("type"), "result")
        self.assertTrue(last.get("is_error"))
        self.assertRegex(last.get("result", ""), r"You've hit your limit · resets \d{1,2}(:\d{2})?(am|pm) \(Europe/Istanbul\)")

    @unittest.skipUnless(PAPERCLIP_PARSE, "Paperclip parse.js path not given")
    def test_02_paperclip_reads_all_blocked_result_as_quota_with_retry_time(self):
        for n in ("02", "03", "04"):
            self.mark(n)
        p = self.run_pool("--print", "--output-format", "stream-json", "--model", "claude-fable-5-2", "--", "x")
        msg = json.loads(p.stdout.strip().splitlines()[-1])["result"]
        js = (
            "import {extractClaudeRetryNotBefore,isClaudeProviderQuotaError} from %s;"
            "const i={parsed:null,stdout:'',stderr:'',errorMessage:process.argv[1]};"
            "const r=extractClaudeRetryNotBefore(i);"
            "console.log(JSON.stringify({q:isClaudeProviderQuotaError(i),r:r?r.toISOString():null}));"
        ) % json.dumps(PAPERCLIP_PARSE)
        out = subprocess.run(["node", "--input-type=module", "-e", js, msg], capture_output=True, text=True)
        res = json.loads(out.stdout)
        self.assertTrue(res["q"])
        self.assertIsNotNone(res["r"])

    def test_03_weekly_limit_marks_until_real_reset(self):
        target = self.next_clock(4, days=2)
        msg = "You've hit your weekly limit · resets %s %d at 4am (Europe/Istanbul)" % (target.strftime("%b"), target.day)
        self.run_pool("--print", "--model", "claude-fable-5-2", scenario="limit:" + msg,
                      extra={"CLAUDE_HAVUZ_HESAPLAR": "02"})
        got = self.marker("02.dolu")
        self.assertIsNotNone(got)
        self.assertLess(abs(got - target.timestamp()), 600)

    def test_04_five_hour_limit_marks_until_clock(self):
        target = self.next_clock(3)
        msg = "You've hit your 5-hour limit · resets 3am (Europe/Istanbul)"
        self.run_pool("--print", "--model", "claude-fable-5-2", scenario="limit:" + msg,
                      extra={"CLAUDE_HAVUZ_HESAPLAR": "02"})
        got = self.marker("02.dolu")
        self.assertIsNotNone(got)
        self.assertLess(abs(got - target.timestamp()), 600)

    def test_05_limit_after_long_run_is_still_marked(self):
        msg = "You've hit your 5-hour limit · resets 3am (Europe/Istanbul)"
        self.run_pool("--print", "--model", "claude-fable-5-2", scenario="limit:" + msg,
                      extra={"CLAUDE_HAVUZ_HESAPLAR": "02", "FAKE_SLEEP": "1.5",
                             "CLAUDE_HAVUZ_SINIR_PENCERE": "1"})
        self.assertIsNotNone(self.marker("02.dolu"))

    def test_06_agent_text_mentioning_limit_does_not_mark(self):
        self.run_pool("--print", "--model", "claude-fable-5-2", scenario="text_mentions_limit",
                      extra={"CLAUDE_HAVUZ_HESAPLAR": "02"})
        self.assertIsNone(self.marker("02.dolu"))
        self.assertFalse([f for f in os.listdir(os.path.join(self.dir, "durum")) if f.startswith("02-")])

    def test_07_auth_failure_skips_account_next_time(self):
        self.run_pool("--print", "--model", "claude-fable-5-2", scenario="auth",
                      extra={"CLAUDE_HAVUZ_HESAPLAR": "02 03"})
        self.run_pool("--print", "--model", "claude-fable-5-2", extra={"CLAUDE_HAVUZ_HESAPLAR": "02 03"})
        self.assertEqual(self.used_accounts(), ["02", "03"])

    def test_08_load_is_spread_across_free_accounts(self):
        for _ in range(6):
            self.run_pool("--print", "--model", "claude-fable-5-2")
        used = self.used_accounts()
        self.assertEqual(sorted(set(used)), ["02", "03", "04"])
        self.assertTrue(all(used.count(a) == 2 for a in ("02", "03", "04")), used)

    def test_09_resume_stays_on_session_account(self):
        open(os.path.join(self.accounts, "04", "projects", "p", "sess-77.jsonl"), "w").close()
        self.run_pool("--print", "--model", "claude-fable-5-2")  # some load elsewhere
        self.run_pool("--print", "--resume", "sess-77", "--model", "claude-fable-5-2")
        self.assertEqual(self.used_accounts()[-1], "04")

    def test_10_account_01_not_used_by_default(self):
        self.mark("02"); self.mark("03"); self.mark("04")
        self.run_pool("--print", "--model", "claude-fable-5-2",
                      extra={"CLAUDE_HAVUZ_SIRA": "01 02 03 04"})
        self.assertNotIn("01", self.used_accounts())

    def test_11_memory_key_not_in_env_and_config_cleaned(self):
        mem = os.path.join(self.root, "bellek")
        os.makedirs(mem)
        with open(os.path.join(mem, "claude-mcp.json"), "w") as fh:
            json.dump({"mcpServers": {"bellek": {"type": "http", "url": "http://127.0.0.1:1/mcp",
                                                 "headers": {"Authorization": "Bearer ${MEMORY_API_KEY}"}}}}, fh)
        with open(os.path.join(mem, "memory.secret.env"), "w") as fh:
            fh.write("MCP_API_KEY=gizli123\n")
        self.run_pool("--print", "--model", "claude-fable-5-2", extra={"MEMORY_HOME": mem})
        rec = self.records()[-1]
        self.assertFalse(rec["memory_key_in_env"])
        self.assertIn("--mcp-config", rec["args"])
        cfg = rec["args"][rec["args"].index("--mcp-config") + 1]
        self.assertFalse(os.path.exists(cfg), "temporary memory config must be removed")

    def test_12_model_fallback_includes_sonnet(self):
        for n in ("02", "03", "04"):
            self.mark(n + "-claude-sonnet-5-5")
        self.run_pool("--print", "--model", "claude-sonnet-5-5")
        args = self.records()[-1]["args"]
        self.assertNotEqual(args[args.index("--model") + 1], "claude-sonnet-5-5")

    def test_13_killed_run_leaves_no_temp_files(self):
        env = dict(self.env, FAKE_SCENARIO="hang")
        p = subprocess.Popen([HAVUZ, "--print", "--model", "claude-fable-5-2"], env=env,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        time.sleep(1.5)
        os.killpg(p.pid, signal.SIGTERM)
        p.wait(timeout=10)
        self.assertEqual(os.listdir(self.tmp), [])

    def terminate_after_output(self, scenario, event_count=1):
        env = dict(self.env, FAKE_SCENARIO=scenario)
        with subprocess.Popen([HAVUZ, "--print"], env=env, stdout=subprocess.PIPE,
                              bufsize=0, start_new_session=True) as pool:
            try:
                events = []
                for _ in range(event_count):
                    ready, _, _ = select.select([pool.stdout], [], [], 10)
                    self.assertTrue(ready, "Fake CLI did not emit the expected event")
                    events.append(json.loads(pool.stdout.readline()))
                pool.terminate()
                return events[-1], pool.wait(timeout=10)
            finally:
                if pool.poll() is None:
                    os.killpg(pool.pid, signal.SIGKILL)

    def test_sigterm_after_successful_result_exits_zero(self):
        event, code = self.terminate_after_output("result_then_hang")
        self.assertEqual(event["type"], "result")
        self.assertEqual(code, 0)

    def test_sigterm_before_result_preserves_failure(self):
        event, code = self.terminate_after_output("hang")
        self.assertEqual(event["type"], "system")
        self.assertEqual(code, 143)

    def test_sigterm_after_error_result_preserves_failure(self):
        event, code = self.terminate_after_output("error_then_hang")
        self.assertTrue(event["is_error"])
        self.assertEqual(code, 143)

    def test_sigterm_after_next_turn_starts_preserves_failure(self):
        event, code = self.terminate_after_output("result_then_init", event_count=2)
        self.assertEqual(event["subtype"], "init")
        self.assertEqual(code, 143)

    def test_sigterm_interrupts_blocked_result_output(self):
        env = dict(self.env, FAKE_SCENARIO="large_result_then_hang")
        with subprocess.Popen([HAVUZ, "--print"], env=env, stdout=subprocess.PIPE,
                              start_new_session=True) as pool:
            try:
                ready, _, _ = select.select([pool.stdout], [], [], 10)
                self.assertTrue(ready, "Pool did not start writing the large result")
                pool.terminate()
                self.assertEqual(pool.wait(timeout=10), 143)
            finally:
                if pool.poll() is None:
                    os.killpg(pool.pid, signal.SIGKILL)

    def test_14_version_passthrough_when_all_blocked(self):
        for n in ("02", "03", "04"):
            self.mark(n)
        p = self.run_pool("--version")
        self.assertEqual(p.returncode, 0)
        self.assertIn("Claude Code", p.stdout)

    def test_15_log_is_rotated(self):
        log = os.path.join(self.dir, "havuz.log")
        with open(log, "w") as fh:
            fh.write("x" * (1024 * 1024 + 10))
        self.run_pool("--print", "--model", "claude-fable-5-2")
        self.assertLess(os.path.getsize(log), 1024 * 1024)
        self.assertTrue(os.path.exists(log + ".1"))

    # role-based settings (user decision 29 Nov 2026: agent skills separate from the owner's)
    def write_roles(self, pilot="hepsi"):
        import shutil as _sh
        roles = os.path.join(self.root, "roller.json")
        _sh.copy(os.path.join(HERE, "..", "roller.json"), roles)
        mapping = os.path.join(self.root, "ajan-roller.json")
        with open(mapping, "w") as fh:
            json.dump({"ajan-koord": {"ad": "Team A PO", "grup": "koordinasyon"}}, fh)
        with open(os.path.join(self.dir, "durum", "rol-pilot"), "w") as fh:
            fh.write(pilot)
        return {"CLAUDE_HAVUZ_ROLLER": roles, "CLAUDE_HAVUZ_AJAN_ROLLER": mapping}

    def settings_of_last_run(self):
        args = self.records()[-1]["args"]
        if "--settings" not in args:
            return None
        with open(args[args.index("--settings") + 1]) as fh:
            return json.load(fh)

    def test_16_role_settings_are_passed(self):
        extra = self.write_roles()
        extra["PAPERCLIP_AGENT_ID"] = "ajan-koord"
        self.run_pool("--print", "--model", "claude-fable-5-2", extra=extra)
        st = self.settings_of_last_run()
        self.assertIsNotNone(st)
        self.assertFalse(st["enabledPlugins"]["design@synced"])
        self.assertFalse(st["enabledPlugins"]["finance@synced"])
        self.assertEqual(st["skillOverrides"]["pane"], "off")
        self.assertEqual(st["skillOverrides"]["simplify"], "off")

    def test_17_pilot_limits_role_settings_to_listed_accounts(self):
        extra = self.write_roles(pilot="04")
        extra.update({"PAPERCLIP_AGENT_ID": "ajan-koord", "CLAUDE_HAVUZ_HESAPLAR": "02"})
        self.run_pool("--print", "--model", "claude-fable-5-2", extra=extra)
        self.assertIsNone(self.settings_of_last_run())

    def test_18_unknown_agent_gets_default_group(self):
        extra = self.write_roles()
        extra["PAPERCLIP_AGENT_ID"] = "bilinmeyen"
        self.run_pool("--print", "--model", "claude-fable-5-2", extra=extra)
        st = self.settings_of_last_run()
        self.assertIsNotNone(st)
        self.assertFalse(st["enabledPlugins"]["design@synced"])  # default group: gelistirici
        self.assertNotIn("simplify", st["skillOverrides"])


if __name__ == "__main__":
    unittest.main()
