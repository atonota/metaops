"""Tests for the Plane task source: mapping, task choice, result writing.

No network: the HTTP layer is replaced by a fake Plane that keeps issues in memory.
"""

import json
import os
import sys
import unittest
from unittest import mock
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import plane  # noqa: E402
import urun  # noqa: E402

ORNEK = {g["kimlik"]: g for g in json.loads(Path(__file__).with_name("ornek_isler.json").read_text())}
BOT = "bot-kullanici"
ETIKETLER = {"l-" + a: a for a in urun.ASAMALAR}
INSAN = "proje-sahibi"
DURUMLAR = [
    {"id": "s-backlog", "name": "Backlog", "group": "backlog"},
    {"id": "s-todo", "name": "Todo", "group": "unstarted"},
    {"id": "s-calisiyor", "name": "In Progress", "group": "started"},
    {"id": "s-engel", "name": "Engelli", "group": "started"},
    {"id": "s-bekliyor", "name": "Birleşme bekliyor", "group": "started"},
    {"id": "s-bitti", "name": "Done", "group": "completed"},
    {"id": "s-iptal", "name": "Cancelled", "group": "cancelled"},
]


class SahtePlane:
    """Answers the few Plane API calls the worker makes."""

    def __init__(self, isler=()):
        self.isler = {i["id"]: dict(i) for i in isler}
        self.yorumlar = []
        self.baglantilar = []
        self.guncellemeler = []

    def __call__(self, yontem, yol, govde=None):
        yol = yol.split("?")[0]
        if yol.endswith("/users/me/"):
            return {"id": BOT}
        if yol.endswith("/states/"):
            return {"results": DURUMLAR, "next_page_results": False}
        if yol.endswith("/labels/"):
            return {"results": [{"id": k, "name": v} for k, v in ETIKETLER.items()], "next_page_results": False}
        if "/comments/" in yol:
            self.yorumlar.append((yol.split("/issues/")[1].split("/")[0], govde["comment_html"]))
            return {"id": "c"}
        if "/links/" in yol:
            uid = yol.split("/issues/")[1].split("/")[0]
            if yontem == "GET":
                return {"results": [{"url": u} for i, u in self.baglantilar if i == uid]}
            if (uid, govde["url"]) in self.baglantilar:  # Plane answers 400 to a repeated address
                raise ValueError("HTTP Error 400: Bad Request")
            self.baglantilar.append((uid, govde["url"]))
            return {"id": "b"}
        if yontem == "PATCH":
            kimlik = yol.rstrip("/").split("/")[-1]
            self.guncellemeler.append((kimlik, govde))
            self.isler[kimlik].update(govde)
            return self.isler[kimlik]
        if yol.split("?")[0].endswith("/issues/"):
            return {"results": list(self.isler.values()), "next_page_results": False}
        raise AssertionError("beklenmeyen istek: %s %s" % (yontem, yol))


def ice_aktarilmis(g, plane_id, durum="s-todo", sira=1):
    return {"id": plane_id, "name": g["baslik"], "description_html": plane.aciklama_html(g["aciklama"]),
            "priority": g["oncelik"], "state": durum, "sequence_id": sira, "labels": ["l-" + g["asama"]],
            "external_source": plane.KAYNAK, "external_id": g["kimlik"], "created_by": BOT}


def proje(istek):
    return plane.Proje(istek, "agentix", "p-idpass", "idpass")


class EslemeTest(unittest.TestCase):
    def test_aciklama_html_ile_geri_okunur(self):
        for g in ORNEK.values():
            self.assertEqual(plane.html_metin(plane.aciklama_html(g["aciklama"])), g["aciklama"])

    def test_ozel_karakterler_kacirilir(self):
        html = plane.aciklama_html("a < b & \"c\"\nikinci satır")
        self.assertNotIn("<b", html)
        self.assertEqual(plane.html_metin(html), "a < b & \"c\"\nikinci satır")

    def test_ice_aktarilan_is_onayli_goreve_doner(self):
        g = ORNEK["ID-57"]
        is_ = ice_aktarilmis(g, "i1")
        gorev = plane.gorev_yap(is_, "idpass", ETIKETLER, BOT)
        self.assertEqual(gorev, g)
        self.assertTrue(plane.onayli_mi(gorev))

    def test_insanin_actigi_is_kendi_kimligini_alir(self):
        is_ = {"id": "i9", "name": "Yeni iş", "description_html": "<p>Ayrıntı</p>", "priority": "urgent",
               "state": "s-todo", "sequence_id": 140, "labels": [], "external_source": None,
               "external_id": None, "created_by": INSAN}
        gorev = plane.gorev_yap(is_, "idpass", {}, BOT)
        self.assertEqual(gorev["kimlik"], "ID-P140")
        self.assertEqual(gorev["depo"], "atonota/idpass")
        self.assertEqual(gorev["dal"], "task/id-p140")
        urun.gorev_dogrula(gorev)

    def test_botun_actigi_yeni_is_de_alinir(self):
        # Owner decision, 26 December 2026: agents may open tasks with the bot key.
        is_ = {"id": "i9", "name": "Ajanın işi", "description_html": "<p>x</p>", "priority": "high",
               "state": "s-todo", "sequence_id": 141, "labels": [], "external_source": None,
               "external_id": None, "created_by": BOT}
        gorev = plane.gorev_yap(is_, "idpass", {}, BOT)
        self.assertEqual(gorev["kimlik"], "ID-P141")
        self.assertEqual(gorev["dal"], "task/id-p141")
        urun.gorev_dogrula(gorev)

    def test_botun_actigi_corecore_isi_alinir(self):
        is_ = {"id": "c9", "name": "Ajanın işi", "description_html": "<p>x</p>", "priority": "urgent",
               "state": "s-todo", "sequence_id": 140, "labels": [], "external_source": None,
               "external_id": None, "created_by": BOT}
        gorev = plane.gorev_yap(is_, "corecore", {}, BOT)
        self.assertEqual(gorev["kimlik"], "CC-P140")
        self.assertEqual(gorev["depo"], "atonota/corecore")

    def test_proje_plane_kisa_adiyla_da_bulunur(self):
        # Plane allows no "-" in a project name. The corecore-web project is found by its id CW.
        projeler = [{"id": "p1", "name": "corecore", "identifier": "CC"},
                    {"id": "p2", "name": "corecore web", "identifier": "CW"}]
        istek = mock.Mock(return_value=projeler)
        proje = plane.ortamdan("corecore-web", istek)
        self.assertEqual(proje.yol, "/api/v1/workspaces/agentix/projects/p2")
        self.assertEqual(proje.ad, "corecore-web")

    def test_corecore_web_isi_kendi_deposuna_gider(self):
        # Owner decision, 26 December 2026: the front end gets its own Plane project and queue.
        is_ = {"id": "w1", "name": "Ön yüz işi", "description_html": "<p>x</p>", "priority": "high",
               "state": "s-todo", "sequence_id": 7, "labels": [], "external_source": None,
               "external_id": None, "created_by": BOT}
        gorev = plane.gorev_yap(is_, "corecore-web", {}, BOT)
        self.assertEqual(gorev["kimlik"], "CW-P7")
        self.assertEqual(gorev["depo"], "atonota/corecore-web")
        self.assertEqual(gorev["dal"], "task/cw-p7")
        urun.gorev_dogrula(gorev)

    def test_baska_urunun_kimligi_alinmaz(self):
        is_ = ice_aktarilmis(ORNEK["CC-49"], "i2")
        self.assertIsNone(plane.gorev_yap(is_, "idpass", {}, BOT))

    def test_sonuc_durumu(self):
        self.assertEqual(plane.sonuc_durumu("pr"), "Birleşme bekliyor")
        self.assertEqual(plane.sonuc_durumu("gereksiz"), "Done")
        for tur in ("engel", "hata", "yerel", "kapsam_disi"):
            self.assertEqual(plane.sonuc_durumu(tur), "Engelli")
        for tur in ("kota", "giris"):
            self.assertEqual(plane.sonuc_durumu(tur), "Todo")


class GorevAlTest(unittest.TestCase):
    def test_en_kucuk_sirali_todo_alinir_ve_calisiyor_olur(self):
        a, b, c = ORNEK["ID-57"], ORNEK["ID-52"], ORNEK["ID-57"]
        sahte = SahtePlane([ice_aktarilmis(a, "i1", sira=5), ice_aktarilmis(b, "i2", sira=3),
                            ice_aktarilmis(c, "i3", durum="s-bitti", sira=1)])
        sonuc = proje(sahte).gorev_al("03")
        self.assertEqual(sonuc["plane_id"], "i2")
        self.assertEqual(sonuc["gorev"], b)
        self.assertTrue(plane.onayli_mi(sonuc["gorev"]))
        self.assertEqual(sahte.isler["i2"]["state"], "s-calisiyor")
        self.assertIn("03", sahte.yorumlar[0][1])

    def test_acil_is_once_alinir(self):
        a, b = ORNEK["ID-57"], ORNEK["ID-52"]
        acil = dict(ice_aktarilmis(b, "i2", sira=9), priority="urgent")
        sahte = SahtePlane([ice_aktarilmis(a, "i1", sira=1), acil])
        self.assertEqual(proje(sahte).gorev_al("03")["plane_id"], "i2")

    def test_iki_sunucu_gorevleri_payla_bolusur(self):
        # Two Temporal servers serve one project. Each takes only its share, so no task runs twice.
        a, b = ORNEK["ID-57"], ORNEK["ID-52"]
        isler = [ice_aktarilmis(a, "i1", sira=4), ice_aktarilmis(b, "i2", sira=7)]
        with mock.patch.dict(os.environ, {"TQ_PLANE_PAY": "1/2"}):
            self.assertEqual(proje(SahtePlane([dict(i) for i in isler])).gorev_al("03")["plane_id"], "i2")
        with mock.patch.dict(os.environ, {"TQ_PLANE_PAY": "0/2"}):
            self.assertEqual(proje(SahtePlane([dict(i) for i in isler])).gorev_al("03")["plane_id"], "i1")
        with mock.patch.dict(os.environ, {"TQ_PLANE_PAY": "1/2"}):
            self.assertIsNone(proje(SahtePlane([dict(isler[0])])).gorev_al("03"))

    def test_gecersiz_pay_reddedilir(self):
        for deger in ("2/2", "x", "1/0", "-1/2"):
            with mock.patch.dict(os.environ, {"TQ_PLANE_PAY": deger}):
                with self.assertRaises(ValueError):
                    proje(SahtePlane([])).gorev_al("03")

    def test_is_yoksa_bos_doner(self):
        sahte = SahtePlane([ice_aktarilmis(ORNEK["ID-57"], "i1", durum="s-bitti")])
        self.assertIsNone(proje(sahte).gorev_al("03"))

    def test_gecersiz_is_engellenir_ve_siradaki_alinir(self):
        baska_urun = ice_aktarilmis(ORNEK["CC-49"], "i0", sira=1)
        sahte = SahtePlane([baska_urun, ice_aktarilmis(ORNEK["ID-57"], "i1", sira=2)])
        self.assertEqual(proje(sahte).gorev_al("03")["plane_id"], "i1")
        self.assertEqual(sahte.isler["i0"]["state"], "s-engel")


def yeni_is(sira, durum="s-todo", metin="Deneme işi."):
    return {"id": "i%d" % sira, "name": "İş %d" % sira, "description_html": plane.aciklama_html(metin),
            "priority": "high", "state": durum, "sequence_id": sira, "labels": [], "external_source": None,
            "external_id": None, "created_by": BOT}


class OnSartTest(unittest.TestCase):
    SART = "BAŞLAMA ŞARTI: Önce şu görevler birleşmeli: CC-P1."

    def al(self, isler, prlar=None, **ortam):
        sahte = SahtePlane(isler)
        p = plane.Proje(sahte, "agentix", "p-corecore", "corecore", prlar=(prlar or {}).get)
        with mock.patch.dict(os.environ, ortam):
            sonuc = p.gorev_al("03")
        return sonuc and sonuc["plane_id"], sahte

    def test_on_sarti_birlesen_is_alinir(self):
        isler = [yeni_is(1, "s-bitti"), yeni_is(2, metin=self.SART)]
        self.assertEqual(self.al(isler, {("atonota/corecore", "task/cc-p1"): ["MERGED"]})[0], "i2")

    def test_pr_acik_ise_is_sirada_kalir(self):
        # "Done" in Plane only says that the PR is open.
        isler = [yeni_is(1, "s-bitti"), yeni_is(2, metin=self.SART), yeni_is(3)]
        alinan, sahte = self.al(isler, {("atonota/corecore", "task/cc-p1"): ["OPEN"]})
        self.assertEqual(alinan, "i3")
        self.assertEqual(sahte.isler["i2"]["state"], "s-todo")
        self.assertEqual([k for k, _ in sahte.yorumlar], ["i3"])

    def test_birlesmeden_kapanan_pr_sarti_saglamaz(self):
        isler = [yeni_is(1, "s-bitti"), yeni_is(2, metin=self.SART)]
        self.assertIsNone(self.al(isler, {("atonota/corecore", "task/cc-p1"): ["CLOSED"]})[0])

    def test_pr_gerektirmeden_biten_is_sarti_saglar(self):
        isler = [yeni_is(1, "s-bitti"), yeni_is(2, metin=self.SART)]
        self.assertEqual(self.al(isler, {("atonota/corecore", "task/cc-p1"): []})[0], "i2")

    def test_bitmeyen_is_sarti_saglamaz(self):
        self.assertIsNone(self.al([yeni_is(1, "s-calisiyor"), yeni_is(2, metin=self.SART)])[0])

    def test_baska_urunun_isi_pr_ile_denetlenir(self):
        isler = [yeni_is(2, metin="BAŞLAMA ŞARTI: Önce şu görevler birleşmeli: CW-P80.")]
        self.assertIsNone(self.al(isler, {("atonota/corecore-web", "task/cw-p80"): []})[0])
        self.assertEqual(self.al(isler, {("atonota/corecore-web", "task/cw-p80"): ["MERGED"]})[0], "i2")

    def test_github_yanit_vermezse_is_bekler(self):
        # `None` means that GitHub gave no answer.
        self.assertIsNone(self.al([yeni_is(1, "s-bitti"), yeni_is(2, metin=self.SART)])[0])

    def test_ayni_dosyaya_dokunan_is_bekler(self):
        isler = [yeni_is(1, "s-calisiyor", "Referans: apps/a/x.py, apps/a/y.py"),
                 yeni_is(2, metin="Referans: apps/a/y.py"), yeni_is(3, metin="Referans: apps/b/z.py")]
        self.assertEqual(self.al(isler, TQ_PLANE_DOSYA="1")[0], "i3")
        self.assertEqual(self.al(isler)[0], "i2")

    def test_acik_pr_da_dosyayi_tutar(self):
        isler = [yeni_is(1, "s-bitti", "Referans: apps/a/y.py"), yeni_is(2, metin="Referans: apps/a/y.py")]
        dal = ("atonota/corecore", "task/cc-p1")
        self.assertIsNone(self.al(isler, {dal: ["OPEN"]}, TQ_PLANE_DOSYA="1")[0])
        self.assertEqual(self.al(isler, {dal: ["MERGED"]}, TQ_PLANE_DOSYA="1")[0], "i2")


class BirlesmeBekleyenTest(unittest.TestCase):
    """"Done" is written only after the PR is merged."""

    DAL = ("atonota/corecore", "task/cc-p1")

    def al(self, durum, prlar, **ortam):
        sahte = SahtePlane([yeni_is(1, durum, "Referans: apps/a/y.py"), yeni_is(2, metin="Referans: apps/a/y.py")])
        p = plane.Proje(sahte, "agentix", "p-corecore", "corecore", prlar={self.DAL: prlar}.get)
        with mock.patch.dict(os.environ, {"TQ_PLANE_DOSYA": "1", **ortam}):
            alinan = p.gorev_al("03")
        return alinan and alinan["plane_id"], sahte

    def test_birlesen_is_bitti_olur_ve_dosyayi_birakir(self):
        alinan, sahte = self.al("s-bekliyor", ["CLOSED", "MERGED"])
        self.assertEqual(sahte.isler["i1"]["state"], "s-bitti")
        self.assertEqual(alinan, "i2")

    def test_acik_pr_bekler_ve_dosyayi_tutar(self):
        alinan, sahte = self.al("s-bekliyor", ["OPEN"])
        self.assertEqual(sahte.isler["i1"]["state"], "s-bekliyor")
        self.assertIsNone(alinan)

    def test_birlesmeden_kapanan_pr_engelli_olur_ve_nedeni_yazilir(self):
        _, sahte = self.al("s-bekliyor", ["CLOSED"])
        self.assertEqual(sahte.isler["i1"]["state"], "s-engel")
        self.assertIn("birleşmeden kapandı", dict(sahte.yorumlar)["i1"])

    def test_github_yanit_vermezse_ya_da_pr_yoksa_durum_degismez(self):
        for prlar in (None, []):
            _, sahte = self.al("s-bekliyor", prlar)
            self.assertEqual(sahte.isler["i1"]["state"], "s-bekliyor")

    def test_baska_payin_isine_dokunulmaz(self):
        _, sahte = self.al("s-bekliyor", ["MERGED"], TQ_PLANE_PAY="0/2")
        self.assertEqual(sahte.isler["i1"]["state"], "s-bekliyor")

    def test_birlesme_bekleyen_is_pr_olmadan_sarti_saglamaz(self):
        sahte = SahtePlane([yeni_is(1, "s-bekliyor"), yeni_is(2, metin=OnSartTest.SART)])
        p = plane.Proje(sahte, "agentix", "p-corecore", "corecore", prlar={self.DAL: []}.get)
        self.assertIsNone(p.gorev_al("03"))


class PrDurumlariTest(unittest.TestCase):
    def test_acik_liste_bir_kez_okunur_ve_birlesen_saklanir(self):
        cagrilar, an = [], [0]

        def oku(*args):
            cagrilar.append(args)
            return [{"headRefName": "task/cc-p2"}] if "open" in args else [{"state": "MERGED"}]

        pr = plane.PrDurumlari(oku, lambda: an[0])
        self.assertEqual(pr(("d", "task/cc-p2")), ["OPEN"])
        self.assertEqual(pr(("d", "task/cc-p1")), ["MERGED"])
        self.assertEqual(pr(("d", "task/cc-p1")), ["MERGED"])
        self.assertEqual(len(cagrilar), 2)
        an[0] = 61
        self.assertEqual(pr(("d", "task/cc-p2")), ["OPEN"])
        self.assertEqual(len(cagrilar), 3)

    def test_yanit_yoksa_bilinmiyor_doner(self):
        self.assertIsNone(plane.PrDurumlari(lambda *a: None)(("d", "task/cc-p1")))


class SonucYazTest(unittest.TestCase):
    def test_pr_birlesmeyi_bekler_ve_baglanti_eklenir(self):
        sahte = SahtePlane([ice_aktarilmis(ORNEK["ID-57"], "i1", durum="s-calisiyor")])
        url = "https://github.com/atonota/idpass/pull/9"
        proje(sahte).sonuc_yaz("i1", {"tur": "pr", "ayrinti": url, "sure_dk": 12.5}, "03")
        self.assertEqual(sahte.isler["i1"]["state"], "s-bekliyor")
        self.assertEqual(sahte.baglantilar, [("i1", url)])
        self.assertIn(url, sahte.yorumlar[-1][1])

    def test_var_olan_baglanti_ikinci_kez_eklenmez(self):
        sahte = SahtePlane([ice_aktarilmis(ORNEK["ID-57"], "i1", durum="s-calisiyor")])
        url = "https://github.com/atonota/idpass/pull/9"
        sahte.baglantilar.append(("i1", url))
        proje(sahte).sonuc_yaz("i1", {"tur": "pr", "ayrinti": url}, "03")
        self.assertEqual(sahte.isler["i1"]["state"], "s-bekliyor")
        self.assertEqual(sahte.baglantilar, [("i1", url)])

    def test_engel_engelli_olur(self):
        sahte = SahtePlane([ice_aktarilmis(ORNEK["ID-57"], "i1", durum="s-calisiyor")])
        proje(sahte).sonuc_yaz("i1", {"tur": "engel", "ayrinti": "anahtar <yok>"}, "03")
        self.assertEqual(sahte.isler["i1"]["state"], "s-engel")
        self.assertIn("anahtar &lt;yok&gt;", sahte.yorumlar[-1][1])

    def test_kota_isi_geri_koyar(self):
        sahte = SahtePlane([ice_aktarilmis(ORNEK["ID-57"], "i1", durum="s-calisiyor")])
        proje(sahte).sonuc_yaz("i1", {"tur": "kota", "ayrinti": "limit"}, "03")
        self.assertEqual(sahte.isler["i1"]["state"], "s-todo")


if __name__ == "__main__":
    unittest.main()


class SonucNotuTest(unittest.TestCase):
    def test_not_yorumda_gorunur(self):
        html = plane.sonuc_html({"tur": "pr", "ayrinti": "u", "not": "Yalnız test eklendi."}, "04")
        self.assertIn("Yalnız test eklendi.", html)
