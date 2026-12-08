"""Tests for the Codex 02 fallback: a full Codex 02 continues on the Claude pool.

Run: python3 -I -B -m unittest discover -s claude-havuz/tests -p 'test_codex_*.py'
"""
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

import test_havuz

HERE = Path(__file__).resolve().parent
LAUNCHER = HERE.parent / "codex_gecisi.py"
SPEC = importlib.util.spec_from_file_location("codex_kopru", HERE.parent / "codex_kopru.py")
kopru = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(kopru)

from test_codex_gecisi import PAPERCLIP_CODEX_QUOTA_RE  # noqa: E402

# What Paperclip's codex_local adapter passes (codex-args.js, 2026.1117.0).
CODEX_ARGS = ["exec", "--json", "--dangerously-bypass-approvals-and-sandbox",
              "--model", "gpt-5.5-codex", "-c", 'model_reasoning_effort="high"']


def sahte_codex_local(stdout):
    """Fake codex_local parser: the fields parse.js reads from Codex JSONL."""
    parsed = {"sessionId": None, "summary": "", "errorMessage": None, "terminal": False,
              "protocol": False, "usage": None}
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        kind = event.get("type") or ""
        parsed["protocol"] = parsed["protocol"] or bool(kind)
        if kind in ("error", "turn.completed", "turn.failed"):
            parsed["terminal"] = True
            usage = event.get("usage") or {}
            counts = [usage.get("input_tokens"), usage.get("output_tokens"),
                      usage.get("cached_input_tokens", 0)]
            if all(type(n) is int and n >= 0 for n in counts) and counts[2] <= counts[0]:
                parsed["usage"] = {"inputTokens": counts[0] - counts[2],
                                   "cachedInputTokens": counts[2], "outputTokens": counts[1]}
        if kind == "thread.started":
            parsed["sessionId"] = event.get("thread_id") or parsed["sessionId"]
        elif kind == "error":
            parsed["errorMessage"] = (event.get("message") or "").strip() or parsed["errorMessage"]
        elif kind == "item.completed":
            item = event.get("item") or {}
            if item.get("type") == "agent_message" and item.get("text"):
                parsed["summary"] = item["text"].strip()
        elif kind == "turn.failed":
            message = ((event.get("error") or {}).get("message") or "").strip()
            parsed["errorMessage"] = message or parsed["errorMessage"]
    return parsed


class ClaudeSecenekleriTest(unittest.TestCase):
    def test_codex_secenekleri_claude_seceneklerine_cevrilir(self):
        self.assertEqual(
            kopru.claude_args(["--search", *CODEX_ARGS, "--skip-git-repo-check", "-"]),
            ["--print", "--output-format", "stream-json", "--verbose",
             "--dangerously-skip-permissions"],
        )

    def test_izin_atlama_yoksa_claude_izin_atlamaz(self):
        args = kopru.claude_args(["exec", "--json", "-c", 'sandbox_mode="workspace-write"', "-"])
        self.assertNotIn("--dangerously-skip-permissions", args)

    def test_codex_oturumu_surdurulmez(self):
        args = kopru.claude_args([*CODEX_ARGS, "resume", "019b-codex-thread", "-"])
        self.assertNotIn("--resume", args)
        self.assertNotIn("019b-codex-thread", args)

    def test_codex_modeli_claudea_verilmez(self):
        self.assertNotIn("--model", kopru.claude_args([*CODEX_ARGS, "-"]))

    def test_bilinmeyen_secenek_reddedilir(self):
        for args in (["exec", "--json", "--bilinmeyen", "-"], ["exec", "--json", "--model"],
                     ["exec", "--json", "serbest metin"], ["--json", "-"]):
            with self.subTest(args=args), self.assertRaises(kopru.UnsupportedCodexOptions):
                kopru.claude_args(args)


class CeviriTest(unittest.TestCase):
    def cevir(self, *events):
        out = []
        durum = kopru.translate((json.dumps(e) if isinstance(e, dict) else e for e in events), out.append)
        return out, durum

    def test_mesaj_sonuc_ve_kullanim_cevrilir(self):
        out, durum = self.cevir(
            {"type": "system", "subtype": "init", "session_id": "claude-s1"},
            {"type": "assistant", "message": {"content": [
                {"type": "text", "text": "Dosyayı okuyorum."},
                {"type": "tool_use", "id": "t1", "name": "Read", "input": {}}]}},
            "json olmayan satır",
            {"type": "result", "subtype": "success", "is_error": False, "result": "İş bitti.",
             "usage": {"input_tokens": 10, "cache_creation_input_tokens": 5,
                       "cache_read_input_tokens": 100, "output_tokens": 7}},
        )
        parsed = sahte_codex_local("\n".join(json.dumps(e) for e in out))
        self.assertEqual(parsed["summary"], "İş bitti.")
        self.assertTrue(parsed["terminal"])
        self.assertIsNone(parsed["errorMessage"])
        self.assertEqual(parsed["usage"],
                         {"inputTokens": 15, "cachedInputTokens": 100, "outputTokens": 7})
        # The Claude session must not be saved as a Codex thread.
        self.assertIsNone(parsed["sessionId"])
        self.assertNotIn("claude-s1", json.dumps(out))
        self.assertEqual([e["item"]["text"] for e in out if e["type"] == "item.completed"],
                         ["Dosyayı okuyorum.", "İş bitti."])
        self.assertEqual(durum, {"sonuc": True, "hata": False, "kota": False})

    def test_son_mesaj_sonucla_ayniysa_yinelenmez(self):
        out, _ = self.cevir(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "tamam"}]}},
            {"type": "result", "is_error": False, "result": "tamam"},
        )
        self.assertEqual(len([e for e in out if e["type"] == "item.completed"]), 1)

    def test_hata_sonucu_turn_failed_olur(self):
        out, durum = self.cevir({"type": "result", "is_error": True, "result": "Invalid API key"})
        parsed = sahte_codex_local("\n".join(json.dumps(e) for e in out))
        self.assertEqual(parsed["errorMessage"], "Invalid API key")
        self.assertEqual(durum, {"sonuc": True, "hata": True, "kota": False})

    def test_kota_sonucu_isaretlenir(self):
        for metin in ("You've hit your limit · resets 3am (Europe/Istanbul)",
                      "Individual quota reached. Resets in 0h10m0s"):
            with self.subTest(metin=metin):
                _, durum = self.cevir({"type": "result", "is_error": True, "result": metin})
                self.assertTrue(durum["kota"])

    def test_sonucsuz_akis_bitis_olayi_yazmaz(self):
        out, durum = self.cevir({"type": "system", "subtype": "init", "session_id": "s"})
        self.assertFalse(sahte_codex_local("\n".join(json.dumps(e) for e in out))["terminal"])
        self.assertFalse(durum["sonuc"])


class CodexDoluGecisTest(test_havuz.PoolFixture):
    """Launcher + real pool script + fake Claude and Gemini programs."""

    def setUp(self):
        super().setUp()
        root = Path(self.root)
        self.probe = root / "probe.py"
        self.probe.write_text(
            "import os\n"
            "from pathlib import Path\n"
            "root = Path(os.environ['SAHTE_CODEX_KOK'])\n"
            "CODEX = root / 'codex'\n"
            "ACCOUNT_ROOTS = {'01': root / 'codex-01', '02': root / 'codex-02'}\n"
            "def probe(account):\n"
            "    (root / 'sorulan').open('a').write(account + '\\n')\n"
            "    return {'account': account, 'state': os.environ['SAHTE_CODEX_DURUM']}\n",
            encoding="utf-8",
        )
        codex = root / "codex"
        codex.write_text('#!/bin/sh\nprintf "%s\\n" "$CODEX_HOME" >> "$SAHTE_CODEX_KOK/acilan"\n',
                         encoding="utf-8")
        codex.chmod(0o700)
        self.agy_record = root / "agy.jsonl"
        self.env.update({
            "SAHTE_CODEX_KOK": self.root,
            "SAHTE_CODEX_DURUM": "subscription_wait",
            "FAKE_READ_STDIN": "1",
            "CODEX_HOME": str(root / "codex-02"),
            "GEMINI_GERCEK_BIN": str(HERE / "sahte_agy.py"),
            "FAKE_AGY_RECORD": str(self.agy_record),
            "PAPERCLIP_AGENT_ID": "fixture-agent",
            "PAPERCLIP_TASK_ID": "fixture-task",
            "PAPERCLIP_RUN_ID": "fixture-run",
        })

    def baslat(self, *extra_args, scenario="ok", extra=None):
        env = dict(self.env, FAKE_SCENARIO=scenario)
        env.update(extra or {})
        return subprocess.run(
            [sys.executable, "-B", str(LAUNCHER), "--probe", str(self.probe), "--",
             *CODEX_ARGS, *extra_args, "-"],
            input="örnek iş", capture_output=True, text=True, env=env, timeout=60,
        )

    def codex_01_kullanilmadi(self):
        root = Path(self.root)
        self.assertEqual((root / "sorulan").read_text().split(), ["02"])
        self.assertFalse((root / "acilan").exists())
        self.assertNotIn("01", self.used_accounts())

    def kota_sayilmaz(self, run):
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertNotRegex(run.stdout + "\n" + run.stderr, PAPERCLIP_CODEX_QUOTA_RE)
        self.assertNotIn("provider_limit_wait", run.stdout + run.stderr)

    def test_codex_02_dolu_is_claude_havuzuyla_biter(self):
        run = self.baslat("resume", "019b-codex-thread")
        self.kota_sayilmaz(run)
        parsed = sahte_codex_local(run.stdout)
        self.assertEqual(parsed["summary"], "tamam")
        self.assertTrue(parsed["terminal"])
        self.assertIsNone(parsed["sessionId"])
        kayit = self.records()[-1]
        self.assertEqual(kayit["stdin"], "örnek iş")
        self.assertIn(os.path.basename(kayit["config_dir"]), ("02", "03", "04"))
        self.assertNotIn("--resume", kayit["args"])
        self.assertNotIn("gpt-5.5-codex", kayit["args"])
        self.assertFalse(self.agy_record.exists())
        self.codex_01_kullanilmadi()

    def test_codex_02_ve_claude_dolu_is_gemini_ile_biter(self):
        for n in ("02", "03", "04"):
            self.mark(n)
        run = self.baslat()
        self.kota_sayilmaz(run)
        parsed = sahte_codex_local(run.stdout)
        self.assertEqual(parsed["summary"], "fixture answer")
        self.assertEqual(parsed["usage"], {"inputTokens": 7, "cachedInputTokens": 2, "outputTokens": 3})
        self.assertEqual(self.records(), [])
        self.assertIn("örnek iş", json.loads(self.agy_record.read_text().splitlines()[-1])["stdin"])
        self.codex_01_kullanilmadi()

    def test_claude_calisirken_dolarsa_is_gemini_ile_biter(self):
        run = self.baslat(scenario="limit:You've hit your limit · resets 3am (Europe/Istanbul)")
        self.kota_sayilmaz(run)
        self.assertEqual(sahte_codex_local(run.stdout)["summary"], "fixture answer")
        self.codex_01_kullanilmadi()

    def test_hepsi_dolu_codex_kota_bicimiyle_cikar(self):
        for n in ("02", "03", "04"):
            self.mark(n)
        run = self.baslat(extra={"FAKE_AGY_SCENARIO": "quota"})
        self.assertEqual(run.returncode, 1)
        self.assertRegex(run.stderr, PAPERCLIP_CODEX_QUOTA_RE)
        self.codex_01_kullanilmadi()

    def test_claude_hatasi_kota_sayilmaz(self):
        run = self.baslat(scenario="auth", extra={"CLAUDE_HAVUZ_HESAPLAR": "02"})
        self.assertNotEqual(run.returncode, 0)
        self.assertNotRegex(run.stdout + "\n" + run.stderr, PAPERCLIP_CODEX_QUOTA_RE)
        self.assertIn("Invalid API key", sahte_codex_local(run.stdout)["errorMessage"])


if __name__ == "__main__":
    unittest.main()
