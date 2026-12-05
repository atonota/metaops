import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const sourceHash = '283cc5a737bc5281d5f76cc690cafb3f3d09e261176dafe9aa119de92ec6242c';
const originalCheck = '    if (typeof manifest.images.app !== \'string\' || !manifest.images.app.startsWith(`propr/app:${sourceRevision}@sha256:`)) return undefined;';
const backportCheck = `    if (typeof manifest.images.app !== 'string' || !manifest.images.app.startsWith(\`propr/app:\${sourceRevision}@sha256:\`)) {
        // This exception is limited to one verified local backport.
        const backport = manifest.localBackport;
        const verifiedBackport = {
            schemaVersion: 1,
            baseAppImage: 'propr/app:f9a13635e9d8ffee068e4530ca22f63e965f4087@sha256:293724886c04ca95801b44b62a61e59e781426207d1420ce08adc5a03999c63d',
            patchedImage: 'sha256:d4838988355ea538258767633d2f13483fd8a50fd672d99eec83b36a454a97a4',
            modulePath: '/usr/src/app/dist/src/jobs/mergeConflictHelpers.js',
            baseModuleSha256: '8bf07cee595e3b01a4d21350c823c837f8b17f28a67b65a71d087a87f84b2bdc',
            patchedModuleSha256: '7c1bd6a06fa59b7bf08e4a4770e2b1c3e4b699d77f2e851e0e612d4017d68369',
            baseManifestSha256: 'dc39485896ad40d556556bd170909862c2f5bd7f72eeec19990b61c182ea2e16',
        };
        if (sourceRevision !== 'f9a13635e9d8ffee068e4530ca22f63e965f4087' ||
            manifest.images.app !== verifiedBackport.patchedImage ||
            !backport || typeof backport !== 'object' || Array.isArray(backport)) return undefined;
        const expectedFields = Object.entries(verifiedBackport);
        if (Object.keys(backport).length !== expectedFields.length ||
            !expectedFields.every(([key, value]) => Object.hasOwn(backport, key) && backport[key] === value)) return undefined;
    }`;

try {
  if (process.argv.length !== 3) {
    throw new Error('Usage: node launcher-patch.mjs SOURCE_LAUNCHER > orchestrator-backport.mjs');
  }
  const source = readFileSync(process.argv[2]);
  if (createHash('sha256').update(source).digest('hex') !== sourceHash) {
    throw new Error('Source launcher SHA-256 mismatch');
  }

  const original = Buffer.from(originalCheck);
  const start = source.indexOf(original);
  const end = start + original.length;
  if (start === -1 || source.indexOf(original, end) !== -1) {
    throw new Error('Expected exactly one launcher app image check');
  }
  process.stdout.write(Buffer.concat([source.subarray(0, start), Buffer.from(backportCheck), source.subarray(end)]));
} catch (error) {
  process.stderr.write(error.message + '\n');
  process.exitCode = 1;
}
