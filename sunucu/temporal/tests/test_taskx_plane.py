"""Tests for the Plane view of the progress page.

The page joins three sources: the approved task list, Plane and the two
Temporal queues. GitHub tells which PRs are merged.
"""

import asyncio
import os
import re
import sys
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import taskx  # noqa: E402

TR = timezone(timedelta(hours=3))
SIMDI = datetime(2026, 12, 23, 18, 50, tzinfo=TR)

ONAYLI = [
    {"kimlik": "CC-01", "baslik": "Aynı uygulamayı iki siteye kurun", "asama": "poc"},
    {"kimlik": "CC-02", "baslik": "Modülü bildirim dosyasından tanıyın", "asama": "poc"},
    {"kimlik": "CC-10", "baslik": "Başka şirketin kaydını engelleyin", "asama": "mvp"},
    {"kimlik": "CC-11", "baslik": "Alan iznini sınayın", "asama": "mvp"},
    {"kimlik": "CC-12", "baslik": "Kur farkını gösterin", "asama": "mvp"},
    {"kimlik": "CC-13", "baslik": "Rapor ekranını açın", "asama": "scale"},
    {"kimlik": "ID-01", "baslik": "Doğrulanan kimlikle oturum açın", "asama": "poc"},
    {"kimlik": "ID-02", "baslik": "Tek uygulamadan güvenli çıkış yapın", "asama": "mvp"},
]


def plane(**ek):
    p = {
        "corecore": {
            # CC-01 is archived: it is not in the Plane list.
            "CC-02": {"durum": "Done", "asama": "poc", "baslik": "Modülü bildirim dosyasından tanıyın"},
            "CC-10": {"durum": "Done", "asama": "mvp", "baslik": "Başka şirketin kaydını engelleyin"},
            "CC-11": {"durum": "In Progress", "asama": "mvp", "baslik": "Alan iznini sınayın"},
            "CC-12": {"durum": "Engelli", "asama": "mvp", "baslik": "Kur farkını gösterin"},
            "CC-13": {"durum": "Todo", "asama": "scale", "baslik": "Rapor ekranını açın"},
        },
        "idpass": {
            "ID-01": {"durum": "Done", "asama": "poc", "baslik": "Doğrulanan kimlikle oturum açın"},
            "ID-02": {"durum": "Todo", "asama": "mvp", "baslik": "Tek uygulamadan güvenli çıkış yapın"},
        },
    }
    p.update(ek)
    return p


PRLER = {
    "CC-02": {"kod": "birlesti", "url": "https://github.com/atonota/corecore/pull/20"},
    "CC-10": {"kod": "acik", "url": "https://github.com/atonota/corecore/pull/21"},
    "ID-01": {"kod": "kapandi", "url": "https://github.com/atonota/idpass/pull/5"},
}


def kuyruklar(**ek):
    k = {
        "corecore": {
            "durum": {
                "calisan": ["CC-11"],
                "calisan_ayrinti": [{"kimlik": "CC-11", "hesap": "03", "basladi": "2026-12-23T15:20:00+00:00"}],
                "hesaplar": ["agy-opus", "02", "03"],
                "dolu_hesaplar": ["agy-opus"],
                "duraklatma_nedeni": None,
                "durdur_istendi": False,
                "kaynak_bos": False,
            },
            "hata": None,
            "kapali": None,
        },
        "idpass": {"durum": None, "hata": "Yanıt 6 saniyede gelmedi.", "kapali": None},
    }
    k.update(ek)
    return k


def topla(**ek):
    return taskx.ilerleme_topla(
        ONAYLI, ek.get("plane", plane()), ek.get("kuyruklar", kuyruklar()), ek.get("prler", PRLER)
    )


def proje(ozet, ad):
    return next(p for p in ozet["projeler"] if p["ad"] == ad)


def gorev(ozet, kimlik):
    for p in ozet["projeler"]:
        for g in p["gorevler"]:
            if g["kimlik"] == kimlik:
                return g
    raise KeyError(kimlik)


class PullHaritasi(unittest.TestCase):
    def test_idpass_integrations_link_each_task_once_only_after_main_merge(self):
        for number, tasks in [
            (2, ["ID-134", "ID-137"]),
            (101, ["ID-44", "ID-68", "ID-69", "ID-94", "ID-104", "ID-105", "ID-107"]),
            (112, ["ID-109"]), (114, ["ID-124"]), (141, ["ID-111", "ID-21"]),
        ]:
            url = f"https://github.com/atonota/idpass/pull/{number}"
            pr = {"html_url": url, "number": number, "head": {"ref": "entegrasyon/giris"},
                  "base": {"ref": "main"}, "merged_at": "2026-12-23T13:00:00Z"}
            self.assertEqual(taskx.pull_haritasi([dict(pr, merged_at=None)]), {})
            self.assertEqual(taskx.pull_haritasi([dict(pr, base={"ref": "release"})]), {})
            self.assertEqual(taskx.pull_haritasi([pr]), {k: {"kod": "birlesti", "url": url} for k in tasks})
            self.assertEqual(list(taskx.pull_haritasi([pr])), tasks)

    def test_idpass_form_branch_requires_idpass_and_main(self):
        url = "https://github.com/atonota/idpass/pull/162"
        pr = {"html_url": url, "number": 162, "head": {"ref": "feat/id-138"},
              "base": {"ref": "main"}, "state": "open"}
        self.assertEqual(taskx.pull_haritasi([pr]), {"ID-138": {"kod": "acik", "url": url}})
        self.assertEqual(taskx.pull_haritasi([dict(pr, base={"ref": "test"})]), {})
        self.assertEqual(taskx.pull_haritasi([dict(pr, html_url=url.replace("idpass", "other"))]), {})
        self.assertEqual(taskx.pull_haritasi([dict(pr, head={"ref": "feat/id-138-extra"})]), {})

    def test_task_branch_gives_the_task_id(self):
        h = taskx.pull_haritasi([
            {"html_url": "https://github.com/atonota/corecore/pull/7", "number": 7, "state": "open",
             "merged_at": None, "head": {"ref": "task/cc-07"}},
        ])
        self.assertEqual(h, {"CC-07": {"kod": "acik", "url": "https://github.com/atonota/corecore/pull/7"}})

    def test_plane_p_task_branch_gives_the_task_id(self):
        # Tasks opened in Plane get ids such as CC-P173. Their branch is task/cc-p173.
        url = "https://github.com/atonota/corecore/pull/720"
        h = taskx.pull_haritasi([
            {"html_url": url, "number": 720, "state": "open", "merged_at": None,
             "head": {"ref": "task/cc-p173"}, "base": {"ref": "main"}},
        ])
        self.assertEqual(h, {"CC-P173": {"kod": "acik", "url": url}})

    def test_corecore_web_task_branch_gives_the_task_id(self):
        url = "https://github.com/atonota/corecore-web/pull/40"
        h = taskx.pull_haritasi([
            {"html_url": url, "number": 40, "state": "open", "merged_at": None,
             "head": {"ref": "task/cw-p7"}, "base": {"ref": "main"}},
        ])
        self.assertEqual(h, {"CW-P7": {"kod": "acik", "url": url}})

    def test_project_ids_are_found_by_plane_identifier(self):
        projects = [{"id": "p2", "name": "corecore web", "identifier": "CW"}]
        self.assertEqual(taskx.plane_kimlikleri(projects)["corecore-web"], "p2")

    def test_corecore_web_is_a_taskx_project(self):
        self.assertIn(("corecore-web", "CW"), [(p[0], p[1]) for p in taskx.PROJELER])

    def test_replacement_needs_same_project_task_title_and_main(self):
        old = {"html_url": "https://github.com/atonota/corecore/pull/576", "number": 576,
               "state": "closed", "head": {"ref": "task/cc-57"}}
        new = dict(old, html_url="https://github.com/atonota/corecore/pull/577", number=577,
                   head={"ref": "fix/cc-57-ayarlar"}, title="Ayarları ayır (CC-57)",
                   base={"ref": "main"}, state="open")
        self.assertEqual(taskx.pull_haritasi([old, new])["CC-57"]["kod"], "acik")
        new.update(state="closed", merged_at="2026-12-23T17:00:00Z")
        self.assertEqual(taskx.pull_haritasi([new, old]),
                         {"CC-57": {"kod": "birlesti", "url": new["html_url"]}})
        for change in ({"title": "CC-570"}, {"base": {"ref": "release"}},
                       {"html_url": "https://github.com/atonota/idpass/pull/577"}):
            self.assertEqual(taskx.pull_haritasi([dict(new, **change)]), {})

    def test_historical_replacements_require_actual_merge_into_main(self):
        for number, task in [(565, "CC-34"), (568, "CC-36")]:
            url = f"https://github.com/atonota/corecore/pull/{number}"
            pr = {"html_url": url, "number": number, "state": "closed", "base": {"ref": "main"}}
            self.assertEqual(taskx.pull_haritasi([pr]), {})
            pr["merged_at"] = "2026-12-23T12:00:00Z"
            self.assertEqual(taskx.pull_haritasi([pr]), {task: {"kod": "birlesti", "url": url}})
            self.assertEqual(taskx.pull_haritasi([dict(pr, base={"ref": "dev"})]), {})
            self.assertEqual(taskx.pull_haritasi([dict(pr, html_url=url.replace("corecore", "idpass"))]), {})

    def test_other_branches_are_ignored(self):
        h = taskx.pull_haritasi([
            {"html_url": "https://github.com/atonota/idpass/pull/95", "number": 95, "state": "closed",
             "merged_at": None, "head": {"ref": "entegrasyon/guvenlik"}},
        ])
        self.assertEqual(h, {})

    def test_merged_pr_wins_over_open_and_closed(self):
        h = taskx.pull_haritasi([
            {"html_url": "https://github.com/atonota/idpass/pull/9", "number": 9, "state": "open",
             "merged_at": None, "head": {"ref": "task/id-88"}},
            {"html_url": "https://github.com/atonota/idpass/pull/3", "number": 3, "state": "closed",
             "merged_at": "2026-12-23T10:00:00Z", "head": {"ref": "task/id-88"}},
            {"html_url": "https://github.com/atonota/idpass/pull/2", "number": 2, "state": "closed",
             "merged_at": None, "head": {"ref": "task/id-88"}},
        ])
        self.assertEqual(h["ID-88"]["kod"], "birlesti")
        self.assertEqual(h["ID-88"]["url"], "https://github.com/atonota/idpass/pull/3")

    def test_open_pr_wins_over_closed(self):
        h = taskx.pull_haritasi([
            {"html_url": "https://github.com/atonota/idpass/pull/2", "number": 2, "state": "closed",
             "merged_at": None, "head": {"ref": "task/id-89"}},
            {"html_url": "https://github.com/atonota/idpass/pull/9", "number": 9, "state": "open",
             "merged_at": None, "head": {"ref": "task/id-89"}},
        ])
        self.assertEqual(h["ID-89"], {"kod": "acik", "url": "https://github.com/atonota/idpass/pull/9"})


class Durum(unittest.TestCase):
    def test_archived_task_counts_as_on_main(self):
        # Only tasks whose code is on main were archived.
        self.assertEqual(gorev(topla(), "CC-01")["durum"], "ana_dal")

    def test_merged_pr_counts_as_on_main(self):
        self.assertEqual(gorev(topla(), "CC-02")["durum"], "ana_dal")

    def test_done_with_open_pr_waits_for_merge(self):
        g = gorev(topla(), "CC-10")
        self.assertEqual(g["durum"], "bekliyor")
        self.assertEqual(g["pr_url"], "https://github.com/atonota/corecore/pull/21")

    def test_done_with_closed_pr_is_shown_as_closed(self):
        self.assertEqual(gorev(topla(), "ID-01")["durum"], "kapandi")

    def test_done_without_pr_is_not_needed(self):
        p = plane()
        p["corecore"]["CC-02"] = dict(p["corecore"]["CC-02"])
        self.assertEqual(gorev(topla(plane=p, prler={}), "CC-02")["durum"], "gereksiz")

    def test_merged_task_counts_once_even_while_worker_is_finishing(self):
        p = plane()
        p["corecore"]["CC-11"]["durum"] = "Done"
        prs = {**PRLER, "CC-11": {"kod": "birlesti", "url": "https://github.com/atonota/corecore/pull/22"}}
        o = topla(plane=p, prler=prs)
        self.assertEqual(gorev(o, "CC-11")["durum"], "ana_dal")
        self.assertEqual(gorev(o, "CC-11")["hesap"], "03")
        cc = proje(o, "corecore")
        self.assertEqual(cc["sayilar"]["ana_dal"], 3)
        self.assertEqual(sum(cc["sayilar"].values()), 6)
        self.assertNotIn("calisiyor", cc["sayilar"])

    def test_running_task_shows_the_account(self):
        g = gorev(topla(), "CC-11")
        self.assertEqual(g["durum"], "calisiyor")
        self.assertEqual(g["hesap"], "03")

    def test_blocked_and_waiting(self):
        o = topla()
        self.assertEqual(gorev(o, "CC-12")["durum"], "engelli")
        self.assertEqual(gorev(o, "CC-13")["durum"], "sirada")

    def test_unreadable_plane_gives_unknown_not_done(self):
        o = topla(plane=plane(corecore=None))
        self.assertEqual(gorev(o, "CC-01")["durum"], "bilinmiyor")
        self.assertEqual(gorev(o, "CC-13")["durum"], "bilinmiyor")
        # A merged PR is still known without Plane.
        self.assertEqual(gorev(o, "CC-02")["durum"], "ana_dal")


class Toplam(unittest.TestCase):
    def test_counts_per_project(self):
        cc = proje(topla(), "corecore")
        self.assertEqual(cc["toplam"], 6)
        self.assertEqual(cc["sayilar"], {"ana_dal": 2, "bekliyor": 1, "calisiyor": 1, "engelli": 1, "sirada": 1})
        self.assertEqual(cc["yuzde"], 33)

    def test_levels_keep_the_product_order(self):
        cc = proje(topla(), "corecore")
        self.assertEqual([s["ad"] for s in cc["seviyeler"]], ["poc", "mvp", "scale"])
        mvp = cc["seviyeler"][1]
        self.assertEqual(mvp["toplam"], 3)
        self.assertEqual([g["kimlik"] for g in mvp["gorevler"]], ["CC-10", "CC-11", "CC-12"])

    def test_ids_sort_by_number(self):
        o = taskx.ilerleme_topla(
            [{"kimlik": "CC-10", "baslik": "b", "asama": "mvp"}, {"kimlik": "CC-9", "baslik": "a", "asama": "mvp"}],
            {"corecore": {}, "idpass": {}}, {}, {},
        )
        self.assertEqual([g["kimlik"] for g in proje(o, "corecore")["gorevler"]], ["CC-9", "CC-10"])

    def test_overall_total(self):
        o = topla()
        self.assertEqual(o["toplam"], 8)
        self.assertEqual(o["sayilar"]["ana_dal"], 2)

    def test_task_written_by_a_person_in_plane_is_shown(self):
        p = plane()
        p["corecore"]["CC-P7"] = {"durum": "Todo", "asama": "mvp", "baslik": "Elle eklenen görev"}
        cc = proje(topla(plane=p), "corecore")
        self.assertEqual(cc["toplam"], 7)
        self.assertIn("CC-P7", [g["kimlik"] for g in cc["gorevler"]])


class HataMetni(unittest.TestCase):
    def test_timeout_has_a_reason(self):
        # The old page printed "Neden:" with nothing after it.
        self.assertTrue(taskx.hata_metni(asyncio.TimeoutError()))
        self.assertTrue(taskx.hata_metni(TimeoutError()))

    def test_other_errors_keep_their_text(self):
        self.assertIn("bağlantı", taskx.hata_metni(OSError("bağlantı reddedildi")))
        self.assertTrue(taskx.hata_metni(RuntimeError()))


class Sayfa(unittest.TestCase):
    def setUp(self):
        self.html = taskx.plane_sayfa(topla(), SIMDI)

    def test_both_products_and_levels_are_shown(self):
        for metin in ("corecore", "idpass", "PoC", "MVP"):
            self.assertIn(metin, self.html)

    def test_task_rows_show_id_title_and_pr(self):
        self.assertIn("CC-10", self.html)
        self.assertIn("Başka şirketin kaydını engelleyin", self.html)
        self.assertIn('href="https://github.com/atonota/corecore/pull/21"', self.html)

    def test_running_task_is_listed_with_its_account(self):
        self.assertIn("Claude 03", self.html)

    def test_running_task_with_a_pr_names_its_state(self):
        o = topla(prler=dict(PRLER, **{"CC-11": {"kod": "kapandi", "url": "https://github.com/atonota/corecore/pull/9"}}))
        self.assertIn("PR durumu: Kapandı", taskx.plane_sayfa(o, SIMDI))

    def test_queue_without_answer_explains_why(self):
        self.assertIn("Yanıt 6 saniyede gelmedi.", self.html)
        self.assertIn("Hetzner sunucusundaki işçi kapalı olabilir.", self.html)
        self.assertNotIn("İşçi Mac'te çalışır", self.html)

    def test_manual_pause_is_calm_and_names_running_work(self):
        renk, _, baslik, metin = taskx.kuyruk_bandi({"durum": {"duraklatma_nedeni": "elle", "calisan": ["CW-P63"]}})
        self.assertEqual((renk, baslik), ("limon", "Kuyruk beklemede."))
        self.assertIn("Başlamış 1 görev sürüyor.", metin)
        self.assertIn("Ajan kuyruğu açınca yeni görevler başlar.", metin)
        self.assertNotIn("devam", metin)

    def test_raw_error_ends_as_a_sentence(self):
        metin = taskx.kuyruk_bandi({"hata": "connection refused"})[3]
        self.assertTrue(metin.startswith("connection refused. Hetzner"))

    def test_pause_after_a_failure_stays_red(self):
        renk, _, baslik, metin = taskx.kuyruk_bandi({"durum": {"duraklatma_nedeni": "plane"}})
        self.assertEqual((renk, baslik), ("gul", "Kuyruk durdu."))
        self.assertIn("Kuyruk Plane'e ulaşamadı. Şu an çalışan görev yok.", metin)

    def test_each_queue_shows_its_own_claude_07_quota(self):
        accounts = ["02", "03", "04", "05", "06", "agy-opus", "agy-gemini", "codex-02", "07"]
        settings = [
            {"proje": "corecore", "adres": "first", "akis": "tasks"},
            {"proje": "corecore", "adres": "second", "akis": "tasks"},
        ]
        replies = [
            {"durum": {"hesaplar": accounts, "dolu_hesaplar": ["02"]}},
            {"durum": {"hesaplar": accounts, "dolu_hesaplar": ["07"]}},
        ]
        with patch.object(taskx, "_bir_kuyruk", side_effect=replies):
            queues = asyncio.run(taskx._kuyruklari_oku(settings))

        html = taskx.plane_sayfa(topla(kuyruklar=queues), SIMDI)
        section = html.split("Kuyruk 1", 1)[1].split("</section>", 1)[0]
        first, second = section.split("Kuyruk 2", 1)
        for queue in (first, second):
            self.assertIn("Bu kuyrukta 9 hesap var.", queue)
            self.assertEqual(queue.count("Claude 07"), 1)
        self.assertNotIn("Claude 07: kota dolu", first)
        self.assertIn("Claude 07: kota dolu", second)

    def test_percent_counts_only_code_on_main(self):
        self.assertIn("6 görevden 2 görevin kodu ana dalda", self.html)

    def test_titles_are_escaped(self):
        o = taskx.ilerleme_topla([{"kimlik": "CC-01", "baslik": "<b>x</b>", "asama": "poc"}],
                                {"corecore": {}, "idpass": {}}, {}, {})
        self.assertNotIn("<b>x</b>", taskx.plane_sayfa(o, SIMDI))

    def test_unsafe_pr_address_is_not_linked(self):
        o = topla(prler={"CC-10": {"kod": "acik", "url": "javascript:alert(1)"}})
        self.assertNotIn("javascript:", taskx.plane_sayfa(o, SIMDI))

    def test_plane_error_is_shown(self):
        o = topla(plane=plane(idpass=None))
        o["hatalar"] = ["Plane okunamadı: idpass. Neden: bağlantı reddedildi."]
        self.assertIn("Plane okunamadı: idpass", taskx.plane_sayfa(o, SIMDI))

    def test_paused_queue_says_how_it_continues(self):
        k = kuyruklar()
        k["corecore"]["durum"] = dict(k["corecore"]["durum"], duraklatma_nedeni="kota", calisan=[])
        html = taskx.plane_sayfa(topla(kuyruklar=k), SIMDI)
        self.assertIn("Kuyruk durdu.", html)

    def test_closed_queue(self):
        k = kuyruklar(idpass={"durum": None, "hata": None, "kapali": "COMPLETED"})
        self.assertIn("Kuyruk kapandı.", taskx.plane_sayfa(topla(kuyruklar=k), SIMDI))

    def test_queue_status_does_not_claim_the_plane_backlog_is_empty(self):
        closed = {"kapali": "COMPLETED"}
        idle = {"durum": {"kaynak_bos": True, "calisan": []}}
        for queue in (closed, idle):
            self.assertNotIn("Plane", taskx.kuyruk_bandi(queue)[3])

    def test_no_text_smaller_than_14px(self):
        for boy in re.findall(r"font-size:\s*(\d+)px", self.html):
            self.assertGreaterEqual(int(boy), 14)

    def test_inline_scripts_are_allowed_by_csp(self):
        for betik in re.findall(r"<script>(.*?)</script>", self.html, re.S):
            self.assertIn(taskx.betik_ozeti(betik), taskx.CSP)



class BirlesmeBekleyenDurumTest(unittest.TestCase):
    def test_acik_pr_birlesme_bekler_birlesen_ana_daldadir(self):
        durum = "Birleşme bekliyor"
        self.assertEqual(taskx.gorev_durumu(durum, True, False, "acik"), "bekliyor")
        self.assertEqual(taskx.gorev_durumu(durum, True, False, ""), "bekliyor")
        self.assertEqual(taskx.gorev_durumu(durum, True, False, "kapandi"), "kapandi")
        self.assertEqual(taskx.gorev_durumu(durum, True, False, "birlesti"), "ana_dal")


if __name__ == "__main__":
    unittest.main()
