import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


FOLDER = Path(__file__).resolve().parents[1]
SCRIPT = FOLDER / "denetle.py"


def paths_with_private_name(root):
    private_name = b"MO" + b"GEM"
    for directory, subdirectories, filenames in os.walk(root):
        if "__pycache__" in subdirectories:
            subdirectories.remove("__pycache__")
        for filename in filenames:
            path = Path(directory) / filename
            if path.suffix != ".pyc" and path.is_file() and private_name in path.read_bytes():
                yield path


class AuditTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("denetle", SCRIPT)
        cls.audit = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.audit)

    def setUp(self):
        self.task = {
            "project": "ORNEK",
            "repository": "sahip/depo",
            "task_title": "Dosya biçimini incele",
            "task_type": "research",
            "problem_statement": ["Ekip dosya biçimini bilmiyor."],
            "expected_result": "Ekip 2 dosya biçimini karşılaştırır.",
            "acceptance_criteria": [{"id": "AC-01", "verify": {"how": "İki biçimi okuyun."}}],
            "out_of_scope": ["Dosya biçimini değiştirmek"],
            "research_question": "Ekip hangi biçimi kullanabilir?",
            "output_format": "Tablo",
            "moves_data": False,
        }

    def check(self):
        return self.audit.audit(self.task, self.audit.load_risky_paths())

    def test_required_fields(self):
        for field in ("project", "repository", "task_title", "task_type",
                      "problem_statement", "expected_result", "acceptance_criteria",
                      "out_of_scope"):
            with self.subTest(field=field):
                value = self.task.pop(field)
                missing, _ = self.check()
                self.assertTrue(any(field in item for item in missing))
                self.task[field] = value

    def test_types(self):
        for kind, fields in (
            ("feature", ("personas", "user_stories", "success_metric")),
            ("bug", ("reproduction_steps", "severity")),
            ("maintenance", ("touched_paths", "rollback")),
            ("infrastructure", ("touched_paths", "rollback")),
            ("research", ("research_question", "output_format")),
            ("epic", ("sub_items",)),
        ):
            self.task["task_type"] = kind
            with self.subTest(kind=kind):
                entries = {field: self.task.pop(field, None) for field in fields}
                missing, _ = self.check()
                for field in fields:
                    self.assertTrue(any(field in item for item in missing), field)
                self.task.update(entries)

    def test_data_move_requires_risk(self):
        self.task["moves_data"] = True
        self.assertTrue(any("risks" in item for item in self.check()[0]))

    def test_risky_path_requires_risk(self):
        for path in (".github/workflows/ci.yml", ".github/**", "./.propr/config"):
            with self.subTest(path=path):
                self.task["touched_paths"] = [path]
                self.assertTrue(any("risks" in item for item in self.check()[0]))

    def assert_risk_required(self, paths):
        self.task["touched_paths"] = paths
        report = self.task_report()
        self.assertIn("Görev hazır değil.", report)
        self.assertIn("risks alanına", report)

    def test_risky_path_as_text_requires_risk(self):
        self.assert_risk_required(".github/workflows/ci.yml")

    def test_risky_path_with_leading_slash_requires_risk(self):
        self.assert_risk_required(["/.github/workflows/ci.yml"])

    def test_risky_path_with_parent_segment_requires_risk(self):
        self.assert_risk_required(["docs/../.github/x"])

    def test_risky_path_with_current_directory_requires_risk(self):
        self.assert_risk_required(["./.github/x"])

    def test_invalid_touched_paths_reports_error_with_exit_zero(self):
        for value in ({}, 1, False, None):
            with self.subTest(value=value):
                self.task["touched_paths"] = value
                report = self.task_report()
                self.assertIn("Görev hazır değil.", report)
                self.assertIn("touched_paths alanına bir yol veya yol listesi yazın.", report)

    def test_paths_come_from_rule_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "rules.json"
            rules = {"settings": {"risky_paths": ["configuration/**"]}}
            path.write_text(json.dumps(rules), encoding="utf-8")
            self.task["touched_paths"] = ["configuration/settings.json"]
            missing, _ = self.audit.audit(self.task, self.audit.load_risky_paths(path))
            self.assertTrue(any("risks" in item for item in missing))

    def test_data_move_requires_explicit_answer(self):
        for value in (None, "false", 0):
            with self.subTest(value=value):
                self.task["moves_data"] = value
                self.assertTrue(any("moves_data" in item for item in self.check()[0]))

    def test_safe_path_does_not_require_risk(self):
        self.task["touched_paths"] = ["docs/README.md"]
        self.assertEqual(self.check()[0], [])

    def assert_warning(self, token):
        missing, warnings = self.check()
        self.assertEqual(missing, [])
        self.assertTrue(any(token in item for item in warnings))

    def test_empty_verification_warns(self):
        self.task["acceptance_criteria"].append({"id": "AC-02", "verify": {"how": " "}})
        self.assert_warning("verify.how")

    def test_measure_warns(self):
        self.task["expected_result"] = "Ekip bir karşılaştırma yapar."
        self.assert_warning("expected_result")

    def test_vague_words_warn(self):
        for word in ("hızlı", "kolay", "gerekirse"):
            self.task["task_title"] = word
            self.assert_warning(word)

    def test_uppercase_vague_word_warns(self):
        self.task["task_title"] = "HIZLI"
        self.assert_warning("“hızlı”")

    def test_vague_word_with_suffix_warns(self):
        self.task["task_title"] = "kolayca"
        self.assert_warning("“kolay”")

    def test_unlinked_example_warns(self):
        self.task["examples"] = [{"covers": ["AC-99"]}]
        self.assert_warning("examples")

    def test_question_blocks_matching_criterion(self):
        self.task["open_questions"] = [{"id": "Q-01", "blocks": ["AC-01"]}]
        self.assertTrue(any("Q-01" in item for item in self.check()[0]))
        self.task["open_questions"][0]["blocks"] = ["AC-99"]
        self.assertEqual(self.check()[0], [])

    def test_blank_verification_alone_is_not_enough(self):
        self.task["acceptance_criteria"][0]["verify"]["how"] = ""
        self.assertTrue(any("acceptance_criteria" in item for item in self.check()[0]))

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-I", str(SCRIPT), *map(str, args)],
            capture_output=True, text=True, check=True,
        ).stdout

    def task_report(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "task.json"
            path.write_text(json.dumps({"data": self.task}), encoding="utf-8")
            return self.cli(path)

    def assert_ready(self, kind, **fields):
        self.task.update(task_type=kind, **fields)
        self.assertIn("Görev hazır.", self.task_report())

    def test_complete_feature_is_ready(self):
        self.assert_ready(
            "feature",
            personas=[{"role": "Editör", "context": "Dosya yükler."}],
            user_stories=[{"as": "Editör", "want": "Biçim seçmek", "so_that": "Dosya yüklerim."}],
            success_metric={
                "measure": "Başarılı yükleme", "unit": "dosya", "how_measured": "Dosyaları sayın.",
                "baseline": 0, "target": 2,
            },
        )

    def test_complete_bug_is_ready(self):
        self.assert_ready("bug", reproduction_steps=["Dosyayı açın."], severity="Orta")

    def test_complete_infrastructure_task_is_ready(self):
        self.assert_ready(
            "infrastructure", touched_paths="docs/README.md", rollback="Eski dosyayı geri alın.",
        )

    def test_complete_research_is_ready(self):
        self.assert_ready("research")

    def test_complete_epic_is_ready(self):
        self.assert_ready("epic", sub_items=[{"title": "Biçimi seç"}, {"title": "Dosyayı yükle"}])

    def test_readiness_and_exit_status(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "task.json"
            path.write_text(json.dumps({"data": self.task}), encoding="utf-8")
            self.assertIn("Görev hazır.", self.cli(path))
            self.task.pop("task_title")
            path.write_text(json.dumps({"data": self.task}), encoding="utf-8")
            report = self.cli(path)
            self.assertIn("Görev hazır değil.", report)
            self.assertIn("task_title", report)

    def test_help_has_only_help_option(self):
        help_text = self.cli("--help")
        options = [line.strip() for line in help_text.splitlines()
                   if line.strip().startswith("-")]
        self.assertEqual(len(options), 1)
        self.assertTrue(options[0].startswith("-h, --help"))

    def test_example(self):
        self.assertIn("Görev hazır değil.", self.cli(FOLDER / "ornek.json"))

    def test_example_project_is_anonymous(self):
        self.assertEqual(list(paths_with_private_name(FOLDER)), [])

    def test_anonymity_scan_ignores_python_cache(self):
        private_name = b"MO" + b"GEM"
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            cache = root / "nested" / "__pycache__"
            cache.mkdir(parents=True)
            (cache / "cached.txt").write_bytes(private_name)
            (root / "compiled.pyc").write_bytes(private_name)

            self.assertEqual(list(paths_with_private_name(root)), [])

    def test_anonymity_scan_reports_private_name_in_source(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "source.py"
            source.write_bytes(b"MO" + b"GEM")

            self.assertEqual(list(paths_with_private_name(root)), [source])
