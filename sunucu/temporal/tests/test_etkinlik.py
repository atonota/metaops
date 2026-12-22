"""Tests for the activity that runs one agent with the real CLI replaced."""

import json
import os
import stat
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


class EtkinlikTest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        kok = self.d.name
        self.bin = os.path.join(kok, "claude")
        with open(self.bin, "w") as f:
            f.write(SAHTE)
        os.chmod(self.bin, os.stat(self.bin).st_mode | stat.S_IEXEC)
        self.ortam = {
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

    def test_argumanlar(self):
        self.calistir("TQ_SONUC: PR https://x/pull/9")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "aja-7")
        with open(os.path.join(klasor, "argumanlar.txt"), encoding="utf-8") as f:
            args = f.read().split("\n")
        self.assertIn("-p", args)
        self.assertIn("--strict-mcp-config", args)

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
