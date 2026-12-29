import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import pr_veri
import takip


class VeriTest(unittest.TestCase):
    def test_hata_olursa_son_saglam_kaydi_koru(self):
        with tempfile.TemporaryDirectory() as d, patch.object(pr_veri.plane, "_gh_json") as get:
            yol = Path(d, "pr.json")
            get.return_value = []
            pr_veri.guncelle(takip.yaz, yol)
            pr_veri.guncelle(takip.yaz, yol)
            self.assertEqual(get.call_count, 3)
            ilk = json.loads(yol.read_text())
            get.return_value = None
            with patch("time.time", return_value=yol.stat().st_mtime + 301), self.assertRaises(ConnectionError):
                pr_veri.guncelle(takip.yaz, yol)
            self.assertEqual(ilk, json.loads(yol.read_text()))
