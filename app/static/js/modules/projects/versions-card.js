// Project page: the schema and term versions of the project. Every action is the CLI's
// `modality-version set|freeze`, through /api/projects/versions; this file only shows rows and sends the choice.
// The answer of `request` for the project it was asked for; null once another project is open.
export async function ifStillOpen(path, openPath, request) {
    try {
        const answer = await request();
        return openPath() === path ? answer : null;
    } catch (error) {
        if (openPath() === path) throw error;
        return null;
    }
}

export function initVersionsCard({ fetchWithApiFallback }) {
    const card = document.getElementById('versionsCard');
    if (!card) return;
    const $ = (id) => document.getElementById(id);
    const feedback = $('versionsFeedback');
    let projectPath = '';

    const show = (ok, text) => {
        feedback.className = `small mt-2 ${ok ? 'text-success' : 'text-danger'}`;
        feedback.replaceChildren(...text.split('\n').map((line) => {
            const row = document.createElement('div');
            row.textContent = line;
            return row;
        }));
    };
    const rowsOf = async (url, options, failure) => {
        const response = await fetchWithApiFallback(url, options);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || failure);
        return data.rows;
    };
    const load = async () => {
        const path = projectPath;
        const rows = await ifStillOpen(path, () => projectPath, () =>
            rowsOf(`/api/projects/versions?project_path=${encodeURIComponent(path)}`, undefined, 'Could not read the versions.'));
        if (rows) render(rows);
    };
    const send = async (body, done) => {
        const path = projectPath;
        // one change at a time: each one rewrites project.json
        card.querySelectorAll('select, button').forEach((control) => { control.disabled = true; });
        try {
            const rows = await ifStillOpen(path, () => projectPath, () => rowsOf('/api/projects/versions', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ project_path: path, ...body }),
            }, 'Could not switch.'));
            if (!rows) return;
            render(rows);
            show(true, done);
        } catch (error) {
            await load().catch(() => {}); // the pull-down goes back to what the project really uses
            show(false, error.message);
        }
    };
    const render = (rows) => {
        $('versionsNewer').classList.toggle('d-none', !rows.some((row) => row.newer));
        $('versionsRows').replaceChildren(...rows.map((row) => {
            const id = `version-${row.name}`;
            const line = document.createElement('div');
            line.className = 'row g-2 align-items-center mb-2';
            const label = document.createElement('div');
            label.className = 'col-sm-3';
            label.innerHTML = window.StudioTheme.fieldLabelHtml({ text: row.name, forId: id }); // escapes its input
            const select = document.createElement('select');
            select.className = 'form-select form-select-sm';
            select.id = id;
            if (!row.pinned || row.name === 'terms') select.add(new Option(`not pinned (uses ${row.newest})`, ''));
            else if (!row.versions.includes(row.selected)) select.add(new Option(`${row.selected} (not available)`, row.selected));
            [...row.versions].reverse().forEach((version) => select.add(new Option(version, version)));
            select.value = row.pinned ? row.selected : '';
            select.addEventListener('change', () => {
                // unpinned terms follow the specification: the command's word for that is "latest"
                const version = select.value || (row.name === 'terms' && row.pinned ? 'latest' : '');
                if (version) send({ name: row.name, version }, `${row.name}: now ${version}`);
            });
            const picker = document.createElement('div');
            picker.className = 'col-sm-4';
            picker.append(select);
            const state = document.createElement('div');
            state.className = 'col-sm-5 small';
            if (row.newer) {
                const note = document.createElement('span');
                note.className = 'badge bg-warning text-dark fw-normal me-2';
                note.textContent = `${row.newest} is available`;
                const keep = document.createElement('button');
                keep.type = 'button';
                keep.className = 'btn btn-outline-secondary btn-sm py-0';
                keep.textContent = `Keep ${row.selected}`;
                keep.addEventListener('click', () => send({ name: row.name, action: 'keep' }, `${row.name}: kept ${row.selected}`));
                state.append(note, keep);
            }
            line.append(label, picker, state);
            return line;
        }));
    };

    async function showFor(path) {
        projectPath = String(path || '').trim();
        card.classList.add('d-none');
        feedback.textContent = '';
        $('versionsRows').replaceChildren(); // never the previous project's rows
        if (!projectPath) return;
        try {
            await load();
        } catch (error) {
            show(false, error.message);
        }
        card.classList.remove('d-none');
    }

    window.addEventListener('prism-project-opened', (event) => showFor(event.detail?.path));
    fetchWithApiFallback('/api/projects/current')
        .then((response) => response.json())
        .then((current) => showFor(current?.path))
        .catch(() => {});
}
