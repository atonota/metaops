import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import izle


class IzleTest(unittest.TestCase):
    def setUp(self):
        self.failed = dict(status="COMPLETED", conclusion="FAILURE", name="dev-tests",
                           completedAt="2026-12-29T12:01:20Z")
        self.pr = dict(headRefName="task/cc-p1", baseRefName="main", number=5, state="OPEN",
                       isCrossRepository=False, isDraft=False, mergeable="MERGEABLE",
                       author={"login": "karacaismail"}, labels=[{"name": "propr"}],
                       createdAt="2026-12-29T12:00:00Z", headRefOid="a"*40,
                       commits=[], statusCheckRollup=[self.failed],
                       url="https://github.com/atonota/corecore/pull/5")

    def test_ayni_kayit_ve_sinir(self):
        self.assertTrue(izle.duzelt(self.pr, []))
        self.assertFalse(izle.duzelt(self.pr, ["a"*40]))
        self.assertFalse(izle.duzelt(self.pr, ["b", "c", "d"]))
        for change in [dict(isCrossRepository=True), dict(author={"login": "other"}), dict(labels=[]),
                       dict(isDraft=True), dict(baseRefName="dev"), dict(state="MERGED")]:
            self.assertFalse(izle.duzelt(dict(self.pr, **change), []))

    def test_bekleyen_ve_iptal_tekrar_edilmez(self):
        for checks in [[], [self.failed, dict(status="IN_PROGRESS")],
                       [dict(self.failed, conclusion="SUCCESS")], [dict(self.failed, conclusion="CANCELLED")]]:
            self.assertFalse(izle.duzelt(dict(self.pr, statusCheckRollup=checks), []))

    def test_kodlama_ve_bekleme_cakisma_yapmaz(self):
        now = izle.zaman(self.pr["createdAt"])
        data = izle.olc(self.pr, now-120, now+300)
        self.assertEqual((data["kodlama_sn"], data["test_bekleme_sn"]), (120, 80))
        self.pr["statusCheckRollup"] = [dict(status="QUEUED")]
        self.assertEqual(izle.olc(self.pr, None, now+100)["test_bekleme_sn"], 100)
        self.assertIsNone(izle.olc(self.pr, None, now+100)["kodlama_sn"])

    def test_geride_kalan_surum_elle_tasinan_is_ve_tekrar(self):
        from unittest.mock import Mock
        import plane
        p = Mock(ad="corecore", yol="/p")
        p.durumlar.return_value = {plane.BIRLESECEK: "w"}
        item = dict(id="u", state="w", sequence_id=1, updated_at=1)
        p.istek.return_value = item
        seen = {}
        ok = Mock(return_value=self.pr)
        def check(read):
            return izle.geri_ver(p, "u", self.pr, read, seen, Mock())
        self.assertFalse(check(Mock(return_value=dict(self.pr, headRefOid="b"*40))))
        p.istek.side_effect = [item, dict(item, updated_at=2)]
        self.assertFalse(check(ok))
        p.istek.side_effect = None
        self.assertTrue(check(ok))
        self.assertFalse(check(ok))
        p.durum_yap.assert_called_once_with("u", plane.ALINACAK)

    def test_biten_duzeltme_sayaci_durur(self):
        now = izle.zaman(self.pr["createdAt"])
        self.assertEqual(izle.olc(self.pr, now+60, now+1000, now+70)["kodlama_sn"], 10)

    def test_yazma_sonrasi_kopma(self):
        from unittest.mock import Mock
        import plane
        p = Mock(ad="corecore", yol="/p")
        p.durumlar.return_value = {plane.BIRLESECEK: "w"}
        item = dict(id="u", state="w", sequence_id=1, updated_at=1)
        p.istek.side_effect = [item, item, dict(item, state="todo")]
        seen, saved = {}, {}
        p.durum_yap.side_effect = TimeoutError()
        with self.assertRaises(TimeoutError):
            izle.geri_ver(p, "u", self.pr, lambda _: self.pr, seen, lambda: saved.update(seen))
        self.assertFalse(izle.duzelt(self.pr, saved[self.pr["url"]]))

    def test_gec_etiket_yalniz_ozeti_bir_kere_uyandirir(self):
        from unittest.mock import Mock
        send = Mock()
        done = {}
        pr = dict(self.pr, labels=[{"name": x} for x in ["propr", "auto-merge"]],
                  statusCheckRollup=[dict(name="build-and-test", conclusion="SUCCESS",
                     detailsUrl="https://github.com/atonota/corecore/actions/runs/12/job/34")])
        kayit = dict(ayrinti=pr["url"], surum=pr["headRefOid"], otomatik=True, gec_etiket=True)
        for r in (dict(kayit, surum="wrong"), kayit, kayit):
            izle.etiket(pr, r, "atonota/corecore", send, done, Mock())
        send.assert_called_once_with("api", "--method", "POST", "repos/atonota/corecore/actions/jobs/34/rerun")
