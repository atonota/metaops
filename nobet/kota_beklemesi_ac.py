#!/usr/bin/env python3
"""Release agents that Paperclip parked after one pool account ran out of quota.

Paperclip parks an agent until the exhausted account resets (error code
provider_limit_wait, retries in status scheduled_retry). It does not know that
the account pool still has other accounts. This script:

  1. finds agents with held retries (reason ai_connection_pool_wait),
  2. starts one manual heartbeat per agent (manual runs are exempt from the wait),
  3. once a manual run succeeds, promotes every held retry of that agent.

It stops for an agent when its manual run fails (then no account is free).
It starts nothing while the 1-minute load is at or above NOBET_YUK_SINIR.
The database is only read; every change is a Paperclip API call.
KOTA_AC_DENEME sets the manual tries per agent, KOTA_AC_SURE the wait per try.
"""
import concurrent.futures
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paperclip_baglanti as pc  # noqa: E402

HELD_QUERY = (
    "select r.agent_id::text agent, a.name, i.identifier from heartbeat_runs r "
    "join agents a on a.id = r.agent_id "
    "join issues i on i.id::text = r.context_snapshot->>'issueId' "
    "where r.status = 'scheduled_retry' and r.scheduled_retry_reason = 'ai_connection_pool_wait' "
    "order by a.name, r.created_at")
RUN_STATE_QUERY = "select status, coalesce(error_code, '') ec from heartbeat_runs where id = $1::uuid"
RECENT_QUERY = (
    "select status, coalesce(error_code, '') ec from heartbeat_runs where agent_id = $1::uuid "
    "and status not in ('queued', 'running', 'scheduled_retry') "
    "order by coalesce(finished_at, updated_at) desc limit 25")
WAITING_MANUAL_QUERY = (
    "select id::text id from heartbeat_runs where agent_id = $1::uuid and invocation_source = 'on_demand' "
    "and status in ('queued', 'running') order by created_at limit 1")


class Releaser:
    def __init__(self, sql, post, load, sleep, tries, wait_seconds):
        self.sql = sql
        self.post = post
        self.load = load
        self.sleep = sleep
        self.tries = tries
        self.wait_seconds = wait_seconds

    def loaded_ok(self):
        return pc.wait_for_load(load=self.load, sleep=self.sleep)

    def run_state(self, run_id):
        rows = self.sql(RUN_STATE_QUERY, (run_id,))
        return (rows[0]["status"], rows[0]["ec"]) if rows else ("missing", "")

    def wait_cleared(self, agent):
        """True when the newest settled runs show a success before any quota failure.

        Paperclip reads the same evidence: it scans the agent's runs from newest to
        oldest and lifts the wait at the first succeeded run.
        """
        for row in self.sql(RECENT_QUERY, (agent,)):
            if row["status"] == "succeeded":
                return True
            if row["status"] == "failed" and "quota" in row["ec"]:
                return False
        return True

    def manual_run(self, agent, name):
        """True when a manual heartbeat of this agent ends as succeeded."""
        if self.wait_cleared(agent):
            print(name, "bekleme kalkmis, elle calisma gerekmedi", flush=True)
            return True
        for attempt in range(1, self.tries + 1):
            if not self.loaded_ok():
                print(name, "yuk yuksek, elle calisma baslatilmadi", flush=True)
                return False
            # Reuse a manual run that is already queued or running; a second one would only pile up.
            waiting = self.sql(WAITING_MANUAL_QUERY, (agent,))
            if waiting:
                run_id = waiting[0]["id"]
            else:
                status, body = self.post("/agents/%s/heartbeat/invoke" % agent, {})
                run_id = body.get("id")
                if status not in (200, 202) or not run_id:
                    print(name, "elle calisma baslamadi", status, body, flush=True)
                    return False
            polls = max(1, self.wait_seconds // 15)
            state = ("queued", "")
            for _ in range(polls):
                self.sleep(15)
                state = self.run_state(run_id)
                if state[0] not in ("queued", "running"):
                    break
            print(time.strftime("%H.%M.%S"), name, "elle calisma", attempt, run_id[:8], state[0], state[1], flush=True)
            if state[0] == "succeeded":
                return True
            if state[0] == "failed":
                return False
        return False

    def release(self, item):
        (agent, name), issues = item
        print(name, "bekletilen isler:", " ".join(issues), flush=True)
        if not self.manual_run(agent, name):
            print(name, "acilamadi, isler bekliyor", flush=True)
            return
        for issue in issues:
            if not self.loaded_ok():
                print(name, "yuk yuksek,", issue, "one alinmadi", flush=True)
                break
            status, body = self.post("/issues/%s/scheduled-retry/retry-now" % issue, {})
            print("  ", name, issue, status, body.get("outcome") or body.get("error"), flush=True)
            self.sleep(4)


def main(sql=None, post=None, load=None, sleep=None, tries=None, wait_seconds=None):
    sql = sql or pc.sql
    releaser = Releaser(
        sql, post or pc.post, load, sleep or time.sleep,
        tries if tries is not None else int(os.environ.get("KOTA_AC_DENEME") or 3),
        wait_seconds if wait_seconds is not None else int(os.environ.get("KOTA_AC_SURE") or 420))
    rows = sql(HELD_QUERY)
    if not rows:
        print("bekletilen is yok")
        return 0
    agents = {}
    for row in rows:
        agents.setdefault((row["agent"], row["name"]), []).append(row["identifier"])
    # Agents are independent, so four are released at a time. Each one still checks the load.
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(releaser.release, agents.items()))
    left = sql(HELD_QUERY)
    print(time.strftime("%H.%M.%S"), "kalan bekletilen is:", len(left))
    return 0


if __name__ == "__main__":
    sys.exit(main())
