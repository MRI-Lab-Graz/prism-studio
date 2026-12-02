import { describe, expect, it } from 'vitest';

import { closePayload, missingFilesSummary } from './rawdata-card.js';

describe('closePayload', () => {
    const base = { projectPath: '/p', noMissingData: false, deviations: '', noDeviations: false, confirm: false };
    it('sends the declarations as given and nothing is decided here', () => {
        expect(closePayload(base)).toEqual({
            project_path: '/p', no_missing_data: false, deviations: null, no_deviations: false, confirm_warnings: false,
        });
    });
    it('trims the deviations and carries the explicit nones and the confirmation', () => {
        const payload = closePayload({ ...base, noMissingData: true, deviations: '  Scanner upgrade ', noDeviations: true, confirm: true });
        expect(payload).toEqual({
            project_path: '/p', no_missing_data: true, deviations: 'Scanner upgrade', no_deviations: true, confirm_warnings: true,
        });
    });
});

describe('missingFilesSummary', () => {
    it('says how many Missing Files entries the project page holds', () => {
        expect(missingFilesSummary(0)).toBe('No entries in Missing Files yet.');
        expect(missingFilesSummary(1)).toBe('1 entry in Missing Files.');
        expect(missingFilesSummary(3)).toBe('3 entries in Missing Files.');
    });
});
