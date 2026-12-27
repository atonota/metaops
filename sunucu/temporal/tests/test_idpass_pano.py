import asyncio
import os
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))
import taskx


class YayinTest(unittest.TestCase):
    def test_both_queues_and_plane_release_items(self):
        def get(path):
            if path.endswith("states/"):
                return [{"name": "In Progress", "id": "x"}]
            if path.endswith("labels/"):
                return []
            return [dict(external_id=f"IP-B{n:02}", sequence_id=212+n, external_source="idpass-release",
                         state="x",name=f"Örnek {n}") for n in range(1, 6)]
        with patch.object(taskx, "_plane_hepsi", get):
            items = taskx._plane_proje("agentix", "idpass", "ID", "pid")
        self.assertEqual(len(items), 5)
        def worker(n, h):
            return {"durum":{"calisan":[n], "calisan_ayrinti":[{"kimlik":n,"hesap":h}],"hesaplar":[h]}}
        config = [{"proje":"idpass","adres":n,"akis":"a"} for n in ["one","two"]]
        with patch.object(taskx, "_bir_kuyruk", new=AsyncMock(side_effect=[
                worker("ID-P213","03"),worker("ID-P214","agy-gemini-2")])):
            queues = asyncio.run(taskx._kuyruklari_oku(config))
        pulls = taskx.pull_haritasi([dict(html_url="https://github.com/atonota/idpass/pull/240",
              base={"ref":"main"},head={"ref":"task/id-p216"},merged_at="now")])
        self.assertEqual(pulls["ID-P216"]["kod"],"birlesti")
        s = taskx.ilerleme_topla([], {"idpass":items}, queues, pulls)
        page = taskx.plane_sayfa(s, datetime.now(timezone.utc))
        for text in ("IP-B01","IP-B02","Claude 03","Antigravity 2","Kabul bekliyor","5 maddeden 0"):
            self.assertIn(text,page[:page.find('IP-B05')+30])
        # The queues come after the task states.
        self.assertGreater(page.index("Kuyruk 2"), page.index("IP-B05"))
        # Automatically open details would disable the one-minute refresh.
        self.assertNotRegex(page, r"<details[^>]*\bopen\b")
        self.assertEqual(s["toplam"],0)
        self.assertEqual(len(queues["idpass"]["durum"]["calisan"]),2)

    def test_corecore_iki_sunucusu_birlikte_sayilir(self):
        # Both Temporal servers run corecore. The page must not hide one of them.
        config = [{"proje": "corecore", "adres": n, "akis": "a"} for n in ["one", "two"]]
        with patch.object(taskx, "_bir_kuyruk", new=AsyncMock(side_effect=[
                {"durum": {"calisan": ["CC-48"], "calisan_ayrinti": [{"kimlik": "CC-48", "hesap": "02"}], "hesaplar": ["02"]}},
                {"durum": {"calisan": [], "calisan_ayrinti": [], "hesaplar": ["02"], "kaynak_bos": True}}])):
            queues = asyncio.run(taskx._kuyruklari_oku(config))
        self.assertEqual(queues["corecore"]["durum"]["calisan"], ["CC-48"])
        self.assertEqual(len(queues["corecore"]["sunucular"]), 2)

    def test_release_fix_and_trial_need_matching_project_and_title(self):
        url = "https://github.com/atonota/idpass/pull/330"
        for prefix in ("fix", "test"):
            branch = prefix + "/id-p347-frappe-sign-out"
            pr = {"title": "ID-P347 Ortak çıkış", "base": {"ref": "main"}}
            self.assertEqual(taskx._pr_kimligi(pr, url, branch), "ID-P347")
            self.assertIsNone(taskx._pr_kimligi(dict(pr, title="ID-P3470"), url, branch))
            self.assertIsNone(taskx._pr_kimligi(pr, url.replace("atonota", "other"), branch))
            self.assertIsNone(taskx._pr_kimligi(dict(pr, base={"ref":"test"}), url, branch))

    def test_done_remains_done_while_old_worker_exits(self):
        item = {"durum":"Done", "yayin":"IP-S07", "baslik":"Çıkış"}
        row = taskx._yayin_maddesi(item, {"hesap":"02"}, {})
        self.assertEqual(row["durum"], "kabul")
        self.assertIsNone(row["hesap"])

    def test_toplu_pr_baska_gorevin_kodunu_teslim_eder(self):
        # CC-08's commits reached main through the batch PR 718. Its own PR stayed open and was closed.
        pulls = taskx.pull_haritasi([
            dict(html_url="https://github.com/atonota/corecore/pull/717", number=717, state="closed",
                 base={"ref": "main"}, head={"ref": "task/cc-08"}, title="Takım daveti (CC-08)"),
            dict(html_url="https://github.com/atonota/corecore/pull/718", number=718, state="closed",
                 base={"ref": "main"}, head={"ref": "toplu/cc-korunan"}, merged_at="now"),
        ])
        self.assertEqual(pulls["CC-08"], {"kod": "birlesti", "url": "https://github.com/atonota/corecore/pull/718"})

    def test_cc37_was_delivered_before_its_task(self):
        # CC-37's behavior and its two checks reached main through PR 110. The task opened no PR.
        delivery = dict(html_url="https://github.com/atonota/corecore/pull/110", number=110, state="closed",
                        merged_at="2026-12-05T09:00:00Z", base={"ref": "main"},
                        head={"ref": "pc/aja2487-app-state-model"}, title="Test: G-35 and G-127")
        self.assertEqual(taskx.pull_haritasi([delivery])["CC-37"]["kod"], "birlesti")
        self.assertNotIn("CC-37", taskx.pull_haritasi([dict(delivery, merged_at=None)]))

    def test_wrong_repo_is_not_counted(self):
        self.assertFalse(taskx.pull_haritasi([dict(html_url="https://github.com/other/demo/pull/3",
              base={"ref":"main"},head={"ref":"task/id-p216"},merged_at="now")]))

    def test_one_queue_error_does_not_hide_other(self):
        config = [{"proje":"idpass","adres":n,"akis":"a"} for n in ["one","two"]]
        with patch.object(taskx, "_bir_kuyruk", new=AsyncMock(side_effect=[
                {"durum":{"calisan":["ID-P213"]}},TimeoutError()])):
            queues = asyncio.run(taskx._kuyruklari_oku(config))
        self.assertEqual(queues["idpass"]["durum"]["calisan"],["ID-P213"])
        self.assertTrue(queues["idpass"]["sunucular"][1]["hata"])
        item = {"yayin":"IP-B02","baslik":"İkinci iş","durum":"In Progress"}
        result = taskx.ilerleme_topla([], {"idpass":{"ID-P214":item}}, queues, {})
        rows = next(p for p in result["projeler"] if p["ad"] == "idpass")["yayin"]
        self.assertEqual(rows[0]["durum"], "bilinmiyor")

    def test_corecore_keeps_last_good_plane_read_when_plane_limits_requests(self):
        import urllib.error
        rows = {"CC-P180": {"durum": "Todo", "asama": "mvp", "baslik": "Görev", "bitti": None}}
        cache = {"zaman": 0, "veri": None, "hatalar": [], "kimlikler": {ad: ad for ad, _, _ in taskx.PROJELER}}
        limit = urllib.error.HTTPError("u", 429, "Too Many Requests", {}, None)
        with patch.object(taskx, "_PLANE", cache), patch.object(taskx, "_plane_proje", return_value=rows):
            self.assertEqual(taskx._plane_oku()[0]["corecore"], rows)
            cache["zaman"] = 0
            with patch.object(taskx, "_plane_proje", side_effect=limit):
                data, warnings = taskx._plane_oku()
            self.assertEqual(data["corecore"], rows)
            self.assertEqual(data["idpass"], rows)
            self.assertIn("corecore için eski Plane verileri gösteriliyor", " ".join(warnings))
            self.assertNotIn("Plane okunamadı: corecore", " ".join(warnings))

    def test_release_list_survives_other_project_error_and_plane_outage(self):
        rows = {"ID-P213": {"yayin": "IP-B01", "baslik": "Giriş", "durum": "Done"}}
        cache = {"zaman": 0, "veri": None, "kimlikler": {ad: ad for ad, _, _ in taskx.PROJELER}}
        def get(_, project, *_args):
            if project != "idpass":
                raise TimeoutError()
            return rows
        with patch.object(taskx, "_PLANE", cache), patch.object(taskx, "_plane_proje", side_effect=get):
            self.assertEqual(taskx._plane_oku()[0]["idpass"], rows)
            cache["zaman"] = 0
            with patch.object(taskx, "_plane_proje", side_effect=TimeoutError()):
                data, warnings = taskx._plane_oku()
                self.assertEqual(data["idpass"], rows)
                self.assertIn("Son başarılı", " ".join(warnings))
