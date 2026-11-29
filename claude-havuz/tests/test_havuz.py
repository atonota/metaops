"""Tests for the Claude account pool (claude-havuz).

Run: python3 -m unittest discover -s tests
HAVUZ_BIN selects the implementation under test (default: ../claude).
"""
import json
import os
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

    # L-2, L-3 and L-4 in record mode (AJA-3235, customer approval 29 Nov 2026)
    def write_limits(self, **degis):
        with open(os.path.join(HERE, "..", "sinirlar.json")) as fh:
            cfg = json.load(fh)
        for kural, alanlar in degis.items():
            cfg["kurallar"][kural.replace("_", "-")].update(alanlar)
        cfg["kontrol_sn"] = 0.1
        yol = os.path.join(self.root, "sinirlar.json")
        with open(yol, "w") as fh:
            json.dump(cfg, fh)
        mapping = os.path.join(self.root, "ajan-roller-sinir.json")
        with open(mapping, "w") as fh:
            json.dump({
                "ajan-dev": {"ad": "Team B Full Stack Developer 2", "grup": "gelistirici"},
                "ajan-qa": {"ad": "Team B QA", "grup": "qa"},
                "ajan-committer": {"ad": "Team B Committer", "grup": "koordinasyon"},
                "ajan-secops": {"ad": "Team SAFe SecOps", "grup": "guvenlik"},
                "ajan-rte": {"ad": "Team SAFe RTE", "grup": "koordinasyon"},
            }, fh)
        return {"CLAUDE_HAVUZ_SINIRLAR": yol, "CLAUDE_HAVUZ_AJAN_ROLLER": mapping}

    def log_text(self):
        try:
            with open(os.path.join(self.dir, "havuz.log")) as fh:
                return fh.read()
        except OSError:
            return ""

    def limit_records(self):
        p = os.path.join(self.dir, "durum", "sinir-kayit.jsonl")
        if not os.path.exists(p):
            return []
        with open(p) as fh:
            return [json.loads(line) for line in fh if line.strip()]

    def test_19_limits_file_is_single_versioned_and_record_mode(self):
        with open(os.path.join(HERE, "..", "sinirlar.json")) as fh:
            cfg = json.load(fh)
        self.assertIsInstance(cfg.get("surum"), int)
        k = cfg["kurallar"]
        self.assertEqual({k[r]["kip"] for r in ("L-2", "L-3", "L-4")}, {"kayit"})
        self.assertEqual(k["L-2"]["yuk_esigi"], 36)
        self.assertEqual(sorted(k["L-2"]["kapsam"]), ["gelistirici", "qa"])
        self.assertEqual(k["L-2"]["bekleme_payi_dk"], 15)
        self.assertNotIn("sinir_sn", k["L-3"])
        self.assertEqual(k["L-4"]["tavan_dk"], {"koordinasyon": 76, "qa": 90, "gelistirici": 190, "committer": 192})

    def test_20_L2_high_load_records_would_wait_for_developer_and_qa(self):
        extra = self.write_limits()
        for ajan in ("ajan-dev", "ajan-qa"):
            p = self.run_pool("--print", "--model", "claude-fable-5-2",
                              extra=dict(extra, PAPERCLIP_AGENT_ID=ajan, CLAUDE_HAVUZ_YUK_TEST="50"))
            self.assertEqual(p.returncode, 0)
        self.assertEqual(self.log_text().count("L-2 bekletirdim"), 2)
        recs = self.limit_records()
        self.assertEqual([r["rol"] for r in recs], ["gelistirici", "qa"])
        self.assertTrue(all(r["L-2"] == "bekletirdim" and r["yuk_1dk"] == 50 for r in recs))

    def test_21_L2_committer_secops_rte_are_out_of_scope(self):
        extra = self.write_limits()
        for ajan in ("ajan-committer", "ajan-secops", "ajan-rte"):
            self.run_pool("--print", "--model", "claude-fable-5-2",
                          extra=dict(extra, PAPERCLIP_AGENT_ID=ajan, CLAUDE_HAVUZ_YUK_TEST="50"))
        self.assertNotIn("bekletirdim", self.log_text())
        self.assertEqual([r["L-2"] for r in self.limit_records()], ["kapsam_disi"] * 3)

    def test_22_L2_normal_load_records_nothing_to_wait(self):
        extra = self.write_limits()
        self.run_pool("--print", "--model", "claude-fable-5-2",
                      extra=dict(extra, PAPERCLIP_AGENT_ID="ajan-dev", CLAUDE_HAVUZ_YUK_TEST="20"))
        self.assertNotIn("bekletirdim", self.log_text())
        self.assertEqual(self.limit_records()[-1]["L-2"], "gecer")

    def test_23_L3_longest_silence_is_measured(self):
        extra = self.write_limits()
        self.run_pool("--print", "--model", "claude-fable-5-2",
                      extra=dict(extra, PAPERCLIP_AGENT_ID="ajan-dev", FAKE_SLEEP="1.2"))
        rec = self.limit_records()[-1]
        self.assertGreaterEqual(rec["en_uzun_sessizlik_sn"], 1.0)
        self.assertLess(rec["en_uzun_sessizlik_sn"], 10)
        self.assertIn("L-3 en_uzun_sessizlik_sn=", self.log_text())

    def test_24_record_mode_never_waits_or_stops(self):
        extra = self.write_limits(L_4={"tavan_dk": {"gelistirici": 0.01}})
        basla = time.time()
        p = self.run_pool("--print", "--model", "claude-fable-5-2",
                          extra=dict(extra, PAPERCLIP_AGENT_ID="ajan-dev", CLAUDE_HAVUZ_YUK_TEST="99",
                                     FAKE_SLEEP="1.5"))
        sure = time.time() - basla
        self.assertEqual(p.returncode, 0)
        self.assertEqual(json.loads(p.stdout.strip().splitlines()[-1])["result"], "tamam")
        self.assertLess(sure, 10, "record mode must not wait")
        log = self.log_text()
        self.assertIn("L-2 bekletirdim", log)
        self.assertIn("L-4 durdururdum", log)
        rec = self.limit_records()[-1]
        self.assertEqual(rec["L-4"], "durdururdum")
        self.assertGreaterEqual(rec["sure_sn"], 1.5)
        self.assertEqual(rec["kod"], 0)

    def test_25_L4_under_ceiling_records_pass(self):
        extra = self.write_limits()
        self.run_pool("--print", "--model", "claude-fable-5-2", extra=dict(extra, PAPERCLIP_AGENT_ID="ajan-qa"))
        self.assertNotIn("durdururdum", self.log_text())
        self.assertEqual(self.limit_records()[-1]["L-4"], "gecer")

    def test_26_broken_limits_file_does_not_break_the_run(self):
        bad = os.path.join(self.root, "bozuk.json")
        with open(bad, "w") as fh:
            fh.write("{bozuk")
        p = self.run_pool("--print", "--model", "claude-fable-5-2", extra={"CLAUDE_HAVUZ_SINIRLAR": bad})
        self.assertEqual(p.returncode, 0)
        self.assertEqual(self.limit_records(), [])
        self.assertIn("SINIRLAR OKUNAMADI", self.log_text())

    def test_27_non_object_limits_file_does_not_break_the_run(self):
        for icerik in ("[]", "null", '"x"'):
            bad = os.path.join(self.root, "nesne-degil.json")
            with open(bad, "w") as fh:
                fh.write(icerik)
            p = self.run_pool("--print", "--model", "claude-fable-5-2", extra={"CLAUDE_HAVUZ_SINIRLAR": bad})
            self.assertEqual(p.returncode, 0, icerik)
            self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(self.limit_records(), [])

    def test_28_bad_rule_value_keeps_other_records(self):
        extra = self.write_limits(L_2={"yuk_esigi": "otuz"}, L_4={"tavan_dk": {"gelistirici": "x"}})
        with open(extra["CLAUDE_HAVUZ_SINIRLAR"]) as fh:
            cfg = json.load(fh)
        cfg["kontrol_sn"] = "x"
        with open(extra["CLAUDE_HAVUZ_SINIRLAR"], "w") as fh:
            json.dump(cfg, fh)
        p = self.run_pool("--print", "--model", "claude-fable-5-2",
                          extra=dict(extra, PAPERCLIP_AGENT_ID="ajan-dev", CLAUDE_HAVUZ_YUK_TEST="50"))
        self.assertEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stderr)
        rec = self.limit_records()[-1]
        self.assertEqual(rec["L-2"], "ayar_hatali")
        self.assertEqual(rec["L-4"], "ayar_hatali")
        self.assertIn("en_uzun_sessizlik_sn", rec)


if __name__ == "__main__":
    unittest.main()
