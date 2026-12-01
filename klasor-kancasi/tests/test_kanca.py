"""Klasör kancasının testleri.

Testler sahte bir ev klasörü kullanır. Gerçek ev klasörüne hiçbir şey yazılmaz.
Kanca betiği alt süreç olarak çalışır. Girdi JSON olarak standart girdiden gider.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KANCA = os.path.join(os.path.dirname(HERE), "kanca.py")


class KancaCase(unittest.TestCase):
    def setUp(self):
        self.ev = os.path.realpath(tempfile.mkdtemp(prefix="klasor-kancasi-ev-"))
        self.belgeler = os.path.join(self.ev, "Documents")
        self.calisma = os.path.join(self.ev, "Developer", "ajan-calisma")
        os.makedirs(self.belgeler)
        os.makedirs(os.path.join(self.calisma, "deneme"))
        with open(os.path.join(self.ev, "AGENTS.md"), "w", encoding="utf-8") as f:
            f.write("kural\n")
        with open(os.path.join(self.belgeler, "notlar.md"), "w", encoding="utf-8") as f:
            f.write("not\n")
        self.once = self.anlik()

    def tearDown(self):
        shutil.rmtree(self.ev, ignore_errors=True)

    def anlik(self):
        return sorted(os.listdir(self.ev)), sorted(os.listdir(self.belgeler))

    def calistir(self, ajan, tool_name, tool_input, cwd=None):
        olay = {
            "hook_event_name": "PreToolUse",
            "session_id": "deneme",
            "cwd": cwd or self.calisma,
            "tool_name": tool_name,
            "tool_input": tool_input,
        }
        if ajan == "codex":
            olay.update({"model": "deneme", "permission_mode": "default",
                         "tool_use_id": "1", "transcript_path": None, "turn_id": "1"})
        env = dict(os.environ, KLASOR_KANCASI_EV=self.ev)
        sonuc = subprocess.run(
            [sys.executable, "-I", "-B", KANCA, "--ajan", ajan],
            input=json.dumps(olay), capture_output=True, text=True, env=env,
            cwd=self.calisma, timeout=30,
        )
        self.assertEqual(sonuc.returncode, 0, sonuc.stderr)
        # Kanca hiçbir zaman dosya açmaz; ev klasörü değişmemiş olmalı.
        self.assertEqual(self.anlik(), self.once)
        if not sonuc.stdout.strip():
            return None
        return json.loads(sonuc.stdout)

    def engellenir(self, ajan, tool_name, tool_input, cwd=None):
        cikti = self.calistir(ajan, tool_name, tool_input, cwd)
        self.assertIsNotNone(cikti, "kanca engellemedi: %r" % (tool_input,))
        ozel = cikti["hookSpecificOutput"]
        self.assertEqual(ozel["hookEventName"], "PreToolUse")
        self.assertEqual(ozel["permissionDecision"], "deny")
        neden = ozel["permissionDecisionReason"]
        self.assertIn(os.path.join(self.calisma, "<iş-numarası>"), neden)
        return neden

    def gecer(self, ajan, tool_name, tool_input, cwd=None):
        cikti = self.calistir(ajan, tool_name, tool_input, cwd)
        self.assertIsNone(cikti, "kanca gereksiz engelledi: %r" % (tool_input,))


class ClaudeKancasi(KancaCase):
    ajan = "claude"

    def bash(self, komut, cwd=None):
        return {"command": komut}

    # 1. ölçüt
    def test_ev_kokune_dosya_yazma_engellenir(self):
        neden = self.engellenir(self.ajan, "Write",
                                {"file_path": os.path.join(self.ev, "deneme.log"), "content": "x"})
        self.assertIn("deneme.log", neden)

    # 2. ölçüt
    def test_belgeler_kokunde_klasor_acma_engellenir(self):
        hedef = os.path.join(self.belgeler, "deneme-klasor")
        self.engellenir(self.ajan, "Bash", self.bash("mkdir " + hedef))
        self.engellenir(self.ajan, "Bash", self.bash("mkdir -p %s/alt/klasor" % hedef))

    def test_yeni_kok_klasor_icine_yazma_engellenir(self):
        self.engellenir(self.ajan, "Write",
                        {"file_path": os.path.join(self.belgeler, "yeni", "a.txt"), "content": "x"})

    def test_notebook_edit_engellenir(self):
        self.engellenir(self.ajan, "NotebookEdit",
                        {"notebook_path": os.path.join(self.ev, "yeni.ipynb"), "new_source": "x"})

    # 3. ölçüt
    def test_kabuk_komutlari_engellenir(self):
        ev = self.ev
        for komut in (
            "touch %s/deneme.log" % ev,
            "echo merhaba > %s/deneme.log" % ev,
            "echo merhaba >> %s/Documents/deneme.log" % ev,
            "echo a &> %s/cikti.log" % ev,
            "ls 2>%s/hata.log" % ev,
            "npm test | tee %s/test.log" % ev,
            "cp README.md %s/" % ev,
            "cp README.md %s/kopya.md" % ev,
            "mv eski.txt %s/Documents/yeni.txt" % ev,
            "cd %s && touch deneme.log" % ev,
            "cd %s; mkdir isler" % ev,
            "touch ~/deneme.log",
            "mkdir $HOME/deneme-klasor",
            "echo x > \"${HOME}/deneme.log\"",
            "cat > %s/not.md <<'EOF'\nmetin > baska.txt\nEOF" % ev,
        ):
            with self.subTest(komut=komut):
                self.engellenir(self.ajan, "Bash", self.bash(komut))

    def test_goreli_yol_ev_klasorunden_engellenir(self):
        self.engellenir(self.ajan, "Bash", self.bash("echo x > test.log"), cwd=self.ev)
        self.engellenir(self.ajan, "Write", {"file_path": "test.log", "content": "x"}, cwd=self.ev)

    # 5. ölçüt
    def test_alt_klasore_yazma_gecer(self):
        hedef = os.path.join(self.calisma, "deneme", "deneme.log")
        self.gecer(self.ajan, "Write", {"file_path": hedef, "content": "x"})
        self.gecer(self.ajan, "Bash", self.bash("echo x > " + hedef))
        self.gecer(self.ajan, "Bash", self.bash("mkdir -p %s/deneme/alt" % self.calisma))
        self.gecer(self.ajan, "Bash", self.bash("touch %s/Documents/notlar.md" % self.ev))
        self.gecer(self.ajan, "Bash", self.bash("echo x > test.log"))

    # 6. ölçüt
    def test_var_olan_dosyayi_duzenleme_gecer(self):
        hedef = os.path.join(self.ev, "AGENTS.md")
        self.gecer(self.ajan, "Edit", {"file_path": hedef, "old_string": "a", "new_string": "b"})
        self.gecer(self.ajan, "MultiEdit", {"file_path": hedef, "edits": []})
        self.gecer(self.ajan, "Write", {"file_path": hedef, "content": "x"})
        self.gecer(self.ajan, "Bash", self.bash("echo ek >> " + hedef))

    def test_okuma_komutlari_gecer(self):
        for komut in ("ls %s" % self.ev, "cat %s/AGENTS.md" % self.ev, "echo x > /dev/null",
                      "git -C %s status 2>/dev/null" % self.ev, "echo 'a > %s/b'" % self.ev):
            with self.subTest(komut=komut):
                self.gecer(self.ajan, "Bash", self.bash(komut))

    def test_bozuk_girdi_kancayi_durdurmaz(self):
        env = dict(os.environ, KLASOR_KANCASI_EV=self.ev)
        sonuc = subprocess.run([sys.executable, "-I", "-B", KANCA, "--ajan", self.ajan],
                               input="{bozuk", capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(sonuc.returncode, 0)
        self.assertEqual(sonuc.stdout, "")


# 4. ölçüt: aynı denemeler Codex biçimiyle yapılır.
class CodexKancasi(ClaudeKancasi):
    ajan = "codex"

    def test_bash_dizi_bicimi_engellenir(self):
        self.engellenir(self.ajan, "Bash",
                        {"command": ["bash", "-lc", "touch %s/deneme.log" % self.ev]})

    def test_apply_patch_yeni_dosya_engellenir(self):
        yama = ("*** Begin Patch\n*** Add File: %s/deneme.log\n+x\n*** End Patch\n" % self.ev)
        self.engellenir(self.ajan, "apply_patch", {"command": yama})
        self.engellenir(self.ajan, "apply_patch", {"input": yama})

    def test_apply_patch_tasima_engellenir(self):
        yama = ("*** Begin Patch\n*** Update File: %s/AGENTS.md\n*** Move to: %s/yeni.md\n"
                "@@\n-kural\n+kural\n*** End Patch\n" % (self.ev, self.ev))
        self.engellenir(self.ajan, "apply_patch", {"command": yama})

    def test_apply_patch_var_olan_dosya_ve_alt_klasor_gecer(self):
        yama = ("*** Begin Patch\n*** Update File: %s/AGENTS.md\n@@\n-kural\n+kural2\n"
                "*** Add File: %s/deneme/yeni.log\n+x\n*** End Patch\n" % (self.ev, self.calisma))
        self.gecer(self.ajan, "apply_patch", {"command": yama})

    def test_apply_patch_goreli_yol(self):
        yama = "*** Begin Patch\n*** Add File: deneme.log\n+x\n*** End Patch\n"
        self.engellenir(self.ajan, "apply_patch", {"command": yama}, cwd=self.ev)
        self.gecer(self.ajan, "apply_patch", {"command": yama})


if __name__ == "__main__":
    unittest.main()
