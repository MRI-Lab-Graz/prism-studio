import { isSameProjectPath } from '../shared/project-state.js';
import { isPavloviaSurvey, parsePrismTemplateJson } from './json-import.js';
import { libraryMatchSummary, renderLibraryMatchCard } from './library-match-card.js';
import { needsPrimaryLanguage } from './primary-language.js';

// Saved-file status shown in front of each template in the dropdowns (native <option>s can't hold icons).
export function templateStatusPrefix(templateMeta) {
  if (templateMeta?.template_valid === true) return '\u2705';
  if (templateMeta?.template_valid === false) return '\u274C';
  return '\u2754';
}

// The versions the editor can check against, as explicit numbers; it starts on the one the project uses.
export async function refreshSchemaVersions(context) {
  const data = await context.apiGet(
    context.withProjectPathQuery(
      `/api/template-editor/schema-versions?modality=${encodeURIComponent(context.modalityEl.value)}`,
      context.getCurrentProjectPath()
    )
  );
  context.schemaEl.innerHTML = data.versions
    .map((v) => `<option value="${context.escapeHtml(v)}">${context.escapeHtml(v)}</option>`)
    .join('');
  context.schemaEl.value = data.selected;
}

export async function refreshTemplateList(context, { silent = false } = {}) {
  const modality = context.modalityEl.value;
  const requestProjectPath = context.getCurrentProjectPath();
  const requestToken = context.projectContextRequestToken;
  if (!silent) {
    context.clearAlert();
    context.btnDownload.disabled = true;
    context.btnSave.disabled = true;
  }
  context.templateMetadata = {};

  const schemaVersion = context.schemaEl.value || 'stable';
  const data = await context.apiGet(
    context.withProjectPathQuery(
      `/api/template-editor/list-merged?modality=${encodeURIComponent(modality)}&schema_version=${encodeURIComponent(schemaVersion)}`,
      requestProjectPath
    )
  );
  if (!context.isProjectContextCurrent(requestProjectPath, requestToken)) {
    return;
  }

  const projectTemplates = (data.templates || []).filter((template) => template.source === 'project');
  const personalTemplates = (data.templates || []).filter((template) => template.source === 'personal');
  const globalTemplates = (data.templates || []).filter((template) => template.source !== 'project' && template.source !== 'personal');
  if (context.btnSavePersonal) {
    context.btnSavePersonal.classList.toggle('d-none', !data.has_personal);
  }

  context.projectTemplateSelectEl.innerHTML = '<option value="">(none in project)</option>';
  for (const template of projectTemplates) {
    const expectedPrefix = `${modality}-`;
    if (!template.filename.startsWith(expectedPrefix) && template.filename !== 'participants_mapping.json') {
      continue;
    }
    if (modality === 'survey' && template.filename === 'participants_mapping.json') {
      continue;
    }
    const option = document.createElement('option');
    option.value = template.filename;
    option.textContent = `${templateStatusPrefix(template)} ${template.filename}`;
    option.dataset.source = template.source;
    option.dataset.path = template.path;
    option.dataset.readonly = template.readonly;
    option.dataset.templateValid = String(template.template_valid);
    option.title = context.templateStatusTitle(template);
    context.projectTemplateSelectEl.appendChild(option);
    context.templateMetadata[template.filename] = template;
  }

  // Rebuilding the options dropped the selection; keep the open project template selected.
  const openFilename = context.currentTemplateFilename;
  if (context.loadedFromProjectLibrary && Array.from(context.projectTemplateSelectEl.options).some((o) => o.value === openFilename)) {
    context.projectTemplateSelectEl.value = openFilename;
  }

  context.globalTemplateSelectEl.innerHTML = '<option value="">(select one)</option>';
  const appendLibrary = (label, templates) => {
    const options = [];
    for (const template of templates) {
      if (!template.filename.startsWith(`${modality}-`)) {
        continue;
      }
      const option = document.createElement('option');
      option.value = template.filename;
      option.textContent = `${templateStatusPrefix(template)} ${template.filename}`;
      option.dataset.source = template.source;
      option.dataset.path = template.path;
      option.dataset.readonly = template.readonly;
      option.dataset.templateValid = String(template.template_valid);
      option.title = context.templateStatusTitle(template);
      options.push(option);
      context.templateMetadata[template.filename] = template;
    }
    if (!options.length) {
      return;
    }
    // Group by library only when there is a personal one to tell apart from the global one.
    const parent = personalTemplates.length ? document.createElement('optgroup') : context.globalTemplateSelectEl;
    if (parent !== context.globalTemplateSelectEl) {
      parent.label = label;
      context.globalTemplateSelectEl.appendChild(parent);
    }
    options.forEach((option) => parent.appendChild(option));
  };
  appendLibrary('Personal library', personalTemplates);
  appendLibrary('Global library', globalTemplates);

  context.projectLibraryRoot = data.sources?.project_library_path || null;
  context.projectLibraryExists = Boolean(data.sources?.project_library_exists);
  context.editorProjectContextPath = requestProjectPath;

  context.updateProjectLibraryStatus();
  context.updateLoadButtonState();
}

export async function loadSelectedTemplate(context) {
  const modality = context.modalityEl.value;
  const schemaVersion = context.schemaEl.value;
  const requestProjectPath = context.getCurrentProjectPath();
  const requestToken = context.projectContextRequestToken;
  const isProjectSelection = Boolean(context.projectTemplateSelectEl.value);
  const activeSelectEl = isProjectSelection ? context.projectTemplateSelectEl : context.globalTemplateSelectEl;
  const filename = activeSelectEl.value;

  if (!filename) {
    context.showAlert('warning', 'Select a template to load.');
    return;
  }

  if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Load a new template and discard them?')) {
    return;
  }

  context.clearAlert();
  context.btnDownload.disabled = true;
  context.btnSave.disabled = true;

  await context.refreshSchema();

  const selectedOpt = activeSelectEl.options[activeSelectEl.selectedIndex];
  const absolutePath = selectedOpt?.dataset?.path || null;
  const isReadonly = selectedOpt ? selectedOpt.dataset.readonly === 'true' : true;
  const queryParams = new URLSearchParams({ modality, schema_version: schemaVersion, filename });

  if (absolutePath) {
    queryParams.set('absolute_path', absolutePath);
  } else {
    const meta = context.templateMetadata[filename];
    if (meta && meta.path) {
      const normalizedPath = meta.path.replace(/\\/g, '/');
      const pathParts = normalizedPath.split('/');
      const modalityIdx = pathParts.lastIndexOf(modality);
      if (modalityIdx > 0) {
        const libraryPath = pathParts.slice(0, modalityIdx).join('/');
        if (libraryPath) {
          queryParams.set('library_path', libraryPath);
        }
      }
    }
  }

  const data = await context.apiGet(`/api/template-editor/load?${queryParams.toString()}`);
  if (!context.isProjectContextCurrent(requestProjectPath, requestToken)) {
    return;
  }

  context.currentTemplate = context.stripInternalTemplateKeys(data.template);
  // An import that reports no language (a Pavlovia survey) must get one before it can be validated.
  context.languageRequiredFor = Array.isArray(data.languages) && data.languages.length === 0 ? context.currentTemplate : null;
  context.stripScoreAnnotationsInTemplate(context.currentTemplate);
  context.originalTemplate = context.cloneDeep(context.currentTemplate);
  context.currentTemplateFilename = data.filename || filename;
  context.loadedFromReadonly = isReadonly;
  context.loadedFromProjectLibrary = !isReadonly;
  context.loadedTemplateProjectPath = isReadonly ? '' : requestProjectPath;
  if (context.btnDelete) {
    context.btnDelete.classList.toggle('d-none', isReadonly);
  }
  context.checkedItemIds = new Set();
  context.selectedItemId = context.itemKeysFromTemplate(context.currentTemplate)[0] || null;
  context.hasUserInteracted = true;
  context.hasExplicitTemplate = true;
  context.previewVariantOverride = null;
  if (context.activeVariantSelectEl) {
    context.activeVariantSelectEl.value = '';
  }
  context.renderAll();
  context.renderJsonDiff();
  await validateCurrent(context, { initial: true });
}

// initial: the start-up load, which must not replace a template the user created while it was fetching.
export async function loadNewTemplate(context, { initial = false } = {}) {
  const modality = context.modalityEl.value;
  const schemaVersion = context.schemaEl.value;
  context.clearAlert();
  context.btnDownload.disabled = true;
  context.btnSave.disabled = true;

  await context.refreshSchema();

  const data = await context.apiGet(
    `/api/template-editor/new?modality=${encodeURIComponent(modality)}&schema_version=${encodeURIComponent(schemaVersion)}`
  );
  if (initial && context.hasExplicitTemplate) return;
  context.currentTemplate = context.stripInternalTemplateKeys(data.template);
  context.stripScoreAnnotationsInTemplate(context.currentTemplate);
  context.originalTemplate = null;
  context.currentTemplateFilename = null;
  context.clearTemplateSelections();
  context.checkedItemIds = new Set();
  context.selectedItemId = context.itemKeysFromTemplate(context.currentTemplate)[0] || null;
  context.hasUserInteracted = true;
  context.loadedFromReadonly = false;
  context.loadedFromProjectLibrary = false;
  context.loadedTemplateProjectPath = '';
  if (context.btnDelete) {
    context.btnDelete.classList.add('d-none');
  }
  context.previewVariantOverride = null;
  if (context.activeVariantSelectEl) {
    context.activeVariantSelectEl.value = '';
  }
  context.renderAll();
  context.renderJsonDiff();
}

// One note box under the result. A long list shows its first lines, the rest folds out.
const NOTES_SHOWN = 5;
function noteBoxHtml(title, itemsHtml, kind = 'warning') {
  if (itemsHtml.length === 0) {
    return '';
  }
  const ul = (items) => `<ul class="mb-0">${items.join('')}</ul>`;
  const rest = itemsHtml.slice(NOTES_SHOWN);
  const heading = `<strong>${title}</strong>${rest.length ? ` (${itemsHtml.length})` : ''}`;
  const folded = rest.length ? `<details><summary>Show ${rest.length} more</summary>${ul(rest)}</details>` : '';
  return `<div class="alert alert-${kind} mt-2 mb-0">${heading}${ul(itemsHtml.slice(0, NOTES_SHOWN))}${folded}</div>`;
}

// What the import could not represent (LimeSurvey): shown with the validation result, which
// replaces the import summary right after an import.
export function importNotesHtml(notes, escapeHtml) {
  return noteBoxHtml('Check after import:', (notes || []).map((note) => `<li>${escapeHtml(note)}</li>`));
}

// What the save reports besides "saved": required fields still empty, and export settings it took out.
export function saveNotesHtml(data, escapeHtml) {
  const box = (title, lines, kind) => noteBoxHtml(title, (lines || []).map((line) => `<li>${escapeHtml(line)}</li>`), kind);
  return box('Still to fill in:', (data.missing || []).map((m) => m.message), 'warning')
    + box('Export settings taken out of the template (value limits and the like stay as item fields):', data.removed, 'info');
}

export async function validateCurrent(context, { initial = false, imported = false, notes = [] } = {}) {
  const modality = context.modalityEl.value;
  const schemaVersion = context.schemaEl.value;
  const requestProjectPath = context.getCurrentProjectPath();
  const requestToken = context.projectContextRequestToken;
  const exportWordButton = context.getExportWordButton();

  const obj = context.currentTemplate;
  if (!obj || typeof obj !== 'object') {
    context.btnDownload.disabled = true;
    context.showAlert('danger', 'No template loaded');
    return false;
  }

  if (!context.hasExplicitTemplate) {
    context.showAlert('warning', '⚠️ No template loaded yet. Select a template from the dropdown, or click <strong>Create</strong> to start a new one.');
    return false;
  }

  context.hasUserInteracted = true;
  if (context.languageRequiredFor === obj && needsPrimaryLanguage(obj)) {
    // The texts have no language yet (a Pavlovia import): choosing it comes first.
    context.btnSave.disabled = true;
    context.btnDownload.disabled = true;
    context.showAlert(
      imported || initial ? 'warning' : 'danger',
      '🌐 <strong>Choose the language of the texts</strong> in the language bar below, then click Validate.'
    );
    return false;
  }
  const data = await context.apiPost('/api/template-editor/validate', {
    modality,
    schema_version: schemaVersion,
    template: obj,
    is_global: context.loadedFromReadonly,
  });
  if (!context.isProjectContextCurrent(requestProjectPath, requestToken)) {
    context.btnSave.disabled = true;
    return false;
  }

  const langWarnings = data.language_warnings || [];
  let langWarnHtml = importNotesHtml(notes, context.escapeHtml);
  langWarnHtml += noteBoxHtml('Language warnings:', langWarnings
    .map((warning) => `<li><i class="fas fa-globe text-warning me-1"></i>${context.escapeHtml(warning.message)}${warning.details ? ` <small class="text-muted">(${context.escapeHtml(typeof warning.details === 'string' ? warning.details : JSON.stringify(warning.details))})</small>` : ''}</li>`));

  langWarnHtml += noteBoxHtml('Item warnings:', (data.item_warnings || [])
    .map((warning) => `<li><code>${context.escapeHtml(warning.path)}</code>: ${context.escapeHtml(warning.message)}</li>`));

  if (data.ok) {
    context.btnDownload.disabled = false;
    if (exportWordButton) {
      exportWordButton.disabled = false;
    }
    const targetDirectory = context.projectLibraryRoot
      ? context.addTrailingDisplaySeparator(context.joinDisplayPath(context.projectLibraryRoot, context.modalityEl.value))
      : null;
    const successMessage = context.projectLibraryRoot
      ? (context.loadedFromReadonly
        ? `✅ Valid template! Ready to save an editable project copy to <code>${targetDirectory}</code>`
        : `✅ Valid template! Ready to save to <code>${targetDirectory}</code>`)
      : '⚠️ Valid template, but <strong>no project selected</strong>. Select a project to enable saving, or download the JSON.';
    context.btnSave.disabled = !context.projectLibraryRoot;
    context.showAlert(context.projectLibraryRoot ? 'success' : 'warning', successMessage + langWarnHtml);
    return true;
  }

  context.btnDownload.disabled = false;
  if (exportWordButton) {
    exportWordButton.disabled = false;
  }
  context.btnSave.disabled = true;
  const errs = (data.errors || []).slice(0, 50);
  // ponytail: message match on jsonschema's wording; move to a backend error code if it ever changes
  const onlyMissing = initial && errs.length > 0 && errs.every((error) => /is a required property$|is required when /.test(error.message));
  const list = errs
    .map((error) => {
      const path = error.path || '(root)';
      const focusPath = context.deriveFocusPath(error.path, error.message);
      const link = `<a href="#" class="error-link" data-path="${context.escapeHtml(focusPath)}"><code>${context.escapeHtml(path)}</code></a>`;
      // A missing field reads better as its name than as "'X' is a required property".
      const message = onlyMissing ? error.message.replace(/^'(.+)' is a required property$/, '$1') : error.message;
      return `<li>${link}: ${context.escapeHtml(message)}</li>`;
    })
    .join('');
  const extra = (data.errors || []).length > errs.length ? `<div class="mt-2 text-muted small">(showing first ${errs.length} errors)</div>` : '';
  const missingHint = imported
    ? 'ℹ️ <strong>Not found in your file</strong> &mdash; please fill these in, then click Validate.'
    : 'ℹ️ Please fill in these details first, then click Validate.';
  context.showAlert(
    onlyMissing ? 'warning' : 'danger',
    `${onlyMissing ? missingHint : '❌ Validation failed.'}<ul class="mb-0">${list}</ul>${extra}` + langWarnHtml
  );
  context.alertAreaEl.querySelectorAll('.error-link').forEach((linkEl) => {
    linkEl.addEventListener('click', (event) => {
      event.preventDefault();
      context.focusField(linkEl.dataset.path);
    });
  });
  context.renderMissingSummary();
  return false;
}

export async function saveCurrent(context) {
  const obj = context.currentTemplate;
  if (!obj || typeof obj !== 'object') {
    context.showAlert('danger', 'No template loaded');
    return;
  }

  const modality = context.modalityEl.value;
  const currentProjectPath = context.getCurrentProjectPath();
  if (!context.projectLibraryRoot || !currentProjectPath) {
    context.showAlert('danger', `<strong>No project selected!</strong><br>All template saves go to <code>${context.getProjectLibraryPattern('{modality}')}</code><br>Please select or create a project first.`);
    return;
  }

  const filename = context.resolveTemplateFilenameForSave(obj, modality);
  const validationPassed = await validateCurrent(context);
  if (!validationPassed) {
    context.showAlert('danger', 'Cannot save: template is currently invalid. Fix validation errors and validate again.');
    return;
  }

  const wasFork = context.loadedFromReadonly;
  const saveDecision = context.getSaveDecision(filename);
  if (!saveDecision.proceed) {
    return;
  }

  context.ensureTemplateNormalized();
  try {
    const data = await context.apiPost('/api/template-editor/save', {
      modality,
      schema_version: context.schemaEl.value || 'stable',
      filename,
      project_path: currentProjectPath,
      allow_overwrite: saveDecision.allowOverwrite,
      is_global: wasFork,
      template: obj,
    });
    if (!isSameProjectPath(currentProjectPath, context.getCurrentProjectPath())) {
      context.loadedFromReadonly = false;
      context.loadedFromProjectLibrary = false;
      context.loadedTemplateProjectPath = '';
      if (context.btnDelete) {
        context.btnDelete.classList.add('d-none');
      }
      context.btnSave.disabled = true;
      context.clearTemplateSelections();
      context.showAlert('warning', `Saved to the previous project library before the active project changed. The current editor state is kept as a detached draft.<br><small>${context.escapeHtml(data.message || '')}</small>`);
      await refreshTemplateList(context, { silent: true });
      return;
    }
    context.currentTemplateFilename = filename;
    context.originalTemplate = context.cloneDeep(context.currentTemplate);
    context.loadedFromReadonly = false;
    context.loadedFromProjectLibrary = true;
    context.loadedTemplateProjectPath = currentProjectPath;
    context.renderJsonDiff();
    const savedPath = context.joinDisplayPath(context.projectLibraryRoot, modality, filename);
    const forkNote = wasFork
      ? '<br><small class="text-info">↗ Saved as a project copy — the global template was not changed.</small>'
      : '';
    context.showAlert('success', `✅ Saved to project library: <code>${savedPath}</code>${forkNote}${saveNotesHtml(data, context.escapeHtml)}`);
    await refreshTemplateList(context, { silent: true });
    await offerShare(context, filename).catch((error) => context.showAlert('warning', `Saved, but sharing failed: ${context.escapeHtml(error.message)}`));
  } catch (error) {
    context.showAlert('danger', `Save failed: ${context.escapeHtml(error.message)}`);
  }
}

// Save the open template into the user's personal library (no project needed).
export async function savePersonal(context) {
  const obj = context.currentTemplate;
  if (!obj || typeof obj !== 'object') {
    context.showAlert('danger', 'No template loaded');
    return;
  }
  const modality = context.modalityEl.value;
  const filename = context.resolveTemplateFilenameForSave(obj, modality);
  if (!(await validateCurrent(context))) {
    context.showAlert('danger', 'Cannot save: template is currently invalid. Fix validation errors and validate again.');
    return;
  }
  const exists = context.templateMetadata[filename]?.source === 'personal';
  if (exists && !confirm(`Replace "${filename}" in your personal library?`)) {
    return;
  }
  context.ensureTemplateNormalized();
  try {
    const data = await context.apiPost('/api/template-editor/save', {
      modality,
      schema_version: context.schemaEl.value || 'stable',
      filename,
      target: 'personal',
      allow_overwrite: exists,
      template: obj,
    });
    context.showAlert('success', `✅ Saved to your personal library: <code>${context.escapeHtml(data.message || filename)}</code>${saveNotesHtml(data, context.escapeHtml)}`);
    await refreshTemplateList(context, { silent: true });
  } catch (error) {
    context.showAlert('danger', `Save failed: ${context.escapeHtml(error.message)}`);
  }
}

// Offer to mail a freshly imported, unmatched template to the PRISM team (asked once).
// "Yes" is a real mail link: browsers only open a mail program from the user's own click.
export async function offerShare(context, filename) {
  if (context.shareCandidate !== filename) {
    return;
  }
  context.shareCandidate = null;
  const mail = await context.apiPost('/api/template-editor/share-mail', { filename, template: context.currentTemplate });
  context.showAlert('info',
    '✅ Saved. <strong>Share this template with the PRISM team (mri-lab@uni-graz.at)?</strong> '
    + 'It will be checked, including its copyright status, before it is added to the library. '
    + 'Yes downloads the file and opens a mail: attach the file and send it.<br>'
    + `<a id="shareYes" class="btn btn-sm btn-primary mt-2 me-2" href="${context.escapeHtml(mail.mailto)}">Yes, share by mail</a>`
    + '<button type="button" id="shareNo" class="btn btn-sm btn-outline-secondary mt-2">No thanks</button>');
  context.alertAreaEl.querySelector('#shareYes').addEventListener('click', () => {
    downloadCurrent(context).catch((error) => context.showAlert('warning', `Sharing failed: ${context.escapeHtml(error.message)}`));
  });
  context.alertAreaEl.querySelector('#shareNo').addEventListener('click', () => context.clearAlert());
}

export async function downloadCurrent(context) {
  const obj = context.currentTemplate;
  if (!obj || typeof obj !== 'object') {
    context.showAlert('danger', 'No template loaded');
    return;
  }

  context.ensureTemplateNormalized();
  const filename = context.resolveTemplateFilenameForSave(obj, context.modalityEl.value);

  const res = await context.fetchWithApiFallback('/api/template-editor/download', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ filename, modality: context.modalityEl.value, template: obj }),
  });

  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.error || `Download failed (${res.status})`);
  }

  const blob = await res.blob();
  const url = window.URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = filename.toLowerCase().endsWith('.json') ? filename : `${filename}.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.URL.revokeObjectURL(url);
}

function applyImportedTemplate(context, data, file) {
  context.currentTemplate = context.stripInternalTemplateKeys(data.template);
  context.stripScoreAnnotationsInTemplate(context.currentTemplate);
  context.originalTemplate = null;
  context.currentTemplateFilename = context.normalizeTemplateFilename(data.suggested_filename, context.modalityEl.value, context.currentTemplate);
  // Only a LimeSurvey import reports library_match; null there means nothing like it is in the library.
  context.shareCandidate = 'library_match' in data && !data.library_match ? context.currentTemplateFilename : null;
  context.loadedFromReadonly = false;
  context.loadedFromProjectLibrary = false;
  context.loadedTemplateProjectPath = '';
  context.hasUserInteracted = true;
  context.hasExplicitTemplate = true;
  context.clearTemplateSelections();
  context.checkedItemIds = new Set();
  context.selectedItemId = context.itemKeysFromTemplate(context.currentTemplate)[0] || null;
  if (context.btnDelete) {
    context.btnDelete.classList.add('d-none');
  }
  context.renderAll();

  const source = (file.name.split('.').pop() || '').toLowerCase().toUpperCase();
  const itemCount = data.item_count || data.question_count || context.itemKeysFromTemplate(context.currentTemplate).length;
  return `<strong>Imported ${context.escapeHtml(file.name)}</strong> (${context.escapeHtml(source)})<br>${context.escapeHtml(String(itemCount))} item(s) extracted.`;
}

export async function finishImport(context, importSummaryMessage, notes = []) {
  const notesHtml = importNotesHtml(notes, context.escapeHtml);
  context.showAlert('success', importSummaryMessage + notesHtml);
  try {
    await validateCurrent(context, { initial: true, imported: true, notes });
  } catch (error) {
    context.btnDownload.disabled = false;
    context.btnSave.disabled = true;
    context.showAlert('warning', `${importSummaryMessage}<br><small>Validation could not be completed: ${context.escapeHtml(error.message)}</small>${notesHtml}`);
  }
}

function hideExcelGroupPicker(context) {
  if (context.excelGroupPickerRowEl) {
    context.excelGroupPickerRowEl.classList.add('d-none');
  }
  if (context.sourceSplitSelectEl) {
    context.sourceSplitSelectEl.classList.add('d-none');
  }
  if (context.sourceRenameRowEl) {
    context.sourceRenameRowEl.classList.add('d-none');
    context.sourceRenameInputEl.value = '';
  }
  if (context.excelGroupPickerSelectEl) {
    context.excelGroupPickerSelectEl.innerHTML = '';
    // Both flows share this select; a handler from an earlier LimeSurvey import must not outlive it.
    context.excelGroupPickerSelectEl.onchange = null;
  }
  if (context.libraryMatchCardEl) {
    context.libraryMatchCardEl.classList.add('d-none');
    context.libraryMatchCardEl.innerHTML = '';
  }
}

async function loadExcelGroup(context, file, group, previousEditorState) {
  try {
    const formData = new FormData();
    formData.append('file', file);
    formData.append('modality', context.modalityEl.value);
    formData.append('schema_version', context.schemaEl.value || 'stable');
    formData.append('group', group);
    formData.append('project_path', context.getCurrentProjectPath() || '');

    const res = await context.fetchWithApiFallback('/api/template-editor/import-excel', {
      method: 'POST',
      body: formData,
    });
    const data = await readImportJson(res, 'Import failed');

    // The picker stays so the next instrument of the same file can be loaded (as with .lsa).
    const importSummaryMessage = applyImportedTemplate(context, data, file);
    await finishImport(context, importSummaryMessage, data.notes);
  } catch (error) {
    context.restoreEditorState(previousEditorState);
    context.showAlert('danger', `Template import failed: ${context.escapeHtml(error.message)}`);
  }
}

// The body of an import response. A server that answers with a page instead of JSON (an old
// process without the route, a crash) would otherwise surface as the browser's own parse error.
export async function readImportJson(res, failureLabel) {
  let data;
  try {
    data = await res.json();
  } catch (_error) {
    throw new Error(res.ok ? `${failureLabel}: the server reply was not JSON` : `${failureLabel} (${res.status})`);
  }
  if (!res.ok) {
    throw new Error(data.error || `${failureLabel} (${res.status})`);
  }
  return data;
}

async function importExcelCodebook(context, file, previousEditorState) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('modality', context.modalityEl.value);
  formData.append('schema_version', context.schemaEl.value || 'stable');

  const res = await context.fetchWithApiFallback('/api/template-editor/import-excel', {
    method: 'POST',
    body: formData,
  });
  const data = await readImportJson(res, 'Template import failed');

  const groups = data.groups || [];
  if (groups.length === 0) {
    throw new Error('No instrument groups detected in the file.');
  }

  if (groups.length === 1) {
    await loadExcelGroup(context, file, groups[0].prefix, previousEditorState);
    return;
  }

  if (!context.excelGroupPickerRowEl || !context.excelGroupPickerSelectEl || !context.btnLoadExcelGroup) {
    throw new Error(`Detected ${groups.length} instrument groups, but this editor build has no group picker UI to choose one.`);
  }

  context.excelGroupPickerSelectEl.innerHTML = groups
    .map((g) => `<option value="${context.escapeHtml(g.prefix)}">${context.escapeHtml(g.prefix)} (${g.item_count} item${g.item_count === 1 ? '' : 's'})</option>`)
    .join('');
  context.excelGroupPickerRowEl.classList.remove('d-none');

  context.btnLoadExcelGroup.onclick = () => {
    const selected = context.excelGroupPickerSelectEl.value;
    if (!selected) {
      return;
    }
    loadExcelGroup(context, file, selected, previousEditorState);
  };

  context.showAlert('info', `Detected ${groups.length} instrument groups in ${context.escapeHtml(file.name)}. Choose one above to load it into the editor.`);
}

const SOURCES = {
  limesurvey: {
    endpoint: '/api/template-editor/import-limesurvey',
    splits: [['group', 'Split by group'], ['question', 'Split by question'], ['survey', 'Whole survey']],
  },
  pavlovia: {
    endpoint: '/api/template-editor/import-pavlovia',
    splits: [['page', 'Split by page'], ['survey', 'Whole survey']],
  },
};

function setSplitOptions(context, source) {
  context.sourceSplitSelectEl.innerHTML = SOURCES[source].splits
    .map(([value, label]) => `<option value="${value}">${label}</option>`)
    .join('');
  context.sourceSplitSelectEl.dataset.source = source;
}

async function fetchLimeSurvey(context, file, fields) {
  const formData = new FormData();
  formData.append('file', file);
  Object.entries(fields).forEach(([name, value]) => formData.append(name, value));
  const res = await context.fetchWithApiFallback(SOURCES[context.sourceSplitSelectEl.dataset.source || 'limesurvey'].endpoint, {
    method: 'POST',
    body: formData,
  });
  return readImportJson(res, 'Import failed');
}

async function loadLimeSurveyQuestionnaire(context, file, key, previousEditorState, useLibrary = false) {
  try {
    const data = await fetchLimeSurvey(context, file, {
      split: context.sourceSplitSelectEl.value,
      key,
      project_path: context.getCurrentProjectPath() || '',
      // The backend refuses a rename together with the library template, so only one is sent.
      ...(useLibrary ? { use_library: '1' } : { name: context.sourceRenameInputEl.value.trim() }),
    });
    await finishImport(context, applyImportedTemplate(context, data, file), data.notes);
  } catch (error) {
    context.restoreEditorState(previousEditorState);
    context.showAlert('danger', `Template import failed: ${context.escapeHtml(error.message)}`);
  }
}

// The backend splits the survey and logs it to the terminal; this only shows the list.
async function importLimeSurvey(context, file, previousEditorState, fromSplitChange = false) {
  const { questionnaires } = await fetchLimeSurvey(context, file, {
    split: context.sourceSplitSelectEl.value,
    project_path: context.getCurrentProjectPath() || '',
  });
  if (questionnaires.length === 0) {
    throw new Error('No questionnaires found in the file.');
  }

  context.excelGroupPickerSelectEl.innerHTML = questionnaires
    .map((q) => `<option value="${context.escapeHtml(q.key)}">${context.escapeHtml(q.name)} (${q.item_count} item${q.item_count === 1 ? '' : 's'})${q.helper ? ' (helper)' : ''}${q.library_match ? ` · ${libraryMatchSummary(q.library_match)}` : ''}</option>`)
    .join('');
  const firstQuestionnaire = questionnaires.find((q) => !q.helper) || questionnaires[0];
  context.excelGroupPickerSelectEl.value = firstQuestionnaire.key;
  context.sourceSplitSelectEl.classList.remove('d-none');
  context.excelGroupPickerRowEl.classList.remove('d-none');

  // The name field is LimeSurvey-only (the Pavlovia import has no rename); empty keeps the file's name.
  const renameable = (context.sourceSplitSelectEl.dataset.source || 'limesurvey') === 'limesurvey';
  context.sourceRenameRowEl.classList.toggle('d-none', !renameable);
  const showCard = () => {
    const entry = questionnaires.find((q) => q.key === context.excelGroupPickerSelectEl.value);
    context.sourceRenameInputEl.value = '';
    context.sourceRenameInputEl.placeholder = entry ? entry.name : '';
    const html = renderLibraryMatchCard(entry && entry.library_match, context.escapeHtml);
    context.libraryMatchCardEl.innerHTML = html;
    context.libraryMatchCardEl.classList.toggle('d-none', !html);
  };
  context.excelGroupPickerSelectEl.onchange = showCard;
  context.libraryMatchCardEl.onclick = (event) => {
    const action = event.target.closest('[data-action]')?.dataset.action;
    if (!action) {
      return;
    }
    if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Loading this questionnaire will discard them. Continue?')) {
      return;
    }
    loadLimeSurveyQuestionnaire(context, file, context.excelGroupPickerSelectEl.value, context.captureEditorState(), action === 'use-library');
  };
  showCard();

  context.sourceSplitSelectEl.onchange = () => {
    importLimeSurvey(context, file, null, true)
      .catch((error) => context.showAlert('danger', context.escapeHtml(error.message)));
  };
  context.btnLoadExcelGroup.onclick = () => {
    if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Loading another questionnaire will discard them. Continue?')) {
      return;
    }
    loadLimeSurveyQuestionnaire(context, file, context.excelGroupPickerSelectEl.value, context.captureEditorState());
  };

  // A split change only re-lists; it never loads (or replaces) a template on its own.
  if (questionnaires.length === 1 && !fromSplitChange) {
    await loadLimeSurveyQuestionnaire(context, file, firstQuestionnaire.key, previousEditorState);
    return;
  }
  context.showAlert('info', `Found ${questionnaires.length} questionnaires in ${context.escapeHtml(file.name)}. Choose one above to load it.`);
}

// The in-app picker returns a path on the machine Studio runs on; the server hands the
// bytes back so the import below treats it like any other file.
async function pickTemplateSource(context) {
  const path = await window.PrismPathPicker.pickServerFile({
    title: 'Select Template Source on Server',
    confirmLabel: 'Import This File',
    extensions: '.json,.lsq,.lsg,.lss,.lsa,.xlsx,.csv,.tsv',
  });
  if (!path) {
    return null;
  }
  const res = await context.fetchWithApiFallback(`/api/template-editor/read-source?path=${encodeURIComponent(path)}`);
  if (!res.ok) {
    throw new Error((await res.json().catch(() => ({}))).error || `Could not read ${path} (${res.status})`);
  }
  return new File([await res.blob()], path.split(/[\\/]/).pop());
}

export async function importTemplateSource(context, file) {

  if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Importing a template source will discard them. Continue?')) {
    return;
  }

  const previousEditorState = context.captureEditorState();
  context.clearAlert();
  context.btnDownload.disabled = true;
  context.btnSave.disabled = true;
  hideExcelGroupPicker(context);

  let importSummaryMessage = '';
  let importNotes = [];

  try {
    await context.refreshSchema();

    const lowerName = (file.name || '').toLowerCase();

    if (lowerName.endsWith('.json')) {
      const text = await file.text();
      if (isPavloviaSurvey(text)) {
        setSplitOptions(context, 'pavlovia');
        await importLimeSurvey(context, file, previousEditorState);
        return;
      }
      // A finished PRISM template: read it here, no converter involved. The
      // normal import finish validates it, and Save to Project asks before
      // overwriting a project template of the same name.
      const template = parsePrismTemplateJson(text, context.modalityEl.value);
      const summary = applyImportedTemplate(
        context,
        { template, suggested_filename: file.name },
        file
      );
      await finishImport(context, summary);
      return;
    }

    const isLsqOrLsg = lowerName.endsWith('.lsq') || lowerName.endsWith('.lsg');
    const isExcelCodebook = lowerName.endsWith('.xlsx') || lowerName.endsWith('.csv') || lowerName.endsWith('.tsv');

    if (isExcelCodebook) {
      // The Excel/CSV/TSV codebook path may pause for the user to pick an
      // instrument group; it handles its own success/validate/error flow.
      await importExcelCodebook(context, file, previousEditorState);
      return;
    }

    if (lowerName.endsWith('.lss') || lowerName.endsWith('.lsa')) {
      setSplitOptions(context, 'limesurvey');
      await importLimeSurvey(context, file, previousEditorState);
      return;
    }

    const formData = new FormData();
    formData.append('file', file);

    let data;
    if (isLsqOrLsg) {
      const res = await context.fetchWithApiFallback('/api/template-editor/import-lsq-lsg', {
        method: 'POST',
        body: formData,
      });
      data = await readImportJson(res, 'Import failed');
      importSummaryMessage = applyImportedTemplate(context, data, file);
      importNotes = data.notes || [];
    }
  } catch (error) {
    context.restoreEditorState(previousEditorState);
    context.showAlert('danger', `Template import failed: ${context.escapeHtml(error.message)}`);
    return;
  }

  await finishImport(context, importSummaryMessage, importNotes);
}

export async function deleteCurrentTemplate(context) {
  const filename = context.currentTemplateFilename;
  if (!filename || context.loadedFromReadonly) {
    return;
  }
  const currentProjectPath = context.getCurrentProjectPath();
  if (!currentProjectPath) {
    context.showAlert('warning', 'No project selected. Reload the template from the current project before deleting it.');
    return;
  }
  if (!confirm(`Permanently delete "${filename}" from the project library? This cannot be undone.`)) {
    return;
  }
  const modality = context.modalityEl.value;
  try {
    const res = await context.fetchWithApiFallback('/api/template-editor/delete', {
      method: 'DELETE',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ modality, filename, project_path: currentProjectPath }),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.error || `Delete failed (${res.status})`);
    }
    context.currentTemplate = {};
    context.originalTemplate = null;
    context.currentTemplateFilename = null;
    context.selectedItemId = null;
    context.checkedItemIds = new Set();
    context.previewVariantOverride = null;
    if (context.activeVariantSelectEl) {
      context.activeVariantSelectEl.value = '';
    }
    context.loadedFromReadonly = false;
    context.loadedFromProjectLibrary = false;
    context.loadedTemplateProjectPath = '';
    context.hasUserInteracted = false;
    context.hasExplicitTemplate = false;
    context.clearTemplateSelections();
    context.btnDelete.classList.add('d-none');
    context.btnSave.disabled = true;
    context.btnDownload.disabled = true;
    context.renderAll();
    context.showAlert('success', `🗑️ Deleted <code>${context.escapeHtml(filename)}</code> from the project library.`);
    await refreshTemplateList(context, { silent: true });
  } catch (error) {
    context.showAlert('danger', context.escapeHtml(error.message));
  }
}

export function bindTemplateEditorSourceWorkflowEvents(context) {
  context.btnImportTemplateSource.addEventListener('click', async () => {
    try {
      const file = await pickTemplateSource(context);
      if (file) {
        await importTemplateSource(context, file);
      }
    } catch (error) {
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  window.addEventListener('beforeunload', (event) => {
    if (context.hasUnsavedChanges()) {
      event.preventDefault();
      event.returnValue = '';
    }
  });

  context.modalityEl.addEventListener('change', async () => {
    const previousModality = context.getTrackedSelectValue(context.modalityEl);
    if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Switch modality and discard them?')) {
      context.revertTrackedSelectValue(context.modalityEl, previousModality);
      return;
    }
    try {
      await refreshSchemaVersions(context);
      await refreshTemplateList(context);
      await loadNewTemplate(context);
      context.hasExplicitTemplate = false;
      context.commitTrackedSelectValue(context.modalityEl);
    } catch (error) {
      context.revertTrackedSelectValue(context.modalityEl, previousModality);
      try {
        await context.refreshSchema();
        await refreshTemplateList(context, { silent: true });
      } catch {}
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  context.schemaEl.addEventListener('change', async () => {
    const previousSchemaVersion = context.getTrackedSelectValue(context.schemaEl);
    if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Switch schema version and discard them?')) {
      context.revertTrackedSelectValue(context.schemaEl, previousSchemaVersion);
      return;
    }
    try {
      context.btnDownload.disabled = true;
      context.btnSave.disabled = true;
      await refreshTemplateList(context);
      await loadNewTemplate(context);
      context.hasExplicitTemplate = false;
      context.commitTrackedSelectValue(context.schemaEl);
    } catch (error) {
      context.revertTrackedSelectValue(context.schemaEl, previousSchemaVersion);
      try {
        await context.refreshSchema();
        await refreshTemplateList(context, { silent: true });
      } catch {}
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  context.btnNew.addEventListener('click', async () => {
    if (context.hasUnsavedChanges() && !confirm('You have unsaved changes. Create a new blank template and discard them?')) {
      return;
    }

    const previousEditorState = context.captureEditorState();
    try {
      await loadNewTemplate(context);
      context.hasExplicitTemplate = true;
    } catch (error) {
      context.restoreEditorState(previousEditorState);
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  context.projectTemplateSelectEl.addEventListener('change', async () => {
    const previousEditorState = context.captureEditorState();
    if (context.projectTemplateSelectEl.value) {
      context.globalTemplateSelectEl.value = '';
      try {
        await loadSelectedTemplate(context);
      } catch (error) {
        context.restoreEditorState(previousEditorState);
        context.showAlert('danger', context.escapeHtml(error.message));
      }
    }
    context.updateLoadButtonState();
  });

  context.globalTemplateSelectEl.addEventListener('change', async () => {
    const previousEditorState = context.captureEditorState();
    if (context.globalTemplateSelectEl.value) {
      context.projectTemplateSelectEl.value = '';
      try {
        await loadSelectedTemplate(context);
      } catch (error) {
        context.restoreEditorState(previousEditorState);
        context.showAlert('danger', context.escapeHtml(error.message));
      }
    }
    context.updateLoadButtonState();
  });

  context.btnValidate.addEventListener('click', async () => {
    try {
      await validateCurrent(context);
    } catch (error) {
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  context.btnSavePersonal?.addEventListener('click', () => savePersonal(context));
  context.btnSave.addEventListener('click', async () => {
    try {
      await saveCurrent(context);
    } catch (error) {
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  context.btnDownload.addEventListener('click', async () => {
    try {
      await downloadCurrent(context);
    } catch (error) {
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });

  if (context.btnDelete) {
    context.btnDelete.addEventListener('click', async () => {
      try {
        await deleteCurrentTemplate(context);
      } catch (error) {
        context.showAlert('danger', context.escapeHtml(error.message));
      }
    });
  }

  window.addEventListener('prism-project-changed', async () => {
    const previousProjectPath = context.editorProjectContextPath;
    context.invalidateProjectContextRequests();
    const nextProjectPath = context.getCurrentProjectPath();
    try {
      await refreshTemplateList(context, { silent: true });
      context.handleProjectContextChange(previousProjectPath, nextProjectPath);
    } catch (error) {
      context.showAlert('danger', context.escapeHtml(error.message));
    }
  });
}

export async function initializeTemplateEditorSourceWorkflow(context) {
  await refreshSchemaVersions(context);
  await context.refreshSchema();
  await refreshTemplateList(context);
  context.projectTemplateSelectEl.value = '';
  context.globalTemplateSelectEl.value = '';
  context.updateLoadButtonState();
  await loadNewTemplate(context, { initial: true });
}