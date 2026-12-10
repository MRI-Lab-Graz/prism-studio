import { describe, it, expect } from 'vitest';
import { whereTerms, whereChipText } from './where-filter.js';

describe('whereTerms', () => {
    it('is empty when nothing is picked', () => {
        expect(whereTerms([])).toEqual([]);
    });
    it('puts the values of one column in one term (alternatives)', () => {
        expect(whereTerms(['cohort=2026', 'cohort=2027'])).toEqual(['cohort=2026,2027']);
    });
    it('keeps one term per column (all must hold)', () => {
        expect(whereTerms(['cohort=2026', 'site=graz', 'cohort=2027'])).toEqual(['cohort=2026,2027', 'site=graz']);
    });
});

describe('whereChipText', () => {
    it('shows column and value', () => {
        expect(whereChipText('cohort=2026')).toBe('cohort: 2026');
    });
});

describe('comparisons', () => {
    it('are sent one term each, beside the picked values', () => {
        expect(whereTerms(['age>=18', 'group=1', 'age<=30', 'group=2'])).toEqual(['age>=18', 'group=1,2', 'age<=30']);
    });
    it('show the operator on the chip', () => {
        expect(whereChipText('age<20')).toBe('age < 20');
        expect(whereChipText('age>=18')).toBe('age \u2265 18');
    });
    it('show the level name of a coded value', () => {
        expect(whereChipText('group=2', { group: { labels: { 2: 'ballet' } } })).toBe('group: ballet');
    });
});
