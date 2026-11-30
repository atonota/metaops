#!/usr/bin/env python3
"""Tests for paperclip/bekleme_kurali_ekle.py (AJA-3479).

Each SecOps condition from AJA-3474 has its own test class.
A fake Paperclip API serves the agent list. Agent folders live in a temp dir.
Run: python3 -I -B -m unittest discover -s paperclip/tests -p test_bekleme_kurali_ekle.py
"""
import difflib
import http.server
import json
import os
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PAPERCLIP_DIR = os.path.dirname(HERE)
SCRIPT = os.path.join(PAPERCLIP_DIR, "bekleme_kurali_ekle.py")
RULE_FILE = os.path.join(PAPERCLIP_DIR, "kurallar", "bekleme-kurali.md")
COMPANY = "7a5ebc45-0000-4000-8000-000000000000"

OLD_LINE = (
    "3. Çalışmayı bitirmeden önce arka planda başlattığınız işleri "
    "durdurun ya da bitmesini bekleyin."
)
NEW_LINE = '3. Arka planda bekleyen işler için "Bekleme kuralı" bölümüne uyun.'

HEAD = """# Team B Backend Developer

Siz bir ajansınız.

## Herkes için kurallar

1. Yalnız size verilen görevi yapın.
2. Yorumları Türkçe yazın.

"""

DEVRI = """## İş devri kuralı

Bu kural 28 Kasım 2026 Cumartesi günü eklendi.

1. Takım içinde işi yalnız PO ve Committer devreder.
2. İşi devretmeyi çalışmanın son adımı yapın.
{third}

"""

TAIL = """## Kesin kural: Co-Authored-By satırı eklenmez

- Commit mesajına hiçbir `Co-Authored-By` satırı eklemeyin.

## Kesin kural: commit, PR ve birleştirme

1. Kimse `main` dalına doğrudan commit atmaz.

```markdown
## Bu bir kod bloğudur, başlık değildir
```
"""

WITH_DEVRI = HEAD + DEVRI.format(third=OLD_LINE) + TAIL
WITH_DEVRI_EXTRA = HEAD + DEVRI.format(
    third=OLD_LINE[:-1] + ". Örneğin açık kalan bir test sunucusunu kapatın."
) + TAIL
WITHOUT_DEVRI = HEAD + TAIL
ONLY_TAIL = TAIL


def rule_lines():
    with open(RULE_FILE, encoding="utf-8") as fh:
        return fh.read().rstrip("\n").split("\n")


class FakeApi:
    """Serves GET /api/companies/<id>/agents with a given payload."""

    def __init__(self, agents):
        payload = json.dumps(agents).encode()
        self.seen_auth = []
        seen = self.seen_auth

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                seen.append(self.headers.get("Authorization"))
                if self.path == f"/api/companies/{COMPANY}/agents":
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(payload)
                else:
                    self.send_response(404)
                    self.end_headers()

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "agents")
        self.backup = os.path.join(self.tmp.name, "yedek")
        os.makedirs(self.root)
        self.agents = []

    def add_agent(self, agent_id, name, content, path=None):
        folder = os.path.join(self.root, agent_id, "instructions")
        os.makedirs(folder, exist_ok=True)
        target = path or os.path.join(folder, "AGENTS.md")
        if content is not None:
            with open(target, "w", encoding="utf-8") as fh:
                fh.write(content)
            os.chmod(target, 0o600)
        self.agents.append({
            "id": agent_id,
            "name": name,
            "companyId": COMPANY,
            "adapterConfig": {"instructionsFilePath": target},
        })
        return target

    def run_script(self, *args, agents=None):
        payload = self.agents if agents is None else agents
        with FakeApi(payload) as api:
            env = {
                "PATH": os.environ.get("PATH", ""),
                "PAPERCLIP_API_KEY": "test-anahtari",
                "PAPERCLIP_COMPANY_ID": COMPANY,
            }
            proc = subprocess.run(
                [sys.executable, "-I", "-B", SCRIPT, "--url", api.url,
                 "--ajan-koku", self.root, "--yedek-klasoru", self.backup, *args],
                capture_output=True, text=True, env=env, timeout=60,
            )
            self.auth = api.seen_auth
        return proc

    def read(self, path):
        with open(path, encoding="utf-8") as fh:
            return fh.read()


AID = [f"00000000-0000-4000-8000-00000000000{i}" for i in range(10)]


class TestKosul1HedefListesi(Base):
    """1. Targets come only from the Paperclip agent list."""

    def test_targets_are_agent_list(self):
        self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        self.add_agent(AID[2], "Ajan İki", WITHOUT_DEVRI)
        # A folder that is not in the agent list is not touched.
        stray = os.path.join(self.root, AID[3], "instructions")
        os.makedirs(stray)
        with open(os.path.join(stray, "AGENTS.md"), "w") as fh:
            fh.write(WITH_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Hedef sayısı: 2", proc.stdout)
        self.assertEqual(self.read(os.path.join(stray, "AGENTS.md")), WITH_DEVRI)
        self.assertEqual(self.auth, ["Bearer test-anahtari"])

    def test_no_path_or_glob_arguments(self):
        for extra in (["*/AGENTS.md"], ["--hedef", "/tmp/x"], ["--metin", "x"]):
            proc = self.run_script(*extra)
            self.assertEqual(proc.returncode, 2, extra)

    def test_bad_agent_id_stops(self):
        self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        bad = list(self.agents) + [{"id": "../dis", "name": "Kötü", "companyId": COMPANY}]
        proc = self.run_script("--yaz", agents=bad)
        self.assertNotEqual(proc.returncode, 0)
        self.assertEqual(self.read(self.agents[0]["adapterConfig"]["instructionsFilePath"]), WITH_DEVRI)

    def test_other_company_stops(self):
        self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        self.agents[0]["companyId"] = "baska-sirket"
        proc = self.run_script("--yaz")
        self.assertNotEqual(proc.returncode, 0)


class TestKosul2GercekKonum(Base):
    """2. Real path must stay inside the agent folder; symlinks are refused."""

    def test_path_outside_agent_folder_stops_everything(self):
        good = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        outside = os.path.join(self.tmp.name, "disari.md")
        with open(outside, "w", encoding="utf-8") as fh:
            fh.write(WITH_DEVRI)
        self.add_agent(AID[2], "Ajan İki", None, path=outside)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ajan klasörünün dışında", proc.stderr)
        self.assertEqual(self.read(good), WITH_DEVRI)
        self.assertEqual(self.read(outside), WITH_DEVRI)

    def test_other_agents_folder_is_outside(self):
        self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        other = self.add_agent(AID[2], "Ajan İki", WITH_DEVRI)
        self.agents[0]["adapterConfig"]["instructionsFilePath"] = other
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.read(other), WITH_DEVRI)

    def test_dotdot_path_stops(self):
        self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        sneaky = os.path.join(self.root, AID[1], "..", AID[2], "instructions", "AGENTS.md")
        self.add_agent(AID[2], "Ajan İki", WITH_DEVRI)
        self.agents[0]["adapterConfig"]["instructionsFilePath"] = sneaky
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)

    def test_symlink_target_refused(self):
        good = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        real = os.path.join(self.root, AID[2], "instructions", "gercek.md")
        os.makedirs(os.path.dirname(real))
        with open(real, "w", encoding="utf-8") as fh:
            fh.write(WITH_DEVRI)
        link = os.path.join(self.root, AID[2], "instructions", "AGENTS.md")
        os.symlink(real, link)
        self.add_agent(AID[2], "Ajan İki", None, path=link)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("symlink", proc.stderr)
        self.assertEqual(self.read(real), WITH_DEVRI)
        self.assertEqual(self.read(good), WITH_DEVRI)

    def test_symlinked_folder_refused(self):
        elsewhere = os.path.join(self.tmp.name, "baska")
        os.makedirs(elsewhere)
        with open(os.path.join(elsewhere, "AGENTS.md"), "w", encoding="utf-8") as fh:
            fh.write(WITH_DEVRI)
        os.makedirs(os.path.join(self.root, AID[1]))
        os.symlink(elsewhere, os.path.join(self.root, AID[1], "instructions"))
        self.add_agent(AID[1], "Ajan Bir", None,
                       path=os.path.join(self.root, AID[1], "instructions", "AGENTS.md"))
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(self.read(os.path.join(elsewhere, "AGENTS.md")), WITH_DEVRI)


class TestKosul3MetinKaynagi(Base):
    """3. Inserted text comes only from paperclip/kurallar/bekleme-kurali.md."""

    def test_inserted_block_equals_rule_file(self):
        target = self.add_agent(AID[1], "Ajan Bir", WITHOUT_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("\n".join(rule_lines()), self.read(target))

    def test_rule_file_shape(self):
        lines = rule_lines()
        self.assertEqual(lines[0], "## Bekleme kuralı: turu arka planda bekleyen işle bitirmeyin")
        self.assertIn("Kaynak işler AJA-3320 ve AJA-3467 kayıtlarıdır.", lines[2])
        self.assertTrue(lines[-1].startswith("11. Bekleme için zamanlı uyanma kurmayın."))
        self.assertEqual(sum(1 for line in lines if line.startswith("## ")), 1)


class TestKosul4DenemeKipi(Base):
    """4. Dry run is the default; writing needs --yaz."""

    def test_default_changes_nothing(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        b = self.add_agent(AID[2], "Ajan İki", WITHOUT_DEVRI)
        before = {p: (self.read(p), os.stat(p).st_mtime_ns) for p in (a, b)}
        proc = self.run_script("--fark")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("DENEME KİPİ", proc.stdout)
        self.assertIn("+" + NEW_LINE, proc.stdout)
        for p, (text, mtime) in before.items():
            self.assertEqual(self.read(p), text)
            self.assertEqual(os.stat(p).st_mtime_ns, mtime)
        self.assertFalse(os.path.exists(self.backup))
        self.assertEqual(os.listdir(os.path.dirname(a)), ["AGENTS.md"])

    def test_yaz_writes(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("YAZMA KİPİ", proc.stdout)
        self.assertIn(NEW_LINE, self.read(a))


class TestKosul5Yedek(Base):
    """5. Backup before write, outside Git, mode 0600."""

    def test_backup_copy_and_mode(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        files = [os.path.join(dp, f) for dp, _, fs in os.walk(self.backup) for f in fs]
        self.assertEqual(len(files), 1)
        self.assertEqual(self.read(files[0]), WITH_DEVRI)
        self.assertEqual(stat.S_IMODE(os.stat(files[0]).st_mode), 0o600)
        self.assertIn(AID[1], files[0])
        self.assertNotEqual(self.read(a), WITH_DEVRI)

    def test_backup_inside_git_refused(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        repo = os.path.join(self.tmp.name, "depo")
        os.makedirs(os.path.join(repo, ".git"))
        self.backup = os.path.join(repo, "alt", "yedek")
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("Git", proc.stderr)
        self.assertEqual(self.read(a), WITH_DEVRI)
        self.assertFalse(os.path.exists(self.backup))

    def test_no_backup_for_unchanged_file(self):
        skipped = HEAD + DEVRI.format(third=OLD_LINE + " Başka bir cümle.") + TAIL
        self.add_agent(AID[1], "Ajan Bir", skipped)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("eslesme-yok", proc.stdout)
        files = [f for _, _, fs in os.walk(self.backup) for f in fs] if os.path.exists(self.backup) else []
        self.assertEqual(files, [])


class TestKosul6AtomikYazma(Base):
    """6. Write to a temp file then replace; keep mode 0600."""

    def test_mode_kept_and_no_temp_left(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        inode_before = os.stat(a).st_ino
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(a).st_mode), 0o600)
        self.assertEqual(os.listdir(os.path.dirname(a)), ["AGENTS.md"])
        # os.replace gives the path a new inode: the file was swapped, not edited in place.
        self.assertNotEqual(os.stat(a).st_ino, inode_before)
        self.assertFalse(os.path.islink(a))

    def test_script_uses_replace(self):
        with open(SCRIPT, encoding="utf-8") as fh:
            source = fh.read()
        self.assertIn("os.replace(tmp, name, src_dir_fd=dir_fd, dst_dir_fd=dir_fd)", source)
        # The temp file is created with O_EXCL inside the checked folder fd (AJA-3710).
        self.assertIn("os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW", source)


class TestKosul7TamEslesme(Base):
    """7. Old item 3 is replaced only on exact match; otherwise report and skip."""

    def test_other_extra_sentence_is_skipped_and_reported(self):
        # AJA-3489: only the one known extra sentence is a second exact match.
        text = HEAD + DEVRI.format(third=OLD_LINE + " Başka bir cümle.") + TAIL
        a = self.add_agent(AID[1], "Ajan Bir", text)
        b = self.add_agent(AID[2], "Ajan İki", WITH_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.read(a), text)
        self.assertIn("eslesme-yok", proc.stdout)
        self.assertIn(AID[1], proc.stdout)
        self.assertIn("Atlanan dosya sayısı: 1", proc.stdout)
        self.assertIn(NEW_LINE, self.read(b))

    def test_changed_old_wording_is_skipped(self):
        # A line that still speaks of background work but is not an exact match.
        text = HEAD + DEVRI.format(
            third="3. Çalışmayı bitirmeden önce arka planda başlattığınız işleri durdurun.") + TAIL
        a = self.add_agent(AID[1], "Ajan Bir", text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.read(a), text)
        self.assertIn("eslesme-yok", proc.stdout)

    def test_two_old_lines_are_skipped(self):
        text = HEAD + DEVRI.format(third=OLD_LINE + "\n4." + OLD_LINE[2:]) + TAIL
        a = self.add_agent(AID[1], "Ajan Bir", text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.read(a), text)
        self.assertIn("eslesme-yok", proc.stdout)

    def test_new_line_without_section_is_skipped(self):
        # Item 3 already says the new text but the section is missing: no guess.
        text = HEAD + DEVRI.format(third=NEW_LINE) + TAIL
        a = self.add_agent(AID[1], "Ajan Bir", text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.read(a), text)
        self.assertIn("eslesme-yok", proc.stdout)

    def test_old_line_outside_devri_section_not_touched(self):
        text = HEAD.replace("2. Yorumları Türkçe yazın.", OLD_LINE) + TAIL
        a = self.add_agent(AID[1], "Ajan Bir", text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(OLD_LINE, self.read(a))
        self.assertNotIn(NEW_LINE, self.read(a))


def undo_parts(after, replaced_line, old_line=OLD_LINE):
    """Remove the two allowed parts from `after` and return what is left.

    Part 1 is the new section with one blank line before it.
    Part 2 is item 3's new line, put back to `old_line`.
    Each part must occur exactly once.
    """
    block = "\n\n" + "\n".join(rule_lines())
    assert after.count(block) == 1, "new section must occur exactly once"
    rest = after.replace(block, "", 1)
    if replaced_line:
        assert rest.count(NEW_LINE) == 1, "new item 3 must occur exactly once"
        rest = rest.replace(NEW_LINE, old_line, 1)
    else:
        assert NEW_LINE not in rest
    return rest


class TestKosul8YalnizIkiParca(Base):
    """8. The diff is exactly the new section plus the new item 3 line."""

    def test_two_parts_with_devri(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = self.read(a)
        # Undoing exactly the two parts gives the original file byte for byte.
        self.assertEqual(undo_parts(after, replaced_line=True), WITH_DEVRI)
        changed = [l for l in difflib.ndiff(WITH_DEVRI.split("\n"), after.split("\n"))
                   if l[:1] in "+-"]
        self.assertEqual([l for l in changed if l.startswith("-")], ["- " + OLD_LINE])
        self.assertEqual([l[2:] for l in changed if l.startswith("+") and l[2:]],
                         [NEW_LINE] + [l for l in rule_lines() if l])
        # The new section sits right under "İş devri kuralı", before the next section.
        idx = after.index(NEW_LINE)
        self.assertLess(idx, after.index(rule_lines()[0]))
        self.assertLess(after.index(rule_lines()[0]),
                        after.index("## Kesin kural: Co-Authored-By satırı eklenmez"))
        # Other sections stay byte for byte.
        for section in (HEAD, TAIL):
            self.assertIn(section, after)

    def test_one_part_without_devri_goes_under_herkes(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITHOUT_DEVRI)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = self.read(a)
        self.assertEqual(undo_parts(after, replaced_line=False), WITHOUT_DEVRI)
        self.assertLess(after.index("## Herkes için kurallar"), after.index(rule_lines()[0]))
        self.assertLess(after.index(rule_lines()[0]), after.index("## Kesin kural: Co-Authored-By"))

    def test_end_of_file_when_no_anchor(self):
        a = self.add_agent(AID[1], "Ajan Bir", ONLY_TAIL)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = self.read(a)
        self.assertTrue(after.startswith(ONLY_TAIL))
        self.assertTrue(after.endswith("\n".join(rule_lines()) + "\n"))
        self.assertEqual(undo_parts(after, replaced_line=False), ONLY_TAIL)

    def test_heading_inside_code_fence_is_not_a_section(self):
        text = "## Herkes için kurallar\n\n```\n## İş devri kuralı\n" + OLD_LINE + "\n```\n"
        a = self.add_agent(AID[1], "Ajan Bir", text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        after = self.read(a)
        self.assertIn(OLD_LINE, after)
        self.assertTrue(after.endswith("\n".join(rule_lines()) + "\n"))


EXTRA_LINE = OLD_LINE + " Örneğin açık kalan bir test sunucusunu kapatın."

# AJA-3489: shape of the five PO, PM and Committer files. Item 3 is another rule.
DEVRI_NO_OLD = """## İş devri kuralı

Bu kural 28 Kasım 2026 Cumartesi günü eklendi.

1. Çalışan işi başka ajana vermeyin. Önce çalışmanın bitmesini bekleyin.
2. Takım içinde işi yalnız PO ve Committer devreder.
3. İşi devretmeyi çalışmanın son adımı yapın. Yorumu ve belgeyi devirden önce yazın.

"""
WITH_DEVRI_NO_OLD = HEAD + DEVRI_NO_OLD + TAIL


class TestAtlananDosyalar(Base):
    """AJA-3489: the 13 files the first run skipped."""

    def test_extra_sentence_line_is_second_exact_match(self):
        self.assertEqual(WITH_DEVRI_EXTRA, HEAD + DEVRI.format(third=EXTRA_LINE) + TAIL)
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI_EXTRA)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Atlanan dosya sayısı: 0", proc.stdout)
        after = self.read(a)
        self.assertNotIn("Örneğin açık kalan bir test sunucusunu kapatın.", after)
        self.assertEqual(undo_parts(after, replaced_line=True, old_line=EXTRA_LINE),
                         WITH_DEVRI_EXTRA)
        changed = [l for l in difflib.ndiff(WITH_DEVRI_EXTRA.split("\n"), after.split("\n"))
                   if l[:1] in "+-"]
        self.assertEqual([l for l in changed if l.startswith("-")], ["- " + EXTRA_LINE])
        self.assertEqual([l[2:] for l in changed if l.startswith("+") and l[2:]],
                         [NEW_LINE] + [l for l in rule_lines() if l])
        self.assertLess(after.index(NEW_LINE), after.index(rule_lines()[0]))
        self.assertLess(after.index(rule_lines()[0]),
                        after.index("## Kesin kural: Co-Authored-By satırı eklenmez"))

    def test_extra_sentence_crlf(self):
        text = WITH_DEVRI_EXTRA.replace("\n", "\r\n")
        a = self.add_agent(AID[1], "Ajan Bir", None)
        with open(a, "w", encoding="utf-8", newline="") as fh:
            fh.write(text)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(a, encoding="utf-8", newline="") as fh:
            after = fh.read()
        self.assertIn(NEW_LINE + "\r\n", after)
        self.assertNotIn(EXTRA_LINE, after)
        self.assertEqual(after.count("\n"), after.count("\r\n"))

    def test_no_old_item_adds_only_section(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI_NO_OLD)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Atlanan dosya sayısı: 0", proc.stdout)
        after = self.read(a)
        # The only part is the new section. Item 3 stays byte for byte.
        self.assertEqual(undo_parts(after, replaced_line=False), WITH_DEVRI_NO_OLD)
        self.assertIn(DEVRI_NO_OLD.rstrip("\n"), after)
        self.assertLess(after.index("## İş devri kuralı"), after.index(rule_lines()[0]))
        self.assertLess(after.index(rule_lines()[0]),
                        after.index("## Kesin kural: Co-Authored-By satırı eklenmez"))

    def test_mixed_run_has_no_skips_and_second_run_changes_nothing(self):
        paths = [
            self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI),
            self.add_agent(AID[2], "Ajan İki", WITH_DEVRI_EXTRA),
            self.add_agent(AID[3], "Ajan Üç", WITH_DEVRI_NO_OLD),
        ]
        dry = self.run_script()
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertIn("Özet: eklenecek=3", dry.stdout)
        self.assertNotIn("eslesme-yok", dry.stdout)
        self.assertEqual(self.run_script("--yaz").returncode, 0)
        first = {p: (self.read(p), os.stat(p).st_ino) for p in paths}
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Özet: zaten-var=3", proc.stdout)
        for p, (text, inode) in first.items():
            self.assertEqual(self.read(p), text)
            self.assertEqual(os.stat(p).st_ino, inode)


class TestTekrarCalisma(Base):
    """A second run changes nothing."""

    def test_idempotent(self):
        a = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        b = self.add_agent(AID[2], "Ajan İki", WITHOUT_DEVRI)
        c = self.add_agent(AID[3], "Ajan Üç", ONLY_TAIL)
        self.assertEqual(self.run_script("--yaz").returncode, 0)
        first = {p: (self.read(p), os.stat(p).st_ino) for p in (a, b, c)}
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(sum(1 for l in proc.stdout.splitlines() if l.startswith("zaten-var\t")), 3)
        for p, (text, inode) in first.items():
            self.assertEqual(self.read(p), text)
            self.assertEqual(os.stat(p).st_ino, inode)
            self.assertEqual(text.count(rule_lines()[0]), 1)


def crlf(text):
    return text.replace("\n", "\r\n")


class TestCrlfSatirSonu(Base):
    """AJA-3710: CRLF files match like LF files and keep CRLF line ends."""

    def write_bytes(self, agent_id, data):
        target = self.add_agent(agent_id, "Ajan CRLF", "")
        with open(target, "wb") as fh:
            fh.write(data)
        return target

    def read_bytes(self, path):
        with open(path, "rb") as fh:
            return fh.read()

    def assert_only_crlf(self, data):
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"), "bare LF found")
        self.assertNotIn(b"\r\r", data)

    def test_crlf_devri_item_replaced_not_appended(self):
        a = self.write_bytes(AID[1], crlf(WITH_DEVRI).encode("utf-8"))
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("eklendi", proc.stdout)
        data = self.read_bytes(a)
        self.assert_only_crlf(data)
        after = data.decode("utf-8").replace("\r\n", "\n")
        self.assertNotIn(OLD_LINE, after)
        self.assertEqual(undo_parts(after, replaced_line=True), WITH_DEVRI)
        self.assertLess(after.index(rule_lines()[0]),
                        after.index("## Kesin kural: Co-Authored-By satırı eklenmez"))

    def test_crlf_under_herkes(self):
        a = self.write_bytes(AID[1], crlf(WITHOUT_DEVRI).encode("utf-8"))
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = self.read_bytes(a)
        self.assert_only_crlf(data)
        after = data.decode("utf-8").replace("\r\n", "\n")
        self.assertEqual(undo_parts(after, replaced_line=False), WITHOUT_DEVRI)
        self.assertLess(after.index(rule_lines()[0]), after.index("## Kesin kural: Co-Authored-By"))

    def test_crlf_without_trailing_newline(self):
        original = crlf(ONLY_TAIL.rstrip("\n"))
        a = self.write_bytes(AID[1], original.encode("utf-8"))
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = self.read_bytes(a)
        self.assert_only_crlf(data)
        text = data.decode("utf-8")
        self.assertTrue(text.startswith(original + "\r\n"))
        self.assertTrue(text.endswith("\r\n".join(rule_lines()) + "\r\n"))

    def test_crlf_second_run_is_zaten_var(self):
        a = self.write_bytes(AID[1], crlf(WITH_DEVRI).encode("utf-8"))
        self.assertEqual(self.run_script("--yaz").returncode, 0)
        first = self.read_bytes(a)
        proc = self.run_script("--yaz")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("zaten-var\t", proc.stdout)
        self.assertEqual(self.read_bytes(a), first)


def load_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("bekleme_kurali_ekle_test", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestUstKlasorSymlinkYarisi(Base):
    """AJA-3710: a folder swapped for a symlink after the checks is refused at write time."""

    def test_instructions_folder_swapped_before_write(self):
        module = load_module()
        target = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        folder = os.path.dirname(target)
        elsewhere = os.path.join(self.tmp.name, "baska")
        os.makedirs(elsewhere)
        decoy = os.path.join(elsewhere, "AGENTS.md")
        with open(decoy, "w", encoding="utf-8") as fh:
            fh.write(WITH_DEVRI)
        moved = os.path.join(self.tmp.name, "tasinan")
        real_transform = module.transform

        def swapping_transform(text, rule):
            result = real_transform(text, rule)
            # Checks are done. Now swap the folder for a symlink.
            os.rename(folder, moved)
            os.symlink(elsewhere, folder)
            return result

        module.transform = swapping_transform
        with FakeApi(self.agents) as api:
            old_err, old_out = sys.stderr, sys.stdout
            sys.stderr = sys.stdout = open(os.devnull, "w")
            try:
                code = module.main(["--url", api.url, "--sirket", COMPANY,
                                    "--ajan-koku", self.root, "--yedek-klasoru", self.backup,
                                    "--yaz"])
            finally:
                sys.stderr.close()
                sys.stderr, sys.stdout = old_err, old_out
        self.assertEqual(code, 1)
        self.assertEqual(self.read(decoy), WITH_DEVRI)
        self.assertEqual(sorted(os.listdir(elsewhere)), ["AGENTS.md"])
        self.assertEqual(self.read(os.path.join(moved, "AGENTS.md")), WITH_DEVRI)

    def test_agent_folder_swapped_before_write(self):
        module = load_module()
        target = self.add_agent(AID[1], "Ajan Bir", WITH_DEVRI)
        agent_dir = os.path.dirname(os.path.dirname(target))
        elsewhere = os.path.join(self.tmp.name, "baska")
        os.makedirs(os.path.join(elsewhere, "instructions"))
        decoy = os.path.join(elsewhere, "instructions", "AGENTS.md")
        with open(decoy, "w", encoding="utf-8") as fh:
            fh.write(WITH_DEVRI)
        moved = os.path.join(self.tmp.name, "tasinan")
        real_transform = module.transform

        def swapping_transform(text, rule):
            result = real_transform(text, rule)
            os.rename(agent_dir, moved)
            os.symlink(elsewhere, agent_dir)
            return result

        module.transform = swapping_transform
        with FakeApi(self.agents) as api:
            old_err, old_out = sys.stderr, sys.stdout
            sys.stderr = sys.stdout = open(os.devnull, "w")
            try:
                code = module.main(["--url", api.url, "--sirket", COMPANY,
                                    "--ajan-koku", self.root, "--yedek-klasoru", self.backup,
                                    "--yaz"])
            finally:
                sys.stderr.close()
                sys.stderr, sys.stdout = old_err, old_out
        self.assertEqual(code, 1)
        self.assertEqual(self.read(decoy), WITH_DEVRI)
        self.assertEqual(sorted(os.listdir(os.path.join(elsewhere, "instructions"))), ["AGENTS.md"])


if __name__ == "__main__":
    unittest.main()
