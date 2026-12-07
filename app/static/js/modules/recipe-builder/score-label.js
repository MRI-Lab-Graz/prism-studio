/**
 * The per-language Label of a score (recipe schema: Scores[].Label, `en` required).
 * Pure helpers; the page only collects the inputs.
 */
'use strict';

function trimmed(inputs) {
    return Object.fromEntries(
        Object.entries(inputs || {})
            .map(([lang, text]) => [lang, String(text || '').trim()])
            .filter(([, value]) => value)
    );
}

/** { lang: text } from the inputs: trimmed, empty languages dropped, null without English. */
export function buildLabel(inputs) {
    const label = trimmed(inputs);
    return label.en ? label : null;
}

/** Message when text would be lost (other languages filled, English empty), else null. */
export function labelProblem(inputs) {
    const label = trimmed(inputs);
    return !label.en && Object.keys(label).length
        ? 'the English label is required; clear every language to remove the label, or fill in English'
        : null;
}

/** The input values of a loaded score: its Label, or {} when it has none. */
export function labelInputsFromScore(score) {
    const label = score && score.Label;
    return label && typeof label === 'object' && !Array.isArray(label) ? { ...label } : {};
}
