import { isSameProjectPath } from '../../shared/project-state.js';
import { mountChipList } from './chip-list.js';

// Project page: close or reopen the project's rawdata. Closing and reopening are the CLI's
// `rawdata close` / `rawdata reopen`, through /api/rawdata; the gate (what must be declared, what refuses)
// is the backend's, so this page only collects the declarations and shows what the backend answers.

/** One chip = one exclusion, stored as the JSON of the entry; '' (no chip) until a participant is typed. */
export function composeExclusion([participant, session, category, reason]) {
    const who = String(participant || '').trim();
    if (!who) return '';
    const entry = { Participant: who, Category: String(category || ''), Reason: String(reason || '').trim() };
    const sessionLabel = String(session || '').trim();
    if (sessionLabel) entry.Session = sessionLabel;
    return JSON.stringify(entry);
}

export function exclusionChipText(stored) {
    try {
        const entry = JSON.parse(stored);
        const session = entry.Session ? ` (session ${entry.Session})` : '';
        return `${entry.Participant}${session}: ${entry.Category}, ${entry.Reason}`;
    } catch (error) {
        return String(stored);
    }
}

/** The request body of `rawdata close`: the declarations as typed; nothing is decided here. */
export function closePayload({ projectPath, exclusions, noExclusions, deviations, noDeviations, confirm }) {
    const entries = exclusions.map((stored) => JSON.parse(stored));
    return {
        project_path: projectPath,
        exclusions: entries.length ? entries : null,
        no_exclusions: Boolean(noExclusions),
        deviations: String(deviations || '').trim() || null,
        no_deviations: Boolean(noDeviations),
        confirm_warnings: Boolean(confirm),
    };
}

const byId = (id) => document.getElementById(id);

export function initRawdataCard({ fetchWithApiFallback }) {
    const card = byId('rawdataCard');
    if (!card) return;
    let projectPath = '';
    let exclusionList = null;

    const statusBadge = byId('rawdataStatus');
    const openView = byId('rawdataOpenView');
    const closedView = byId('rawdataClosedView');
    const problems = byId('rawdataProblems');
    const confirmButton = byId('rawdataConfirm');
    const feedback = byId('rawdataFeedback');

    const show = (ok, text) => {
        feedback.className = `small mt-2 ${ok ? 'text-success' : 'text-danger'}`;
        feedback.textContent = text;
    };
    const showProblems = (list, needsConfirmation) => {
        problems.replaceChildren(...list.map((text) => Object.assign(document.createElement('li'), { textContent: text })));
        problems.classList.toggle('d-none', list.length === 0);
        confirmButton.classList.toggle('d-none', !needsConfirmation);
    };

    const mountExclusions = (categories) => {
        const participant = Object.assign(document.createElement('input'), {
            type: 'text', className: 'form-control', placeholder: 'sub-012',
        });
        participant.setAttribute('aria-label', 'Participant');
        const session = Object.assign(document.createElement('input'), {
            type: 'text', className: 'form-control', placeholder: 'session (optional)',
        });
        session.setAttribute('aria-label', 'Session');
        const category = document.createElement('select');
        category.className = 'form-select';
        category.setAttribute('aria-label', 'Category');
        categories.forEach((name) => category.append(Object.assign(document.createElement('option'), { value: name, textContent: name })));
        const reason = Object.assign(document.createElement('input'), {
            type: 'text', className: 'form-control', placeholder: 'reason',
        });
        reason.setAttribute('aria-label', 'Reason');
        exclusionList = mountChipList(byId('rawdataExclusions'), {
            fields: [participant, session, category, reason],
            compose: composeExclusion,
            chipText: exclusionChipText,
        });
    };

    const render = (state) => {
        card.classList.remove('d-none');
        const closed = state.closed;
        statusBadge.className = `badge ${closed ? 'bg-secondary' : 'bg-success'} ms-2`;
        statusBadge.textContent = closed ? `closed (version ${state.version})` : 'open';
        openView.classList.toggle('d-none', closed);
        closedView.classList.toggle('d-none', !closed);
        showProblems([], false);
        if (closed) {
            const lines = state.exclusions.map(exclusionChipText);
            byId('rawdataClosedExclusions').replaceChildren(
                ...(lines.length ? lines : ['No participant dropped out or was excluded.']).map((text) =>
                    Object.assign(document.createElement('li'), { textContent: text }))
            );
            byId('rawdataClosedDeviations').textContent = state.deviations || 'No deviations were reported.';
            byId('rawdataClosedAt').textContent = state.closed_at ? `Closed ${state.closed_at}.` : '';
        } else if (!exclusionList) {
            mountExclusions(state.categories);
        }
    };

    // Another project must not inherit what was typed for the previous one.
    const resetForm = () => {
        if (exclusionList) exclusionList.setValues([]);
        byId('rawdataNoExclusions').checked = false;
        byId('rawdataNoDeviations').checked = false;
        byId('rawdataDeviations').value = '';
        byId('rawdataReopenReason').value = '';
        showProblems([], false);
        feedback.textContent = '';
    };

    async function load(path) {
        const next = String(path || '').trim();
        if (!isSameProjectPath(next, projectPath)) resetForm();
        projectPath = next;
        card.classList.add('d-none');
        if (!projectPath) return;
        try {
            const response = await fetchWithApiFallback(`/api/rawdata?project_path=${encodeURIComponent(projectPath)}`);
            const body = await response.json();
            if (response.ok && body.ok) render(body);
        } catch (error) {
            console.error('Error loading the rawdata state:', error);
        }
    }

    async function post(url, payload) {
        const response = await fetchWithApiFallback(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });
        return { response, body: await response.json() };
    }

    async function close(confirm) {
        try {
            const { response, body } = await post('/api/rawdata/close', closePayload({
                projectPath,
                exclusions: exclusionList ? exclusionList.getValues() : [],
                noExclusions: byId('rawdataNoExclusions').checked,
                deviations: byId('rawdataDeviations').value,
                noDeviations: byId('rawdataNoDeviations').checked,
                confirm,
            }));
            if (!response.ok) {
                showProblems(body.problems || [body.error || 'Could not close.'], Boolean(body.needs_confirmation));
                show(false, 'The rawdata was not closed.');
                return;
            }
            await load(projectPath);
            show(true, [body.message, ...body.warnings.map((warning) => `Warning: ${warning}.`)].join(' '));
        } catch (error) {
            show(false, error.message || 'Could not close.');
        }
    }

    byId('rawdataClose').addEventListener('click', () => close(false));
    confirmButton.addEventListener('click', () => close(true));
    byId('rawdataReopen').addEventListener('click', async () => {
        try {
            const { response, body } = await post('/api/rawdata/reopen', {
                project_path: projectPath, reason: byId('rawdataReopenReason').value,
            });
            if (!response.ok) throw new Error(body.error || 'Could not reopen.');
            byId('rawdataReopenReason').value = '';
            await load(projectPath);
            show(true, 'Rawdata reopened.');
        } catch (error) {
            show(false, error.message || 'Could not reopen.');
        }
    });

    window.addEventListener('prism-project-opened', (event) => load(event.detail?.path));
    fetchWithApiFallback('/api/projects/current')
        .then((response) => response.json())
        .then((current) => load(current?.path))
        .catch(() => {});
}
