import { createHash } from 'node:crypto';
import { readFile, writeFile } from 'node:fs/promises';

const input = new URL('./runtime-mergeConflictHelpers.js', import.meta.url);
const output = new URL('./backport-mergeConflictHelpers.js', import.meta.url);
const bytes = await readFile(input);
const expected = '8bf07cee595e3b01a4d21350c823c837f8b17f28a67b65a71d087a87f84b2bdc';
if (createHash('sha256').update(bytes).digest('hex') !== expected) {
    throw new Error('RED: runtime module SHA-256 mismatch');
}

const signature = 'export function buildMergeConflictCommitMessage(options) {\n';
const start = bytes.indexOf(signature) + Buffer.byteLength(signature);
const end = bytes.indexOf('\n}', start);
const body = [
    "    const { pullRequestNumber, conflictedFiles, wasCleanMerge } = options;",
    "    if (wasCleanMerge) {",
    "        return `merge: merge target branch into PR branch",
    "",
    "Automatically merged target branch into PR branch (clean merge, no conflicts).",
    "",
    "PR: #${pullRequestNumber}`;",
    "    }",
    "    const fileList = conflictedFiles && conflictedFiles.length > 0",
    "        ? `\\nResolved conflicts in:\\n${conflictedFiles.map(f => `- ${f}`).join('\\n')}`",
    "        : '';",
    "    return `merge: resolve merge conflicts",
    "",
    "Automatically resolved merge conflicts after merging target branch into PR branch.${fileList}",
    "",
    "PR: #${pullRequestNumber}`;",
].join('\n');

await writeFile(output, Buffer.concat([
    bytes.subarray(0, start),
    Buffer.from(body),
    bytes.subarray(end),
]));
