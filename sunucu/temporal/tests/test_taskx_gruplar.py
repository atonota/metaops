"""Tests for the three state groups: finished, in progress, needs a look."""

import os
import re
import sys
import time
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "taskx"))

import taskx  # noqa: E402

SIMDI = datetime(2026, 12, 27, 18, 0, tzinfo=timezone(timedelta(hours=3)))
GOREV_GRUBU = {
    "bitti": ["ana_dal"],
    "suruyor": ["bekliyor", "calisiyor", "sirada"],
    "bakilacak": ["engelli", "kapandi", "gereksiz", "bilinmiyor"],
}
YAYIN_GRUBU = {
    "bitti": ["kabul"],
    "suruyor": ["inceleme", "bekliyor", "calisiyor", "sirada"],
    "bakilacak": ["engelli", "bilinmiyor"],
}


def ozet():
    """Every task state and every release state appears at least once."""
    def is_(durum, **ek):
        return dict({"durum": durum, "asama": "mvp", "baslik": "Örnek görev"}, **ek)

    def pr(n, kod, depo="corecore"):
        return {"kod": kod, "url": "https://github.com/atonota/%s/pull/%d" % (depo, n)}

    plane = {
        "corecore": {
            # The ids run against the group order on purpose.
            "CC-01": is_("Engelli"), "CC-02": is_("Todo"), "CC-03": is_("Done"), "CC-04": is_("Done"),
            "CC-05": is_("In Progress"), "CC-06": is_("Done"), "CC-07": is_("Done"), "CC-08": is_("Done"),
            "CC-09": is_("Todo", asama="poc"),
        },
        "idpass": dict(
            {"ID-1": is_("Done")},
            **{"ID-P%d" % n: is_(d, yayin="IP-%02d" % n) for n, d in enumerate(
                ("In Progress", "Engelli", "Todo", "In Progress", "In Progress", "In Progress", "Done", "Done"), 1)}),
        "corecore-web": None,
    }
    prler = {"CC-04": pr(4, "kapandi"), "CC-06": pr(6, "acik"), "CC-07": pr(7, "birlesti"), "CC-08": pr(8, "birlesti"),
             "ID-1": pr(1, "birlesti", "idpass"), "ID-P5": pr(5, "acik", "idpass"), "ID-P6": pr(6, "birlesti", "idpass")}
    kuyruk = {"idpass": {"durum": {"calisan": ["ID-P4"], "hesaplar": ["02", "03"]}}}
    onayli = [{"kimlik": "CW-01", "baslik": "Örnek görev", "asama": "mvp"}]
    return taskx.ilerleme_topla(onayli, plane, kuyruk, prler)


def bolum(sayfa, ad):
    b = sayfa[sayfa.index('id="proje-%s"' % ad):]
    return b[:b.index("</section>")]


def grup_sayilari(parca, sinif):
    return {k: int(n) for k, n in re.findall(
        r'class="%s[^"]*" data-grup="(\w+)"><b class="sayi">(\d+)</b>' % sinif, parca)}


def durum_sayilari(parca):
    """The count is None where the group heading already says the same number."""
    return [(k, int(n) if n else None) for k, n in re.findall(
        r'class="durum" data-durum="(\w+)"><span class="renk[^>]*></span>(?:<b class="sayi">(\d+)</b> )?', parca)]


def serit_sirasi(parca):
    s = parca[parca.index('class="grup-serit'):]
    s = s[:re.search(r"</span></span></span>", s).start()]
    return re.findall(r'data-durum="(\w+)"', s)


def beklenen(sayilar, gruplar):
    return {g: sum(sayilar.get(d, 0) for d in durumlar) for g, durumlar in gruplar.items()}


class Gruplar(unittest.TestCase):
    def test_every_state_belongs_to_the_agreed_group_in_the_agreed_order(self):
        for durumlar, gruplar in ((taskx.GOREV_DURUMLARI, GOREV_GRUBU), (taskx.YAYIN_DURUMLARI, YAYIN_GRUBU)):
            self.assertEqual([(d[0], d[5]) for d in durumlar], [(d, g) for g, ds in gruplar.items() for d in ds])
        self.assertEqual([g[0] for g in taskx.DURUM_GRUPLARI], list(GOREV_GRUBU))
        self.assertEqual([g[1] for g in taskx.DURUM_GRUPLARI], ["Bitti", "Sürüyor ya da sırada", "Bakılması gerek"])

    def test_two_states_in_one_list_never_share_a_colour(self):
        for durumlar in (taskx.GOREV_DURUMLARI, taskx.YAYIN_DURUMLARI):
            renkler = [d[2] for d in durumlar]
            self.assertEqual(len(renkler), len(set(renkler)))
            for r in renkler:
                self.assertIn(".serit-%s " % r, taskx.CSS)
                self.assertIn(".pastel-%s " % r, taskx.CSS)

    def test_a_shared_state_looks_the_same_in_both_lists(self):
        gorev = {d[0]: d for d in taskx.GOREV_DURUMLARI}
        for d in taskx.YAYIN_DURUMLARI:
            if d[0] in gorev:
                self.assertEqual(d[1:4], gorev[d[0]][1:4])


class Ekran(unittest.TestCase):
    def setUp(self):
        self.ozet = ozet()
        self.sayfa = taskx.plane_sayfa(self.ozet, SIMDI)
        s = self.sayfa[self.sayfa.index('<section class="ilerleme'):]
        self.genel = s[:s.index("</section>")]

    def test_fixture_covers_every_state(self):
        self.assertEqual(set(self.ozet["sayilar"]), {d[0] for d in taskx.GOREV_DURUMLARI})
        yayin = next(p for p in self.ozet["projeler"] if p["ad"] == "idpass")["yayin"]
        self.assertEqual({g["durum"] for g in yayin}, {d[0] for d in taskx.YAYIN_DURUMLARI})

    def test_cancelled_release_has_a_linkable_section(self):
        product = next(p for p in self.ozet["projeler"] if p["ad"] == "idpass")
        product["yayin"].append(taskx._yayin_maddesi(
            {"yayin": "ID-TEST", "baslik": "Deneme", "durum": "Cancelled"}, None, {}))
        section = bolum(taskx.plane_sayfa(self.ozet, SIMDI), "idpass")
        self.assertIn('data-detail="release-cancelled"', section)
        self.assertIn("ID-TEST", section)

    def test_overall_groups_add_up_to_the_total(self):
        gruplar = grup_sayilari(self.genel, "grup-baslik")
        self.assertEqual(gruplar, beklenen(self.ozet["sayilar"], GOREV_GRUBU))
        self.assertEqual(sum(gruplar.values()), self.ozet["toplam"])
        self.assertEqual(gruplar["bitti"], self.ozet["sayilar"]["ana_dal"])

    def test_product_groups_add_up_to_the_product_total(self):
        for p in self.ozet["projeler"]:
            b = bolum(self.sayfa, p["ad"])
            if p["yayin"]:
                b = b[b.index("Önceki geliştirme görevleri"):]
            gruplar = grup_sayilari(b[:b.index("Seviyelere göre görevler")], "grup-baslik")
            self.assertEqual(gruplar, beklenen(p["sayilar"], GOREV_GRUBU), p["ad"])
            self.assertEqual(sum(gruplar.values()), p["toplam"])

    def test_closed_level_card_says_the_group_counts_in_text(self):
        for p in self.ozet["projeler"]:
            b = bolum(self.sayfa, p["ad"])
            kartlar = b[b.index("Seviyelere göre görevler"):].split('<details class="seviye" data-detail="level-')[1:]
            self.assertEqual(len(kartlar), len(p["seviyeler"]))
            for kart, s in zip(kartlar, p["seviyeler"]):
                self.assertTrue(kart.startswith((s["ad"] or "none") + '">'))
                gruplar = grup_sayilari(kart[:kart.index("</summary>")], "grup-kisa")
                self.assertEqual(gruplar, beklenen(s["sayilar"], GOREV_GRUBU))
                self.assertEqual(sum(gruplar.values()), s["toplam"])

    def test_open_level_lists_tasks_in_group_and_state_order(self):
        kart = bolum(self.sayfa, "corecore").split('<details class="seviye" data-detail="level-')[2]
        self.assertEqual(re.findall(r'class="kimlik">([\w-]+)<', kart),
                         ["CC-07", "CC-08", "CC-06", "CC-05", "CC-02", "CC-01", "CC-04", "CC-03"])
        self.assertEqual(grup_sayilari(kart, "grup-baslik"), {"bitti": 2, "suruyor": 3, "bakilacak": 3})

    def test_release_groups_add_up_to_the_release_total(self):
        p = next(p for p in self.ozet["projeler"] if p["ad"] == "idpass")
        b = bolum(self.sayfa, "idpass")
        b = b[b.index("Yayına hazırlık"):b.index("Önceki geliştirme görevleri")]
        gruplar = grup_sayilari(b, "grup-baslik")
        self.assertEqual(gruplar, {"bitti": 2, "suruyor": 4, "bakilacak": 2})
        self.assertEqual(sum(gruplar.values()), len(p["yayin"]))
        sira = [d for ds in YAYIN_GRUBU.values() for d in ds]
        self.assertEqual([d for d, _ in durum_sayilari(b)], sira)
        self.assertEqual(serit_sirasi(b), sira)

    def test_stripe_and_list_use_the_same_order(self):
        sira = [d for ds in GOREV_GRUBU.values() for d in ds]
        self.assertEqual([d for d, _ in durum_sayilari(self.genel)], sira)
        self.assertEqual(serit_sirasi(self.genel), sira)

    def test_an_empty_group_stays_visible_with_zero(self):
        o = taskx.ilerleme_topla([], {"corecore": {"CC-01": {"durum": "Todo", "asama": "mvp", "baslik": "x"}},
                                      "idpass": {}, "corecore-web": {}}, {}, {})
        s = taskx.plane_sayfa(o, SIMDI)
        s = s[s.index('<section class="ilerleme'):]
        self.assertEqual(grup_sayilari(s[:s.index("</section>")], "grup-baslik"),
                         {"bitti": 0, "suruyor": 1, "bakilacak": 0})
        self.assertNotIn("bakması gerekiyor", s[:s.index("</section>")])

    def test_a_state_that_is_alone_in_its_group_does_not_repeat_the_count(self):
        self.assertEqual(dict(durum_sayilari(self.genel))["ana_dal"], None)
        self.assertEqual(dict(durum_sayilari(self.genel))["sirada"], 2)
        yayin = bolum(self.sayfa, "idpass")
        yayin = yayin[:yayin.index("Önceki geliştirme görevleri")]
        self.assertEqual(dict(durum_sayilari(yayin))["kabul"], None)
        self.assertEqual(dict(durum_sayilari(yayin))["engelli"], 1)

    def test_group_note_appears_only_in_the_total_card(self):
        for p in self.ozet["projeler"]:
            p["plane_okundu"] = True
        sayfa = taskx.plane_sayfa(self.ozet, SIMDI)
        self.assertEqual(sayfa.count("Birinin bu görevlere bakması gerekiyor."), 1)
        self.assertLess(sayfa.index("bakması gerekiyor"), sayfa.index('class="proje"'))

    def test_a_read_error_is_not_presented_as_work_to_do(self):
        # corecore-web could not be read from Plane in this fixture.
        self.assertNotIn("bakması gerekiyor", self.sayfa)
        self.assertIn("Okuyamadığımız görevler de bu grupta olabilir.", self.genel)
        for p in self.ozet["projeler"]:
            p["plane_okundu"] = True
        s = taskx.plane_sayfa(dict(self.ozet, github_hatasi="Bağlantı koptu."), SIMDI)
        self.assertNotIn("bakması gerekiyor", s)

    def test_an_unread_product_gets_a_lower_bound_not_a_percentage(self):
        self.assertIn("1 görev biliyoruz. En az 0 görevin kodu ana dalda.", bolum(self.sayfa, "corecore-web"))
        self.assertNotIn("Bu, yüzde", self.genel)
        self.assertNotIn("Bitenler yüzde", bolum(self.sayfa, "corecore-web"))

    def test_calendar_text_gives_every_reason_for_its_different_total(self):
        h = taskx.takvim_html({"gunler": {}, "aylar": [(2026, 12)], "bugun": "2026-12-27"}, {})
        self.assertIn("Takvim, kodu henüz ana dala girmemiş görevleri ve yayına hazırlık maddelerini de sayar.", h)

    def test_release_note_for_an_unknown_state_gives_the_reason(self):
        self.assertIn("Bu maddede çalışan ajan bulamadık.", self.sayfa)

    def test_every_keyboard_target_has_a_mark_that_is_not_only_a_background(self):
        for hedef in (".dugme:focus-visible > span", ".gun:focus-visible .gun-no", ".kapat:focus-visible .ikon"):
            self.assertIn("[data-klavye] " + hedef, taskx.CSS)

    def test_finished_tasks_are_folded_when_the_level_has_other_groups(self):
        kartlar = bolum(self.sayfa, "corecore").split('<details class="seviye" data-detail="level-')
        self.assertEqual(kartlar[2].count('<details class="bitenler" data-detail="completed">'), 1)
        self.assertNotRegex(self.sayfa, r"<details[^>]*\bopen\b")
        biten = bolum(self.sayfa, "idpass").split('<details class="seviye" data-detail="level-')[-1]
        self.assertIn("ID-1", biten)
        self.assertNotIn("bitenler", biten)

    def test_started_section_exists_only_with_started_tasks(self):
        self.assertIn("Başlayan görevler", bolum(self.sayfa, "corecore"))
        self.assertNotIn("Başlayan görevler", bolum(self.sayfa, "corecore-web"))

    def test_shared_explanations_are_written_once(self):
        for metin in ("Kuyruk, görevleri yapay zekâ ajanlarına dağıtır.", "bir seviyeye dokunun"):
            self.assertEqual(self.sayfa.count(metin), 1, metin)
        b = bolum(self.sayfa, "idpass")
        self.assertGreater(b.index("kabul testlerini ayrıca"), b.rindex('data-grup="bakilacak"><b', 0, b.index("Önceki")))

    def test_github_error_warns_next_to_the_total(self):
        uyari = "GitHub'ı okuyamadık."
        self.assertNotIn(uyari, self.sayfa)
        s = taskx.plane_sayfa(dict(self.ozet, github_hatasi="Bağlantı <koptu>."), SIMDI)
        self.assertEqual(s.count(uyari), 1)
        k = s[s.index('<section class="ilerleme'):]
        k = k[:k.index("</section>")]
        self.assertIn(uyari, k)
        self.assertIn("Bu yüzden bütün grupların sayısı yanlış olabilir. Neden: Bağlantı &lt;koptu&gt;.", k)

    def test_github_error_travels_in_its_own_field(self):
        with patch.dict(os.environ, {"TQ_KUYRUKLAR": "[]"}), \
                patch.object(taskx, "_plane_oku", return_value=({}, [])), \
                patch.object(taskx, "_pull_oku", return_value=({}, "Bağlantı koptu.")), \
                patch.object(taskx, "_onayli", return_value=[]), patch.object(taskx, "_arsiv", return_value=[]), \
                patch.object(taskx, "plane_sayfa", side_effect=lambda o, _: o):
            o = taskx.plane_govdesi(SIMDI)
        self.assertEqual((o["github_hatasi"], o["hatalar"]), ("Bağlantı koptu.", []))

    def test_github_error_stays_while_the_failed_read_is_reused(self):
        depo = {"zaman": 0.0, "pulls": {}, "son": {}}
        with patch.object(taskx, "_PULL", depo), patch("sys.stderr"), \
                patch.object(taskx.urllib.request, "urlopen", side_effect=OSError("bağlantı koptu")) as istek:
            ilk = taskx._pull_oku()
            sayi = istek.call_count
            self.assertIn("bağlantı koptu", ilk[1])
            self.assertEqual(taskx._pull_oku(), ilk)
            self.assertEqual(istek.call_count, sayi)
            depo["zaman"] = time.time() - taskx.GITHUB_SURE - 1
            istek.side_effect = lambda *a, **k: __import__("io").BytesIO(b"[]")
            self.assertIsNone(taskx._pull_oku()[1])

    def test_unread_plane_text_does_not_claim_what_is_known(self):
        self.assertIn("Plane'i okuyamadık. Bu yüzden görevlerin çoğunun durumunu bilmiyoruz.",
                      bolum(self.sayfa, "corecore-web"))

    def test_unknown_total_is_not_written_as_zero(self):
        s = taskx.plane_sayfa(taskx.ilerleme_topla([], {}, {}, {}), SIMDI)
        self.assertNotIn("0 görevden", s)
        self.assertNotIn("Aşağıdaki sayı", s)
        self.assertEqual(s.count("Görev sayısı şu an bilinmiyor."), 4)

    def test_percent_is_at_least_one_after_the_first_finished_task(self):
        self.assertEqual(taskx._gorunen_yuzde({"ana_dal": 1}, 300, 0), 1)
        self.assertEqual(taskx._gorunen_yuzde({}, 300, 0), 0)
        self.assertEqual(taskx._gorunen_yuzde({"ana_dal": 300}, 300, 100), 100)

    def test_headings_are_never_inside_a_span(self):
        acik = 0
        for kapanis, ad in re.findall(r"<(/?)(span|h[1-6])\b", self.sayfa):
            if ad == "span":
                acik += -1 if kapanis else 1
            elif not kapanis:
                self.assertEqual(acik, 0)

    def test_every_card_summary_has_text_for_the_focus_mark(self):
        b = self.sayfa[self.sayfa.index('id="proje-corecore"'):]
        for ozet_ in re.findall(r"<summary.*?</summary>", b, re.S):
            self.assertIn("odak-ad", ozet_)
        self.assertRegex(taskx.CSS, r"\[data-klavye\] summary:focus-visible \.odak-ad \{[^}]*underline 3px")

    def test_texts_say_only_what_the_code_knows(self):
        for eski in ("Gerek kalmadı", "Şu an çalışan görev", "İki ürün", "Ajan görevi kapattı"):
            self.assertNotIn(eski, self.sayfa)
        for yeni in ("PR bulunamadı", "Başladı", "yayına hazırlık maddeleri bu toplama girmez"):
            self.assertIn(yeni, self.sayfa)

    def test_the_first_use_of_pr_and_main_branch_is_explained(self):
        self.assertLess(self.sayfa.index("PR, kodu ana dala ekleme isteğidir."), self.sayfa.index("PR açık"))
        self.assertIn("Ana dal, ürünün asıl kodunun durduğu yerdir.", self.genel)

    def test_task_state_comes_before_queue_and_accounts(self):
        for ad in ("corecore", "idpass", "corecore-web"):
            b = bolum(self.sayfa, ad)
            self.assertLess(b.index("Seviyelere göre görevler"), b.index("Kuyruk ve hesaplar"))

    def test_state_notes_are_written_once_not_in_every_product(self):
        self.assertEqual(self.sayfa.count("Görev sıra bekliyor."), 1)
        self.assertIn("Görev sıra bekliyor.", self.genel)

    def test_products_come_before_the_calendar(self):
        o = dict(self.ozet, takvim=taskx.takvim_verisi([], SIMDI))
        s = taskx.plane_sayfa(o, SIMDI)
        self.assertLess(s.index('id="proje-corecore-web"'), s.index('id="takvim-baslik"'))

    def test_unread_product_is_named_next_to_the_total(self):
        self.assertIn("Plane'den okuyamadığımız ürün: corecore-web.", self.genel)

    def test_unread_product_without_tasks_is_not_shown_as_zero(self):
        o = taskx.ilerleme_topla([], {"corecore": {}, "idpass": {}, "corecore-web": None}, {}, {})
        s = taskx.plane_sayfa(o, SIMDI)
        self.assertIn("Görev sayısı şu an bilinmiyor.", bolum(s, "corecore-web"))
        self.assertNotIn("0 görevden", bolum(s, "corecore-web"))
        self.assertIn("Bu üründe henüz görev yok.", bolum(s, "corecore"))

    def test_rounding_never_says_100_while_a_task_is_open(self):
        is_ = {"CC-%d" % n: {"durum": "Done", "asama": "mvp", "baslik": "x"} for n in range(1, 217)}
        pr = {k: {"kod": "birlesti", "url": ""} for k in is_ if k != "CC-216"}
        s = taskx.plane_sayfa(taskx.ilerleme_topla([], {"corecore": is_, "idpass": {}, "corecore-web": {}}, {}, pr), SIMDI)
        self.assertNotIn("yüzde 100", s)
        self.assertIn("Bitenler yüzde 99 eder.", s)

    def test_pr_link_names_its_task(self):
        self.assertIn('aria-label="PR\'ı aç: CC-06"', self.sayfa)

    def test_heading_levels_do_not_skip(self):
        duzeyler = [int(n) for n in re.findall(r"<h([1-6])\b", self.sayfa)]
        self.assertEqual(duzeyler[0], 1)
        for once, sonra in zip(duzeyler, duzeyler[1:]):
            self.assertLessEqual(sonra, once + 1)


class OkumaTest(unittest.TestCase):
    def test_projeler_birlikte_okunur_hata_ayri_kalir(self):
        import threading

        ids = {ad: ad for ad, _, _ in taskx.PROJELER}
        gate = threading.Barrier(len(ids), timeout=2)

        def getir(alan, ad, onek, uid):
            gate.wait()
            if ad == "idpass":
                raise OSError("Test")
            return {ad: uid}

        with patch.object(taskx, "_PLANE", dict(veri=None, kimlikler=ids)), \
                patch.object(taskx, "_plane_proje", side_effect=getir) as call:
            veri, hatalar = taskx._plane_oku()
            self.assertEqual(veri["corecore"], {"corecore": "corecore"})
            self.assertIsNone(veri["idpass"])
            self.assertEqual(len(hatalar), 1)
            self.assertEqual(taskx._plane_oku(), (veri, hatalar))
            self.assertEqual(call.call_count, len(ids))

    def test_kaynaklar_birbirini_beklemez(self):
        import threading

        gate = threading.Barrier(3, timeout=2)

        async def kuyruk(_):
            gate.wait()
            return []

        def oku():
            gate.wait()
            return {}, []

        with patch.dict(os.environ, {"TQ_KUYRUKLAR": "[]"}), patch.object(taskx, "_plane_oku", oku), \
                patch.object(taskx, "_kuyruklari_oku", kuyruk), patch.object(taskx, "_pull_oku", oku), \
                patch.object(taskx, "_onayli", return_value=[]), patch.object(taskx, "_arsiv", return_value=[]), \
                patch.object(taskx, "plane_sayfa", return_value="ok"):
            self.assertEqual(taskx.plane_govdesi(SIMDI), "ok")

    def test_yerel_kayit_github_kotasi_harcamaz(self):
        import json
        import tempfile
        url = "https://github.com/atonota/corecore/pull/610"
        data = dict(html_url=url, number=610, base=dict(ref="main"), head=dict(ref="task/cc-p18"), state="open")
        with tempfile.NamedTemporaryFile(mode="w") as f, patch.dict(os.environ, {"TQ_PR_VERI": f.name}), \
                patch.object(taskx.urllib.request, "urlopen") as call:
            json.dump(dict(surum=1, pulls={url: data}), f)
            f.flush()
            items, error = taskx._pull_oku()
            self.assertIsNone(error)
            self.assertEqual(items["CC-P18"]["url"], url)
            call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
