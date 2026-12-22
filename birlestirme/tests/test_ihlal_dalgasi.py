#!/usr/bin/env python3
"""Tests for open PR violation wave planner (AJA-3263). No network is used."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
import pr_karar  # noqa: E402
import ihlal_dalgasi  # noqa: E402

GOOD = HERE / "ornekler" / "iyi-commitler.json"
BAD = HERE / "ornekler" / "kotu-commitler.json"
SCRIPT_PATH = ROOT / "ihlal_dalgasi.py"
PLAN_PATH = ROOT / "ihlal-dalga-plani.md"


def load_raw(path):
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def run_cli(*args):
    out = io.StringIO()
    err = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = ihlal_dalgasi.main(list(args))
    return code, out.getvalue(), err.getvalue()


class IhlalDalgasiTests(unittest.TestCase):
    def setUp(self):
        self.settings = pr_karar.load_settings()
        self.good_raw = load_raw(GOOD)
        self.bad_raw = load_raw(BAD)

    def test_01_no_rule_duplication(self):
        text = SCRIPT_PATH.read_text(encoding="utf-8")
        self.assertIn("commit_violations", text)
        lowered = text.lower()
        forbidden_tokens = [
            pattern.replace("\\s*", "").replace("^", "").lower()
            for pattern in self.settings["forbidden_commit_line_patterns"]
        ]
        forbidden_tokens.append(self.settings["allowed_author_email"].lower())
        forbidden_tokens.append("merge pull request")
        for token in forbidden_tokens:
            self.assertNotIn(token, lowered)

    def test_02_evaluates_open_prs_with_pr_karar_rules(self):
        pulls_by_repo = {
            "atonota/corecore": [
                {
                    "number": 10,
                    "state": "open",
                    "title": "Temiz iş (AJA-100)",
                    "body": "",
                    "user": {"login": "karacaismail"},
                    "head": {"ref": "pc/aja100-temiz", "sha": "a" * 40},
                },
                {
                    "number": 20,
                    "state": "open",
                    "title": "Çakışmalı ama ihlalli PR",
                    "body": "İş: AJA-200",
                    "user": {"login": "karacaismail"},
                    "head": {"ref": "pc/aja200-ihlal", "sha": "b" * 40},
                },
            ]
        }
        commits_by_pr = {
            ("atonota/corecore", 10): [self.good_raw],
            ("atonota/corecore", 20): [self.bad_raw],
        }
        registry = {
            "atonota/corecore#20": {
                "issue_id": "uuid-200",
                "author_agent_id": "agent-200",
                "head": "b" * 40,
            }
        }

        def fake_gh(*args):
            path = args[1]
            if path == "repos/atonota/corecore/pulls?state=open&per_page=100":
                return [pulls_by_repo["atonota/corecore"]]
            if path == "repos/atonota/corecore/pulls/10/commits":
                return commits_by_pr[("atonota/corecore", 10)]
            if path == "repos/atonota/corecore/pulls/20/commits":
                return commits_by_pr[("atonota/corecore", 20)]
            raise AssertionError(f"Unexpected gh call: {args}")

        report = ihlal_dalgasi.measure_repositories(
            ["atonota/corecore"],
            settings=self.settings,
            registry=registry,
            gh_fn=fake_gh,
        )
        self.assertEqual(report["toplam_acik_pr"], 2)
        self.assertEqual(report["ihlalli_pr_sayisi"], 1)
        self.assertEqual(report["toplam_ihlal_sayisi"], 4)
        item = report["ihlalli_prlar"][0]
        self.assertEqual(item["repo"], "atonota/corecore")
        self.assertEqual(item["number"], 20)
        self.assertEqual(item["yazar_ajan"], "agent-200")
        self.assertEqual(item["isler"], ["AJA-200"])
        self.assertEqual(item["kurallar"], ["K-07", "K-08"])

    def test_03_splits_into_waves_of_at_most_five(self):
        self.assertEqual(ihlal_dalgasi.dalgalara_bol([]), [])
        items = [
            {"repo": "atonota/metaops" if i == 15 else "atonota/corecore", "number": 300 - i}
            for i in range(1, 16)
        ]
        waves = ihlal_dalgasi.dalgalara_bol(items, dalga_boyu=5)
        self.assertEqual(len(waves), 3)
        for index, wave in enumerate(waves, 1):
            self.assertEqual(wave["dalga"], index)
            self.assertLessEqual(len(wave["prlar"]), 5)
            self.assertEqual(wave["pr_sayisi"], 5)
        ordered_keys = [(p["repo"], p["number"]) for w in waves for p in w["prlar"]]
        self.assertEqual(ordered_keys, sorted(ordered_keys))

    def test_04_rejects_invalid_wave_size_and_repo_name(self):
        for bad_size in (0, -1, 6, True, "5"):
            with self.assertRaises(ValueError):
                ihlal_dalgasi.dalgalara_bol([], dalga_boyu=bad_size)
        with self.assertRaises(SystemExit) as ctx_repo:
            run_cli("gecersiz-depo")
        self.assertEqual(ctx_repo.exception.code, 2)
        with self.assertRaises(SystemExit) as ctx_wave:
            run_cli("atonota/metaops", "--dalga-boyu", "6")
        self.assertEqual(ctx_wave.exception.code, 2)

    def test_05_resolves_author_via_legacy_alias_and_missing_registry(self):
        registry = {
            "metafrappe/backend#74": {
                "issue_id": "issue-74",
                "author_agent_id": "agent-backend-74",
                "head": "c" * 40,
            }
        }
        pr_with_alias = {
            "number": 74,
            "title": "Deneme (AJA-2287)",
            "body": "Ek iş: AJA-3545 ve AJA-2287",
            "user": {"login": "karacaismail"},
            "head": {"ref": "pc/aja2287-trial", "sha": "c" * 40},
        }
        pr_without_reg = {
            "number": 95,
            "title": "Devir notu",
            "body": "",
            "user": {"login": "karacaismail"},
            "head": {"ref": "pc/devir-notu", "sha": "d" * 40},
        }
        author_alias = ihlal_dalgasi.pr_yazari_bul("atonota/corecore", pr_with_alias, registry)
        self.assertEqual(author_alias["yazar_ajan"], "agent-backend-74")
        self.assertEqual(author_alias["github_yazari"], "karacaismail")
        self.assertEqual(author_alias["isler"], ["AJA-2287", "AJA-3545"])

        author_missing = ihlal_dalgasi.pr_yazari_bul("atonota/metaops", pr_without_reg, registry)
        self.assertIsNone(author_missing["yazar_ajan"])
        self.assertEqual(author_missing["github_yazari"], "karacaismail")
        self.assertEqual(author_missing["isler"], [])

    def test_06_cli_reports_zero_violations_and_json_mode(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as tmp:
            json.dump({}, tmp)
            reg_path = tmp.name
        try:
            def fake_gh(*args):
                path = args[1]
                if path == "repos/atonota/safeboard/pulls?state=open&per_page=100":
                    return [[{
                        "number": 3,
                        "state": "open",
                        "title": "Temiz PR (AJA-2661)",
                        "body": "",
                        "user": {"login": "karacaismail"},
                        "head": {"ref": "docs/aja-2661", "sha": "e" * 40},
                    }]]
                if path == "repos/atonota/safeboard/pulls/3/commits":
                    return [self.good_raw]
                raise AssertionError(f"Unexpected gh call: {args}")

            with mock.patch.object(ihlal_dalgasi, "gh_call", side_effect=fake_gh):
                code, text_out, _ = run_cli("atonota/safeboard", "--kayit", reg_path)
                self.assertEqual(code, 0)
                self.assertIn("Açık PR'larda ihlalli PR sayısı: 0", text_out)
                self.assertIn("Açık PR'larda ihlal yok.", text_out)

                code_json, json_out, _ = run_cli("atonota/safeboard", "--kayit", reg_path, "--json")
                self.assertEqual(code_json, 0)
                parsed = json.loads(json_out)
                self.assertEqual(parsed["ihlalli_pr_sayisi"], 0)
                self.assertEqual(parsed["dalgalar"], [])
        finally:
            os.unlink(reg_path)

    def test_07_wave_plan_document_has_valid_five_pr_waves(self):
        self.assertTrue(PLAN_PATH.is_file(), PLAN_PATH)
        content = PLAN_PATH.read_text(encoding="utf-8")
        self.assertNotIn("@", content)
        self.assertNotIn("AtonotA Login", content)
        self.assertNotIn("atonota.net", content)

        wave_sections = re.split(r"^### (\d+)\. dalga\b.*$", content, flags=re.M)
        # wave_sections = [before, "1", body1, "2", body2, ...]
        self.assertGreaterEqual(len(wave_sections), 3)
        wave_numbers = [int(n) for n in wave_sections[1::2]]
        wave_bodies = wave_sections[2::2]
        self.assertEqual(wave_numbers, list(range(1, len(wave_numbers) + 1)))

        seen_prs = set()
        for num, body in zip(wave_numbers, wave_bodies):
            section_only = body.split("\n## ", 1)[0]
            rows = []
            for line in section_only.splitlines():
                if not line.startswith("| ") or line.startswith("| Sıra") or line.startswith("| ---"):
                    continue
                cells = [c.strip() for c in line.strip().strip("|").split("|")]
                rows.append(cells)
            self.assertGreaterEqual(len(rows), 1, f"Wave {num} is empty")
            self.assertLessEqual(len(rows), 5, f"Wave {num} exceeds 5 PRs")
            for row in rows:
                self.assertEqual(len(row), 8, row)
                pr_key = row[1].strip("`")
                self.assertRegex(pr_key, r"^[a-z0-9_.-]+/[a-z0-9_.-]+#[1-9][0-9]*$")
                self.assertNotIn(pr_key, seen_prs)
                seen_prs.add(pr_key)
                self.assertTrue(row[2].strip("`"))
                self.assertTrue(row[4])
                self.assertEqual(row[5].strip("`"), "karacaismail")
                rules = {r.strip(" `") for r in row[6].split(",")}
                self.assertTrue(rules <= {"K-07", "K-08"}, rules)
                self.assertGreater(int(row[7]), 0)


if __name__ == "__main__":
    unittest.main()
