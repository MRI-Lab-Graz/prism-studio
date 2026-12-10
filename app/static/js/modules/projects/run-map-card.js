// Project page: the run map (source run label -> written run name) and the "move mapping files" notice.
// Every action is the CLI's `run-map set|unset` / `mapping migrate`, through /api/run-map and /api/mapping/*;
// this file only collects input, calls the route and shows what it answers.
export function initRunMapCard({ fetchWithApiFallback }) {
    const card = document.getElementById('runMapCard');
    if (!card) return;
    const $ = (id) => document.getElementById(id);
    const rows = $('runMapRows');
    const feedback = $('runMapFeedback');
    let projectPath = '';

    const show = (ok, text) => {
        feedback.className = `small px-3 ${ok ? 'text-success' : 'text-danger'}`;
        feedback.textContent = text;
    };
    const call = async (url, method, body) => {
        const response = await fetchWithApiFallback(url, {
            method,
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ project_path: projectPath, ...body }),
        });
        const data = await response.json();
        if (!response.ok) throw new Error(data.error || 'Could not save.');
        return data;
    };
    const render = (map) => {
        rows.replaceChildren(
            ...Object.entries(map).flatMap(([section, entries]) =>
                Object.entries(entries).map(([label, name]) => {
                    const session = section === '*' ? '' : section.replace(/^ses-/, '');
                    const group = document.createElement('div');
                    group.className = 'input-group input-group-sm mb-1';
                    const text = document.createElement('span');
                    text.className = 'input-group-text';
                    text.textContent = `${label} → run-${name}${session ? ` (session ${session} only)` : ''}`;
                    const remove = document.createElement('button');
                    remove.type = 'button';
                    remove.className = 'btn btn-outline-danger';
                    remove.textContent = 'Remove';
                    remove.setAttribute('aria-label', `Remove ${label}${session ? ` in session ${session}` : ''}`);
                    remove.addEventListener('click', async () => {
                        try {
                            render((await call('/api/run-map', 'DELETE', { labels: [label], session })).map);
                            show(true, 'Removed.');
                        } catch (error) {
                            show(false, error.message);
                        }
                    });
                    group.append(text, remove);
                    return group;
                })
            )
        );
    };
    const legacy = (files) => {
        $('mappingLegacyNotice').classList.toggle('d-none', files.length === 0);
        $('mappingLegacyFiles').textContent = files.join(', ');
    };

    async function showFor(path) {
        projectPath = String(path || '').trim();
        card.classList.add('d-none');
        feedback.textContent = '';
        render({}); // never the previous project's entries
        if (!projectPath) return;
        try {
            const status = await (await fetchWithApiFallback(`/api/mapping/status?project_path=${encodeURIComponent(projectPath)}`)).json();
            legacy(status.legacy || []);
            const body = await (await fetchWithApiFallback(`/api/run-map?project_path=${encodeURIComponent(projectPath)}`)).json();
            if (body.ok) render(body.map);
            else show(false, body.error || 'Could not load the run map.');
            card.classList.remove('d-none'); // the card is always there in a project: runs are defined here first
        } catch (error) {
            console.error('Error loading the run map:', error);
        }
    }

    $('runMapAdd').addEventListener('click', async () => {
        try {
            const body = { entries: { [$('runMapLabel').value]: $('runMapTarget').value }, session: $('runMapSession').value.trim() };
            render((await call('/api/run-map', 'POST', body)).map);
            $('runMapLabel').value = $('runMapTarget').value = '';
            show(true, 'Saved. New imports use these names; files already written are not renamed.');
        } catch (error) {
            show(false, error.message);
        }
    });
    $('mappingMigrate').addEventListener('click', async () => {
        try {
            const { moved } = await call('/api/mapping/migrate', 'POST', {});
            legacy([]);
            window.dispatchEvent(new CustomEvent('prism-mappings-moved', { detail: { path: projectPath } }));
            show(true, moved.join('; ') || 'Nothing to move.');
        } catch (error) {
            show(false, error.message);
        }
    });

    window.addEventListener('prism-project-opened', (event) => showFor(event.detail?.path));
    fetchWithApiFallback('/api/projects/current')
        .then((response) => response.json())
        .then((current) => showFor(current?.path))
        .catch(() => {});
}
