"""Tests for the activity that runs one agent with the real CLI replaced."""

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isci"))

import etkinlik  # noqa: E402

SAHTE = """#!/bin/sh
cat > "$PWD/istem.txt"
printf '%s\\n' "$@" > "$PWD/argumanlar.txt"
echo "hesap=$CLAUDE_CONFIG_DIR"
echo "$SAHTE_CIKTI"
"""

from pathlib import Path
ORNEK = {g["kimlik"]:g for g in json.loads(Path(__file__).with_name("ornek_isler.json").read_text())}
GOREV = dict(ORNEK["CC-07"])


SAHTE_AGY = """#!/bin/sh
printf '%s\\0' "$@" > "$PWD/argumanlar.txt"
echo "ev=$HOME"
echo "gh=$GH_TOKEN"
echo "git=$GIT_CONFIG_GLOBAL"
echo "$SAHTE_CIKTI"
"""

SAHTE_GH = """#!/bin/sh
test -n "$SAHTE_GH_KAYIT" && printf '%s\\n' "$*" >> "$SAHTE_GH_KAYIT"
test "$1 $2" = "auth token" && echo sahte-belirtec
exit 0
"""


class EtkinlikTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(etkinlik, "urun_dogrula",
            side_effect=lambda key,url: {"tur":"pr","ayrinti":url,"etiket":False}))
        self.enterContext(mock.patch.object(etkinlik, "ana_dal_kaniti", return_value=None))
        self.d = tempfile.TemporaryDirectory()
        kok = self.d.name
        self.bin = os.path.join(kok, "claude")
        with open(self.bin, "w") as f:
            f.write(SAHTE)
        os.chmod(self.bin, os.stat(self.bin).st_mode | stat.S_IEXEC)
        for ad, icerik in (("agy", SAHTE_AGY), ("gh", SAHTE_GH)):
            yol = os.path.join(kok, ad)
            with open(yol, "w") as f:
                f.write(icerik)
            os.chmod(yol, os.stat(yol).st_mode | stat.S_IEXEC)
        self.ortam = {
            "TQ_AGY_BIN": os.path.join(kok, "agy"),
            "TQ_GH_BIN": os.path.join(kok, "gh"),
            "TQ_AGY_EV": os.path.join(kok, "agy-ev"),
            "TQ_CLAUDE_BIN": self.bin,
            "TQ_HESAP_KOK": os.path.join(kok, "hesaplar"),
            "TQ_CALISMA_KOK": os.path.join(kok, "is"),
            # Points nowhere, so no test can touch a real macOS keychain.
            "TQ_SECURITY_BIN": os.path.join(kok, "security"),
        }

    def tearDown(self):
        self.d.cleanup()

    def calistir(self, cikti, hesap="03"):
        ortam = dict(self.ortam, SAHTE_CIKTI=cikti)
        with mock.patch.dict(os.environ, ortam), mock.patch.object(etkinlik, "_kalp_atisi", lambda: None):
            return etkinlik.ajan_calistir_yerel(GOREV, hesap)

    def test_idpass_accounts_and_project_boundary(self):
        import kuyruk
        import plane_etkinlik

        self.assertEqual(kuyruk.plane_hesaplari("idpass", None),
                         ["02", "03", "04", "07", "agy-gemini", "codex-02"])
        self.assertEqual(kuyruk.plane_hesaplari("idpass", "04"), ["04"])
        self.assertEqual(kuyruk.plane_hesaplari("corecore", "codex-02,06"), ["codex-02", "06"])
        for project, selected in (("corecore", None), ("corecore", "codex-01"),
                                  ("idpass", "codex-01"), ("idpass", "02,02")):
            with self.assertRaises(ValueError):
                kuyruk.plane_hesaplari(project, selected)
        with mock.patch.object(plane_etkinlik, "_proje") as project:
            with self.assertRaises(ValueError):
                plane_etkinlik.plane_gorev_al("corecore", "codex-01")
            project.assert_not_called()
        with self.assertRaises(ValueError):
            self.calistir("unused", hesap="codex-01")

    def test_idpass_codex_uses_only_management_wrapper(self):
        wrapper = Path(self.d.name) / ".config/claude-denetim/codex-02.sh"
        wrapper.parent.mkdir(parents=True)
        wrapper.write_text(SAHTE + 'echo "TQ_SONUC: PR https://github.com/atonota/idpass/pull/1" >&2\n')
        wrapper.chmod(0o700)
        with mock.patch.dict(GOREV, ORNEK["ID-57"], clear=True), \
                mock.patch.object(etkinlik, "EV", self.d.name), \
                mock.patch.dict(os.environ, TQ_PLANE_PROJE="idpass", CLAUDE_CONFIG_DIR="unrelated"):
            result = self.calistir("TQ_SONUC: YEREL abc123 yetki yok", hesap="codex-02")
        self.assertEqual(result["tur"], "yerel")
        folder = Path(self.ortam["TQ_CALISMA_KOK"]) / "id-57"
        args = (folder / "argumanlar.txt").read_text().splitlines()
        self.assertEqual(args[0], "exec")
        self.assertNotIn("--sandbox", args)
        self.assertNotIn("--dangerously-bypass-approvals-and-sandbox", args)
        self.assertIn("--ephemeral", args)
        self.assertNotIn("unrelated", (folder / "cikti.log").read_text())
        self.assertNotIn("pull/1", (folder / "cikti.log").read_text())
        self.assertIn("atonota/idpass", (folder / "istem.txt").read_text())
        self.assertIn("--approve-for-me", args)
        wrapper.write_text('#!/bin/sh\ncat >/dev/null\necho "TQ_SONUC: YEREL abc"\n'
                           'echo "usage limit reached" >&2\nexit 1\n')
        with mock.patch.dict(GOREV, ORNEK["ID-57"], clear=True), \
                mock.patch.object(etkinlik, "EV", self.d.name), \
                mock.patch.dict(os.environ, TQ_PLANE_PROJE="idpass"):
            self.assertEqual(self.calistir("", hesap="codex-02")["tur"], "kota")
        # The account check refused before Codex started. The task must go back to "Todo".
        wrapper.write_text('#!/bin/sh\ncat >/dev/null\n'
                           'echo "Codex abonelik kotası yeni görev için uygun değil: unknown" >&2\nexit 3\n')
        with mock.patch.dict(GOREV, ORNEK["ID-57"], clear=True), \
                mock.patch.object(etkinlik, "EV", self.d.name), \
                mock.patch.dict(os.environ, TQ_PLANE_PROJE="idpass"):
            self.assertEqual(self.calistir("", hesap="codex-02")["tur"], "kota")

    def test_two_products_use_distinct_repositories(self):
        for key, repo in [("ID-57", "atonota/idpass"), ("CC-49", "atonota/corecore")]:
            with mock.patch.dict(GOREV, ORNEK[key], clear=True):
                result = self.calistir("TQ_SONUC: YEREL abc1234 yetki yok")
                self.assertEqual(result["tur"], "yerel")
                folder = os.path.join(self.ortam["TQ_CALISMA_KOK"], key.lower())
                with open(os.path.join(folder, "istem.txt")) as f:
                    prompt = f.read()
                self.assertIn("Yalnız " + repo + " deposunda", prompt)
                self.assertIn("task/" + key.lower(), prompt)
                with open(os.path.join(folder, "argumanlar.txt")) as f:
                    self.assertIn("--dangerously-skip-permissions", f.read())

    def test_unattended_product_accounts(self):
        for account, key in (("02","CC-49"), ("03","ID-57"), ("04","CC-50"), ("05","ID-52")):
            with self.subTest(account=account), mock.patch.dict(GOREV, ORNEK[key], clear=True):
                result = self.calistir("TQ_SONUC: YEREL abc123 yetki yok", hesap=account)
                self.assertEqual(result["tur"], "yerel")
                folder = os.path.join(self.ortam["TQ_CALISMA_KOK"], key.lower())
                with open(os.path.join(folder,"argumanlar.txt")) as f:
                    args = f.read().splitlines()
                self.assertIn("--dangerously-skip-permissions",args)
                self.assertNotIn("--permission-mode",args)
                self.assertNotIn("--allowedTools",args)
                self.assertNotIn("dontAsk",args)
                self.assertEqual(args[args.index("--permission-prompts")+1], "none")
                for tool in ("AskUserQuestion", "TaskCreate", "TaskUpdate", "Bash(gh issue create *)"):
                    self.assertIn(tool, args)

    def test_reject_unapproved_before_start(self):
        # Owner, 23 Aralık 2026: Plane is the task source, so a description may change there.
        # The id, repository, branch and fields are still checked before any agent starts.
        with mock.patch.object(etkinlik, "_baslat") as start:
            for change in ({"kimlik":"CC-999"}, {"kimlik":"ID-57-ci"}, {"depo":"atonota/idpass"},
                           {"dal":"main"}, {"oncelik":"yeni"}, {"engel":"Başka işi yap"}, {"baslik":" "}):
                with self.assertRaises(ValueError):
                    etkinlik.ajan_calistir_yerel(dict(GOREV,**change),"02")
            start.assert_not_called()

    def test_plane_isi_baska_urunun_iscisinde_calismaz(self):
        with mock.patch.object(etkinlik, "_baslat") as start, \
                mock.patch.dict(os.environ, dict(self.ortam, TQ_PLANE_PROJE="idpass")):
            with self.assertRaises(ValueError):
                etkinlik.ajan_calistir_yerel(GOREV, "02")
            start.assert_not_called()

    def test_plane_de_acilan_gorev_calisir(self):
        yeni = {"kimlik": "ID-P140", "baslik": "Yeni iş", "aciklama": "Ayrıntı", "oncelik": "urgent",
                "depo": "atonota/idpass", "dal": "task/id-p140", "asama": ""}
        with mock.patch.dict(GOREV, yeni, clear=True):
            sonuc = self.calistir("TQ_SONUC: YEREL abc1234 yetki yok")
        self.assertEqual(sonuc["tur"], "yerel")

    def test_no_false_closure(self):
        with mock.patch.dict(GOREV, ORNEK["ID-57"], clear=True):
            for line in ["KAPSAM_DISI idpass", "PR https://github.com/atonota/corecore/pull/2",
                         "GEREKSIZ login.test.mjs#first login.test.mjs#second"]:
                self.assertEqual(self.calistir("TQ_SONUC: " + line)["tur"], "hata")

    def test_pr_sonucu_ve_hesap_klasoru(self):
        sonuc = self.calistir("TQ_SONUC: PR https://github.com/atonota/corecore/pull/9")
        self.assertEqual(sonuc["tur"], "pr")
        self.assertEqual(sonuc["ayrinti"], "https://github.com/atonota/corecore/pull/9")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        with open(os.path.join(klasor, "cikti.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("hesap=" + os.path.join(self.ortam["TQ_HESAP_KOK"], "03"), log)
        with open(os.path.join(klasor, "istem.txt"), encoding="utf-8") as f:
            self.assertIn("CC-07", f.read())

    def test_baska_depoya_etiket_konmaz(self):
        kayit = os.path.join(self.d.name, "gh.txt")
        with mock.patch.dict(os.environ, {"SAHTE_GH_KAYIT": kayit}):
            self.calistir("TQ_SONUC: PR https://github.com/atonota/metaops/pull/9")
        self.assertFalse(os.path.exists(kayit))

    def test_each_task_gets_its_own_browser_test_port(self):
        """Agents of one queue share a machine. A shared port makes one agent test another agent's build."""
        ports = [etkinlik.browser_test_port(k) for k in ("CW-P63", "CW-P64", "CC-P63", "ID-P63")]
        self.assertEqual(len(set(ports)), 4)
        self.assertTrue(all(1024 < p < 32768 for p in ports))
        self.assertEqual(ports[0], etkinlik.browser_test_port("CW-P63"))
        with mock.patch.object(etkinlik.subprocess, "Popen", side_effect=RuntimeError("stop")) as start:
            with self.assertRaises(RuntimeError):
                etkinlik._baslat(GOREV, "03", self.d.name, os.path.join(self.d.name, "log"),
                                 os.path.join(self.d.name, "pid"), 0, "claude", self.d.name)
        self.assertEqual(start.call_args.kwargs["env"]["E2E_PORT"], str(etkinlik.browser_test_port("CC-07")))

    def test_argumanlar(self):
        self.calistir("TQ_SONUC: PR https://github.com/atonota/corecore/pull/9")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        with open(os.path.join(klasor, "argumanlar.txt"), encoding="utf-8") as f:
            args = f.read().split("\n")
        self.assertIn("-p", args)
        self.assertIn("--strict-mcp-config", args)

    def test_second_account_works_in_every_project(self):
        import kuyruk
        for project in (None, "corecore"):
            self.assertEqual(kuyruk.hesaplari_dogrula(["agy-gemini-2"], project), ["agy-gemini-2"])
        self.assertEqual(kuyruk.plane_hesaplari("idpass", "agy-gemini-2"), ["agy-gemini-2"])
        self.assertEqual(kuyruk.agy_modeli("agy-gemini-2"), "gemini-4-carbon-high")

    def test_second_account_requires_an_independent_login(self):
        import kuyruk
        default = list(kuyruk.IDPASS_HESAPLARI)
        second = os.path.join(self.d.name, "idpass-ikinci")
        os.mkdir(second)
        with open(os.path.join(self.d.name, "idpass-hesaplar.txt"), "w") as f:
            f.write("a b")
        with mock.patch.dict(os.environ, self.ortam):
            with mock.patch.object(etkinlik, "_agy_kimlik", side_effect=["a", "b"]):
                self.assertEqual(etkinlik.plane_secimi("idpass", None), default + ["agy-gemini-2"])
            with mock.patch.object(etkinlik, "_agy_kimlik", return_value="b"):
                env, args, _ = etkinlik._agy_hazirla("test", "gemini-4-carbon-high", "agy-gemini-2")
                self.assertEqual(env["HOME"], second)
            with mock.patch.object(etkinlik, "_agy_kimlik", side_effect=["a", "a"]):
                self.assertEqual(etkinlik.plane_secimi("idpass", None), default)
            with mock.patch.object(etkinlik, "_agy_kimlik", side_effect=["other", "b"]):
                ready = etkinlik.plane_secimi("idpass", None)
                self.assertNotIn("agy-gemini", ready)
                self.assertIn("agy-gemini-2", ready)
            with mock.patch.object(etkinlik, "_agy_kimlik", return_value=None):
                with self.assertRaises(ValueError):
                    etkinlik.plane_secimi("idpass", "agy-gemini-2")
            with mock.patch.object(etkinlik, "_agy_kimlik", return_value="other"):
                with self.assertRaises(ValueError):
                    etkinlik._agy_hazirla("test", "gemini-4-carbon-high", "agy-gemini-2")
            with mock.patch.dict(os.environ, TQ_PLANE_PROJE="idpass"):
                with mock.patch.object(etkinlik, "_agy_kimlik", return_value="other"):
                    self.assertIsNone(etkinlik._agy_ev())
            with mock.patch.object(etkinlik, "_agy_kimlik") as status:
                self.assertEqual(etkinlik.plane_secimi("idpass", "04"), ["04"])
                self.assertEqual(etkinlik.plane_secimi("corecore", "02"), ["02"])
                status.assert_not_called()

    def test_responds_only_to_verified_cli_identity(self):
        with mock.patch.object(subprocess, "run") as run:
            run.return_value.stdout = "Signed in as A@example.org (Google OAuth)."
            self.assertEqual(etkinlik._agy_kimlik("agy", "/second"), "a@example.org")
            self.assertEqual(run.call_args.kwargs["env"]["HOME"], "/second")
            run.return_value.stdout = "Login required"
            self.assertIsNone(etkinlik._agy_kimlik("agy", "/second"))
            run.side_effect = subprocess.TimeoutExpired("agy", 5)
            with mock.patch.object(etkinlik.time, "sleep"):
                self.assertIsNone(etkinlik._agy_kimlik("agy", "/second"))

    def test_slow_status_under_load_is_retried_not_failed(self):
        # 26 Dec 2026: with load average near 240 the 5 s status check timed out,
        # five tasks failed in a row and the queue paused although the login was fine.
        ok = mock.Mock(stdout="Signed in as A@example.org (Google OAuth).")
        with mock.patch.object(etkinlik.time, "sleep") as sleep:
            with mock.patch.object(subprocess, "run") as run:
                run.side_effect = [subprocess.TimeoutExpired("agy", 30), ok]
                self.assertEqual(etkinlik._agy_kimlik("agy", "/second"), "a@example.org")
                self.assertEqual(run.call_count, 2)
                self.assertGreaterEqual(run.call_args.kwargs["timeout"], 30)
                sleep.assert_called_once()
            with mock.patch.object(subprocess, "run") as run:
                run.side_effect = subprocess.TimeoutExpired("agy", 30)
                self.assertIsNone(etkinlik._agy_kimlik("agy", "/second"))
                self.assertEqual(run.call_count, 3)
            with mock.patch.object(subprocess, "run") as run:
                run.return_value.stdout = "Login required"
                self.assertIsNone(etkinlik._agy_kimlik("agy", "/second"))
                self.assertEqual(run.call_count, 1)


    def _keychain_calls(self, home):
        """Run the helper against a fake security tool and return its calls."""
        log = os.path.join(self.d.name, "security.log")
        tool = self.ortam["TQ_SECURITY_BIN"]
        with open(tool, "w") as f:
            f.write('#!/bin/sh\necho "$HOME|$*" >> "%s"\n[ "$1" = create-keychain ] && : > "$4"\nexit 0\n' % log)
        os.chmod(tool, 0o700)
        with mock.patch.dict(os.environ, self.ortam):
            etkinlik._ensure_agy_keychain(home)
        if not os.path.exists(log):
            return []
        with open(log) as f:
            return [line.rstrip("\n").split("|", 1) for line in f]

    def test_new_agy_account_gets_its_own_keychain(self):
        home = os.path.join(self.d.name, "new-account")
        os.mkdir(home)
        keychain = os.path.join(home, "Library", "Keychains", "login.keychain-db")
        calls = self._keychain_calls(home)
        self.assertEqual([c[1] for c in calls], [
            "create-keychain -p  " + keychain,
            "set-keychain-settings " + keychain,
            "default-keychain -d user -s " + keychain,
            "list-keychains -d user -s " + keychain,
            "unlock-keychain -p  " + keychain,
        ])
        # HOME must be the account folder, or the user's own keychain settings change.
        self.assertEqual({c[0] for c in calls}, {home})

    def test_existing_agy_keychain_is_only_unlocked(self):
        home = os.path.join(self.d.name, "old-account")
        keychain = os.path.join(home, "Library", "Keychains", "login.keychain-db")
        os.makedirs(os.path.dirname(keychain))
        with open(keychain, "w"):
            pass
        self.assertEqual([c[1] for c in self._keychain_calls(home)], ["unlock-keychain -p  " + keychain])

    def test_keychain_helper_skips_real_and_missing_home(self):
        with mock.patch.object(etkinlik, "EV", self.d.name):
            self.assertEqual(self._keychain_calls(self.d.name), [])
        self.assertEqual(self._keychain_calls(os.path.join(self.d.name, "missing")), [])

    def test_keychain_is_ready_before_agy_starts(self):
        order = []
        with mock.patch.object(etkinlik, "_ensure_agy_keychain", side_effect=lambda home: order.append(home)):
            with mock.patch.object(subprocess, "run") as run:
                run.side_effect = lambda *a, **k: order.append("agy") or mock.Mock(stdout="")
                etkinlik._agy_kimlik("agy", "/second")
                self.assertEqual(order, ["/second", "agy"])
        with mock.patch.dict(os.environ, self.ortam):
            with mock.patch.object(etkinlik, "_ensure_agy_keychain") as ensure:
                env, _, _ = etkinlik._agy_hazirla("test", "gemini-4-carbon-high", "agy-gemini")
                ensure.assert_called_once_with(env["HOME"])

    def test_antigravity_hesabi(self):
        sonuc = self.calistir("TQ_SONUC: PR https://github.com/atonota/corecore/pull/5", hesap="agy-gemini")
        self.assertEqual(sonuc["tur"], "pr")
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        with open(os.path.join(klasor, "cikti.log"), encoding="utf-8") as f:
            log = f.read()
        self.assertIn("ev=" + self.ortam["TQ_AGY_EV"], log)
        self.assertIn("gh=sahte-belirtec", log)
        self.assertIn("git=" + os.path.join(os.path.expanduser("~"), ".gitconfig"), log)
        with open(os.path.join(klasor, "argumanlar.txt"), encoding="utf-8") as f:
            args = f.read().split("\0")
        self.assertEqual(args[args.index("--model") + 1], "gemini-4-carbon-high")
        self.assertEqual(args[args.index("--mode") + 1], "auto")
        # Headless agy denies shell commands it cannot ask about. The agent
        # then stops before the PR, like the Claude path without this flag.
        self.assertIn("--dangerously-skip-permissions", args)
        self.assertIn("CC-07", args[args.index("-p") + 1])

    def test_finished_child_is_not_a_running_agent(self):
        # A retried activity waits for the agent's pid. A finished child that nobody waited
        # for keeps its pid, so the account stayed busy until the four-hour limit.
        child = subprocess.Popen(["true"])
        os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
        self.assertFalse(etkinlik._canli_pid_mi(child.pid))
        child.wait()

    def test_calisan_ajani_devralir(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        os.makedirs(klasor)
        log = os.path.join(klasor, "cikti.log")
        with open(log, "w", encoding="utf-8") as f:
            f.write("# önceki deneme\n")
        # The orphan agent is a grandchild, so it is not our zombie.
        subprocess.run(
            ["sh", "-c", "(sleep 1; echo 'TQ_SONUC: PR https://github.com/atonota/corecore/pull/3' >> \"$1\") >/dev/null 2>&1 & echo $! > \"$2\"",
             "sh", log, os.path.join(klasor, "ajan.pid")],
            check=True,
        )
        with mock.patch.object(etkinlik, "KONTROL_SN", 0.2):
            sonuc = self.calistir("TQ_SONUC: GEREKSIZ yeni çalıştırma olmamalı")
        self.assertEqual(sonuc["tur"], "pr")
        self.assertEqual(sonuc["ayrinti"], "https://github.com/atonota/corecore/pull/3")
        self.assertFalse(os.path.exists(os.path.join(klasor, "istem.txt")))
        self.assertFalse(os.path.exists(os.path.join(klasor, "ajan.pid")))

    def test_biten_yetim_ajanin_sonucunu_okur(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        os.makedirs(klasor)
        with open(os.path.join(klasor, "ajan.pid"), "w") as f:
            f.write("999999")
        with open(os.path.join(klasor, "cikti.log"), "w", encoding="utf-8") as f:
            f.write("TQ_SONUC: PR https://github.com/atonota/corecore/pull/4\n")
        sonuc = self.calistir("TQ_SONUC: GEREKSIZ yeni çalıştırma olmamalı")
        self.assertEqual(sonuc["ayrinti"], "https://github.com/atonota/corecore/pull/4")
        self.assertFalse(os.path.exists(os.path.join(klasor, "istem.txt")))

    def test_olu_pid_yeni_calistirma_baslatir(self):
        klasor = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07")
        os.makedirs(klasor)
        with open(os.path.join(klasor, "ajan.pid"), "w") as f:
            f.write("999999")
        with open(os.path.join(klasor, "cikti.log"), "w", encoding="utf-8") as f:
            f.write("Failed to authenticate\n")
        self.assertEqual(self.calistir("TQ_SONUC: GEREKSIZ app.py test_a test_b")["tur"], "gereksiz")

    def test_kota(self):
        self.assertEqual(self.calistir("You've hit your limit · resets 5pm")["tur"], "kota")

    def test_01_hesabi_calismaz(self):
        with self.assertRaises(ValueError):
            self.calistir("TQ_SONUC: PR https://github.com/atonota/corecore/pull/9", hesap="01")

    def test_sonuc_kaydi(self):
        self.calistir("TQ_SONUC: GEREKSIZ app.py test_a test_b")
        yol = os.path.join(self.ortam["TQ_CALISMA_KOK"], "cc-07", "sonuc.json")
        with open(yol, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["tur"], "gereksiz")


if __name__ == "__main__":
    unittest.main()


class EtiketTest(unittest.TestCase):
    """Owner's request, 23 Aralık 2026: every corecore PR of the worker carries the propr label."""

    PR = {"headRefName": "task/cc-07", "baseRefName": "main", "isCrossRepository": False, "state": "OPEN",
          "files": [{"path": "apps/x.py", "additions": 3}, {"path": "apps/tests/test_x.py", "additions": 3}]}

    def test_kota_dolarsa_sabit_ve_eksiksiz_pr_dogrulanir(self):
        url = "https://github.com/atonota/corecore/pull/9"
        h = {"ref": "task/cc-07", "repo": {"full_name": "atonota/corecore"}, "sha": "a"*40}
        pr = {"head": h, "base": {"ref": "main", "sha": "b"*40}, "html_url": url, "changed_files": 2,
              "state": "open", "draft": False, "user": {"login": "karacaismail"}, "labels": []}
        files = [{**x, "filename": x["path"]} for x in self.PR["files"]]
        hata = subprocess.CalledProcessError(1, ["gh"])
        for son, liste, tur in [(pr, files, "pr"), (pr, files[:1], "hata"),
                                ({**pr, "head": {**h, "sha": "c"*40}}, files, "hata"),
                                ({**pr, "state": "closed"}, files, "hata")]:
            veri = [subprocess.CompletedProcess([], 0, json.dumps(x)) for x in (pr, liste, son)]
            with mock.patch.object(etkinlik.subprocess, "run", side_effect=[hata, *veri, hata]) as run:
                sonuc = etkinlik.urun_dogrula("CC-07", url)
            self.assertEqual(sonuc["tur"], tur)
            if tur == "pr":
                self.assertFalse(sonuc["etiket"])
                self.assertEqual(sonuc["surum"], h["sha"])
            else:
                self.assertFalse(any("edit" in c.args[0] for c in run.call_args_list))

    def calistir(self, kimlik, url, pr):
        cagrilar = []

        def sahte(args, **kw):
            cagrilar.append(args[1:])
            veri = pr if args[1:3] == ["pr", "view"] else {}
            return subprocess.CompletedProcess(args, 0, json.dumps(veri), "")

        with mock.patch.object(etkinlik.subprocess, "run", side_effect=sahte):
            return etkinlik.urun_dogrula(kimlik, url), cagrilar

    def test_corecore_pr_propr_etiketi_alir(self):
        url = "https://github.com/atonota/corecore/pull/9"
        sonuc, cagrilar = self.calistir("CC-07", url, self.PR)
        self.assertEqual(sonuc["tur"], "pr")
        self.assertTrue(sonuc["etiket"])
        self.assertIn(["pr", "edit", url, "--add-label", "propr"], cagrilar)

    def test_idpass_pr_de_birlestirme_etiketi_alir(self):
        # Owner, 23 Aralık 2026: ProPR handles idpass PRs too.
        # No auto-merge label: ProPR's GitHub merge commits carry the bot as author (see etkinlik.py).
        url = "https://github.com/atonota/idpass/pull/9"
        pr = dict(self.PR, headRefName="task/id-57")
        sonuc, cagrilar = self.calistir("ID-57", url, pr)
        self.assertEqual(sonuc["tur"], "pr")
        self.assertTrue(sonuc["etiket"])
        self.assertIn(["pr", "edit", url, "--add-label", "propr"], cagrilar)


class AnaDalKanitiTest(unittest.TestCase):
    """Owner, 23 Aralık 2026: "gereksiz" counts only when the named tests are already on main."""

    AGAC = ["headless.mjs", "tests/headless.test.mjs", "apps/platform_core/platform_core/sdk/__init__.py",
            "apps/platform_core/platform_core/sdk/test_sdk.py", "apps/platform_core/platform_core/access/engine.py"]
    ICERIK = {"apps/platform_core/platform_core/sdk/test_sdk.py":
              "class SchemaTest:\n\tdef test_minimum_disclosure(self):\n\t\tpass\n\tdef test_proposal_is_not_a_write(self):\n"}

    def sor(self, kimlik, ayrinti):
        def okuyucu(depo, yol=None):
            return self.AGAC if yol is None else self.ICERIK.get(yol, "")
        return etkinlik.ana_dal_kaniti(kimlik, ayrinti, okuyucu)

    def test_main_dalindaki_testler_kabul_edilir(self):
        self.assertIsNone(self.sor("ID-01", "headless.mjs tests/headless.test.mjs#login tests/headless.test.mjs#retry"))
        self.assertIsNone(self.sor("CC-49", "apps/platform_core/platform_core/sdk/__init__.py "
                                   "apps/platform_core/platform_core/sdk/test_sdk.py#test_minimum_disclosure "
                                   "apps/platform_core/platform_core/sdk/test_sdk.py#test_proposal_is_not_a_write"))

    def test_gonderilmeyen_test_dosyasi_reddedilir(self):
        neden = self.sor("ID-51", "headless.mjs tests/id-51.test.mjs#ID-51-A tests/id-51.test.mjs#ID-51-B")
        self.assertIn("tests/id-51.test.mjs", neden)

    def test_dosyada_olmayan_test_islevi_reddedilir(self):
        neden = self.sor("CC-09", "apps/platform_core/platform_core/access/engine.py "
                         "platform_core/sdk/test_sdk.py#test_minimum_disclosure platform_core/sdk/test_sdk.py#test_missing")
        self.assertIn("test_missing", neden)

    def test_modul_adiyla_verilen_test_bulunur(self):
        self.assertIsNone(self.sor("CC-109", "apps/platform_core/platform_core/sdk/__init__.py#preview; "
                                   "platform_core.sdk.test_sdk.SchemaTest#test_proposal_is_not_a_write; "
                                   "platform_core.sdk.test_sdk.SchemaTest#test_minimum_disclosure"))

    def test_test_dosyasi_hic_yoksa_reddedilir(self):
        self.assertIsNotNone(self.sor("CC-49", "apps/platform_core/platform_core/sdk/__init__.py test_a test_b"))

    def test_uygulama_dosyasi_main_dalinda_olmali(self):
        neden = self.sor("ID-01", "yeni.mjs tests/headless.test.mjs#login tests/headless.test.mjs#retry")
        self.assertIsNotNone(neden)


class YalnizTestPrTest(EtiketTest):
    """A task whose behavior is on main is delivered by a PR that adds only its tests."""

    def test_yalniz_test_ekleyen_pr_kabul_edilir_ve_not_yazilir(self):
        url = "https://github.com/atonota/idpass/pull/35"
        pr = dict(self.PR, headRefName="task/id-43",
                  files=[{"path": "tests/id-43.test.mjs", "additions": 46, "deletions": 0}])
        sonuc, _ = self.calistir("ID-43", url, pr)
        self.assertEqual(sonuc["tur"], "pr")
        self.assertIn("Yalnız test", sonuc["not"])

    def test_belge_ya_da_bos_pr_hala_reddedilir(self):
        url = "https://github.com/atonota/idpass/pull/37"
        pr = dict(self.PR, headRefName="task/id-43", files=[{"path": "README.md", "additions": 3}])
        sonuc, _ = self.calistir("ID-43", url, pr)
        self.assertEqual(sonuc["tur"], "hata")

    def test_test_silen_pr_yalniz_test_sayilmaz(self):
        url = "https://github.com/atonota/idpass/pull/38"
        pr = dict(self.PR, headRefName="task/id-43",
                  files=[{"path": "tests/id-43.test.mjs", "additions": 0, "deletions": 9}])
        sonuc, _ = self.calistir("ID-43", url, pr)
        self.assertEqual(sonuc["tur"], "hata")


class OtomatikBirlestirmeTest(EtiketTest):
    """TQ_OTOMATIK_BIRLESTIRME lists the repositories whose PRs ProPR merges by itself."""

    def test_listede_olmayan_depo_auto_merge_almaz(self):
        url = "https://github.com/atonota/corecore/pull/9"
        with mock.patch.dict(os.environ, {"TQ_OTOMATIK_BIRLESTIRME": "atonota/idpass"}):
            _, cagrilar = self.calistir("CC-07", url, self.PR)
        self.assertIn(["pr", "edit", url, "--add-label", "propr"], cagrilar)
        self.assertFalse(any("auto-merge" in c for c in cagrilar))

    def test_listedeki_depo_auto_merge_alir(self):
        url = "https://github.com/atonota/idpass/pull/9"
        pr = dict(self.PR, headRefName="task/id-57")
        with mock.patch.dict(os.environ, {"TQ_OTOMATIK_BIRLESTIRME": "atonota/idpass"}):
            sonuc, cagrilar = self.calistir("ID-57", url, pr)
        self.assertIn(["pr", "edit", url, "--add-label", "propr", "--add-label", "auto-merge"], cagrilar)
        self.assertTrue(sonuc["etiket"])

    def test_ayar_yoksa_auto_merge_konmaz(self):
        url = "https://github.com/atonota/idpass/pull/9"
        pr = dict(self.PR, headRefName="task/id-57")
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TQ_OTOMATIK_BIRLESTIRME", None)
            _, cagrilar = self.calistir("ID-57", url, pr)
        self.assertFalse(any("auto-merge" in c for c in cagrilar))


class TestYenidenTest(unittest.TestCase):
    """Labels must not cause an unconditional repeat of the test suite."""

    PR = dict(EtiketTest.PR, headRefName="task/id-57")

    def calistir(self, ortam):
        cagrilar = []

        def sahte(args, **kw):
            cagrilar.append(args[1:])
            if args[1:3] == ["pr", "view"]:
                cikti = json.dumps(self.PR)
            elif args[1:3] == ["run", "list"]:
                cikti = json.dumps([{"databaseId": 4242}])
            else:
                cikti = ""
            return subprocess.CompletedProcess(args, 0, cikti, "")

        with mock.patch.object(etkinlik.subprocess, "run", side_effect=sahte), mock.patch.dict(os.environ, ortam):
            etkinlik.urun_dogrula("ID-57", "https://github.com/atonota/idpass/pull/9")
        return cagrilar

    def test_etiket_tum_testleri_yeniden_baslatmaz(self):
        calls = self.calistir({"TQ_OTOMATIK_BIRLESTIRME": "atonota/idpass"})
        self.assertTrue(any("auto-merge" in c for c in calls))
        self.assertFalse(any(c[0] == "run" for c in calls))

    def test_otomatik_birlestirme_yoksa_test_yeniden_baslamaz(self):
        cagrilar = self.calistir({"TQ_OTOMATIK_BIRLESTIRME": ""})
        self.assertFalse(any(c[:2] == ["run", "rerun"] for c in cagrilar))
