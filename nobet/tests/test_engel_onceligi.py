"""Tests for engel_onceligi.py (AJA-6806, rule from AJA-6804).

Rule 1: a root blocker gets at least the highest priority of the issues that
wait for it, at least "high", and "critical" when it holds up many issues.
Rule 2: a "blocked" issue whose blockers are all "done" or "cancelled" becomes
"todo", unless a question or approval card still waits for an answer.

Every test talks to the fake Paperclip only.
"""
import contextlib
import io
import json
import os

from yardim import COMPANY, NOBET, DutyCase, high_load, load, low_load, no_sleep

PAGE = f"/api/companies/{COMPANY}/issues?status=blocked&limit=200&sortField=id&sortDir=asc"


def issue(identifier, status="blocked", priority="medium", blocked_by=(), cards=(), approvals=(), run=None):
    """run is the status of the issue's execution run, for example "queued". None: no run."""
    return {"identifier": identifier, "status": status, "priority": priority,
            "blocked_by": list(blocked_by), "cards": list(cards), "approvals": list(approvals), "run": run}


class BlockerPriorityCase(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("engel_onceligi")
        self.record_path = os.path.join(self.durum, "engel-onceligi-kayit.jsonl")

    def world(self, *issues):
        """Publish the issues on the fake API. The id of an issue is "id-" + identifier."""
        by_name = {item["identifier"]: item for item in issues}

        def summary(name):
            item = by_name[name]
            return {"id": "id-" + name, "identifier": name, "title": "Başlık " + name,
                    "status": item["status"], "priority": item["priority"]}

        blocked = sorted((summary(n) for n, i in by_name.items() if i["status"] == "blocked"),
                         key=lambda row: row["id"])
        for row in blocked:
            row["companyId"] = COMPANY
        self.api.get_responses[PAGE] = (200, blocked)
        if blocked:
            self.api.get_responses[PAGE + "&afterId=" + blocked[-1]["id"]] = (200, [])
        for name, item in by_name.items():
            detail = dict(summary(name), companyId=COMPANY,
                          blockedBy=[summary(other) for other in item["blocked_by"]])
            if item["run"] is not None:
                detail["executionRunId"] = "run-" + name
                if item["run"] != "unreadable":
                    self.api.get_responses[f"/api/heartbeat-runs/run-{name}"] = (
                        200, {"id": "run-" + name, "companyId": COMPANY, "issueId": "id-" + name,
                              "status": item["run"]})
            self.api.get_responses[f"/api/issues/id-{name}"] = (200, detail)
            self.api.get_responses[f"/api/issues/id-{name}/interactions"] = (200, item["cards"])
            self.api.get_responses[f"/api/issues/id-{name}/approvals"] = (200, item["approvals"])

    def config(self, **values):
        path = os.path.join(self.root, "ayar.json")
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(values, handle)
        os.environ["ENGEL_ONCELIGI_AYAR"] = path

    def run_tool(self, *args, load_fn=low_load):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.mod.main(list(args), load=load_fn, sleep=no_sleep)
        return code, out.getvalue()

    def patches(self):
        return [(r["path"], r["body"]) for r in self.api.writes()]

    def priority_patches(self):
        return {path.rsplit("/", 1)[1]: body["priority"] for path, body in self.patches() if "priority" in body}

    def opened(self):
        return [path.rsplit("/", 1)[1] for path, body in self.patches() if body.get("status") == "todo"]

    def records(self):
        try:
            with open(self.record_path, encoding="utf-8") as handle:
                return [json.loads(line) for line in handle if line.strip()]
        except OSError:
            return []


class RuleOneTests(BlockerPriorityCase):
    def test_root_gets_highest_priority_of_waiting_issues(self):
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-9"]),
                   issue("AJA-2", priority="medium", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="todo", priority="low"))
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(self.priority_patches(), {"id-AJA-9": "critical"})
        self.assertTrue(all(r["method"] == "PATCH" for r in self.api.writes()))

    def test_root_is_at_least_high(self):
        self.world(issue("AJA-1", priority="low", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="in_progress", priority="low"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-9": "high"})

    def test_root_with_many_waiting_issues_is_critical(self):
        waiting = [issue(f"AJA-{n}", priority="low", blocked_by=["AJA-99"]) for n in range(10, 20)]
        self.world(*waiting, issue("AJA-99", status="todo", priority="high"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-99": "critical"})

    def test_nine_waiting_issues_are_not_enough_for_critical(self):
        waiting = [issue(f"AJA-{n}", priority="low", blocked_by=["AJA-99"]) for n in range(10, 19)]
        self.world(*waiting, issue("AJA-99", status="todo", priority="low"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-99": "high"})

    def test_critical_threshold_comes_from_the_config_file(self):
        self.config(kritik_esik=2, acma_tavani=10)
        self.world(issue("AJA-1", priority="low", blocked_by=["AJA-9"]),
                   issue("AJA-2", priority="low", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="todo", priority="high"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-9": "critical"})

    def test_repository_config_holds_the_trial_values(self):
        with open(os.path.join(NOBET, "engel_onceligi_ayar.json"), encoding="utf-8") as handle:
            values = json.load(handle)
        self.assertEqual(values["kritik_esik"], 10)
        self.assertEqual(values["acma_tavani"], 10)

    def test_priority_is_never_lowered(self):
        self.world(issue("AJA-1", priority="low", blocked_by=["AJA-8"]),
                   issue("AJA-2", priority="medium", blocked_by=["AJA-9"]),
                   issue("AJA-8", status="todo", priority="critical"),
                   issue("AJA-9", status="todo", priority="high"))
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(self.patches(), [])

    def test_chain_raises_only_the_root(self):
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-2"]),
                   issue("AJA-2", priority="low", blocked_by=["AJA-3"]),
                   issue("AJA-3", status="todo", priority="low"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-3": "critical"})

    def test_blocked_issue_without_blocker_link_is_a_root(self):
        self.world(issue("AJA-1", priority="high", blocked_by=["AJA-2"]),
                   issue("AJA-2", priority="low"))
        self.run_tool("--uygula")
        self.assertEqual(self.priority_patches(), {"id-AJA-2": "high"})
        self.assertEqual(self.opened(), [])

    def test_closed_blocker_is_not_raised(self):
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-8", "AJA-9"]),
                   issue("AJA-8", status="done", priority="low"),
                   issue("AJA-9", status="todo", priority="critical"))
        self.run_tool("--uygula")
        self.assertEqual(self.patches(), [])

    def test_unknown_priority_is_left_alone(self):
        self.world(issue("AJA-1", priority="high", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="todo", priority="acil"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(self.patches(), [])
        self.assertEqual(code, 1)
        self.assertIn("DİKKAT", out)


class RuleTwoTests(BlockerPriorityCase):
    def test_issue_with_done_blockers_becomes_todo(self):
        self.world(issue("AJA-1", blocked_by=["AJA-8", "AJA-9"]),
                   issue("AJA-8", status="done"), issue("AJA-9", status="done"))
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(self.opened(), ["id-AJA-1"])
        self.assertEqual(len(self.patches()), 1)

    def test_issue_with_an_open_blocker_stays_blocked(self):
        self.world(issue("AJA-1", blocked_by=["AJA-8", "AJA-9"]),
                   issue("AJA-8", status="done"), issue("AJA-9", status="in_review", priority="critical"))
        self.run_tool("--uygula")
        self.assertEqual(self.opened(), [])

    def test_issue_without_blocker_link_stays_blocked(self):
        self.world(issue("AJA-1"))
        self.run_tool("--uygula")
        self.assertEqual(self.patches(), [])

    def test_pending_question_card_keeps_the_issue_blocked(self):
        card = {"id": "c1", "kind": "ask_user_questions", "status": "pending"}
        self.world(issue("AJA-1", blocked_by=["AJA-9"], cards=[card]), issue("AJA-9", status="done"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(self.patches(), [])
        self.assertIn("AJA-1", out)
        self.assertIn("kart", out)

    def test_pending_approval_card_keeps_the_issue_blocked(self):
        approval = {"id": "a1", "type": "request_board_approval", "status": "pending"}
        self.world(issue("AJA-1", blocked_by=["AJA-9"], approvals=[approval]), issue("AJA-9", status="done"))
        self.run_tool("--uygula")
        self.assertEqual(self.patches(), [])

    def test_answered_cards_do_not_keep_the_issue_blocked(self):
        card = {"id": "c1", "kind": "ask_user_questions", "status": "answered"}
        approval = {"id": "a1", "type": "request_board_approval", "status": "approved"}
        self.world(issue("AJA-1", blocked_by=["AJA-9"], cards=[card], approvals=[approval]),
                   issue("AJA-9", status="done"))
        self.run_tool("--uygula")
        self.assertEqual(self.opened(), ["id-AJA-1"])

    def test_unreadable_cards_keep_the_issue_blocked(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"]), issue("AJA-9", status="done"))
        self.api.get_responses["/api/issues/id-AJA-1/interactions"] = (500, {})
        code, out = self.run_tool("--uygula")
        self.assertEqual(self.patches(), [])
        self.assertEqual(code, 1)
        self.assertIn("DİKKAT", out)

    def test_cancelled_link_is_removed_before_the_status_changes(self):
        self.world(issue("AJA-1", blocked_by=["AJA-7", "AJA-8", "AJA-9"]),
                   issue("AJA-7", status="cancelled"), issue("AJA-8", status="done"),
                   issue("AJA-9", status="cancelled"))
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        patches = self.patches()
        self.assertEqual(len(patches), 2)
        self.assertEqual(patches[0], ("/api/issues/id-AJA-1", {"blockedByIssueIds": ["id-AJA-8"]}))
        self.assertEqual(patches[1][0], "/api/issues/id-AJA-1")
        self.assertEqual(patches[1][1]["status"], "todo")
        self.assertNotIn("blockedByIssueIds", patches[1][1])

    def test_status_is_not_sent_when_the_link_removal_fails(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"]), issue("AJA-9", status="cancelled"))
        self.api.responses["/api/issues/id-AJA-1"] = (500, {"error": "x"})
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 1)
        self.assertEqual(len(self.patches()), 1)
        self.assertEqual(self.records(), [])
        self.assertIn("HATA", out)

    def test_next_run_finishes_an_issue_whose_links_it_removed(self):
        """The link was removed but the status change did not happen: no link is left."""
        self.world(issue("AJA-1"))
        with open(self.record_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": "id-AJA-1", "is": "AJA-1", "alan": "blockedByIssueIds",
                                     "eski": ["id-AJA-9"], "yeni": []}) + "\n")
        self.run_tool("--uygula")
        self.assertEqual(self.opened(), ["id-AJA-1"])


class SafetyTests(BlockerPriorityCase):
    def mixed_world(self):
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-9"]),
                   issue("AJA-2", blocked_by=["AJA-7", "AJA-8"]),
                   issue("AJA-7", status="cancelled"), issue("AJA-8", status="done"),
                   issue("AJA-9", status="todo", priority="low"))

    def test_report_mode_changes_nothing(self):
        self.mixed_world()
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertEqual(self.api.writes(), [])
        self.assertFalse(os.path.exists(self.record_path))
        self.assertIn("AJA-9", out)
        self.assertIn("AJA-2", out)
        self.assertIn("--uygula", out)

    def test_at_most_ten_issues_are_opened_in_one_run(self):
        stale = [issue(f"AJA-{n}", blocked_by=["AJA-99"]) for n in range(10, 22)]
        self.world(*stale, issue("AJA-99", status="done"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.opened()), 10)
        self.assertIn("2", out)

    def test_open_limit_comes_from_the_config_file(self):
        self.config(kritik_esik=10, acma_tavani=3)
        stale = [issue(f"AJA-{n}", blocked_by=["AJA-99"]) for n in range(10, 22)]
        self.world(*stale, issue("AJA-99", status="done"))
        self.run_tool("--uygula")
        self.assertEqual(len(self.opened()), 3)

    def test_higher_priority_issue_is_opened_first(self):
        self.config(kritik_esik=10, acma_tavani=1)
        self.world(issue("AJA-1", priority="low", blocked_by=["AJA-9"]),
                   issue("AJA-2", priority="critical", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="done"))
        self.run_tool("--uygula")
        self.assertEqual(self.opened(), ["id-AJA-2"])

    def test_broken_config_stops_the_tool(self):
        for values in ({"kritik_esik": 0, "acma_tavani": 10}, {"kritik_esik": 10},
                       {"kritik_esik": 10, "acma_tavani": "çok"}, {"kritik_esik": True, "acma_tavani": 10}):
            self.config(**values)
            self.mixed_world()
            code, out = self.run_tool("--uygula")
            self.assertEqual(code, 1, values)
            self.assertEqual(self.api.requests, [], values)
            self.assertIn("ayar", out.lower())

    def test_every_change_is_recorded_with_old_and_new_value(self):
        self.mixed_world()
        self.run_tool("--uygula")
        records = self.records()
        self.assertEqual([(r["is"], r["alan"], r["eski"], r["yeni"]) for r in records], [
            ("AJA-9", "priority", "low", "critical"),
            ("AJA-2", "blockedByIssueIds", ["id-AJA-7", "id-AJA-8"], ["id-AJA-8"]),
            ("AJA-2", "status", "blocked", "todo"),
        ])
        self.assertTrue(all(r.get("zaman") and r.get("id") for r in records))
        self.assertEqual(len(records), len(self.api.writes()))

    def test_second_run_does_not_repeat_a_change(self):
        """The fake API keeps showing the old state; the record stops the repeat."""
        self.mixed_world()
        self.run_tool("--uygula")
        first = len(self.api.writes())
        self.assertEqual(first, 3)
        code, out = self.run_tool("--uygula")
        self.assertEqual(len(self.api.writes()), first)
        self.assertEqual(len(self.records()), first)
        self.assertEqual(code, 1)
        self.assertIn("DİKKAT", out)

    def test_second_run_is_quiet_when_paperclip_shows_the_new_state(self):
        self.mixed_world()
        self.run_tool("--uygula")
        first = len(self.api.writes())
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-9"]),
                   issue("AJA-2", status="todo", blocked_by=["AJA-8"]),
                   issue("AJA-8", status="done"),
                   issue("AJA-9", status="todo", priority="critical"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(len(self.api.writes()), first)
        self.assertNotIn("DİKKAT", out)

    def test_high_load_sends_no_change(self):
        self.mixed_world()
        code, out = self.run_tool("--uygula", load_fn=high_load)
        self.assertEqual(code, 1)
        self.assertEqual(self.api.writes(), [])
        self.assertIn("Yük", out)

    def test_load_is_checked_again_before_a_priority_change(self):
        """The load rises while the tool reads the blocked issues."""
        self.mixed_world()
        samples = []

        def rising_load():
            samples.append(1)
            return 1.0 if len(samples) == 1 else 99.0

        code, out = self.run_tool("--uygula", load_fn=rising_load)
        self.assertEqual(code, 1)
        self.assertEqual(self.api.writes(), [])
        self.assertEqual(self.records(), [])
        self.assertIn("DİKKAT", out)
        self.assertIn("Yük", out)

    def test_load_is_checked_again_between_link_removal_and_reopening(self):
        """The load rises while the link is removed; a later run finishes the issue."""
        self.world(issue("AJA-1", blocked_by=["AJA-9"]), issue("AJA-9", status="cancelled"))
        samples = []

        def rising_load():
            samples.append(1)
            return 1.0 if len(samples) <= 2 else 99.0

        code, out = self.run_tool("--uygula", load_fn=rising_load)
        self.assertEqual(code, 1)
        self.assertEqual(self.patches(), [("/api/issues/id-AJA-1", {"blockedByIssueIds": []})])
        self.assertEqual([r["alan"] for r in self.records()], ["blockedByIssueIds"])
        self.assertIn("DİKKAT", out)
        self.assertIn("Yük", out)
        self.world(issue("AJA-1"))
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertEqual(self.opened(), ["id-AJA-1"])

    def test_raised_root_keeps_its_new_priority_in_the_open_order(self):
        """A stale root that was just raised to critical is opened before a medium issue."""
        self.config(kritik_esik=10, acma_tavani=1)
        self.world(issue("AJA-1", priority="critical", blocked_by=["AJA-2"]),
                   issue("AJA-2", priority="low", blocked_by=["AJA-8"]),
                   issue("AJA-3", priority="medium", blocked_by=["AJA-8"]),
                   issue("AJA-8", status="done"))
        for args in ((), ("--uygula",)):
            code, out = self.run_tool(*args)
            self.assertEqual(code, 0)
            if not args:
                self.assertIn("Öneri: AJA-2 todo", out)
            self.assertNotIn("AJA-3 todo", out)
        self.assertEqual(self.priority_patches(), {"id-AJA-2": "critical"})
        self.assertEqual(self.opened(), ["id-AJA-2"])

    def test_missing_company_stops_the_tool(self):
        self.mixed_world()
        os.environ.pop("PAPERCLIP_COMPANY_ID")
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 1)
        self.assertEqual(self.api.requests, [])

    def test_issue_of_another_company_stops_the_tool(self):
        self.mixed_world()
        status, rows = self.api.get_responses[PAGE]
        rows[0]["companyId"] = "22222222-2222-2222-2222-222222222222"
        code, _ = self.run_tool("--uygula")
        self.assertEqual(code, 1)
        self.assertEqual(self.api.writes(), [])

    def test_unreadable_list_stops_the_tool(self):
        self.api.get_responses[PAGE] = (500, {})
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 1)
        self.assertEqual(self.api.writes(), [])
        self.assertIn("HATA", out)

    def test_unknown_option_stops_the_tool(self):
        self.mixed_world()
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            self.run_tool("--uygla")
        self.assertEqual(self.api.requests, [])

    def test_requests_go_only_to_the_fake_api(self):
        self.mixed_world()
        self.assertTrue(os.environ["PAPERCLIP_API"].startswith("http://127.0.0.1:"))
        self.assertNotIn(":3100", os.environ["PAPERCLIP_API"])
        self.run_tool("--uygula")
        self.assertTrue(self.api.requests)
        self.assertTrue(all(r.get("auth") is None for r in self.api.writes()))


class MeasurementTests(BlockerPriorityCase):
    def test_two_numbers_are_printed(self):
        self.world(issue("AJA-1", priority="high", blocked_by=["AJA-7"]),
                   issue("AJA-2", priority="high", blocked_by=["AJA-8"]),
                   issue("AJA-3", priority="high", blocked_by=["AJA-9"]),
                   issue("AJA-4", blocked_by=["AJA-6"]),
                   issue("AJA-5", blocked_by=["AJA-6"], cards=[{"id": "c", "kind": "x", "status": "pending"}]),
                   issue("AJA-6", status="done"),
                   issue("AJA-7", status="todo", priority="low"),
                   issue("AJA-8", status="todo", priority="medium"),
                   issue("AJA-9", status="todo", priority="critical"))
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("Ölçüm 1: önceliği low ya da medium olan kök engel sayısı 2.", out)
        self.assertIn("Ölçüm 2: engelleri bitmiş ama blocked duran iş sayısı 2.", out)

    def test_numbers_are_zero_in_a_clean_world(self):
        self.world(issue("AJA-1", priority="high", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="todo", priority="high"))
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("kök engel sayısı 0.", out)
        self.assertIn("iş sayısı 0.", out)


class StuckIssueTests(BlockerPriorityCase):
    """AJA-7099: count stale issues apart from the queue and count issues with no blocker link."""

    def test_queued_issue_is_not_stuck_and_is_not_opened(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"], run="queued"),
                   issue("AJA-2", blocked_by=["AJA-9"], run="running"),
                   issue("AJA-3", blocked_by=["AJA-9"], run="scheduled_retry"),
                   issue("AJA-4", blocked_by=["AJA-9"]),
                   issue("AJA-9", status="done"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 0)
        self.assertIn("Ölçüm 2: engelleri bitmiş ama blocked duran iş sayısı 4.", out)
        self.assertIn("Ölçüm 3: bunlardan kuyrukta çalışması olan iş 3, takılı iş 1.", out)
        self.assertEqual(self.opened(), ["id-AJA-4"])

    def test_finished_run_does_not_count_as_a_wake(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"], run="succeeded"),
                   issue("AJA-9", status="done"))
        code, out = self.run_tool("--uygula")
        self.assertIn("kuyrukta çalışması olan iş 0, takılı iş 1.", out)
        self.assertEqual(self.opened(), ["id-AJA-1"])

    def test_run_of_another_issue_does_not_count(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"], run="queued"),
                   issue("AJA-9", status="done"))
        self.api.get_responses["/api/heartbeat-runs/run-AJA-1"][1]["issueId"] = "id-AJA-5"
        code, out = self.run_tool("--uygula")
        self.assertIn("takılı iş 1.", out)
        self.assertEqual(self.opened(), ["id-AJA-1"])

    def test_unreadable_run_keeps_the_issue_blocked_with_a_warning(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"], run="unreadable"),
                   issue("AJA-9", status="done"))
        code, out = self.run_tool("--uygula")
        self.assertEqual(code, 1)
        self.assertIn("DİKKAT: AJA-1", out)
        self.assertIn("takılı iş 1.", out)
        self.assertEqual(self.opened(), [])

    def test_open_note_starts_with_the_owner_step(self):
        self.world(issue("AJA-1", blocked_by=["AJA-9"]), issue("AJA-9", status="done"))
        self.run_tool("--uygula")
        note = self.patches()[0][1]["comment"]
        self.assertTrue(note.startswith("İş sahibi: "), note)

    def test_issues_without_blocker_link_are_counted_and_named(self):
        self.world(issue("AJA-1"), issue("AJA-2", run="queued"),
                   issue("AJA-3", blocked_by=["AJA-9"]), issue("AJA-9", status="todo", priority="high"))
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertIn("Ölçüm 4: engeli yazılmamış blocked iş sayısı 2.", out)
        self.assertIn("Engeli yazılmamış işler: AJA-1, AJA-2.", out)
        self.assertEqual(self.patches(), [])

    def test_five_issues_without_blocker_link_raise_a_warning(self):
        self.world(*[issue(f"AJA-{n}", priority="high") for n in range(1, 6)])
        code, out = self.run_tool()
        self.assertEqual(code, 1)
        self.assertIn("Ölçüm 4: engeli yazılmamış blocked iş sayısı 5.", out)
        self.assertIn("DİKKAT: 5 blocked işin engeli yazılmamış.", out)

    def test_four_issues_without_blocker_link_are_below_the_warning(self):
        self.world(*[issue(f"AJA-{n}", priority="high") for n in range(1, 5)])
        code, out = self.run_tool()
        self.assertEqual(code, 0)
        self.assertNotIn("DİKKAT", out)

    def test_half_done_issue_is_not_counted_as_unwritten(self):
        with open(self.record_path, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"id": "id-AJA-1", "alan": "blockedByIssueIds", "eski": ["id-AJA-9"],
                                     "yeni": []}) + "\n")
        self.world(issue("AJA-1"))
        code, out = self.run_tool()
        self.assertIn("Ölçüm 4: engeli yazılmamış blocked iş sayısı 0.", out)


class PatchTests(DutyCase):
    def test_patch_sends_json_without_credential(self):
        pc = load("paperclip_baglanti")
        status, _ = pc.patch("/issues/x", {"priority": "high"})
        self.assertEqual(status, 200)
        self.assertEqual(self.api.writes(), [{"method": "PATCH", "path": "/api/issues/x",
                                             "body": {"priority": "high"}, "auth": None}])

    def test_patch_returns_the_error_status(self):
        pc = load("paperclip_baglanti")
        self.api.responses["/api/issues/x"] = (409, {"error": "x"})
        status, _ = pc.patch("/issues/x", {"priority": "high"})
        self.assertEqual(status, 409)
