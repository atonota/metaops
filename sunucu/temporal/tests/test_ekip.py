"""Queue capacity, collision and bounded work regression checks."""

import os
import tempfile
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import plane
import plane_akis
import urun
import degisiklik_testi
from kilit import ortak_oku


class EkipTest(unittest.TestCase):
    def test_nine_overlapping_scans_read_once_with_original_timestamp(self):
        gate = Barrier(9)
        fetch = Mock(return_value=[{"state": "old"}])

        def scan(_):
            since = time.time_ns()
            gate.wait()
            return ortak_oku("issues", fetch, 60, since)

        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(os.environ, TQ_KILIT=root),
        ):
            with ThreadPoolExecutor(max_workers=9) as pool:
                reads = list(pool.map(scan, range(9)))
            self.assertEqual(len({stamp for stamp, _ in reads}), 1)
            self.assertEqual(fetch.call_count, 1)
            fetch.return_value = [{"state": "new"}]
            self.assertEqual(
                ortak_oku("issues", fetch, 60, time.time_ns())[1], fetch.return_value
            )
            self.assertEqual(fetch.call_count, 2)
            self.assertIsNone(ortak_oku("other", lambda: None, 60)[1])
            self.assertEqual(ortak_oku("other", lambda: [1], 60)[1], [1])

    def test_pr_state_is_known_before_releasing_shared_files(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(os.environ, TQ_KILIT=root),
        ):
            with patch.object(plane, "_gh_json", return_value=None):
                with self.assertRaises(plane.TaramaBekliyor):
                    plane.ortak_pr(("atonota/corecore", "task/cc-p1"))
            rows = [
                {"state": "closed", "merged_at": "now"},
                {"state": "open", "merged_at": None},
            ]
            with patch.object(plane, "_gh_json", return_value=rows) as read:
                for _ in range(2):
                    self.assertEqual(
                        plane.ortak_pr(("atonota/corecore", "task/cc-p1")), ["OPEN"]
                    )
                read.assert_called_once()

    def test_new_pr_after_empty_answer_blocks_without_delay(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(os.environ, TQ_KILIT=root),
        ):
            with patch.object(
                plane,
                "_gh_json",
                side_effect=[[], [{"state": "open", "merged_at": None}]],
            ):
                branch = ("atonota/corecore", "task/cc-p2")
                self.assertEqual(plane.ortak_pr(branch), [])
                self.assertEqual(plane.ortak_pr(branch), ["OPEN"])

    def test_existing_history_opt_in_and_quota(self):
        q = plane_akis.PlaneAkisi()
        q.proje, q.hesaplar, q.yayin = "corecore", ["02", "03"], False
        self.assertEqual(len(q._bos_hesaplar()), 2)
        q.ekip_kur()
        q.dolu.add("02")
        slots = q._bos_hesaplar()
        self.assertEqual(len(set(slots)), 9)
        self.assertTrue(all(a == "03" for a, _ in slots))
        q.calisan[slots[0]] = ("CC-P1", None)
        self.assertEqual(len(q._bos_hesaplar()), 8)
        q.dolu.add("03")
        self.assertEqual(q._bos_hesaplar(), [])

    @patch.dict(os.environ, TQ_TEK_GOREV="1")
    def test_never_create_a_child_on_split(self):
        p = plane.Proje(Mock(), "a", "p", "corecore")
        p._durumlar = {plane.CALISIYOR: "active"}
        p.istek.return_value = {"state": "active"}
        p.alt_isler = Mock()
        p.yorum = Mock()
        p.durum_yap = Mock()
        p.sonuc_yaz("i", {"tur": "bol", "ayrinti": "[]"}, "02")
        p.alt_isler.assert_not_called()
        p.durum_yap.assert_called_once_with("i", plane.ENGELLI)
        self.assertNotIn(
            "TQ_SONUC: BOL", urun.istem({"kimlik": "CC-P10", "baslik": "Yeni ürün"})
        )

    @patch.dict(os.environ, TQ_TEK_GOREV="1")
    def test_delayed_split_never_reopens_or_duplicates(self):
        notes = []
        state = "done"

        def request(method, path, data=None):
            if method == "POST":
                notes.append(dict(data, created_by="bot"))
            elif method == "PATCH":
                raise ConnectionError("429")
            else:
                return notes if "/comments/" in path else {"state": state}

        p = plane.Proje(request, "a", "p", "corecore")
        p._bot = "bot"
        p._durumlar = {plane.CALISIYOR: "active", plane.ENGELLI: "blocked"}
        with (
            tempfile.TemporaryDirectory() as root,
            patch.dict(os.environ, TQ_KILIT=root),
        ):
            p.sonuc_yaz("i", {"tur": "bol"}, "02")
            self.assertFalse(notes)
            state = "active"
            for _ in range(2):
                with self.assertRaises(ConnectionError):
                    p.sonuc_yaz("i", {"tur": "bol"}, "02")
            self.assertEqual(len(notes), 1)

    def test_only_shared_reference_document_is_read_only(self):
        path = "apps/platform_core/platform_core/sdk/README.md"
        line = f"Referans: {path}, app/x.py"
        self.assertEqual(plane.yazilacak("Yeni kayıt", line), {"app/x.py"})
        self.assertIn(path, plane.yazilacak("SDK belgesini yazın", line))
        self.assertIn(path, plane.yazilacak("Güncelle", line + "\nREADME.md değişecek"))

    def test_no_untrusted_paths_or_revision_switches(self):
        with patch.dict(os.environ, TQ_PLANE_PROJE="corecore", TQ_CALISMA_KOK="/is"):
            with self.assertRaises(ValueError):
                degisiklik_testi.degisiklik_sina("../../temp", "f" * 40)
        self.assertEqual(
            degisiklik_testi.kontrol(Path("."), "--help")["durum"], "not_run"
        )

    def test_invalid_code_and_merge_markers(self):
        def git(args, **kwargs):
            return Mock(
                stdout={
                    "merge-base": b"b" * 40,
                    "diff": b"m.py\0data.json\0",
                    "cat-file": {
                        "-t": b"blob",
                        "-s": b"30",
                        "blob": b"<<<<<<< HEAD\ninvalid (",
                    }.get(args[3]),
                }[args[2]]
            )

        with (
            tempfile.TemporaryDirectory() as root,
            patch("subprocess.run", side_effect=git),
        ):
            (Path(root) / ".git").mkdir()
            result = degisiklik_testi.kontrol(Path(root), "a" * 40)
            self.assertEqual(
                (result["durum"], result["hata"]), ("fail", ["conflict", "syntax"])
            )
