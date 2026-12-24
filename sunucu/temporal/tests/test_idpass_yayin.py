# SPDX-License-Identifier: MIT
import os
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))
import idpass_yayin as y
import kuyruk


class YayinTest(unittest.TestCase):
    def setUp(self):
        self.p = Mock(ad="idpass", yol="/idpass")
        self.p.durumlar.return_value = {"Todo":"t", "In Progress":"i"}
        self.item = dict(id="u", name="Giriş", external_id="IP-B10", external_source="idpass-release",
                         sequence_id=222, description_html="<p>İki kurum</p>", priority="high", state="t")
        self.row = dict(id="u", digest=y.digest(self.item), key="ID-P222", locks=["a"],
                        port=7233, mode="code", phase="mvp")
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.receipt = os.path.join(self.temp.name, "claim")

    def test_claim_and_retry(self):
        claimed = dict(self.item, state="i", updated_at="r1")
        self.p.istek.side_effect = [self.item, claimed, claimed]
        task = y.claim(self.p, [self.row], 7233, [], [], self.receipt)
        self.assertEqual(task["plane_rev"], "r1")
        self.assertEqual(task["gorev"]["dal"], "task/id-p222")
        self.assertEqual(task, y.claim(self.p, [self.row], 7233, [], [], self.receipt))
        self.p.durum_yap.assert_called_once_with("u", "In Progress")

    def test_human_other_lane_active_completed(self):
        rows = [dict(self.row,mode="manual"),dict(self.row,port=7234),
                dict(self.row,key="active"),dict(self.row,key="done",locks=["b"]),self.row]
        self.assertIsNone(y.claim(self.p, rows, 7233, ["active"], ["done"], self.receipt))
        self.p.istek.assert_not_called()

    def test_changed_item_is_never_claimed(self):
        for changes in (dict(description_html="changed"),dict(id="other"),dict(external_source="other"),
                        dict(name="changed"),dict(state="i")):
            self.p.istek.return_value=dict(self.item,**changes)
            self.assertIsNone(y.claim(self.p,[self.row],7233,[],[],self.receipt))
        self.p.durum_yap.assert_not_called()

    def test_no_cross_lane_or_duplicate_rows(self):
        for other in (dict(self.row, id="v"),dict(self.row,key="b"),
                      dict(self.row,id="w",key="c",port=7234)):
            with self.assertRaises(ValueError):
                y.validate([self.row,other])

    def test_pending_pr_is_excluded(self):
        self.assertIsNone(y.claim(self.p, [self.row], 7233, [], [], self.receipt, {"a"}))
        self.p.istek.assert_not_called()

    def test_late_result_preserves_external_decision(self):
        for change in (dict(state="done"), dict(state="t"), dict(external_source="other", state="i"),
                       dict(id="other", state="i"), dict(archived_at="archived", state="i"),
                       dict(deleted_at="deleted", state="i")):
            self.p.istek.return_value = dict(self.item, **change)
            for kind in ("hata", "kota", "engel", "giris", "pr"):
                y.result(self.p, "u", {"tur":kind, "ayrinti":"not a url"}, "02")
        self.p.durum_yap.assert_not_called()
        self.p.baglanti.assert_not_called()
        self.p.yorum.assert_not_called()

    def test_older_attempt_cannot_block_reopened_item(self):
        self.p.istek.return_value = dict(self.item, state="i", updated_at="r2")
        y.result(self.p, "u", {"tur":"hata", "plane_rev":"r1"}, "02")
        self.p.durum_yap.assert_not_called()
        self.p.yorum.assert_not_called()
        y.result(self.p, "u", {"tur":"hata", "plane_rev":"r2"}, "02")
        self.p.durum_yap.assert_called_once_with("u", "Engelli")

    def test_error_not_left_running(self):
        self.p.istek.return_value = dict(self.item, state="i")
        y.result(self.p, "u", {"tur":"hata", "ayrinti":"secret"}, "02")
        self.p.durum_yap.assert_called_once_with("u", "Engelli")
        self.assertNotIn("secret", self.p.yorum.call_args.args[1])

    def test_restricted_account(self):
        self.assertEqual(kuyruk.hesaplari_dogrula(["06"],"idpass"),["06"])
        with self.assertRaises(ValueError):
            kuyruk.hesaplari_dogrula(["06"],"corecore")

    def test_no_automatic_acceptance(self):
        self.p.istek.return_value = dict(self.item, state="i")
        for kind in ("gereksiz","pr"):
            y.result(self.p,"u",{"tur":kind,"ayrinti":"not a url"},"02")
        self.p.durum_yap.assert_not_called()
        y.result(self.p,"u",{"tur":"kota"},"02")
        self.p.durum_yap.assert_called_once_with("u","Todo")


class PaginationTest(unittest.TestCase):
    def test_all_files_are_locked_and_partial_or_moved_heads_are_rejected(self):
        first = Mock(stdout='[{"headRefName":"topic","number":4,"headRefOid":"abc",'
                            '"files":[{"path":"a"}],"changedFiles":2}]')
        full = Mock(stdout='[[{"filename":"a"}],[{"filename":"b","previous_filename":"c"}]]')
        partial = Mock(stdout='[[{"filename":"a"}]]')
        with patch.object(y.subprocess, "run", side_effect=[first, full, Mock(stdout="abc")]):
            self.assertEqual(y.open_files(), {"topic", "a", "b", "c"})
        for files, head in [(partial, "abc"), (full, "def")]:
            with patch.object(y.subprocess, "run", side_effect=[first, files, Mock(stdout=head)]):
                with self.assertRaises(ValueError):
                    y.open_files()
