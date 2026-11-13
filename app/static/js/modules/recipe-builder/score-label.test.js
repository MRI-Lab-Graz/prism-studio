import { describe, expect, it } from 'vitest';

import { buildLabel, labelInputsFromScore, labelProblem } from './score-label.js';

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

describe('buildLabel own properties', () => {
    it('keeps a __proto__ language as an own key', () => {
        const label = buildLabel(JSON.parse('{"en":"Total","__proto__":"x"}'));
        expect(Object.keys(label)).toEqual(['en', '__proto__']);
        expect(Object.getPrototypeOf(label)).toBe(Object.prototype);
    });
});

describe('labelProblem', () => {
    it('names the problem when English is empty but another language has text', () => {
        expect(labelProblem({ en: ' ', de: 'Summe' })).toMatch(/English/);
    });
    it('is null when everything is empty or English is filled', () => {
        expect(labelProblem({ en: '', de: ' ' })).toBeNull();
        expect(labelProblem(undefined)).toBeNull();
        expect(labelProblem({ en: 'Total', de: 'Summe' })).toBeNull();
    });
});
