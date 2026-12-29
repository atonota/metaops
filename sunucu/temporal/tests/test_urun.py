# SPDX-License-Identifier: MIT
import subprocess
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
    def test_prompt_runs_the_short_checks_before_the_push(self):
        text = urun.istem({"kimlik": "CC-P1", "baslik": "x"})
        self.assertIn(f'bash {urun.ON_DENETIM} "<PR başlığı>"', text)
        self.assertLess(text.index(str(urun.ON_DENETIM)), text.index("PR'ı gönderince"))
        self.assertIn("tek göndermede düzelt", text)
        self.assertIn("yalnız çakışma varsa al", text)

    def test_the_short_check_script_is_shipped_with_the_worker(self):
        self.assertTrue(urun.ON_DENETIM.is_file())
        self.assertEqual(subprocess.run(["bash", "-n", str(urun.ON_DENETIM)]).returncode, 0)

    def test_routing(self):
        jobs = urun.hazirla([form("CC-01"), form("CC-02"), form("ID-01")])
        self.assertEqual([g["kimlik"] for g in jobs], ["CC-01","ID-01","CC-02"])
        for job in jobs:
            prompt = kuyruk.istem_yaz(job)
            self.assertIn(job["depo"], prompt)
            self.assertIn(job["dal"], prompt)
            self.assertIn(job["kimlik"]+"-B", prompt)
            self.assertNotIn("geri al.", prompt)
            self.assertIn("Ürün kodu", prompt)
        self.assertNotIn("corecore", kuyruk.istem_yaz(jobs[1]))

    def test_reject_legacy_and_index(self):
        for sample in ([], [{"kimlik":"OLD-10"}], [{"form_id":"product_index"}],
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

    def test_repairs_never_create_new_jobs(self):
        with self.assertRaises(ValueError):
            urun.depo("ID-45-ci")
        prompt = kuyruk.istem_yaz({"kimlik":"ID-45","baslik":"Onar"})
        self.assertIn("aynı dala", prompt)
        self.assertIn("task/id-45", prompt)
        self.assertIn("GitHub issue",prompt)
        self.assertNotIn("corecore",prompt)

    def test_local_result(self):
        self.assertEqual(kuyruk.sonuc_oku("TQ_SONUC: YEREL abc1234 gönderilemedi")["tur"], "yerel")

    def test_evidence(self):
        self.assertTrue(urun.kanit_var("headless.mjs login.test.mjs#first login.test.mjs#retry"))
        self.assertFalse(urun.kanit_var("headless.mjs login.test.mjs#first login.test.mjs#first"))
        self.assertFalse(urun.kanit_var("Benzer dosya var."))
        self.assertTrue(urun.kanit_var("feature.py test_new test_old"))

    def test_react_evidence(self):
        # corecore-web names .tsx components and .test.tsx tests.
        proof = "src/shell/Table.tsx src/shell/Table.test.tsx#first src/shell/Table.test.tsx#second"
        self.assertTrue(urun.kanit_var(proof))
        self.assertFalse(urun.kanit_var("src/shell/Table.test.tsx#first src/shell/Table.test.tsx#second"))
        self.assertEqual(urun.kanit_parcalari(proof), (["src/shell/Table.test.tsx"], ["src/shell/Table.tsx"], {}))

    def test_document_only_change_never_qualifies(self):
        pr = {"baseRefName":"main","headRefName":"task/cc-01","isCrossRepository":False, "state":"OPEN"}
        for path,accepted in [("README.md", False),("src/data/products.json",False),("apps/platform_core/a.py", True)]:
            pr["files"] = [{"path":path,"additions":5},{"path":"tests/test_a.py","additions":1}]
            self.assertEqual(urun.urun_degisikligi("CC-01",pr), accepted)
        pr["isCrossRepository"] = True
        self.assertFalse(urun.urun_degisikligi("CC-01",pr))

    def test_deploy_script_without_a_suffix_qualifies(self):
        # corecore deploy/remote/backup is a shell script without a suffix.
        pr = {"headRefName": "task/cc-p187", "baseRefName": "main", "isCrossRepository": False, "state": "OPEN",
              "files": [{"path": "deploy/remote/backup", "additions": 9}, {"path": "deploy/tests/test_a.py", "additions": 9}]}
        self.assertTrue(urun.urun_degisikligi("CC-P187", pr))
        for path in ("LICENSE", "deploy/LICENSE", "deploy/.gitignore"):
            pr["files"][0]["path"] = path
            self.assertFalse(urun.urun_degisikligi("CC-P187", pr))

    def test_react_component_and_its_test_qualify(self):
        # corecore-web components and their tests are .tsx files.
        pr = {"headRefName": "task/cw-p1", "baseRefName": "main", "isCrossRepository": False, "state": "OPEN",
              "files": [{"path": "src/shell/table.tsx", "additions": 9}, {"path": "src/shell/table.test.tsx", "additions": 9}]}
        self.assertTrue(urun.urun_degisikligi("CW-P1", pr))
        pr["files"] = pr["files"][1:]
        self.assertFalse(urun.urun_degisikligi("CW-P1", pr))
        self.assertTrue(urun.yalniz_test("CW-P1", pr))

    def test_idpass_mobile_product_and_external_test(self):
        pr = dict(baseRefName="main", headRefName="task/id-p314", isCrossRepository=False, state="OPEN")
        test = dict(path="tests/id-p314.test.mjs", additions=2)
        for path in ("sdk/swift/login.swift", "sdk/kotlin/login.kt", "sdk/flutter/lib/login.dart"):
            pr["files"] = [dict(path=path, additions=3)]
            self.assertFalse(urun.urun_degisikligi("ID-P314", pr))
            pr["files"].append(test)
            self.assertTrue(urun.urun_degisikligi("ID-P314", pr))
            self.assertFalse(urun.urun_degisikligi("ID-P315", pr))
        for path in ("sdk/swift/Package.swift", "sdk/swift/example/Tests/LoginTests.swift",
                     "sdk/flutter/test/demo_test.dart", "docs/login.swift", "sdk/swift/login.kt"):
            pr["files"] = [dict(path=path, additions=4), test]
            self.assertFalse(urun.urun_degisikligi("ID-P314", pr))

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


class RetryCommands(unittest.IsolatedAsyncioTestCase):
    async def test_failed_check_reuses_known_id(self):
        from unittest.mock import patch, Mock, AsyncMock
        import komut
        handle = Mock()
        url = "https://github.com/atonota/corecore/pull/15"
        handle.query = AsyncMock(return_value={"sonuclar":{
            "CC-01":{"tur":"pr","ayrinti":url},
            "CC-999":{"tur":"pr","ayrinti":url},
            "ID-01":{"tur":"pr","ayrinti":url},
            "CC-02":{"tur":"engel","ayrinti":"Aynı iş"},
        }})
        handle.signal = AsyncMock()
        client = Mock()
        client.get_workflow_handle.return_value = handle
        with patch.object(komut,"_istemci",AsyncMock(return_value=client)), patch.object(komut,"_kirmizi_mi",return_value=True):
            await komut.ci_duzelt(None)
            handle.signal.assert_awaited_once_with("ci_duzelt",["CC-01"])
            handle.signal.reset_mock()
            await komut.engel_kaldir(Mock(kimlikler=[]))
            handle.signal.assert_awaited_once_with("yeniden_dene",["CC-02"])

    async def test_plane_baslat_kalici_secenegi_akisa_gecer(self):
        # Owner decision, 26 December 2026: the idpass queue stays open like corecore.
        import komut
        from unittest.mock import AsyncMock, Mock, patch
        client = Mock()
        client.start_workflow = AsyncMock()
        args = komut.argparse.Namespace(proje="idpass", hesaplar="02", sinir=5, kalici=True)
        with patch.object(komut, "_istemci", AsyncMock(return_value=client)), \
                patch.dict(komut.os.environ, {}, clear=False) as ortam:
            ortam.pop("TQ_IDPASS_LISTE", None)
            await komut.plane_baslat(args)
        girdi = client.start_workflow.await_args.args[1]
        self.assertIs(girdi["kalici"], True)

    async def test_direct_workflow_injection(self):
        import akis
        from temporalio.exceptions import ApplicationError
        with self.assertRaises(ApplicationError):
            await akis.KuyrukAkisi().run({"gorevler":[{"kimlik":"CC-01","baslik":"Yeni görev"}]})


class HazirCalismaTest(unittest.TestCase):
    # Owner, 23 Aralık 2026: do not write Codex's prepared change a second time.
    def istem(self, kimlik):
        return urun.istem({"kimlik": kimlik, "baslik": "İş", "aciklama": ""})

    def test_hazir_pr_once_incelenir(self):
        cc, idp = self.istem("CC-49"), self.istem("ID-57")
        self.assertIn("https://github.com/atonota/corecore/pull/501", cc)
        self.assertNotIn("idpass/pull/1", cc)
        self.assertIn("https://github.com/atonota/idpass/pull/1", idp)
        for metin in (cc, idp):
            self.assertIn("aynı değişikliği yeniden yazma", metin)

    def test_ci_isciyi_bekletmez_ve_wcmatch_engel_sayilmaz(self):
        metin = self.istem("CC-49")
        self.assertIn("gh pr checks", metin)
        self.assertNotIn("--watch", metin)
        self.assertIn("250", metin)
        self.assertIn("TQ_SONUC: BOL", metin)
        self.assertIn("GHSA-5fhc-4v76-7q52", metin)
        self.assertIn("istisna yazma", metin)


class OnYuzIstemTest(unittest.TestCase):
    def test_corecore_web_gorevi_hazir_calisma_olmadan_istem_alir(self):
        # corecore-web has no prepared Codex work. The prompt must not name one.
        g = {"kimlik": "CW-P1", "baslik": "Ön yüz işi", "aciklama": "x", "oncelik": "high",
             "depo": "atonota/corecore-web", "dal": "task/cw-p1", "asama": "mvp"}
        metin = urun.istem(g)
        self.assertIn("Yalnız atonota/corecore-web deposunda", metin)
        self.assertNotIn("Hazır çalışma:", metin)
