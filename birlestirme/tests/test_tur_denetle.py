import subprocess, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import tur_denetle as t


class Karar(unittest.TestCase):
    def k(self, baslik, dosyalar=("src/a.py",), govde="", tam=True):
        s = t.karar(baslik, govde, list(dosyalar), tam)
        return s["baslik"], s["belirsiz"]

    def test_dogru_baslik_degismez(self):
        for b in ("fix: giriş açılır", "feat(panel): rapor iner", "feat!: eski uç kalktı", "content: yazı"):
            self.assertEqual(self.k(b), (b, False))

    def test_yalniz_belge_ozellik_olamaz(self):
        self.assertEqual(self.k("feat(ai): kılavuz", ["docs/a.md", "README.md"]), ("docs(ai): kılavuz", False))

    def test_yalniz_test_ozellik_olamaz(self):
        self.assertEqual(self.k("feat: sınama", ["tests/a.py", "src/b.test.ts"]), ("test: sınama", False))

    def test_yalniz_ci_belirsizdir(self):
        self.assertEqual(self.k("feat: ortak akış", [".github/workflows/a.yml"]), ("feat: ortak akış", True))

    def test_sonradan_kod_gelirse_belirsiz(self):
        for b in ("test: rapor", "docs: rapor", "ci: rapor"):
            self.assertEqual(self.k(b, ["tests/a.py", "src/a.py"]), (b, True))

    def test_bozuk_yazilan_unlem_kaybolmaz(self):
        for b in ("Feat!: eski uç kalktı", "feat!:x", "feat(api)! : x"):
            self.assertEqual(self.k(b, ["docs/a.md"]), (b, True))

    def test_docs_icindeki_kod_belge_sayilmaz(self):
        self.assertEqual(self.k("feat: arama", ["docs/src/search.tsx"]), ("feat: arama", False))

    def test_karisik_dosyada_feat_kalir(self):
        self.assertEqual(self.k("feat: rapor", ["docs/a.md", "src/a.py"]), ("feat: rapor", False))

    def test_belge_ve_test_karisiksa_belirsiz(self):
        self.assertEqual(self.k("feat: rapor", ["docs/a.md", "tests/a.py"]), ("feat: rapor", True))

    def test_tursuz_kod_belirsiz_ve_baslik_ayni(self):
        self.assertEqual(self.k("CC-P1: Rapor"), ("CC-P1: Rapor", True))

    def test_tursuz_belge_tur_alir(self):
        self.assertEqual(self.k("Kılavuz", ["docs/a.md"]), ("docs: Kılavuz", False))

    def test_asla_feat_uretmez(self):
        for b in ("Yeni özellik", "chore: x", "fix: y", "incele: z"):
            self.assertFalse(self.k(b)[0].startswith("feat"))

    def test_incele_belirsizdir(self):
        self.assertTrue(self.k("incele(ai): x")[1])

    def test_govdedeki_bozma_notu_yalniz_etiketlenir(self):
        self.assertEqual(self.k("fix(api): x", govde="a\n\nBREAKING CHANGE: eski uç yok"), ("fix(api): x", True))
        self.assertEqual(self.k("feat: x", ["docs/a.md"], govde="BREAKING CHANGE: uç"), ("feat: x", True))

    def test_bos_bozma_notu_sayilmaz(self):
        for g in ("BREAKING CHANGE: yok", "<!--\nBREAKING CHANGE: yazın\n-->", "```\nBREAKING CHANGE: örnek\n```"):
            self.assertEqual(self.k("fix: x", govde=g), ("fix: x", False))

    def test_kapanmayan_yorum_hizli_ve_gizlidir(self):
        import time
        b = time.monotonic()
        self.assertEqual(self.k("fix: x", govde="<!--" * 16000 + "\nBREAKING CHANGE: a"), ("fix: x", False))
        self.assertLess(time.monotonic() - b, 0.5)

    def test_geri_alma_basligi_degismez(self):
        b = 'Revert "feat: x"'
        self.assertEqual(self.k(b, ["docs/a.md"]), (b, True))

    def test_propr_basligina_dokunulmaz(self):
        b = "⚠️❻ [169 by Opus] Kılavuz"
        self.assertEqual(self.k(b, ["docs/a.md"]), (b, True))

    def test_unlem_korunur(self):
        self.assertEqual(self.k("feat!: x", ["docs/a.md"]), ("feat!: x", False))

    def test_astro_icerigi_belge_sayilmaz(self):
        self.assertEqual(self.k("feat: yazı", ["src/content/blog/a.md"]), ("feat: yazı", False))

    def test_eksik_dosya_listesiyle_duzeltme_yok(self):
        self.assertEqual(self.k("feat: x", ["docs/a.md"], tam=False), ("feat: x", False))
        self.assertEqual(self.k("feat: x", []), ("feat: x", False))


class Akis(unittest.TestCase):
    def test_gh_bozulursa_is_durmaz(self):
        with mock.patch.object(t, "gh", side_effect=subprocess.CalledProcessError(1, "gh")):
            self.assertEqual(t.main(["a/b", "1", "--uygula"]), 0)

    def _calis(self, arg, pr, dosya):
        cagri = []
        def gh(*a, girdi=None):
            cagri.append((a, girdi))
            if a[-1].endswith("/files?per_page=100"): return dosya
            if a[-1] == "repos/a/b/pulls/1": return pr
            return {}
        with mock.patch.object(t, "gh", gh): self.assertEqual(t.main(arg), 0)
        return [c for c in cagri if "-X" in c[0]]

    PR = {"title": "feat: k", "body": None, "changed_files": 1, "labels": [], "state": "open"}

    def test_onizleme_yazmaz(self):
        self.assertEqual(self._calis(["a/b", "1"], self.PR, [{"filename": "docs/a.md"}]), [])

    def test_uygula_yalniz_basligi_yazar(self):
        y = self._calis(["a/b", "1", "--uygula"], self.PR, [{"filename": "docs/a.md"}])
        self.assertEqual([c[1] for c in y], [{"title": "docs: k"}])

    def test_tasinan_kod_belge_sayilmaz(self):
        d = [{"filename": "docs/a.md", "previous_filename": "src/a.py"}]
        self.assertEqual(self._calis(["a/b", "1", "--uygula"], self.PR, d), [])

    def test_kapali_pr_degismez(self):
        self.assertEqual(self._calis(["a/b", "1", "--uygula"], {**self.PR, "state": "closed"}, [{"filename": "docs/a.md"}]), [])

    def test_arada_degisen_baslik_ezilmez(self):
        okunan = [self.PR, {**self.PR, "title": "feat!: k"}]
        yazilan = []
        def gh(*a, girdi=None):
            if "-X" in a: yazilan.append(girdi)
            return [{"filename": "docs/a.md"}] if "files" in a[-1] else okunan.pop(0)
        with mock.patch.object(t, "gh", gh): self.assertEqual(t.main(["a/b", "1", "--uygula"]), 0)
        self.assertEqual(yazilan, [])

    def test_arada_yeni_kod_gelirse_hicbir_sey_yazilmaz(self):
        for baslik, dosya in (("feat: k", "docs/a.md"), ("belirsiz", "src/a.py")):
            ilk = {**self.PR, "title": baslik, "head": {"sha": "a"}}
            okunan, cagri = [ilk, {**ilk, "head": {"sha": "b"}}], []
            def gh(*a, girdi=None):
                cagri.append(a)
                return [{"filename": dosya}] if "files" in a[-1] else okunan.pop(0)
            with mock.patch.object(t, "gh", gh):
                t.main(["a/b", "1", "--uygula"])
            self.assertFalse([c for c in cagri if "-X" in c], baslik)

    def test_baslik_yazilamazsa_etiket_konur(self):
        yazilan = []
        def gh(*a, girdi=None):
            if "PATCH" in a: raise subprocess.CalledProcessError(1, "gh")
            if "-X" in a: yazilan.append(girdi)
            return [{"filename": "docs/a.md"}] if "files" in a[-1] else self.PR
        with mock.patch.object(t, "gh", gh): self.assertEqual(t.main(["a/b", "1", "--uygula"]), 0)
        self.assertEqual(yazilan, [{"labels": [t.ETIKET]}])

    def test_etiket_eklenir_ve_kalkar(self):
        y = self._calis(["a/b", "1", "--uygula"], {**self.PR, "title": "Rapor"}, [{"filename": "a.py"}])
        self.assertIn({"labels": [t.ETIKET]}, [c[1] for c in y])
        y = self._calis(["a/b", "1", "--uygula"], {**self.PR, "title": "fix: r", "labels": [{"name": t.ETIKET}]}, [{"filename": "a.py"}])
        self.assertIn("DELETE", y[0][0])


class IsAkisi(unittest.TestCase):
    METIN = (Path(__file__).resolve().parents[2] / ".github/workflows/tur-denetimi.yml").read_text(encoding="utf-8")

    def test_is_hicbir_zaman_pr_durdurmaz(self):
        self.assertIn("workflow_call", self.METIN)
        self.assertEqual(self.METIN.count("continue-on-error: true"), self.METIN.count("- name: "))

    def test_iptal_kirmizi_sayilmasin_diye_grup_yok(self):
        self.assertNotIn("concurrency:", self.METIN)
        self.assertEqual(self.METIN.count("        timeout-minutes: 1"), self.METIN.count("- name: "))

    def test_yalniz_tam_commit_kodu_calisir(self):
        self.assertIn("^[0-9a-f]{40}$", self.METIN)
        self.assertEqual(self.METIN.count("if: steps.kod.outcome == 'success'"), 2)

    def test_github_in_kapattigi_olay_kullanilmaz(self):
        self.assertIn("if: github.event_name == 'pull_request'\n", self.METIN)
        self.assertNotIn("pull_request_target", self.METIN)

    def test_pr_kodu_indirilmez(self):
        self.assertIn("repository: atonota/metaops", self.METIN)
        self.assertNotIn("pull_request.head", self.METIN)
        self.assertNotIn("pull_request.title", self.METIN)


if __name__ == "__main__":
    unittest.main()
