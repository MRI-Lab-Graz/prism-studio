import { describe, expect, it } from 'vitest';

import { copiesSummary } from './participants-copies.js';

describe('copied subjects check', () => {
    it('shows the backend message of every suspected copy and says it is a hint', () => {
        const result = { subjects: 3, pairs: [{ message: 'sub-y copies sub-x: 100% of 16 shared answers agree (participants).' }] };
        expect(copiesSummary(result)).toEqual({
            tone: 'warning',
            heading: '1 suspected copy among 3 subjects',
            lines: ['sub-y copies sub-x: 100% of 16 shared answers agree (participants).'],
        });
    });

    it('says so when nothing was found', () => {
        expect(copiesSummary({ subjects: 12, pairs: [] })).toEqual({
            tone: 'success', heading: 'No suspected copies among 12 subjects', lines: [],
        });
    });

    it('shows the error of the backend', () => {
        expect(copiesSummary({ error: 'No project selected' })).toEqual({
            tone: 'danger', heading: 'No project selected', lines: [],
        });
    });
});
