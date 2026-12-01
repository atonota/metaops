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
        self.queries = []

    def run_main(self, rows, load_fn=low_load):
        def fake_sql(query, params=()):
            self.queries.append((query, tuple(params)))
            return rows
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = self.mod.main(sql=fake_sql, load=load_fn, sleep=no_sleep)
        return code, out.getvalue()

    def declined(self):
        return [p for p in self.api.paths() if p.endswith("/decline")]

    # Design section 5
    def test_limit_card_is_declined_with_reason(self):
        code, out = self.run_main([card()])
        self.assertEqual(code, 0)
        self.assertEqual(self.declined(), ["/api/connection-intents/c1/decline"])
        reason = self.api.requests[0]["body"]["reason"]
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
        self.assertEqual(self.api.requests, [])

    def test_no_pending_card_exits_zero(self):
        code, out = self.run_main([])
        self.assertEqual(code, 0)
        self.assertEqual(self.api.requests, [])
        self.assertIn("yok", out)

    # SecOps check 1: the card's own source run is read, not the newest failed run.
    def test_check1_card_without_source_run_is_kept(self):
        code, out = self.run_main([card(run=None)])
        self.assertEqual(code, 1)
        self.assertEqual(self.declined(), [])
        self.assertIn("INCELE", out)

    def test_check1_query_joins_the_source_run(self):
        self.run_main([])
        query = self.queries[0][0].lower()
        self.assertIn("source_run_id", query)
        self.assertNotIn("order by r.finished_at", query)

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

    def test_check4_query_filters_company_with_parameter(self):
        self.run_main([])
        query, params = self.queries[0]
        self.assertIn("$1", query)
        self.assertEqual(params, (COMPANY,))
        self.assertNotIn(COMPANY, query)

    def test_check4_without_company_nothing_is_declined(self):
        import os
        os.environ.pop("PAPERCLIP_COMPANY_ID")
        code, out = self.run_main([card()])
        self.assertEqual(code, 1)
        self.assertEqual(self.api.requests, [])
        self.assertIn("PAPERCLIP_COMPANY_ID", out)

    # SecOps check 5: a failing card is kept, a good card next to it is still declined.
    def test_check5_only_the_good_card_is_declined(self):
        rows = [card("bad", "AJA-2", service="github"), card("good", "AJA-3")]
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

    def test_queries_are_read_only(self):
        self.run_main([])
        for query, _ in self.queries:
            self.assertTrue(query.lstrip().lower().startswith("select"))


if __name__ == "__main__":
    unittest.main()
