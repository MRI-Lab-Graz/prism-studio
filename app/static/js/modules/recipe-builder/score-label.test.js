import { describe, expect, it } from 'vitest';

import { buildLabel, labelInputsFromScore } from './score-label.js';

describe('buildLabel', () => {
    it('trims values and drops empty languages', () => {
        expect(buildLabel({ en: ' Total ', de: 'Summe', fr: '  ' })).toEqual({ en: 'Total', de: 'Summe' });
    });

    it('returns null when English is empty', () => {
        expect(buildLabel({ en: '  ', de: 'Summe' })).toBeNull();
        expect(buildLabel({ de: 'Summe' })).toBeNull();
        expect(buildLabel(undefined)).toBeNull();
    });
});

describe('labelInputsFromScore', () => {
    it('reads the Label of a loaded score, empty when there is none', () => {
        expect(labelInputsFromScore({ Label: { en: 'Total', de: 'Summe' } })).toEqual({ en: 'Total', de: 'Summe' });
        expect(labelInputsFromScore({})).toEqual({});
        expect(labelInputsFromScore({ Label: 'x' })).toEqual({});
    });
});
