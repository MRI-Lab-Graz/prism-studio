import { describe, expect, it } from 'vitest';

import { closePayload, composeExclusion, exclusionChipText } from './rawdata-card.js';

describe('composeExclusion', () => {
    it('needs a participant to make a chip', () => {
        expect(composeExclusion(['', '', 'dropout', 'left'])).toBe('');
        expect(composeExclusion(['   ', '1', 'dropout', 'left'])).toBe('');
    });
    it('keeps the session as the exact string typed and leaves it out when empty', () => {
        expect(JSON.parse(composeExclusion(['sub-012', ' 01 ', 'dropout', ' left early ']))).toEqual({
            Participant: 'sub-012', Category: 'dropout', Reason: 'left early', Session: '01',
        });
        expect(JSON.parse(composeExclusion(['sub-012', '', 'withdrew', 'x']))).toEqual({
            Participant: 'sub-012', Category: 'withdrew', Reason: 'x',
        });
    });
    it('does not judge the reason or category: the backend refuses what is wrong', () => {
        expect(JSON.parse(composeExclusion(['sub-1', '', '', '']))).toEqual({
            Participant: 'sub-1', Category: '', Reason: '',
        });
    });
});

describe('exclusionChipText', () => {
    it('shows participant, session, category and reason', () => {
        const entry = composeExclusion(['sub-012', '1', 'dropout', 'left early']);
        expect(exclusionChipText(entry)).toBe('sub-012 (session 1): dropout, left early');
    });
    it('leaves out the session when there is none', () => {
        expect(exclusionChipText(composeExclusion(['sub-012', '', 'other', 'moved']))).toBe('sub-012: other, moved');
    });
    it('shows text that is not an entry as it is', () => {
        expect(exclusionChipText('not json')).toBe('not json');
    });
});

describe('closePayload', () => {
    const base = { projectPath: '/p', exclusions: [], noExclusions: false, deviations: '', noDeviations: false, confirm: false };
    it('sends the declarations as given and nothing is decided here', () => {
        expect(closePayload(base)).toEqual({
            project_path: '/p', exclusions: null, no_exclusions: false,
            deviations: null, no_deviations: false, confirm_warnings: false,
        });
    });
    it('parses the chip entries and trims the deviations', () => {
        const chip = composeExclusion(['sub-012', '1', 'dropout', 'left']);
        const payload = closePayload({ ...base, exclusions: [chip], deviations: '  Scanner upgrade ', confirm: true });
        expect(payload.exclusions).toEqual([{ Participant: 'sub-012', Category: 'dropout', Reason: 'left', Session: '1' }]);
        expect(payload.deviations).toBe('Scanner upgrade');
        expect(payload.confirm_warnings).toBe(true);
    });
    it('carries the explicit nones', () => {
        const payload = closePayload({ ...base, noExclusions: true, noDeviations: true });
        expect(payload.no_exclusions).toBe(true);
        expect(payload.no_deviations).toBe(true);
    });
});
