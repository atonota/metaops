"""Shared setup for the duty tests: module loader, temp folders, fake API."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NOBET = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from sahte_paperclip import FakePaperclip  # noqa: E402

COMPANY = "11111111-1111-1111-1111-111111111111"
ENV_KEYS = ("PAPERCLIP_API", "NOBET_DURUM_DIR", "CLAUDE_HAVUZ_DIR", "PAPERCLIP_COMPANY_ID",
            "PAPERCLIP_DB_URL", "PAPERCLIP_PG_MODULE", "NOBET_SINIR", "NOBET_HESAPLAR",
            "ENGEL_ONCELIGI_AYAR")


def load(name):
    """Load a duty script from nobet/ by path (python3 -I leaves it off sys.path)."""
    path = os.path.join(NOBET, name + ".py")
    spec = importlib.util.spec_from_file_location("nobet_test_" + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class DutyCase(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.get(k) for k in ENV_KEYS}
        self.root = tempfile.mkdtemp(prefix="nobet-test-")
        self.durum = os.path.join(self.root, "nobet")
        self.havuz = os.path.join(self.root, "havuz")
        os.makedirs(self.durum)
        os.makedirs(os.path.join(self.havuz, "durum"))
        self.api = FakePaperclip().start()
        for key in ENV_KEYS:
            os.environ.pop(key, None)
        os.environ.update({
            "PAPERCLIP_API": self.api.url,
            "NOBET_DURUM_DIR": self.durum,
            "CLAUDE_HAVUZ_DIR": self.havuz,
            "PAPERCLIP_COMPANY_ID": COMPANY,
        })

    def tearDown(self):
        self.api.stop()
        for key, value in self.saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        shutil.rmtree(self.root, ignore_errors=True)

    def log_text(self):
        try:
            with open(os.path.join(self.durum, "nobet.log"), encoding="utf-8") as handle:
                return handle.read()
        except OSError:
            return ""


def no_sleep(_seconds):
    return None


def low_load():
    return 1.0


def high_load():
    return 99.0
