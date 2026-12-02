import importlib.util
import os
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


class CodexGecisiTest(unittest.TestCase):
    def test_dolu_codex_02_sonrasi_opus_calismayi_bitirir(self):
        probe = Mock(return_value={"state": "subscription_wait"})
        codex = Mock()
        opus = Mock(return_value=0)

        self.assertEqual(router.run(probe, codex, opus), 0)
        probe.assert_called_once_with("02")
        codex.assert_not_called()
        opus.assert_called_once_with()

    def test_gecis_payinda_codex_01_secilmez(self):
        probe = Mock(return_value={"state": "handoff_margin"})
        codex = Mock()
        opus = Mock(return_value=17)

        self.assertEqual(router.run(probe, codex, opus), 17)
        probe.assert_called_once_with("02")
        codex.assert_not_called()
        opus.assert_called_once_with()

    def test_yeni_calisma_kota_acilinca_codex_02ye_doner(self):
        probe = Mock(side_effect=[{"state": "subscription_wait"}, {"state": "available"}])
        codex = Mock(return_value=0)
        opus = Mock(return_value=0)

        self.assertEqual(router.run(probe, codex, opus), 0)
        self.assertEqual(router.run(probe, codex, opus), 0)
        self.assertEqual([call.args for call in probe.call_args_list], [("02",), ("02",)])
        codex.assert_called_once_with()
        opus.assert_called_once_with()

    def test_bilinmeyen_kota_dolu_kota_gibi_islenmez(self):
        codex = Mock()
        opus = Mock()

        self.assertEqual(router.run(lambda account: {"state": "unknown"}, codex, opus), 3)
        codex.assert_not_called()
        opus.assert_not_called()

    def test_codex_hatasi_opus_ile_yeniden_calistirilmaz(self):
        opus = Mock()

        self.assertEqual(router.run(lambda account: {"state": "available"}, lambda: 17, opus), 17)
        opus.assert_not_called()


class CodexBaslaticiTest(unittest.TestCase):
    def test_yeni_calisma_ayri_durum_klasorunde_codex_02ye_doner(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            probe = root / "probe.py"
            probe.write_text(
                "import os\n"
                "from pathlib import Path\n"
                "root = Path(os.environ['CLAUDE_HAVUZ_DIR'])\n"
                "CODEX = root / 'codex'\n"
                "ACCOUNT_ROOTS = {'02': root / '02'}\n"
                "def probe(account):\n"
                "    assert account == '02'\n"
                "    return {'account': account, 'state': (root / 'state').read_text().replace('all-full', 'subscription_wait').replace('other-75', 'subscription_wait')}\n",
                encoding="utf-8",
            )
            codex = root / "codex"
            opus = root / "opus"
            gemini = root / "gemini"
            for path, script in (
                (codex, 'test "$CODEX_HOME" = "$CLAUDE_HAVUZ_DIR/02" || exit 1\nprintf "Codex 02: "; cat\n'),
                (opus, 'if [ "$(cat "$CLAUDE_HAVUZ_DIR/state")" = all-full ]; then '
                 'printf "CLAUDE_HAVUZ_HEPSI_DOLU en_erken=1900000000\\n" >&2; exit 75; fi\n'
                 'if [ "$(cat "$CLAUDE_HAVUZ_DIR/state")" = other-75 ]; then exit 75; fi\n'
                 'printf "Claude Opus: "; cat\n'),
                (gemini, 'printf "Gemini 4 Carbon: "; cat\n'),
            ):
                path.write_text("#!/bin/sh\n" + script, encoding="utf-8")
                path.chmod(0o700)
            command = [
                sys.executable, "-B", SPEC.origin,
                "--probe", str(probe), "--opus-runner", str(opus),
                "--gemini-runner", str(gemini),
                "--", "exec", "--json", "-",
            ]
            env = {**os.environ, "CLAUDE_HAVUZ_DIR": str(root)}
            for state, expected in (
                ("subscription_wait", "Claude Opus: örnek iş"),
                ("all-full", "Gemini 4 Carbon: örnek iş"),
                ("available", "Codex 02: örnek iş"),
            ):
                with self.subTest(state=state):
                    (root / "state").write_text(state, encoding="utf-8")
                    result = subprocess.run(
                        command, input="örnek iş", capture_output=True, text=True,
                        env=env, timeout=5, check=True,
                    )
                    self.assertEqual(result.stdout, expected)
                    self.assertNotIn("provider_limit_wait", result.stderr)

            (root / "state").write_text("other-75", encoding="utf-8")
            result = subprocess.run(
                command, input="örnek iş", capture_output=True, text=True,
                env=env, timeout=5,
            )
            self.assertEqual(result.returncode, 75)
            self.assertEqual(result.stdout, "")
