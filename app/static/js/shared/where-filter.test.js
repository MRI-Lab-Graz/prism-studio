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
