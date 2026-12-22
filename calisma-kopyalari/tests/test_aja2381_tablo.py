"""AJA-2381 tablosunun biçimini denetler.

Tablo 117 çalışma kopyasının her biri için bir satır taşır.
Her satırın sonucu izinli değerlerden biridir.
"PR gerekli" satırındaki kopya kaldırılmış olamaz.
"""

import pathlib
import unittest

TABLO = pathlib.Path(__file__).resolve().parents[1] / "aja-2381-tablo.md"
SONUCLAR = {"taşındı", "gereksiz", "PR gerekli"}
KOPYA = {"bu işte kaldırıldı", "önceden kaldırılmıştı", "duruyor"}


def satirlar():
    rows = []
    metin = TABLO.read_text(encoding="utf-8").split("\n## Tablo\n", 1)[1]
    for line in metin.splitlines():
        if not line.startswith("| ") or line.startswith("| Sıra") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)
    return rows


class TabloTest(unittest.TestCase):
    def test_tablo_dosyasi_var(self):
        self.assertTrue(TABLO.is_file(), TABLO)

    def test_117_satir_ve_tekil_klasor(self):
        rows = satirlar()
        self.assertEqual(len(rows), 117)
        self.assertEqual(len({r[1] for r in rows}), 117)
        self.assertEqual([int(r[0]) for r in rows], list(range(1, 118)))

    def test_her_satir_yedi_sutun_ve_izinli_deger(self):
        for r in satirlar():
            self.assertEqual(len(r), 7, r)
            self.assertIn(r[4], SONUCLAR, r)
            self.assertIn(r[6], KOPYA, r)
            self.assertTrue(r[5], r)

    def test_pr_gerekli_kopya_bu_iste_kaldirilmaz(self):
        for r in satirlar():
            if r[4] == "PR gerekli":
                self.assertNotEqual(r[6], "bu işte kaldırıldı", r)


if __name__ == "__main__":
    unittest.main()
