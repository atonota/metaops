#!/usr/bin/env node
// Recover agents stuck in the "pausing" lifecycle state.
//
// A quota death cancels an agent run before any OS process starts (the
// provider_limit_wait error). Such a legacy, cancelled, conversation-adapter
// run whose cancellation was never acknowledged makes the server's
// agentExecutionsHaveStopped() check return false forever. When the board then
// pauses that agent, the pausing host step waits for that check, never gets it,
// and the lifecycle worker defers every tick. The agent sits in "pausing" with
// a growing attempts count and burns no work. It survives a server restart,
// because the blocker lives in database rows, not memory.
//
// There is no supported API transition out of "pausing": the state machine
// (agent-lifecycle/domain/policy.js) allows resume only from paused, ready or
// resuming, and complete needs the host step that never finishes. So the only
// working recovery is the one the operator has applied by hand: reset the
// lifecycle row and bump lifecycle_version, so the stale deferring loop fails
// its next optimistic write and stops. This script does exactly that, and only
// for agents whose stuck signature is unambiguous.
//
// The write is narrow: lifecycle_state must be 'pausing', hostComplete must be
// false and attempts must be at or above the threshold. Without --apply the
// script only lists the agents it would recover.
//
// Environment:
//   PAPERCLIP_PG_MODULE   required, path of the node "pg" module.
//   PAPERCLIP_DB_URL      required, Postgres connection string (never logged).
//   PAUSING_EN_AZ_DENEME  minimum attempts before an agent counts as stuck
//                         (default 120). A normal pause finishes in a few
//                         attempts, so this never touches an agent that is
//                         pausing normally.

function requireEnv(name) {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

const STUCK_WHERE =
  "lifecycle_state = 'pausing' " +
  "and coalesce(lifecycle_operation->>'hostComplete', 'false') = 'false' " +
  "and coalesce((lifecycle_operation->>'attempts')::int, 0) >= $1";

async function main() {
  const { Client } = require(requireEnv('PAPERCLIP_PG_MODULE'));
  const connectionString = requireEnv('PAPERCLIP_DB_URL');
  const minAttempts = Number(process.env.PAUSING_EN_AZ_DENEME || 120);
  const apply = process.argv.includes('--apply');
  const client = new Client({ connectionString, statement_timeout: 15000 });
  await client.connect();
  try {
    if (!apply) {
      const list = await client.query(
        "select name, coalesce((lifecycle_operation->>'attempts')::int, 0) as attempts " +
        "from agents where " + STUCK_WHERE,
        [minAttempts]);
      for (const agent of list.rows) {
        console.log(`ASILI ${agent.name} deneme ${agent.attempts}`);
      }
      return;
    }
    // Reset the lifecycle row to a healthy idle/ready agent and bump the
    // version so the stale pausing loop fails its next write. Same effect as
    // the proven manual fix, but scoped to the unambiguous stuck signature.
    const updated = await client.query(
      "update agents set status = 'idle', lifecycle_state = 'ready', " +
      "paused_at = null, pause_reason = null, lifecycle_holds = '[]'::jsonb, " +
      "lifecycle_error = null, lifecycle_version = lifecycle_version + 1, " +
      "lifecycle_operation = jsonb_build_object(" +
      "'id', (lifecycle_operation->>'id'), 'attempts', 0, 'resumeState', 'ready', " +
      "'hostComplete', false, 'responsibleUserId', 'local-board', " +
      "'completedPluginIds', '[]'::jsonb), updated_at = now() " +
      "where " + STUCK_WHERE + " returning name",
      [minAttempts]);
    for (const agent of updated.rows) {
      console.log(`ASILI AJAN ACILDI ${agent.name}`);
    }
  } finally {
    await client.end();
  }
}

main().catch((error) => { console.error('pausing_kurtar: ' + error.message); process.exit(1); });
