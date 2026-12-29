import json
import os
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "isci"))
import plane
from test_plane import SahtePlane


class PayTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.yol = Path(tmp.name, "paylar.json")
        self.yol.write_text(json.dumps([1, 2]))
        env = patch.dict(os.environ, TQ_PLANE_PAY="1/6", TQ_KILIT=tmp.name, TQ_PAYLAR=str(self.yol))
        env.start()
        self.addCleanup(env.stop)
        self.is_ = dict(id="i", sequence_id=2, state="s-todo", name="İş", updated_at="rev")
        self.api = SahtePlane([self.is_])

    def call(self, method, path, body=None):
        if method == "GET" and path.endswith("/issues/i/"):
            return self.api.isler["i"]
        return self.api(method, path, body)

    def gorev(self):
        p = plane.Proje(self.call, "a", "p", "corecore")
        p.pay_acik = lambda pay: pay == 2
        return p.gorev_al("02")

    def test_baska_pay_ve_eski_bilgi(self):
        self.assertIsNone(plane.Proje(self.call, "a", "p", "corecore").gorev_al("02"))
        os.utime(self.yol, (0, 0))
        self.assertIsNone(self.gorev())
        self.yol.write_text("[1]")
        self.assertIsNone(self.gorev())
        self.yol.write_text("[1, 2]")
        self.assertEqual(self.gorev()["gorev"]["kimlik"], "CC-P2")

    def test_iki_isci_tek_kayit(self):
        barrier = threading.Barrier(2)
        def liste(*args):
            snapshot = dict(self.is_)
            barrier.wait(timeout=3)
            return [snapshot]
        with patch.object(plane.Proje, "isler", liste), ThreadPoolExecutor(2) as pool:
            jobs = list(pool.map(lambda _: self.gorev(), range(2)))
        self.assertEqual(sum(bool(x) for x in jobs), 1)
        self.assertEqual(len(self.api.guncellemeler), 1)
