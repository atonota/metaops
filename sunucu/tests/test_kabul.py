#!/usr/bin/env python3
"""Tests of the admission rules. The rules are pure functions: no database, no network.

Run: python3 -I -B -m unittest discover -s sunucu/tests
"""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "kontrol"))
from kontrol import kabul  # noqa: E402

RUNNING = {"stopped": False}
PARENT = {"team": "a", "depth": 1, "children": 0}


def task(**changes):
    return dict({"kind": "task", "source": "board", "role": "owner", "team": "a", "parent": None}, **changes)


def subtask(**changes):
    return dict({"kind": "subtask", "source": "board", "role": "lead", "team": "a", "parent": dict(PARENT)}, **changes)


class CreationTest(unittest.TestCase):
    def test_owner_creates_a_task_on_the_board(self):
        self.assertEqual(kabul.may_create(task(), RUNNING), (True, "ok"))

    def test_chat_never_creates_work_even_for_the_owner(self):
        self.assertEqual(kabul.may_create(task(source="chat"), RUNNING), (False, "chat_never_creates"))
        self.assertEqual(kabul.may_create(subtask(source="chat"), RUNNING), (False, "chat_never_creates"))

    def test_review_findings_never_create_work(self):
        self.assertEqual(kabul.may_create(subtask(source="review"), RUNNING), (False, "chat_never_creates"))

    def test_an_unknown_source_is_refused(self):
        self.assertEqual(kabul.may_create(task(source="heartbeat"), RUNNING)[0], False)

    def test_agents_do_not_create_tasks(self):
        for role in ("lead", "developer", "reviewer"):
            self.assertEqual(kabul.may_create(task(role=role), RUNNING), (False, "owner_only"))

    def test_lead_splits_only_a_task_of_the_own_team(self):
        self.assertEqual(kabul.may_create(subtask(), RUNNING), (True, "ok"))
        self.assertEqual(kabul.may_create(subtask(team="b"), RUNNING), (False, "own_task_only"))
        self.assertEqual(kabul.may_create(subtask(role="developer"), RUNNING), (False, "own_task_only"))
        self.assertEqual(kabul.may_create(subtask(parent=None), RUNNING), (False, "own_task_only"))

    def test_a_subtask_cannot_be_split_again(self):
        deep = dict(PARENT, depth=2)
        self.assertEqual(kabul.may_create(subtask(parent=deep), RUNNING), (False, "too_deep"))

    def test_a_task_has_at_most_five_subtasks(self):
        self.assertEqual(kabul.may_create(subtask(parent=dict(PARENT, children=4)), RUNNING), (True, "ok"))
        self.assertEqual(kabul.may_create(subtask(parent=dict(PARENT, children=5)), RUNNING), (False, "too_many_children"))

    def test_the_stop_flag_refuses_everything(self):
        self.assertEqual(kabul.may_create(task(), {"stopped": True}), (False, "stopped"))


class StartTest(unittest.TestCase):
    def test_an_idle_agent_of_a_team_with_room_starts(self):
        self.assertEqual(kabul.may_start({"active": 0}, {"open_prs": 1}, RUNNING), (True, "ok"))

    def test_an_agent_does_one_thing_at_a_time(self):
        self.assertEqual(kabul.may_start({"active": 1}, {"open_prs": 0}, RUNNING), (False, "agent_busy"))

    def test_a_team_keeps_at_most_two_open_pull_requests(self):
        self.assertEqual(kabul.may_start({"active": 0}, {"open_prs": 2}, RUNNING), (False, "team_pr_limit"))

    def test_the_stop_flag_refuses_every_start(self):
        self.assertEqual(kabul.may_start({"active": 0}, {"open_prs": 0}, {"stopped": True}), (False, "stopped"))


if __name__ == "__main__":
    unittest.main()
