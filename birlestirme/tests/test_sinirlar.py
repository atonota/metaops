"""Validate the open pull request limits approved in AJA-3626."""

import json
from pathlib import Path
import unittest


CONFIG_PATH = Path(__file__).resolve().parents[1] / "sinirlar.json"


class OpenPullRequestLimitsTests(unittest.TestCase):
    def test_config_matches_approved_limits(self):
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        self.assertEqual(
            config,
            {
                "version": 1,
                "measured_at": "2026-11-30T00:35:00Z",
                "measurement_window": {
                    "hours": 72,
                    "starts_at": "2026-11-27T00:30:00Z",
                },
                "formula": "floor(merged_pull_requests / 3 * 2)",
                "default_limit": 2,
                "repository_limits": {
                    "metafrappe/backend": 39,
                    "metafrappe/frontend": 12,
                    "metafrappe/safeboard": 8,
                    "atonota/corecore": 39,
                    "atonota/corecore-web": 12,
                    "atonota/safeboard": 8,
                    "karacaismail/metaops": 6,
                    "karacaismail/atonota-web": 4,
                    "karacaismail/frappesetup": 21,
                },
            },
        )
        for value in (
            config["version"],
            config["measurement_window"]["hours"],
            config["default_limit"],
            *config["repository_limits"].values(),
        ):
            self.assertIs(type(value), int)
