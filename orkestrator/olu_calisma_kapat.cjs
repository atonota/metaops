#!/usr/bin/env node
// Cancel Paperclip run records whose process is gone.
//
// After a server crash a run can stay "running" although its process died.
// Paperclip then starts no new run for that agent. This script finds such
// records and cancels them through the API. Without --apply it only lists them.
//
// The database is only read (a READ ONLY transaction). Records are cancelled
// through the Paperclip API.
//
// Environment:
//   PAPERCLIP_PG_MODULE   required, path of the node "pg" module.
//   PAPERCLIP_DB_URL      required, Postgres connection string (never logged).
//   PAPERCLIP_API         API base (default http://127.0.0.1:3100/api).
//   OLU_CALISMA_MIN_SANIYE  minimum record age in seconds (default 180).
//   OLU_CALISMA_ONCESI    epoch seconds; only runs started before it are considered.

function requireEnv(name) {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set`);
  return value;
}

function processIsAlive(pid) {
  try {
    process.kill(pid, 0);
    return true;
  } catch (error) {
    // EPERM means the process exists but belongs to someone else.
    return error.code === 'EPERM';
  }
}

async function main() {
  const { Client } = require(requireEnv('PAPERCLIP_PG_MODULE'));
  const connectionString = requireEnv('PAPERCLIP_DB_URL');
  const api = process.env.PAPERCLIP_API || 'http://127.0.0.1:3100/api';
  const minAge = Number(process.env.OLU_CALISMA_MIN_SANIYE || 180);
  const apply = process.argv.includes('--apply');
  const before = process.env.OLU_CALISMA_ONCESI ? Number(process.env.OLU_CALISMA_ONCESI) : Infinity;
  const client = new Client({ connectionString, statement_timeout: 15000 });
  await client.connect();
  await client.query('BEGIN READ ONLY');
  const result = await client.query(
    "select r.id, a.name, r.process_pid as pid, " +
    "extract(epoch from now() - coalesce(r.process_started_at, r.started_at))::int as age, " +
    "extract(epoch from coalesce(r.process_started_at, r.started_at))::bigint as started " +
    "from heartbeat_runs r join agents a on a.id = r.agent_id where r.status = 'running'");
  await client.query('ROLLBACK');
  await client.end();
  for (const run of result.rows) {
    if (!run.pid || run.age < minAge || processIsAlive(run.pid)) continue;
    // A run the current server started may still be finishing; leave it alone.
    if (run.started != null && Number(run.started) >= before) continue;
    if (!apply) {
      console.log(`OLU ${run.name} pid ${run.pid}`);
      continue;
    }
    const response = await fetch(`${api}/heartbeat-runs/${run.id}/cancel`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}',
    });
    if (response.ok) {
      console.log(`OLU KAYIT KAPANDI ${run.name} (${response.status}) kayit ${run.id}`);
    } else {
      console.error(`OLU KAYIT KAPANMADI ${run.name} (${response.status}) kayit ${run.id}`);
      process.exitCode = 1;
    }
  }
}

main().catch((error) => { console.error('olu_calisma_kapat: ' + error.message); process.exit(1); });
