import { describe, expect, it, vi } from 'vitest';

import { finishImport, importNotesHtml, loadNewTemplate, offerShare, readImportJson, refreshSchemaVersions, refreshTemplateList, saveNotesHtml, templateStatusPrefix, validateCurrent } from './source-workflow.js';

const REQUIRED = [{ path: 'Study', message: "'TaskName' is a required property" }];
const REAL_ERROR = [...REQUIRED, { path: 'Study.Authors', message: "1 is not of type 'string'" }];

async function alertFor(errors, options) {
    const alerts = [];
    const el = { disabled: false, classList: { toggle() {}, add() {} } };
    const context = {
        modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
        getCurrentProjectPath: () => '/p', projectContextRequestToken: 1,
        getExportWordButton: () => null, currentTemplate: {}, hasExplicitTemplate: true,
        apiPost: async () => ({ ok: false, errors }),
        isProjectContextCurrent: () => true,
        btnDownload: el, btnSave: el, alertAreaEl: { querySelectorAll: () => [] },
        deriveFocusPath: (p) => p, escapeHtml: (s) => s, renderMissingSummary() {},
        showAlert: (type, html) => alerts.push({ type, html }),
    };
    await validateCurrent(context, options);
    return alerts[0];
}

describe('validateCurrent right after loading a template', () => {
    it('shows missing required fields as a hint, not an error', async () => {
        const alert = await alertFor(REQUIRED, { initial: true });
        expect(alert.type).toBe('warning');
        expect(alert.html).not.toContain('Validation failed');
        expect(alert.html).toContain('TaskName');
    });

    it('still fails loudly on an explicit Validate', async () => {
        expect((await alertFor(REQUIRED)).type).toBe('danger');
    });

    it('stays red when there is a real error too', async () => {
        expect((await alertFor(REAL_ERROR, { initial: true })).type).toBe('danger');
    });
});

const LIMESURVEY_IMPORT_ERRORS = [
    { path: 'Study', message: "'Citation' is a required property" },
    { path: 'Study', message: "'Category' is a required property" },
    { path: 'Technical', message: "'SoftwareVersion' is a required property" },
    { path: 'Technical/SoftwareVersion', message: "SoftwareVersion is required when SoftwarePlatform is 'LimeSurvey'" },
];

describe('validateCurrent right after an import', () => {
    it('says the fields were not found in the file, instead of reporting a failure', async () => {
        const alert = await alertFor(LIMESURVEY_IMPORT_ERRORS, { initial: true, imported: true });
        expect(alert.type).toBe('warning');
        expect(alert.html).toContain('Not found in your file');
        expect(alert.html).not.toContain('Validation failed');
        expect(alert.html).toContain('Citation');
        expect(alert.html).toContain('SoftwareVersion is required when');
    });

    it('treats "is required when ..." as a missing field, not an error, after a load too', async () => {
        const alert = await alertFor(LIMESURVEY_IMPORT_ERRORS, { initial: true });
        expect(alert.type).toBe('warning');
    });

    it('stays red when the import also has a real error', async () => {
        const alert = await alertFor([...LIMESURVEY_IMPORT_ERRORS, ...REAL_ERROR.slice(1)], { initial: true, imported: true });
        expect(alert.type).toBe('danger');
        expect(alert.html).toContain('Validation failed');
    });

    it('still fails loudly when the user clicks Validate', async () => {
        expect((await alertFor(LIMESURVEY_IMPORT_ERRORS)).type).toBe('danger');
    });
});

describe('finishImport', () => {
    it('validates as an import, so missing details are a hint and not a failure', async () => {
        const alerts = [];
        const el = { disabled: false, classList: { toggle() {}, add() {} } };
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '/p', projectContextRequestToken: 1,
            getExportWordButton: () => null, currentTemplate: {}, hasExplicitTemplate: true,
            apiPost: async () => ({ ok: false, errors: LIMESURVEY_IMPORT_ERRORS }),
            isProjectContextCurrent: () => true,
            btnDownload: el, btnSave: el, alertAreaEl: { querySelectorAll: () => [] },
            deriveFocusPath: (p) => p, escapeHtml: (s) => s, renderMissingSummary() {},
            showAlert: (type, html) => alerts.push({ type, html }),
        };
        await finishImport(context, 'Imported x');
        expect(alerts.at(-1).type).toBe('warning');
        expect(alerts.at(-1).html).toContain('Not found in your file');
    });
});

describe('save notes', () => {
    const escapeHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

    it('name what is still missing and what the save removed, escaped', () => {
        const html = saveNotesHtml({
            missing: [{ path: 'Technical/Respondent', message: 'Technical/Respondent is missing', severity: 'error' }],
            removed: ['Q1: mandatory <b>moved</b>'],
        }, escapeHtml);
        expect(html).toContain('Still to fill in');
        expect(html).toContain('Technical/Respondent is missing');
        expect(html).toContain('Export settings taken out of the template');
        expect(html).toContain('&lt;b&gt;moved&lt;/b&gt;');
    });

    it('is empty when nothing is missing or removed', () => {
        expect(saveNotesHtml({ missing: [], removed: [] }, escapeHtml)).toBe('');
        expect(saveNotesHtml({}, escapeHtml)).toBe('');
    });
});

describe('long note lists', () => {
    const lines = Array.from({ length: 12 }, (_, i) => `note ${i + 1}`);

    it('show the first five and fold the rest', () => {
        const html = importNotesHtml(lines, (s) => s);
        const [shown, folded] = html.split('<details');
        expect(shown).toContain('note 5</li>');
        expect(shown).not.toContain('note 6</li>');
        expect(folded).toContain('Show 7 more');
        expect(folded).toContain('note 12</li>');
        expect(html).toContain('Check after import:</strong> (12)');
    });

    it('keep the import notes when there are language warnings too', async () => {
        const alerts = [];
        const el = { disabled: false, classList: { add() {}, remove() {} } };
        await validateCurrent({
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '', projectContextRequestToken: 0, isProjectContextCurrent: () => true,
            getExportWordButton: () => null, currentTemplate: { Technical: { Language: 'en' } },
            hasExplicitTemplate: true, btnDownload: el, btnSave: el, escapeHtml: (s) => s,
            apiPost: async () => ({ ok: true, language_warnings: [{ message: 'lang note' }] }),
            showAlert: (type, html) => alerts.push(html),
        }, { notes: ['import note'] });
        expect(alerts.at(-1)).toContain('import note');
        expect(alerts.at(-1)).toContain('lang note');
    });

    it('do not fold a short list', () => {
        expect(importNotesHtml(lines.slice(0, 5), (s) => s)).not.toContain('<details');
    });
});

describe('import notes', () => {
    const escapeHtml = (s) => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

    it('list what the import could not represent, escaped', () => {
        const html = importNotesHtml(['Wellbeing / boxes: <b>type M</b> is lossy'], escapeHtml);
        expect(html).toContain('Check after import');
        expect(html).toContain('Wellbeing / boxes: &lt;b&gt;type M&lt;/b&gt; is lossy');
        expect(html).not.toContain('<b>type M');
        expect(importNotesHtml([], escapeHtml)).toBe('');
        expect(importNotesHtml(undefined, escapeHtml)).toBe('');
    });

    async function finishWith(ok, notes) {
        const alerts = [];
        const el = { disabled: false, classList: { toggle() {}, add() {} } };
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '/p', projectContextRequestToken: 1, projectLibraryRoot: '/p/library',
            getExportWordButton: () => null, currentTemplate: {}, hasExplicitTemplate: true,
            apiPost: async () => (ok ? { ok: true } : { ok: false, errors: LIMESURVEY_IMPORT_ERRORS }),
            isProjectContextCurrent: () => true,
            btnDownload: el, btnSave: el, alertAreaEl: { querySelectorAll: () => [] },
            deriveFocusPath: (p) => p, escapeHtml, renderMissingSummary() {},
            addTrailingDisplaySeparator: (p) => p, joinDisplayPath: (a, b) => `${a}/${b}`,
            showAlert: (type, html) => alerts.push({ type, html }),
        };
        await finishImport(context, 'Imported x', notes);
        return alerts;
    }

    it('stay visible after a valid import is validated', async () => {
        const alerts = await finishWith(true, ['Lossy / boxes: type M']);
        expect(alerts[0].html).toContain('Lossy / boxes: type M');
        expect(alerts.at(-1).html).toContain('Valid template');
        expect(alerts.at(-1).html).toContain('Lossy / boxes: type M');
    });

    it('stay visible when the import still needs details', async () => {
        const alerts = await finishWith(false, ['Lossy / boxes: type M']);
        expect(alerts.at(-1).type).toBe('warning');
        expect(alerts.at(-1).html).toContain('Lossy / boxes: type M');
    });

    it('are absent when there are none', async () => {
        expect((await finishWith(true)).at(-1).html).not.toContain('Check after import');
    });
});

describe('refreshTemplateList', () => {
    async function selectedAfterRefresh(loadedFromProjectLibrary, currentTemplateFilename) {
        globalThis.document = { createElement: () => ({ dataset: {} }) };
        // like a real <select>: rebuilding the options clears the selection
        const select = () => {
            const s = { value: '', options: [], appendChild(o) { this.options.push(o); } };
            Object.defineProperty(s, 'innerHTML', { set() { this.options = []; this.value = ''; } });
            return s;
        };
        const templates = [{ filename: 'survey-aq10.json', source: 'project', path: '/p/aq10' }];
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '/p', projectContextRequestToken: 1,
            withProjectPathQuery: (u) => u, apiGet: async () => ({ templates }),
            isProjectContextCurrent: () => true,
            templateStatusTitle: () => '',
            templateMetadata: {}, projectTemplateSelectEl: select(), globalTemplateSelectEl: select(),
            updateProjectLibraryStatus() {}, updateLoadButtonState() {},
            loadedFromProjectLibrary, currentTemplateFilename,
        };
        await refreshTemplateList(context, { silent: true });
        return context.projectTemplateSelectEl.value;
    }

    it('selects the open project template again', async () => {
        expect(await selectedAfterRefresh(true, 'survey-aq10.json')).toBe('survey-aq10.json');
    });

    it('selects nothing when the open template is not a project file', async () => {
        expect(await selectedAfterRefresh(false, 'survey-aq10.json')).toBe('');
    });

    it('selects nothing when the open file is gone from the project', async () => {
        expect(await selectedAfterRefresh(true, 'survey-deleted.json')).toBe('');
    });
});


describe('refreshTemplateList with a personal library', () => {
    async function refreshed(templates, hasPersonal) {
        const element = (tag) => ({ tag, dataset: {}, children: [], appendChild(child) { this.children.push(child); } });
        globalThis.document = { createElement: element };
        const select = () => {
            const s = element('select');
            s.value = '';
            Object.defineProperty(s, 'innerHTML', { set() { this.children = []; this.value = ''; } });
            Object.defineProperty(s, 'options', { get() { return this.children.flatMap((c) => (c.tag === 'optgroup' ? c.children : [c])); } });
            return s;
        };
        const classes = new Set(['d-none']);
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '/p', projectContextRequestToken: 1,
            withProjectPathQuery: (u) => u,
            apiGet: async () => ({ templates, has_personal: hasPersonal }),
            isProjectContextCurrent: () => true, templateStatusTitle: () => '',
            templateMetadata: {}, projectTemplateSelectEl: select(), globalTemplateSelectEl: select(),
            btnSavePersonal: { classList: { toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)) } },
            updateProjectLibraryStatus() {}, updateLoadButtonState() {},
        };
        await refreshTemplateList(context, { silent: true });
        return { context, hiddenButton: classes.has('d-none') };
    }
    const TEMPLATES = [
        { filename: 'survey-mine.json', source: 'personal', path: '/me/survey-mine.json' },
        { filename: 'survey-gad7.json', source: 'global', path: '/g/survey-gad7.json' },
    ];

    it('groups the library dropdown by personal and global', async () => {
        const { context } = await refreshed(TEMPLATES, true);
        const groups = context.globalTemplateSelectEl.children.filter((c) => c.tag === 'optgroup');
        expect(groups.map((g) => g.label)).toEqual(['Personal library', 'Global library']);
        expect(groups[0].children.map((o) => o.value)).toEqual(['survey-mine.json']);
        expect(groups[1].children.map((o) => o.value)).toEqual(['survey-gad7.json']);
    });

    it('shows the save-to-personal button only when a personal library is set', async () => {
        expect((await refreshed(TEMPLATES, true)).hiddenButton).toBe(false);
        expect((await refreshed([TEMPLATES[1]], false)).hiddenButton).toBe(true);
    });

    it('keeps a plain list when there is no personal template', async () => {
        const { context } = await refreshed([TEMPLATES[1]], false);
        expect(context.globalTemplateSelectEl.children.filter((c) => c.tag === 'optgroup')).toEqual([]);
        expect(context.globalTemplateSelectEl.options.map((o) => o.value)).toContain('survey-gad7.json');
    });
});


describe('offerShare', () => {
    const MAIL = { mailto: 'mailto:mri-lab@uni-graz.at?subject=A%26B' };
    const make = (shareCandidate) => {
        const buttons = {};
        const alerts = [];
        return {
            alerts, buttons, shareCandidate,
            apiPost: vi.fn(async () => MAIL),
            escapeHtml: (s) => s.replace(/&/g, '&amp;'),
            showAlert: (type, html) => alerts.push({ type, html }),
            clearAlert: vi.fn(),
            alertAreaEl: { querySelector: (sel) => (buttons[sel] = { addEventListener: vi.fn() }) },
        };
    };

    it('asks nothing for a template that was not an unmatched import', async () => {
        const context = make(null);
        await offerShare(context, 'survey-x.json');
        expect(context.alerts).toEqual([]);
        expect(context.apiPost).not.toHaveBeenCalled();
    });

    it('asks nothing when a different template was saved', async () => {
        const context = make('survey-x.json');
        await offerShare(context, 'survey-y.json');
        expect(context.alerts).toEqual([]);
    });

    it('shows Yes as a real mail link and No as a button, and asks only once', async () => {
        const context = make('survey-x.json');
        await offerShare(context, 'survey-x.json');
        await offerShare(context, 'survey-x.json');
        expect(context.alerts).toHaveLength(1);
        const html = context.alerts[0].html;
        expect(html).toContain('mri-lab@uni-graz.at');
        expect(html).toContain('<a id="shareYes"');
        expect(html).toContain('href="mailto:mri-lab@uni-graz.at?subject=A%26B"');
        expect(html).toContain('id="shareNo"');
        expect(context.shareCandidate).toBeNull();
    });
});

describe('readImportJson', () => {
    const response = (status, body) => ({
        ok: status >= 200 && status < 300,
        status,
        json: async () => {
            if (typeof body === 'string') {
                throw new SyntaxError('The string did not match the expected pattern.');
            }
            return body;
        },
    });

    it('returns the parsed body of a successful response', async () => {
        expect(await readImportJson(response(200, { template: {} }), 'Import failed')).toEqual({ template: {} });
    });

    it('throws the server message of a failed response', async () => {
        await expect(readImportJson(response(400, { error: 'No questionnaire' }), 'Import failed')).rejects.toThrow('No questionnaire');
    });

    it('names the status when the server sent a page instead of JSON (stale or crashed server)', async () => {
        await expect(readImportJson(response(404, '<html>Not Found</html>'), 'Import failed')).rejects.toThrow('Import failed (404)');
    });

    it('says the reply was not JSON when a successful response is not JSON', async () => {
        await expect(readImportJson(response(200, 'oops'), 'Import failed')).rejects.toThrow(/not JSON/);
    });
});

describe('validateCurrent without a language', () => {
    // asked: the template was just imported with no language known (a Pavlovia survey)
    const run = async (language, options, { asked = true } = {}) => {
        const alerts = [];
        let posted = false;
        const el = { disabled: false, classList: { toggle() {}, add() {} } };
        const template = { Technical: { Language: language }, Study: { TaskName: 'x' }, A1: { Description: 'Frage' } };
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            getCurrentProjectPath: () => '/p', projectContextRequestToken: 1,
            getExportWordButton: () => null, hasExplicitTemplate: true,
            currentTemplate: template, languageRequiredFor: asked ? template : null,
            apiPost: async () => { posted = true; return { ok: true }; },
            isProjectContextCurrent: () => true,
            btnDownload: el, btnSave: { ...el }, alertAreaEl: { querySelectorAll: () => [] },
            deriveFocusPath: (p) => p, escapeHtml: (s) => s, renderMissingSummary() {},
            showAlert: (type, html) => alerts.push({ type, html }),
        };
        const result = await validateCurrent(context, options);
        return { result, alerts, posted, context };
    };

    it('asks for the language instead of validating, and keeps Save and Download off', async () => {
        const { result, alerts, posted, context } = await run('', { initial: true, imported: true });
        expect(result).toBe(false);
        expect(posted).toBe(false);
        expect(alerts[0].html).toContain('Choose the language of the texts');
        expect(context.btnSave.disabled).toBe(true);
        expect(context.btnDownload.disabled).toBe(true);
    });

    it('is a warning right after an import and an error on an explicit Validate', async () => {
        expect((await run('', { initial: true, imported: true })).alerts[0].type).toBe('warning');
        expect((await run('')).alerts[0].type).toBe('danger');
    });

    it('validates normally once a language is set', async () => {
        expect((await run('de')).posted).toBe(true);
    });

    it('does not ask for a template that was loaded, not imported (most library templates have no language)', async () => {
        expect((await run('', {}, { asked: false })).posted).toBe(true);
    });
});

describe('templateStatusPrefix', () => {
    it('marks a valid saved file with a check, an invalid one with a cross, an unknown one with a question mark', () => {
        expect(templateStatusPrefix({ template_valid: true })).toBe('\u2705');
        expect(templateStatusPrefix({ template_valid: false })).toBe('\u274C');
        expect(templateStatusPrefix({ template_valid: null })).toBe('\u2754');
        expect(templateStatusPrefix(undefined)).toBe('\u2754');
    });
});


describe('loadNewTemplate at start-up', () => {
    function startUpContext(onFetch) {
        const el = { disabled: false, classList: { add() {} } };
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { value: 'stable' },
            clearAlert() {}, btnDownload: el, btnSave: el, btnDelete: el,
            refreshSchema: async () => {},
            apiGet: async () => { onFetch(context); return { template: { Study: {} } }; },
            stripInternalTemplateKeys: (t) => t, stripScoreAnnotationsInTemplate() {},
            clearTemplateSelections() {}, itemKeysFromTemplate: () => [],
            currentTemplate: { Study: { TaskName: 'typed by the user' } }, hasExplicitTemplate: false,
            renderAll: vi.fn(), renderJsonDiff: vi.fn(),
        };
        return context;
    }

    it('does not replace a template the user created while it was loading', async () => {
        const context = startUpContext((c) => { c.hasExplicitTemplate = true; });
        await loadNewTemplate(context, { initial: true });
        expect(context.renderAll).not.toHaveBeenCalled();
        expect(context.currentTemplate.Study.TaskName).toBe('typed by the user');
    });

    it('still shows the blank template when the user has not created one', async () => {
        const context = startUpContext(() => {});
        await loadNewTemplate(context, { initial: true });
        expect(context.renderAll).toHaveBeenCalledOnce();
    });

    it('the New button always replaces the template', async () => {
        const context = startUpContext((c) => { c.hasExplicitTemplate = true; });
        await loadNewTemplate(context);
        expect(context.renderAll).toHaveBeenCalledOnce();
    });
});


describe('refreshSchemaVersions', () => {
    it('offers the explicit versions the server names and starts on the one in use', async () => {
        const urls = [];
        const context = {
            modalityEl: { value: 'survey' }, schemaEl: { innerHTML: '', value: '' },
            getCurrentProjectPath: () => '/p',
            withProjectPathQuery: (url, path) => `${url}&project_path=${path}`,
            apiGet: async (url) => { urls.push(url); return { versions: ['2.1.8', '2.1.7', 'v0.2'], selected: '2.1.7' }; },
            escapeHtml: (text) => text,
        };

        await refreshSchemaVersions(context);

        expect(urls).toEqual(['/api/template-editor/schema-versions?modality=survey&project_path=/p']);
        expect(context.schemaEl.innerHTML).toBe('<option value="2.1.8">2.1.8</option><option value="2.1.7">2.1.7</option><option value="v0.2">v0.2</option>');
        expect(context.schemaEl.value).toBe('2.1.7');
    });
});
