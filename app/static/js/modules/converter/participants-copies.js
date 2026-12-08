/** "Check for copied subjects": runs the backend check (same function as `participants copies`) and shows its messages. */
import { fetchWithApiFallback } from '../../shared/api.js';

export function copiesSummary(result) {
    if (result.error) return { tone: 'danger', heading: result.error, lines: [] };
    const n = result.pairs.length;
    const subjects = `${result.subjects} subject${result.subjects === 1 ? '' : 's'}`;
    return n
        ? { tone: 'warning', heading: `${n} suspected cop${n === 1 ? 'y' : 'ies'} among ${subjects}`, lines: result.pairs.map((p) => p.message) }
        : { tone: 'success', heading: `No suspected copies among ${subjects}`, lines: [] };
}

export function initParticipantsCopiesCheck() {
    const button = document.getElementById('participantsCopiesBtn');
    const box = document.getElementById('participantsCopiesResult');
    if (!button || !box) return;
    button.addEventListener('click', async () => {
        button.disabled = true;
        let result;
        try {
            result = await (await fetchWithApiFallback('/api/participants-copies', { method: 'POST' })).json();
        } catch (error) {
            result = { error: String(error.message || error) };
        } finally {
            button.disabled = false;
        }
        const { tone, heading, lines } = copiesSummary(result);
        box.className = `alert alert-${tone} mt-3 mb-0`;
        box.replaceChildren(Object.assign(document.createElement('strong'), { textContent: heading }));
        if (lines.length) {
            const list = document.createElement('ul');
            list.className = 'small mb-0 mt-2';
            lines.forEach((text) => list.append(Object.assign(document.createElement('li'), { textContent: text })));
            box.append(list);
        }
    });
}
