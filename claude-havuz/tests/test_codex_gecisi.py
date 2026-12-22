import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

SPEC = importlib.util.spec_from_file_location(
    "codex_gecisi", Path(__file__).resolve().parents[1] / "codex_gecisi.py"
)
router = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(router)

# Paperclip codex_local adaptörünün kota hatası kalıbı (parse.js, 2026.1117.0).
PAPERCLIP_CODEX_QUOTA_RE = re.compile(
    r"(?:you(?:'|’)ve hit your usage limit|usage limit|model (?:is )?at capacity"
    r"|at capacity for this model|capacity limit)",
    re.IGNORECASE,
)


class CodexKotaKapisiTest(unittest.TestCase):
    def test_dolu_codex_02_kota_bicimiyle_cikar(self):
        for state in ("subscription_wait", "handoff_margin"):
            with self.subTest(state=state):
                probe = Mock(return_value={"state": state})
                codex = Mock()
                quota_exit = Mock(return_value=1)

                self.assertEqual(router.run(probe, codex, quota_exit), 1)
                probe.assert_called_once_with("02")
                codex.assert_not_called()
                quota_exit.assert_called_once_with()

    def test_acik_codex_02_codex_02yi_acar(self):
        probe = Mock(return_value={"state": "available"})
        codex = Mock(return_value=0)
        quota_exit = Mock()

        self.assertEqual(router.run(probe, codex, quota_exit), 0)
        probe.assert_called_once_with("02")
        quota_exit.assert_not_called()

    def test_bilinmeyen_kota_dolu_kota_gibi_islenmez(self):
        codex = Mock()
        quota_exit = Mock()

        self.assertEqual(router.run(lambda account: {"state": "unknown"}, codex, quota_exit), 3)
        codex.assert_not_called()
        quota_exit.assert_not_called()

    def test_opus_ve_gemini_secenekleri_yoktur(self):
        source = Path(SPEC.origin).read_text(encoding="utf-8")
        self.assertNotIn("--opus-runner", source)
        self.assertNotIn("--gemini-runner", source)


class CodexBaslaticiTest(unittest.TestCase):
    def test_ayri_durum_klasorunde_kota_kapisi(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            probe = root / "probe.py"
            probe.write_text(
                "import os\n"
                "from pathlib import Path\n"
                "root = Path(os.environ['CLAUDE_HAVUZ_DIR'])\n"
                "CODEX = root / 'codex'\n"
                "ACCOUNT_ROOTS = {'01': root / '01', '02': root / '02'}\n"
                "def probe(account):\n"
                "    (root / 'sorulan').open('a').write(account + '\\n')\n"
                "    return {'account': account, 'state': (root / 'state').read_text()}\n",
                encoding="utf-8",
            )
            codex = root / "codex"
            codex.write_text(
                "#!/bin/sh\n"
                'printf "%s\\n" "$CODEX_HOME" >> "$CLAUDE_HAVUZ_DIR/acilan"\n'
                'test "$CODEX_HOME" = "$CLAUDE_HAVUZ_DIR/02" || exit 1\n'
                'printf "Codex 02: "; cat\n',
                encoding="utf-8",
            )
            codex.chmod(0o700)
            # Sahte havuz: çıkış kodunu ve gördüğü ayarı dosyadan verir.
            pool = root / "havuz"
            pool.write_text(
                "#!/bin/sh\n"
                'printf "%s %s\\n" "$CLAUDE_HAVUZ_GEMINI" "$*" >> "$CLAUDE_HAVUZ_DIR/havuz-acilan"\n'
                'exit "$(cat "$CLAUDE_HAVUZ_DIR/havuz-kodu")"\n',
                encoding="utf-8",
            )
            pool.chmod(0o700)
            command = [
                sys.executable, "-B", SPEC.origin, "--probe", str(probe),
                "--pool", str(pool), "--", "exec", "--json", "-",
            ]
            env = {**os.environ, "CLAUDE_HAVUZ_DIR": str(root)}

            # Codex 02, Claude ve Gemini dolu: çıkış Codex kota biçimindedir.
            (root / "state").write_text("subscription_wait", encoding="utf-8")
            (root / "havuz-kodu").write_text("75", encoding="utf-8")
            result = subprocess.run(
                command, input="örnek iş", capture_output=True, text=True,
                env=env, timeout=5,
            )
            self.assertEqual(result.returncode, 1)
            self.assertEqual(result.stdout, "")
            self.assertRegex(result.stderr, PAPERCLIP_CODEX_QUOTA_RE)
            self.assertNotIn("provider_limit_wait", result.stderr)
            self.assertFalse((root / "acilan").exists())
            # Havuz Gemini geçişi açık olarak ve Claude seçenekleriyle açılır.
            self.assertEqual(
                (root / "havuz-acilan").read_text().strip(),
                "1 --print --output-format stream-json --verbose",
            )

            # Kota açılınca yeni çalışma Codex 02 ile başlar.
            (root / "state").write_text("available", encoding="utf-8")
            result = subprocess.run(
                command, input="örnek iş", capture_output=True, text=True,
                env=env, timeout=5, check=True,
            )
            self.assertEqual(result.stdout, "Codex 02: örnek iş")

            # Codex 01 hiçbir denemede sorulmaz ve açılmaz.
            self.assertEqual((root / "sorulan").read_text().split(), ["02", "02"])
            self.assertEqual((root / "acilan").read_text().split(), [str(root / "02")])


class CodexDolulukTest(unittest.TestCase):
    """AJA-6240: every Codex 02 start refreshes the probe file and doluluk.json."""

    def test_her_baslangic_doluluk_dosyasini_yeniler(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            probe = root / "probe.py"
            probe.write_text(
                "import os\n"
                "from pathlib import Path\n"
                "root = Path(os.environ['CLAUDE_HAVUZ_DIR'])\n"
                "CODEX = root / 'codex'\n"
                "ACCOUNT_ROOTS = {'01': root / '01', '02': root / '02'}\n"
                "def probe(account):\n"
                "    return {'account': account, 'state': (root / 'state').read_text(),\n"
                "            'windows': {'primary': {'usedPercent': 7}}}\n",
                encoding="utf-8",
            )
            codex = root / "codex"
            codex.write_text("#!/bin/sh\nprintf 'Codex 02'\n", encoding="utf-8")
            codex.chmod(0o700)
            # Sahte havuz: yenileme çağrısını ve gördüğü kota dosyasını kaydeder.
            pool = root / "havuz"
            pool.write_text(
                "#!/bin/sh\n"
                'printf "%s|%s\\n" "$*" "$CLAUDE_HAVUZ_CODEX_02" >> "$CLAUDE_HAVUZ_DIR/havuz-acilan"\n'
                'echo gürültü\n'
                'exit 9\n',
                encoding="utf-8",
            )
            pool.chmod(0o700)
            output = root / "codex-02-availability.json"
            env = {**os.environ, "CLAUDE_HAVUZ_DIR": str(root)}
            (root / "state").write_text("available", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", SPEC.origin, "--probe", str(probe), "--pool", str(pool),
                 "--output", str(output), "--", "exec", "-"],
                capture_output=True, text=True, env=env, timeout=10,
            )
            # Yenileme hatası Codex çalışmasını bozmaz. Havuzun çıktısı karışmaz.
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "Codex 02")
            saved = json.loads(output.read_text(encoding="utf-8"))
            self.assertEqual(saved["state"], "available")
            self.assertEqual(saved["windows"]["primary"]["usedPercent"], 7)
            self.assertEqual(
                (root / "havuz-acilan").read_text().splitlines(),
                ["--doluluk-yaz|%s" % output],
            )

    def test_cikti_yolu_yoksa_havuz_yenilenmez(self):
        calls = []
        router.doluluk_yenile(None, Path("/yok/havuz"), {"state": "available"},
                              runner=lambda *a, **k: calls.append(a))
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
