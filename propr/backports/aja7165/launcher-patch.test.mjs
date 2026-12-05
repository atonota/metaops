import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';
import * as original from './packaged-orchestrator.mjs';

const testOriginal = process.env.TEST_PACKAGED_LAUNCHER === '1';
const launcher = await import(testOriginal
  ? './packaged-orchestrator.mjs'
  : './orchestrator-backport.mjs');
const here = fileURLToPath(new URL('.', import.meta.url));
const sourcePath = join(here, 'manifest-source.json');
const source = JSON.parse(readFileSync(sourcePath, 'utf8'));
const revision = 'f9a13635e9d8ffee068e4530ca22f63e965f4087';
const image = 'sha256:d4838988355ea538258767633d2f13483fd8a50fd672d99eec83b36a454a97a4';
const localBackport = {
  schemaVersion: 1,
  baseAppImage: source.images.app,
  patchedImage: image,
  modulePath: '/usr/src/app/dist/src/jobs/mergeConflictHelpers.js',
  baseModuleSha256: '8bf07cee595e3b01a4d21350c823c837f8b17f28a67b65a71d087a87f84b2bdc',
  patchedModuleSha256: '7c1bd6a06fa59b7bf08e4a4770e2b1c3e4b699d77f2e851e0e612d4017d68369',
  baseManifestSha256: 'dc39485896ad40d556556bd170909862c2f5bd7f72eeec19990b61c182ea2e16',
};
const backport = { ...source, images: { ...source.images, app: image }, localBackport };

function runPatch(script, input) {
  const result = spawnSync(process.execPath, [join(here, script), input], { timeout: 5000 });
  assert.ifError(result.error);
  return result;
}

test('local backport preserves the managed agent and legacy override in four app services', () => {
  const dir = mkdtempSync(join(here, '.launcher-test-'));
  try {
    const manifestPath = join(dir, 'manifest.json');
    const options = {
      envFileLocal: join(dir, 'unused.env'),
      envFileValues: { NODE_ENV: 'production', AGENT_DOCKER_IMAGE: 'propr/agent:latest' },
    };
    if (testOriginal) {
      // Isolate the old launcher failure from the old manifest writer.
      writeFileSync(manifestPath, JSON.stringify(backport));
    } else {
      const manifest = runPatch('manifest-patch.mjs', sourcePath);
      assert.equal(manifest.status, 0, manifest.stderr.toString());
      assert.deepEqual(JSON.parse(manifest.stdout), backport);
      writeFileSync(manifestPath, manifest.stdout);
    }
    const before = original.resolveConfig({}, { ...options, manifestPath: sourcePath });
    const after = launcher.resolveConfig({}, { ...options, manifestPath });
    const agent = source.images.agent;
    assert.deepEqual(before.managedAgent, { image: agent, sourceRevision: revision });
    assert.equal(before.agentDockerImageOverride, agent);
    assert.deepEqual(after.managedAgent, before.managedAgent, 'managed agent pin must survive the bare app image ID');
    assert.equal(after.agentDockerImageOverride, before.agentDockerImageOverride);
    const keys = /^(PROPR_MANAGED_AGENT_IMAGE|PROPR_MANAGED_AGENT_REVISION|AGENT_DOCKER_IMAGE)=/;
    const bindings = ({ args }) => args.filter((arg, index) => args[index - 1] === '-e' && keys.test(arg));
    for (const service of ['worker', 'daemon', 'api', 'indexing-worker']) {
      const oldSpec = original.buildServiceSpec(before, service);
      const newSpec = launcher.buildServiceSpec(after, service);
      assert.equal(newSpec.image, image, service);
      assert.deepEqual(bindings(oldSpec), [
        'PROPR_MANAGED_AGENT_IMAGE=' + agent,
        'PROPR_MANAGED_AGENT_REVISION=' + revision,
        'AGENT_DOCKER_IMAGE=' + agent,
      ], service);
      assert.deepEqual(bindings(newSpec), bindings(oldSpec), service);
    }
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test('launcher generator refuses changed input and preserves all bytes outside the function body', () => {
  const input = join(here, 'packaged-orchestrator.mjs');
  const before = readFileSync(input);
  const result = runPatch('launcher-patch.mjs', input);
  assert.equal(result.status, 0, result.stderr.toString());
  assert.deepEqual(result.stdout, readFileSync(join(here, 'orchestrator-backport.mjs')));

  const declaration = Buffer.from('export function managedAgentPinFrom(manifest) {\n');
  const closing = Buffer.from('\n}\n');
  const oldStart = before.indexOf(declaration);
  const newStart = result.stdout.indexOf(declaration);
  assert.ok(oldStart >= 0);
  assert.equal(newStart, oldStart);
  const bodyStart = oldStart + declaration.length;
  const oldEnd = before.indexOf(closing, bodyStart);
  const newEnd = result.stdout.indexOf(closing, bodyStart);
  assert.ok(oldEnd > bodyStart && newEnd > bodyStart);
  assert.deepEqual(result.stdout.subarray(0, bodyStart), before.subarray(0, bodyStart));
  assert.deepEqual(result.stdout.subarray(newEnd), before.subarray(oldEnd));

  const dir = mkdtempSync(join(here, '.launcher-test-'));
  try {
    const changed = join(dir, 'changed.mjs');
    writeFileSync(changed, Buffer.concat([before, Buffer.from('\n')]));
    const rejected = runPatch('launcher-patch.mjs', changed);
    assert.equal(rejected.status, 1);
    assert.equal(rejected.stdout.length, 0);
    assert.match(rejected.stderr.toString(), /Source launcher SHA-256 mismatch/);
  } finally {
    rmSync(dir, { recursive: true });
  }
});

test('local backport rejects malformed records, wrong values and missing keys', () => {
  assert.ok(launcher.managedAgentPinFrom(backport), 'positive control');
  for (const [key, value] of Object.entries(localBackport)) {
    const incorrect = { ...localBackport, [key]: typeof value === 'number' ? 2 : value + 'x' };
    assert.equal(launcher.managedAgentPinFrom({ ...backport, localBackport: incorrect }), undefined, key);
    const missing = { ...localBackport };
    delete missing[key];
    assert.equal(launcher.managedAgentPinFrom({ ...backport, localBackport: missing }), undefined, 'missing ' + key);
  }
  for (const record of [undefined, null, [], 'backport', { ...localBackport, extra: true }]) {
    assert.equal(launcher.managedAgentPinFrom({ ...backport, localBackport: record }), undefined);
  }
  assert.equal(launcher.managedAgentPinFrom({ ...backport, images: { ...backport.images, app: image + 'x' } }), undefined);
});

test('local backport still requires the original release checks and exact revision', () => {
  const runtime = backport.desktopRuntime;
  const otherRevision = 'a'.repeat(40);
  const otherAgent = source.images.agent.replace(revision, otherRevision);
  for (const candidate of [
    { ...backport, desktopRuntime: { ...runtime, distribution: 'preview' } },
    { ...backport, desktopRuntime: { ...runtime, sourceRevision: otherRevision } },
    { ...backport, git_sha: otherRevision },
    { ...backport, images: { ...backport.images, agent: otherAgent } },
    {
      ...backport,
      git_sha: otherRevision,
      images: { ...backport.images, agent: otherAgent },
      desktopRuntime: { ...runtime, sourceRevision: otherRevision, managedAgent: { image: otherAgent } },
    },
  ]) {
    assert.equal(launcher.managedAgentPinFrom(candidate), undefined);
  }
  assert.deepEqual(launcher.managedAgentPinFrom({ ...source, localBackport: { schemaVersion: 99 } }),
    original.managedAgentPinFrom(source));
});
