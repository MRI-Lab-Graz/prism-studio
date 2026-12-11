import { describe, expect, it } from 'vitest';

import { ifStillOpen } from './versions-card.js';

describe('ifStillOpen (a slow answer must not show under another project)', () => {
    it('keeps the answer while the same project is open', async () => {
        expect(await ifStillOpen('/a', () => '/a', async () => 'rows')).toBe('rows');
    });
    it('drops the answer, and an error, once another project was opened', async () => {
        expect(await ifStillOpen('/a', () => '/b', async () => 'rows')).toBe(null);
        expect(await ifStillOpen('/a', () => '/b', async () => { throw new Error('late'); })).toBe(null);
    });
});
