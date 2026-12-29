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
    @patch.object(takip.plane, "_gh_json", side_effect=[None, [], {"workflow_runs": []}])
    def test_kotada_gorev_degismez(self, get):
        veri = {"acik": {"corecore": {"CC-P1": "url"}}}
        with patch.object(takip, "gonder") as gh, patch.object(takip.plane, "ortamdan") as plane:
            self.assertEqual(takip.proje("corecore", [], veri, True), {})
            gh.assert_not_called()
            plane.assert_not_called()
        self.assertEqual(get.call_count, 3)
        self.assertEqual(veri["acik"], {"corecore": {"CC-P1": "url"}})

    @patch.object(takip.plane, "_gh_json")
    def test_kota_dolunca_yalniz_calisan_son_surumu_olc(self, get):
        depo = "atonota/corecore"
        repo = {"full_name": depo}
        ref = "task/cc-p1"
        sha = "a"*40
        tarih = "2026-12-29T12:00:00Z"
        pr = {"head": {"ref": ref, "sha": sha, "repo": repo}, "base": {"ref": "main"},
                  "html_url": f"https://github.com/{depo}/pull/5", "user": {"login": "karacaismail"},
                  "created_at": tarih, "state": "open"}
        run = {"head_sha": sha, "head_repository": repo, "head_branch": ref, "status": "queued",
                   "head_commit": {"id": sha, "timestamp": tarih}}
        an = takip.izle.zaman(tarih)
        for fark, gecerli in [({}, True), ({"head_sha": "eski"}, False),
                              ({"status": "completed"}, False), ({"head_repository": {}}, False)]:
            get.side_effect = [[pr], {"workflow_runs": [dict(run, **fark)]}]
            olcum = takip.yedek(depo, {"CC-P1": an-30}, {}, an+90)
            self.assertEqual(olcum.get("CC-P1", {}).get("test_bekleme_sn"), 90 if gecerli else None)
            self.assertEqual(olcum.get("CC-P1", {}).get("kodlama_sn"), 30 if gecerli else None)
            self.assertTrue(all(c.args[0] == "api" for c in get.call_args_list))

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
