/**
 * The per-language Label of a score (recipe schema: Scores[].Label, `en` required).
 * Pure helpers; the page only collects the inputs.
 */
'use strict';

/** { lang: text } from the inputs: trimmed, empty languages dropped, null without English. */
export function buildLabel(inputs) {
    const label = {};
    Object.entries(inputs || {}).forEach(([lang, text]) => {
        const value = String(text || '').trim();
        if (value) label[lang] = value;
    });
    return label.en ? label : null;
}

/** The input values of a loaded score: its Label, or {} when it has none. */
export function labelInputsFromScore(score) {
    const label = score && score.Label;
    return label && typeof label === 'object' && !Array.isArray(label) ? { ...label } : {};
}
