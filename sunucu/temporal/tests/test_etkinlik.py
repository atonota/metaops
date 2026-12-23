"""Tests for the activity that runs one agent with the real CLI replaced."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import etkinlik  # noqa: E402

SAHTE = """#!/bin/sh
cat > "$PWD/istem.txt"
printf '%s\\n' "$@" > "$PWD/argumanlar.txt"
echo "hesap=$CLAUDE_CONFIG_DIR"
echo "$SAHTE_CIKTI"
"""

GOREV = {"kimlik": "AJA-7", "baslik": "İş", "aciklama": "Ayrıntı", "oncelik": "high"}


SAHTE_AGY = """#!/bin/sh
printf '%s\\0' "$@" > "$PWD/argumanlar.txt"
echo "ev=$HOME"
echo "gh=$GH_TOKEN"
echo "git=$GIT_CONFIG_GLOBAL"
echo "$SAHTE_CIKTI"
"""

SAHTE_GH = """#!/bin/sh
test -n "$SAHTE_GH_KAYIT" && printf '%s\\n' "$*" >> "$SAHTE_GH_KAYIT"
test "$1 $2" = "auth token" && echo sahte-belirtec
exit 0
"""


class EtkinlikTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        kok = self.d.name
        self.bin = os.path.join(kok, "claude")
        with open(self.bin, "w") as f:
            f.write(SAHTE)
        os.chmod(self.bin, os.stat(self.bin).st_mode | stat.S_IEXEC)
        for ad, icerik in (("agy", SAHTE_AGY), ("gh", SAHTE_GH)):
            yol = os.path.join(kok, ad)
            with open(yol, "w") as f:
                f.write(icerik)
            os.chmod(yol, os.stat(yol).st_mode | stat.S_IEXEC)
        self.ortam = {
            "TQ_AGY_BIN": os.path.join(kok, "agy"),
            "TQ_GH_BIN": os.path.join(kok, "gh"),
            "TQ_AGY_EV": os.path.join(kok, "agy-ev"),
            "TQ_CLAUDE_BIN": self.bin,
            "TQ_HESAP_KOK": os.path.join(kok, "hesaplar"),
            "TQ_CALISMA_KOK": os.path.join(kok, "is"),
        }

    def tearDown(self):
        self.d.cleanup()

    def calistir(self, cikti, hesap="03"):
        ortam = dict(self.ortam, SAHTE_CIKTI=cikti)
        with mock.patch.dict(os.environ, ortam), mock.patch.object(etkinlik, "_kalp_atisi", lambda: None):
            return etkinlik.ajan_calistir_yerel(GOREV, hesap)

    def test_two_products_use_distinct_repositories(self):
        for key, repo in [("ID-57", "atonota/idpass"), ("CC-49", "atonota/corecore")]:
            with mock.patch.dict(GOREV, kimlik=key):
                result = self.calistir("TQ_SONUC: YEREL abc1234 yetki yok")
                self.assertEqual(result["tur"], "yerel")
                folder = os.path.join(self.ortam["TQ_CALISMA_KOK"], key.lower())
                with open(os.path.join(folder, "istem.txt")) as f:
                    prompt = f.read()
                self.assertIn("Yalnız " + repo + " deposunda", prompt)
                self.assertIn("task/" + key.lower(), prompt)
                with open(os.path.join(folder, "argumanlar.txt")) as f:
                    self.assertNotIn("--dangerously-skip-permissions", f.read())

    def test_unattended_product_accounts(self):
        for account, key in (("02","CC-49"), ("03","ID-57"), ("04","CC-50"), ("05","ID-52")):
            with self.subTest(account=account), mock.patch.dict(GOREV, kimlik=key):
                result = self.calistir("TQ_SONUC: YEREL abc123 yetki yok", hesap=account)
                self.assertEqual(result["tur"], "yerel")
                folder = os.path.join(self.ortam["TQ_CALISMA_KOK"], key.lower())
                with open(os.path.join(folder,"argumanlar.txt")) as f:
                    args = f.read().splitlines()
                self.assertEqual(args[args.index("--permission-mode")+1], "dontAsk")
                self.assertEqual(args[args.index("--permission-prompts")+1], "none")
                self.assertEqual(args[args.index("--disallowedTools")+1], "AskUserQuestion")
                for item in ("Read","Edit","Write","Bash(git status *)","Bash(node --test *)",
                             "Bash(python3 -m unittest *)","Bash(git push -u origin task/"+key.lower()+")"):
                    self.assertIn(item, args)
                self.assertNotIn("Bash",args)
                self.assertNotIn("Bash(git push *)",args)
                self.assertFalse(any(a.startswith("Bash(gh pr merge") for a in args))

    def test_no_false_closure(self):
        with mock.patch.dict(GOREV, kimlik="ID-57"):
            for line in ["KAPSAM_DISI idpass", "PR https://github.com/atonota/corecore/pull/2",
                         "GEREKSIZ login.test.mjs#first login.test.mjs#second"]:
                self.assertEqual(self.calistir("TQ_SONUC: " + line)["tur"], "hata")

    def test_pr_sonucu_ve_hesap_klasoru(self):
        sonuc = self.calistir("TQ_SONUC: PR https://x/pull/9")
        self.assertEqual(sonuc["tur"], "pr")
        self.assertEqual(sonuc["ayrinti"], "https://x/pull/9")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        with open(os.path.join(klasor, "cikti.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("hesap=" + os.path.join(self.ortam["TQ_HESAP_KOK"], "03"), log)
        with open(os.path.join(klasor, "istem.txt"), encoding="utf-8") as f:
            self.assertIn("AJA-7", f.read())

    def test_corecore_prina_propr_etiketi(self):
        # ProPR merges only a pull request with the "propr" label (owner, 22 Aralık 2026).
        kayit = os.path.join(self.d.name, "gh.txt")
        with mock.patch.dict(os.environ, {"SAHTE_GH_KAYIT": kayit}):
            sonuc = self.calistir("TQ_SONUC: PR https://github.com/atonota/corecore/pull/470")
        self.assertEqual(sonuc["tur"], "pr")
        with open(kayit, encoding="utf-8") as f:
            self.assertIn("pr edit https://github.com/atonota/corecore/pull/470 --add-label propr", f.read())

    def test_baska_depoya_etiket_konmaz(self):
        kayit = os.path.join(self.d.name, "gh.txt")
        with mock.patch.dict(os.environ, {"SAHTE_GH_KAYIT": kayit}):
            self.calistir("TQ_SONUC: PR https://github.com/atonota/metaops/pull/9")
        self.assertFalse(os.path.exists(kayit))

    def test_argumanlar(self):
        self.calistir("TQ_SONUC: PR https://x/pull/9")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        with open(os.path.join(klasor, "argumanlar.txt"), encoding="utf-8") as f:
            args = f.read().split("\n")
        self.assertIn("-p", args)
        self.assertIn("--strict-mcp-config", args)

    def test_antigravity_hesabi(self):
        sonuc = self.calistir("TQ_SONUC: PR https://x/pull/5", hesap="agy-gemini")
        self.assertEqual(sonuc["tur"], "pr")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        with open(os.path.join(klasor, "cikti.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("ev=" + self.ortam["TQ_AGY_EV"], log)
        self.assertIn("gh=sahte-belirtec", log)
        self.assertIn("git=" + os.path.join(os.path.expanduser("~"), ".gitconfig"), log)
        with open(os.path.join(klasor, "argumanlar.txt"), encoding="utf-8") as f:
            args = f.read().split("\0")
        self.assertEqual(args[args.index("--model") + 1], "gemini-4-carbon-high")
        self.assertEqual(args[args.index("--mode") + 1], "auto")
        self.assertIn("AJA-7", args[args.index("-p") + 1])

    def test_calisan_ajani_devralir(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        os.makedirs(klasor)
        log = os.path.join(klasor, "cikti.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("# önceki deneme\n")
        # The orphan agent is a grandchild, so it is not our zombie.
        subprocess.run(
            ["sh", "-c", "(sleep 1; echo 'TQ_SONUC: PR https://x/pull/3' >> \"$1\") >/dev/null 2>&1 & echo $! > \"$2\"",
             "sh", log, os.path.join(klasor, "ajan.pid")],
            check=True,
        )
        with mock.patch.object(etkinlik, "KONTROL_SN", 0.2):
            sonuc = self.calistir("TQ_SONUC: GEREKSIZ yeni çalıştırma olmamalı")
        self.assertEqual(sonuc["tur"], "pr")
        self.assertEqual(sonuc["ayrinti"], "https://x/pull/3")
        self.assertFalse(os.path.exists(os.path.join(klasor, "istem.txt")))
        self.assertFalse(os.path.exists(os.path.join(klasor, "ajan.pid")))

    def test_biten_yetim_ajanin_sonucunu_okur(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        os.makedirs(klasor)
        with open(os.path.join(klasor, "ajan.pid"), "w") as f:
            f.write("999999")
        with open(os.path.join(klasor, "cikti.log"), "w", encoding="utf-8") as f:
            f.write("TQ_SONUC: PR https://x/pull/4\n")
        sonuc = self.calistir("TQ_SONUC: GEREKSIZ yeni çalıştırma olmamalı")
        self.assertEqual(sonuc["ayrinti"], "https://x/pull/4")
        self.assertFalse(os.path.exists(os.path.join(klasor, "istem.txt")))

    def test_olu_pid_yeni_calistirma_baslatir(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        os.makedirs(klasor)
        with open(os.path.join(klasor, "ajan.pid"), "w") as f:
            f.write("999999")
        with open(os.path.join(klasor, "cikti.log"), "w", encoding="utf-8") as f:
            f.write("Failed to authenticate\n")
        self.assertEqual(self.calistir("TQ_SONUC: GEREKSIZ zaten var")["tur"], "gereksiz")

    def test_kota(self):
        self.assertEqual(self.calistir("You've hit your limit · resets 5pm")["tur"], "kota")

    def test_01_hesabi_calismaz(self):
        with self.assertRaises(ValueError):
            self.calistir("TQ_SONUC: PR https://x/pull/9", hesap="01")

    def test_sonuc_kaydi(self):
        self.calistir("TQ_SONUC: GEREKSIZ zaten var")
        yol = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7", "sonuc.json")
        with open(yol, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["tur"], "gereksiz")


if __name__ == "__main__":
    unittest.main()
