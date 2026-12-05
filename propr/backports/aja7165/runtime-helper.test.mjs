import assert from 'node:assert/strict';
import { after, test } from 'node:test';
import { pathToFileURL } from 'node:url';
import { closeConnection } from '@propr/core';

after(async () => { await closeConnection(); });
if (!process.env.HELPER_PATH) throw new Error('HELPER_PATH is required');
const { buildMergeConflictCommitMessage } = await import(pathToFileURL(process.env.HELPER_PATH));
const options = {
    baseBranch: 'private-base-7165',
    headBranch: 'private-head-7165',
    model: 'claude-opus-5-5',
    pullRequestNumber: 7165,
};
const conflictBody = 'Automatically resolved merge conflicts after merging target branch into PR branch.';

function check(overrides, expected) {
    const message = buildMergeConflictCommitMessage({ ...options, ...overrides });
    assert.equal(message, [...expected, '', 'PR: #7165'].join('\n'));
    for (const value of [options.baseBranch, options.headBranch, options.model]) {
        assert.ok(!message.includes(value));
    }
    assert.doesNotMatch(message, /^(?:model|co-authored-by):/im);
}

test('clean merge preserves the complete message', () => {
    check({ wasCleanMerge: true }, [
        'merge: merge target branch into PR branch', '',
        'Automatically merged target branch into PR branch (clean merge, no conflicts).',
    ]);
});

test('resolved merge preserves file names and order', () => {
    check({ wasCleanMerge: false, conflictedFiles: ['b.ts', 'src/a file.ts'] }, [
        'merge: resolve merge conflicts', '', conflictBody,
        'Resolved conflicts in:', '- b.ts', '- src/a file.ts',
    ]);
});

test('empty file list omits the list heading', () => {
    check({ wasCleanMerge: false, conflictedFiles: [] }, [
        'merge: resolve merge conflicts', '', conflictBody,
    ]);
});
