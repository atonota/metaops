#!/usr/bin/python3 -I
"""Depo sahibinin aynı depodaki test işi dışında işlem başlatma."""

import json
import os
import sys


def allowed() -> bool:
    repo = os.environ["GITHUB_REPOSITORY"]
    if repo not in ("atonota/corecore", "atonota/corecore-web"):
        return False
    if os.environ["GITHUB_EVENT_NAME"] != "pull_request":
        return False
    owner = "karacaismail"
    with open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8") as payload:
        pr = json.load(payload)["pull_request"]
    return (
        os.environ["GITHUB_ACTOR"] == owner
        and pr["user"]["login"] == owner
        and pr["head"]["repo"]["full_name"] == repo
        and pr["base"]["ref"] == "main"
        and os.environ["GITHUB_WORKFLOW_REF"].startswith(
            f"{repo}/.github/workflows/ci.yml@"
        )
    )


if __name__ == "__main__":
    sys.exit(0 if allowed() else 1)
