"""Tests for the TaskX name, the logo and the calendar."""

import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import taskx  # noqa: E402

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 23, 19, 30, tzinfo=TR)

PULLS = [
    {"html_url": "https://github.com/atonota/corecore/pull/20", "number": 20, "state": "closed",
     "created_at": "2026-12-22T08:00:00Z", "closed_at": "2026-12-23T09:00:00Z",
     "merged_at": "2026-12-23T09:00:00Z", "head": {"ref": "task/cc-02"}},
    {"html_url": "https://github.com/atonota/idpass/pull/78", "number": 78, "state": "closed",
     "created_at": "2026-12-23T06:00:00Z", "closed_at": "2026-12-23T15:07:55Z",
     "merged_at": None, "head": {"ref": "task/id-88"}},
    {"html_url": "https://github.com/atonota/idpass/pull/95", "number": 95, "state": "closed",
     "created_at": "2026-12-23T06:00:00Z", "closed_at": "2026-12-23T15:00:00Z",
     "merged_at": None, "head": {"ref": "entegrasyon/guvenlik"}},
    # 21:30 UTC is already the next day in Türkiye.
    {"html_url": "https://github.com/atonota/corecore/pull/21", "number": 21, "state": "open",
     "created_at": "2026-12-22T21:30:00Z", "closed_at": None, "merged_at": None, "head": {"ref": "task/cc-10"}},
]

PLANE = {
    "corecore": {
        "CC-02": {"durum": "Done", "asama": "poc", "baslik": "Modülü tanıyın", "bitti": "2026-12-23T09:05:00+00:00"},
        "CC-13": {"durum": "Todo", "asama": "scale", "baslik": "Rapor ekranı", "bitti": None},
    },
    "idpass": {
        "ID-88": {"durum": "Done", "asama": "mvp", "baslik": "Giriş kaydı", "bitti": "2026-12-22T10:00:00+00:00"},
    },
}
ARSIV = [{"kimlik": "CC-01", "proje": "corecore", "bitti": "2026-12-21T12:00:00+00:00", "arsiv": "2026-12-23"}]


def olaylar():
    return taskx.bitis_olaylari(PLANE, ARSIV)


class Ad(unittest.TestCase):
    def setUp(self):
        o = taskx.ilerleme_topla([], {"corecore": {}, "idpass": {}}, {}, {})
        self.html = taskx.plane_sayfa(o, SIMDI)

    def test_the_app_is_called_taskx(self):
        self.assertIn("<title>TaskX</title>", self.html)
        self.assertIn('content="TaskX"', self.html)
        self.assertNotIn("Görev kuyruğu</h1>", self.html)

    def test_error_page_uses_the_name(self):
        self.assertIn("<title>TaskX</title>", taskx.hata_sayfasi("Neden: x", SIMDI))

    def test_logo_is_drawn_and_moves(self):
        self.assertIn('class="logo-isaret"', self.html)
        self.assertIn("logo-ciz", taskx.CSS)

    def test_logo_motion_uses_the_shared_curve_and_respects_reduced_motion(self):
        kural = re.search(r"\.logo-cizgi \{[^}]*\}", taskx.CSS).group(0)
        self.assertIn("var(--egri)", kural)
        azalt = taskx.CSS[taskx.CSS.index("prefers-reduced-motion"):]
        self.assertIn(".logo-cizgi", azalt)


class Olaylar(unittest.TestCase):
    def test_only_task_branches_count(self):
        urller = [o["url"] for o in taskx.pull_haritasi(PULLS).values()]
        self.assertNotIn("https://github.com/atonota/idpass/pull/95", urller)

    def test_fix_branch_counts_for_its_task(self):
        pr = {"html_url": "https://github.com/atonota/corecore/pull/577", "number": 577, "state": "closed",
              "created_at": "2026-12-23T08:00:00Z", "closed_at": "2026-12-23T17:00:00Z",
              "merged_at": "2026-12-23T17:00:00Z", "title": "Ayarları ayır (CC-57)",
              "base": {"ref": "main"}, "head": {"ref": "fix/cc-57-ayarlar"}}
        self.assertEqual(set(taskx.pull_haritasi([pr])), {"CC-57"})

    def test_merged_pr_still_updates_product_status(self):
        self.assertEqual(taskx.pull_haritasi(PULLS)["CC-02"]["kod"], "birlesti")

    def test_closed_pr_is_not_merged(self):
        self.assertEqual(taskx.pull_haritasi(PULLS)["ID-88"]["kod"], "kapandi")

    def test_done_and_archived_tasks_give_finished_events(self):
        bitti = {o["kimlik"]: o["proje"] for o in taskx.bitis_olaylari(PLANE, ARSIV)}
        self.assertEqual(bitti, {"CC-02": "corecore", "ID-88": "idpass", "CC-01": "corecore"})

    def test_unread_plane_gives_no_events(self):
        self.assertEqual(taskx.bitis_olaylari({"corecore": None, "idpass": None}, []), [])


class Takvim(unittest.TestCase):
    def setUp(self):
        self.t = taskx.takvim_verisi(olaylar(), SIMDI)

    def test_days_use_turkish_time(self):
        self.assertIn("2026-12-23", self.t["gunler"])
        item = dict(PLANE["idpass"]["ID-88"], bitti="2026-12-22T21:30:00Z")
        tasks = taskx.bitis_olaylari({"idpass": {"ID-88": item}}, [])
        self.assertEqual(taskx.takvim_verisi(tasks, SIMDI)["gunler"], {"2026-12-23": {"idpass": {"ID-88"}}})

    def test_counts_per_project_and_day(self):
        self.assertEqual(self.t["gunler"]["2026-12-23"], {"corecore": {"CC-02"}})
        self.assertEqual(self.t["gunler"]["2026-12-21"], {"corecore": {"CC-01"}})

    def test_months_are_newest_first(self):
        self.assertEqual(self.t["aylar"][0], (2026, 12))


class TakvimSayfasi(unittest.TestCase):
    def setUp(self):
        o = taskx.ilerleme_topla([], {"corecore": {}, "idpass": {}}, {}, {})
        o["takvim"] = taskx.takvim_verisi(olaylar(), SIMDI)
        self.html = taskx.plane_sayfa(o, SIMDI)

    def test_calendar_shows_the_month(self):
        self.assertIn("Aralık 2026", self.html)

    def test_a_day_with_events_opens_its_list(self):
        self.assertIn('aria-controls="liste-gun-2026-12-23"', self.html)
        self.assertIn('id="liste-gun-2026-12-23"', self.html)

    def test_day_and_month_show_only_plane_tasks(self):
        calendar = self.html.split('<section class="takvim"', 1)[1].split('<section class="proje"', 1)[0]
        day = re.search(r'<dialog id="liste-gun-2026-12-23".*?</dialog>', calendar, re.S).group(0)
        self.assertIn("CC-02", day)
        self.assertNotIn("ID-88", day)
        self.assertNotIn("PR", calendar)
        self.assertIn("23 Aralık 2026 Çarşamba: 1 görev bitti.", calendar)
        self.assertIn("<b>corecore:</b> 2 görev bitti.", calendar)
        self.assertIn("<b>idpass:</b> 1 görev bitti.", calendar)
        self.assertEqual(re.findall(r'class="gun-sayi">(\d+)<', calendar), ["1", "1", "1"])

    def test_day_without_events_is_not_a_button(self):
        self.assertNotIn('aria-controls="liste-gun-2026-12-05"', self.html)

    def test_current_state_overrides_stale_archive_and_reopened_items(self):
        old = [dict(ARSIV[0], kimlik=k) for k in ("CC-02", "CC-13", "CC-01", "CC-01")]
        done = taskx.bitis_olaylari(PLANE, old)
        self.assertEqual(sorted(o["kimlik"] for o in done), ["CC-01", "CC-02", "ID-88"])
        self.assertEqual(next(o["an"] for o in done if o["kimlik"] == "CC-02"), PLANE["corecore"]["CC-02"]["bitti"])

    def test_release_item_keeps_its_label_and_turkish_completion_day(self):
        item = dict(PLANE["idpass"]["ID-88"], yayin="IP-B21", bitti="2026-12-22T21:01:00Z")
        daily = taskx.bitis_olaylari({"idpass": {"ID-P233": item}}, [])
        calendar = taskx.takvim_html(taskx.takvim_verisi(daily, SIMDI), {"ID-P233": "IP-B21 Giriş kaydı"})
        self.assertIn("23 Aralık 2026 Çarşamba: 1 görev bitti.", calendar)
        self.assertIn("IP-B21", calendar)
        self.assertIn("Giriş kaydı", calendar)

    def test_shared_release_label_does_not_merge_distinct_plane_items(self):
        done = dict(PLANE["idpass"]["ID-88"], yayin="IP-B21")
        for a, b in ((done, dict(done, durum="Todo")), (dict(done, durum="Todo"), done)):
            tasks = {"ID-P233": a, "ID-P234": b}
            finished = taskx.bitis_olaylari({"idpass": tasks}, [])
            self.assertEqual([row["kimlik"] for row in finished], [k for k, v in tasks.items() if v == done])

    def test_real_page_does_not_add_pr_only_days(self):
        from unittest.mock import patch
        item = dict(PLANE["idpass"]["ID-88"], yayin="IP-B21")
        with patch.dict(os.environ, TQ_KUYRUKLAR="[]"), patch.object(taskx, "_onayli", return_value=[]), \
                patch.object(taskx, "_arsiv", return_value=[]), \
                patch.object(taskx, "_plane_oku", return_value=({"corecore": {}, "idpass": {"ID-P233": item}}, [])), \
                patch.object(taskx, "_pull_oku", return_value=(taskx.pull_haritasi(PULLS), None)):
            page = taskx.plane_govdesi(SIMDI)
        self.assertNotIn('aria-controls="liste-gun-2026-12-23"', page)
        dialog = re.search(r'<dialog id="liste-gun-2026-12-22".*?</dialog>', page, re.S).group(0)
        self.assertIn("ID-P233", dialog)
        self.assertIn("IP-B21", dialog)
        self.assertIn("Giriş kaydı", dialog)

    def test_today_is_marked(self):
        self.assertIn('aria-current="date"', self.html)

    def test_no_text_smaller_than_14px(self):
        for boy in re.findall(r"font-size:\s*(\d+(?:\.\d+)?)px", self.html):
            self.assertGreaterEqual(float(boy), 14)

    def test_inline_scripts_are_allowed_by_csp(self):
        for betik in re.findall(r"<script>(.*?)</script>", self.html, re.S):
            self.assertIn(taskx.betik_ozeti(betik), taskx.CSP)


if __name__ == "__main__":
    unittest.main()
