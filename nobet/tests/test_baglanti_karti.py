"""Tests for baglanti_karti_reddet.py (design section 5 and the SecOps checks).

SecOps (AJA-4268) asked for six checks before a card is declined:
  1. the run in source_run_id is read,
  2. that run failed with a usage limit,
  3. payload.serviceSlug is "anthropic",
  4. the card belongs to this company,
  5. otherwise the card is not declined and "INCELE" is printed,
  6. every declined card id is written to the log.
"""
import contextlib
import io
import os
import unittest

from yardim import COMPANY, DutyCase, high_load, load, low_load, no_sleep

LIMIT_ERROR = "Claude run failed: You've hit your weekly limit · resets 4am (Europe/Istanbul)"


def card(card_id="c1", issue="AJA-1", run="r1", company=COMPANY, service="anthropic",
         run_code="claude_auth_required", run_error=LIMIT_ERROR, run_found=True):
    return {
        "id": card_id, "identifier": issue, "company": company, "service": service,
        "source_run": run, "run_id": run if (run and run_found) else None,
        "run_code": run_code if run_found else None,
        "run_error": run_error if run_found else None,
    }


class CardTests(DutyCase):
    def setUp(self):
        super().setUp()
        self.mod = load("baglanti_karti_reddet")
        self.issue_list = f"/api/companies/{COMPANY}/issues"

    def run_main(self, rows, load_fn=low_load):
        issues = []
        for index, row in enumerate(rows):
            issue_id = f"i{index}"
            issues.append({"id": issue_id, "companyId": COMPANY, "identifier": row["identifier"]})
            self.api.get_responses[f"/api/issues/{issue_id}/interactions"] = (200, [{
                "id": row["id"], "companyId": row["company"], "issueId": row.get("issue_id", issue_id),
                "kind": "connection_intent", "status": "pending", "createdAt": "2026-12-01T00:00:00Z",
                "payload": {"serviceSlug": row["service"]}, "sourceRunId": row["source_run"],
            }])
            if row["run_id"]:
                run = {"id": row["run_id"], "companyId": row.get("run_company", COMPANY),
                       "error": row["run_error"], "contextSnapshot": {"issueId": row.get("run_issue", issue_id)}}
                if "run_code" in row:
                    run["errorCode"] = row["run_code"]
                self.api.get_responses[f"/api/heartbeat-runs/{row['source_run']}"] = (200, run)
        for offset in range(len(issues) + 1):
            path = f"{self.issue_list}?limit=100&sortField=id&sortDir=asc"
            if offset:
                path += f"&afterId={issues[offset - 1]['id']}"
            self.api.get_responses[path] = (200, issues[offset:offset + 1])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.mod.main(load=load_fn, sleep=no_sleep)
        return code, out.getvalue()

    def declined(self):
        return [p for p in self.api.paths() if p.endswith("/decline")]

    # Design section 5
    def test_limit_card_is_declined_with_reason(self):
        code, out = self.run_main([card()])
        self.assertEqual(code, 0)
        self.assertEqual(self.declined(), ["/api/connection-intents/c1/decline"])
        reason = next(r["body"] for r in self.api.requests if r["method"] == "POST")["reason"]
        self.assertIn("kullanım sınırına", reason)
        self.assertIn("reddedildi", out)

    def test_other_error_is_not_declined(self):
        code, out = self.run_main([card(run_error="Invalid API key")])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    def test_high_load_sends_nothing(self):
        code, _ = self.run_main([card()], load_fn=high_load)
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])

    def test_no_pending_card_exits_zero(self):
        code, out = self.run_main([])
        self.assertEqual(code, 0)
        self.assertEqual(self.declined(), [])
        self.assertIn("yok", out)

    # SecOps check 1: the card's own source run is read, not the newest failed run.
    def test_check1_card_without_source_run_is_kept(self):
        code, out = self.run_main([card(run=None)])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    def test_reads_later_issues_and_the_cards_exact_source_run(self):
        code, _ = self.run_main([card("first", service="github"), card("later", run="r2")])
        self.assertEqual(code, 1)
        self.assertIn(f"{self.issue_list}?limit=100&sortField=id&sortDir=asc&afterId=i0", self.api.paths())
        self.assertIn("/api/issues/i1/interactions", self.api.paths())
        self.assertIn("/api/heartbeat-runs/r2", self.api.paths())
        self.assertEqual(self.declined(), ["/api/connection-intents/later/decline"])

    # SecOps check 2: the source run failed with a usage limit (code and text).
    def test_check2_source_run_with_other_code_is_kept(self):
        code, out = self.run_main([card(run_code="adapter_failed")])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    def test_check2_missing_source_run_is_kept(self):
        code, _ = self.run_main([card(run_found=False)])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])

    # SecOps check 3: only Anthropic cards.
    def test_check3_other_service_is_kept(self):
        code, out = self.run_main([card(service="openai")])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    # SecOps check 4: only this company's cards.
    def test_check4_other_company_is_kept(self):
        code, out = self.run_main([card(company="22222222-2222-2222-2222-222222222222")])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    def test_unverified_card_or_run_is_kept(self):
        for changes, message in [
            ({"issue_id": "other"}, "kart isi"),
            ({"run_company": None}, "kaynak calisma sirketi"),
            ({"run_id": "other"}, "kaynak calisma kimligi"),
            ({"run_issue": "other"}, "kaynak calisma isi"),
        ]:
            with self.subTest(changes=changes):
                code, out = self.run_main([dict(card(), **changes)])
                self.assertEqual(code, 1)
                self.assertIn(message, out)
                self.assertEqual(self.declined(), [])

    def test_hidden_code_is_distinct_from_null_code(self):
        hidden = card()
        del hidden["run_code"]
        for row, message in [(hidden, "hata kodu gorunmuyor"), (card(run_code=None), "hata kodu yok")]:
            with self.subTest(message=message):
                code, out = self.run_main([row])
                self.assertEqual(code, 1)
                self.assertIn(message, out)
                self.assertEqual(self.declined(), [])

    def test_check4_without_company_nothing_is_declined(self):
        os.environ.pop("PAPERCLIP_COMPANY_ID")
        code, out = self.run_main([card()])
        self.assertEqual(code, 1)
        self.assertEqual(self.api.requests, [])
        self.assertIn("PAPERCLIP_COMPANY_ID", out)

    # SecOps check 5: a failing card is kept, a good card next to it is still declined.
    def test_check5_only_the_good_card_is_declined(self):
        rows = [card("bad", "AJA-2", service="github"), card("good", "AJA-3", run="r2")]
        code, out = self.run_main(rows)
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), ["/api/connection-intents/good/decline"])
        self.assertIn("INCELE AJA-2 bad", out)

    # SecOps check 6: the declined card id goes to the log.
    def test_check6_declined_card_id_is_logged(self):
        self.run_main([card("card-77", "AJA-9")])
        log = self.log_text()
        self.assertIn("card-77", log)
        self.assertIn("AJA-9", log)

if __name__ == "__main__":
    unittest.main()
