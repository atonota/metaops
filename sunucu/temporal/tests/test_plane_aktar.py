"""Import of the approved tasks into a fake Plane kept in memory."""

import itertools
import json
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import plane  # noqa: E402
import plane_aktar  # noqa: E402

ORNEK = json.loads(Path(__file__).with_name("ornek_isler.json").read_text())


class BosPlane:
    def __init__(self):
        self.sayi = itertools.count(1)
        self.projeler = []
        self.durumlar = {}
        self.etiketler = {}
        self.isler = {}
        self.yorumlar = []
        self.baglantilar = []

    def __call__(self, yontem, yol, govde=None):
        yol = yol.split("?")[0]
        parca = yol.strip("/").split("/")
        if yol.endswith("/projects/"):
            if yontem == "POST":
                p = dict(govde, id="p%d" % next(self.sayi))
                self.projeler.append(p)
                self.durumlar[p["id"]] = [{"id": p["id"] + "-" + n, "name": n} for n in
                                          ("Backlog", "Todo", "In Progress", "Done", "Cancelled")]
                self.etiketler[p["id"]] = []
                self.isler[p["id"]] = []
                return p
            return {"results": self.projeler}
        pid = parca[parca.index("projects") + 1]
        if yol.endswith("/states/"):
            if yontem == "POST":
                self.durumlar[pid].append({"id": pid + "-" + govde["name"], "name": govde["name"]})
            return {"results": self.durumlar[pid]}
        if yol.endswith("/labels/"):
            if yontem == "POST":
                self.etiketler[pid].append({"id": "l-" + govde["name"], "name": govde["name"]})
            return {"results": self.etiketler[pid]}
        if yol.endswith("/comments/"):
            self.yorumlar.append((parca[-2], govde["comment_html"]))
            return {}
        if yol.endswith("/links/"):
            if yontem == "GET":
                return {"results": [{"url": u} for i, u in self.baglantilar if i == parca[-2]]}
            self.baglantilar.append((parca[-2], govde["url"]))
            return {}
        if yol.endswith("/issues/"):
            if yontem == "POST":
                i = dict(govde, id="i%d" % next(self.sayi))
                self.isler[pid].append(i)
                return i
            return {"results": self.isler[pid]}
        raise AssertionError(yol)


class AktarTest(unittest.TestCase):
    def test_iki_proje_acilir_ve_gorevler_dogru_projeye_girer(self):
        p = BosPlane()
        sayac = plane_aktar.aktar(p, "agentix", ORNEK, {}, yaz=lambda _: None)
        self.assertEqual(sorted(x["name"] for x in p.projeler), ["corecore", "idpass"])
        self.assertEqual(sayac["idpass"], (2, 2, 0))
        self.assertEqual(sayac["corecore"], (10, 10, 0))
        idp = next(x["id"] for x in p.projeler if x["name"] == "idpass")
        self.assertEqual({i["external_id"] for i in p.isler[idp]}, {"ID-57", "ID-52"})
        self.assertTrue(all(i["state"] == idp + "-Todo" for i in p.isler[idp]))
        self.assertIn(idp + "-" + plane.ENGELLI, [d["id"] for d in p.durumlar[idp]])

    def test_bitmis_gorev_done_olur_pr_baglantisi_ve_yorum_eklenir(self):
        p = BosPlane()
        url = "https://github.com/atonota/corecore/pull/504"
        sonuclar = {"CC-01": {"tur": "pr", "ayrinti": url, "hesap": "02"},
                    "CC-02": {"tur": "gereksiz", "ayrinti": "a.py test_x test_y", "hesap": "04"},
                    "CC-03": {"tur": "engel", "ayrinti": "x", "hesap": "03"}}
        sayac = plane_aktar.aktar(p, "agentix", ORNEK, sonuclar, yaz=lambda _: None)
        self.assertEqual(sayac["corecore"], (10, 10, 2))
        cc = next(x["id"] for x in p.projeler if x["name"] == "corecore")
        durum = {i["external_id"]: i["state"] for i in p.isler[cc]}
        self.assertEqual(durum["CC-01"], cc + "-Done")
        self.assertEqual(durum["CC-02"], cc + "-Done")
        self.assertEqual(durum["CC-03"], cc + "-Todo")
        self.assertEqual([u for _, u in p.baglantilar], [url])
        self.assertEqual(len(p.yorumlar), 2)

    def test_ikinci_calisma_bir_sey_eklemez(self):
        p = BosPlane()
        plane_aktar.aktar(p, "agentix", ORNEK, {}, yaz=lambda _: None)
        sayac = plane_aktar.aktar(p, "agentix", ORNEK, {}, yaz=lambda _: None)
        self.assertEqual(sayac["corecore"], (10, 0, 0))
        self.assertEqual(len(p.projeler), 2)
        self.assertEqual(sum(len(v) for v in p.isler.values()), 12)

    def test_onaysiz_liste_reddedilir(self):
        with self.assertRaises(ValueError):
            plane_aktar.aktar(BosPlane(), "agentix", [dict(ORNEK[0], baslik="Başka")], {}, yaz=lambda _: None)


if __name__ == "__main__":
    unittest.main()
