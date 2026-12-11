// Project page: the schema and term versions of the project. Every action is the CLI's
// `modality-version set|freeze`, through /api/projects/versions; this file only shows rows and sends the choice.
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
    const load = async () => {
        const response = await fetchWithApiFallback(`/api/projects/versions?project_path=${encodeURIComponent(projectPath)}`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Could not read the versions.');
        render(data.rows);
    };
    const send = async (body, done) => {
        try {
            const response = await fetchWithApiFallback('/api/projects/versions', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ project_path: projectPath, ...body }),
            });
            const data = await response.json();
            if (!response.ok) throw new Error(data.error || 'Could not switch.');
            render(data.rows);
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
            if (!row.pinned) select.add(new Option(`not pinned (uses ${row.newest})`, ''));
            else if (!row.versions.includes(row.selected)) select.add(new Option(`${row.selected} (not available)`, row.selected));
            [...row.versions].reverse().forEach((version) => select.add(new Option(version, version)));
            select.value = row.pinned ? row.selected : '';
            select.addEventListener('change', () => {
                if (select.value) send({ name: row.name, version: select.value }, `${row.name}: now ${select.value}`);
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
