# SPDX-License-Identifier: MIT
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))

import kuyruk
import urun


def form(k):
    repo = urun.depo(k)
    return {"form_id":"product_implementation", "form_version":"1.0.0",
            "target":{"action":"implement", "system":"github","repository":repo},
            "data":{"local_id":k, "task_type":"implementation","product":repo.split("/")[1],
                    "task_title":"Örnek","related_files":["feature.py"], "suggested_test_file":"tests/test_example.py",
                    "phase":"poc", "priority":"high", "test_fixture":"İki şirket", "out_of_scope":[], "rules":[],
                    "dependencies":[],"prerequisite_ids":[], "open_questions":[], "implementation_steps":["Uygula."],
                    "delivery":{"source_branch":"task/"+k.lower(),"repository":repo,"branch":"main","method":"pull_request"},
                    "acceptance_criteria":[{"id":k+"-"+c,"verification":"Dene","result":"Sonuç"} for c in "AB"]}}


class Products(unittest.TestCase):
    def test_routing(self):
        jobs = urun.hazirla([form("CC-01"), form("CC-02"), form("ID-01")])
        self.assertEqual([g["kimlik"] for g in jobs], ["CC-01","ID-01","CC-02"])
        for job in jobs:
            prompt = kuyruk.istem_yaz(job)
            self.assertIn(job["depo"], prompt)
            self.assertIn(job["dal"], prompt)
            self.assertIn(job["kimlik"]+"-B", prompt)
            self.assertNotIn("geri al.", prompt)
            self.assertNotIn("Paperclip", prompt)
        self.assertNotIn("corecore", kuyruk.istem_yaz(jobs[1]))

    def test_reject_legacy_and_index(self):
        for sample in ([], [{"kimlik":"AJA-10"}], [{"form_id":"product_index"}],
                       [form("CC-01")]*2):
            with self.assertRaises(ValueError):
                urun.hazirla(sample)

    def test_no_redirects(self):
        g = form("ID-42")
        g["data"]["delivery"]["repository"] = "atonota/corecore"
        with self.assertRaises(ValueError):
            urun.hazirla([g])
        self.assertFalse(urun.pr_adresi("ID-42","https://github.com/atonota/corecore/pull/42"))
        with self.assertRaises(ValueError):
            urun.depo("ID-01/..")

    def test_repo_specific_repair(self):
        url = "https://github.com/atonota/idpass/pull/45"
        prompt = kuyruk.istem_yaz({"kimlik":"ID-45-ci", "baslik":"Onar", "duzelt_pr":url})
        self.assertIn(url, prompt)
        self.assertNotIn("corecore",prompt)

    def test_local_result(self):
        self.assertEqual(kuyruk.sonuc_oku("TQ_SONUC: YEREL abc1234 gönderilemedi")["tur"], "yerel")

    def test_evidence(self):
        self.assertTrue(urun.kanit_var("headless.mjs login.test.mjs#first login.test.mjs#retry"))
        self.assertFalse(urun.kanit_var("headless.mjs login.test.mjs#first login.test.mjs#first"))
        self.assertFalse(urun.kanit_var("Benzer dosya var."))
        self.assertTrue(urun.kanit_var("feature.py test_new test_old"))

    def test_document_only_change_never_qualifies(self):
        pr = {"baseRefName":"main","headRefName":"task/cc-01","isCrossRepository":False, "state":"OPEN"}
        for path,accepted in [("README.md", False),("src/data/products.json",False),("apps/platform_core/a.py", True)]:
            pr["files"] = [{"path":path,"additions":5},{"path":"tests/test_a.py","additions":1}]
            self.assertEqual(urun.urun_degisikligi("CC-01",pr), accepted)
        pr["isCrossRepository"] = True
        self.assertFalse(urun.urun_degisikligi("CC-01",pr))

    def test_local_result_pauses_distribution(self):
        from unittest.mock import Mock, patch
        import akis
        q = akis.KuyrukAkisi()
        q.gorevler = [{"kimlik":"ID-12"}, {"kimlik":"CC-01"}]
        q.bekleyen.append(1)
        task = Mock()
        task.done.return_value = True
        task.result.return_value = {"tur":"yerel","ayrinti":"Yetki yok"}
        q.calisan["02"] = (0, task)
        with patch.object(akis.workflow, "now"):
            q._bitenleri_isle()
        self.assertEqual(q.duraklatma_nedeni, "teslim")
        self.assertEqual(q.sonuclar["ID-12"]["tur"], "yerel")
        self.assertFalse(q._uyanmali())
        self.assertEqual(list(q.bekleyen), [1])
