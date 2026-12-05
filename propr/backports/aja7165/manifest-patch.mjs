import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const sourceHash = 'dc39485896ad40d556556bd170909862c2f5bd7f72eeec19990b61c182ea2e16';
const localBackport = {
  schemaVersion: 1,
  baseAppImage: 'propr/app:f9a13635e9d8ffee068e4530ca22f63e965f4087@sha256:293724886c04ca95801b44b62a61e59e781426207d1420ce08adc5a03999c63d',
  patchedImage: 'sha256:d4838988355ea538258767633d2f13483fd8a50fd672d99eec83b36a454a97a4',
  modulePath: '/usr/src/app/dist/src/jobs/mergeConflictHelpers.js',
  baseModuleSha256: '8bf07cee595e3b01a4d21350c823c837f8b17f28a67b65a71d087a87f84b2bdc',
  patchedModuleSha256: '7c1bd6a06fa59b7bf08e4a4770e2b1c3e4b699d77f2e851e0e612d4017d68369',
  baseManifestSha256: sourceHash,
};

try {
  if (process.argv.length !== 3) {
    throw new Error('Usage: node manifest-patch.mjs SOURCE_MANIFEST > NEW_FILE');
  }
  const source = readFileSync(process.argv[2]);
  const actualHash = createHash('sha256').update(source).digest('hex');
  if (actualHash !== sourceHash) {
    throw new Error('Source manifest SHA-256 mismatch');
  }

  const manifest = JSON.parse(source);
  manifest.images.app = localBackport.patchedImage;
  manifest.localBackport = localBackport;
  process.stdout.write(JSON.stringify(manifest, null, 2) + '\n');
} catch (error) {
  process.stderr.write(error.message + '\n');
  process.exitCode = 1;
}
