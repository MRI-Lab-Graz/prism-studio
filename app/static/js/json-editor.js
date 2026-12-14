const jsonEditorScriptUrl = document.currentScript?.src || window.location.href;

document.addEventListener('DOMContentLoaded', async function() {
    const jsonFileInput = document.getElementById('jsonFileInput');
    const jsonFileBtn = document.getElementById('jsonFileBtn');
    const newJsonBtn = document.getElementById('newJsonBtn');
    const uploadArea = document.getElementById('uploadArea');
    const fileOpenCard = document.getElementById('fileOpenCard');
    const editorSection = document.getElementById('editorSection');
    const editorFileName = document.getElementById('editorFileName');
    const alertContainer = document.getElementById('alertContainer');
    const openDifferentFileBtn = document.getElementById('openDifferentFileBtn');

    const sharedApiModuleUrl = new URL('./shared/api.js', jsonEditorScriptUrl).href;
    const pathPickerModuleUrl = new URL('./shared/path-picker.js', jsonEditorScriptUrl).href;
    // Not awaited here: nothing may be awaited before the listeners below are attached,
    // or a file chosen or a button clicked in that gap is silently lost.
    let findDuplicateKey;
    const duplicatesReady = import(new URL('./shared/json-duplicates.js', jsonEditorScriptUrl).href)
        .then(module => { findDuplicateKey = module.findDuplicateKey; });
    // JSON.parse keeps the last of two equal keys without a word: refuse instead.
    const parseJsonText = text => {
        const dup = findDuplicateKey(text);
        if (dup !== null) throw new Error(`the key "${dup}" appears twice in the same object`);
        return JSON.parse(text);
    };
    let sharedFetchWithApiFallbackPromise = null;
    let browseFileWithFallbackPromise = null;
    let browseSaveFileWithFallbackPromise = null;
    const projectRoot = (uploadArea?.dataset.projectRoot || '').trim();
    const KNOWN_PROJECT_FILE_TYPES = ['dataset_description', 'participants', 'samples'];
    const isKnownProjectFileType = fileType =>
        KNOWN_PROJECT_FILE_TYPES.includes(fileType) || fileType.startsWith('task-');

    // Check for autoload parameter (coming from project page e.g. ?autoload=participants&from=project)
    const urlParams = new URLSearchParams(window.location.search);
    const autoloadFile = urlParams.get('autoload');
    const fromProject = urlParams.get('from') === 'project';

    function loadSharedFetchWithApiFallback() {
        if (!sharedFetchWithApiFallbackPromise) {
            sharedFetchWithApiFallbackPromise = import(sharedApiModuleUrl).then(({ fetchWithApiFallback }) => {
                if (typeof fetchWithApiFallback !== 'function') {
                    throw new Error('Shared API helper is unavailable.');
                }
                return fetchWithApiFallback;
            });
        }
        return sharedFetchWithApiFallbackPromise;
    }

    async function fetchWithApiFallback(
        url,
        options = {},
        fallbackMessage = 'Cannot reach PRISM backend API. Please restart PRISM Studio and try again.'
    ) {
        const sharedFetchWithApiFallback = await loadSharedFetchWithApiFallback();
        return sharedFetchWithApiFallback(url, options, fallbackMessage);
    }

    function loadBrowseFileWithFallback() {
        if (!browseFileWithFallbackPromise) {
            browseFileWithFallbackPromise = import(pathPickerModuleUrl).then(({ browseFileWithFallback }) => {
                if (typeof browseFileWithFallback !== 'function') {
                    throw new Error('Shared path picker is unavailable.');
                }
                return browseFileWithFallback;
            });
        }
        return browseFileWithFallbackPromise;
    }

    function loadBrowseSaveFileWithFallback() {
        if (!browseSaveFileWithFallbackPromise) {
            browseSaveFileWithFallbackPromise = import(pathPickerModuleUrl).then(({ browseSaveFileWithFallback }) => {
                if (typeof browseSaveFileWithFallback !== 'function') {
                    throw new Error('Shared path picker is unavailable.');
                }
                return browseSaveFileWithFallback;
            });
        }
        return browseSaveFileWithFallbackPromise;
    }

    // Open file button: use the native/in-app file picker (starting in the current
    // project's folder). No custom `fallback` here -- omitting it lets the shared
    // picker fall back to its own in-app directory browser (which still honors
    // startPath) when a native dialog isn't available; only fall back to the plain
    // <input type="file"> if the picker module itself fails to load.
    jsonFileBtn.addEventListener('click', async () => {
        try {
            const browseFile = await loadBrowseFileWithFallback();
            const pickedPath = await browseFile(fetchWithApiFallback, {
                title: 'Select JSON file',
                confirmLabel: 'Use This File',
                extensions: '.json',
                projectJsonOnly: false,
                startPath: projectRoot
            });
            if (pickedPath) {
                await openJsonFileFromPath(pickedPath);
            }
        } catch (error) {
            console.warn('File picker unavailable, using browser file input:', error);
            jsonFileInput.click();
        }
    });

    // "Create New": start editing a blank JSON object. The real filename is
    // chosen later via the Save As dialog. Nothing is written to disk until then.
    newJsonBtn.addEventListener('click', async () => {
        await showJsonEditor({}, 'untitled.json');
    });

    // "Open different file" resets to the picker
    openDifferentFileBtn.addEventListener('click', () => {
        editorSection.style.display = 'none';
        fileOpenCard.style.display = 'block';
    });

    // File input change
    jsonFileInput.addEventListener('change', async function() {
        if (!jsonFileInput.files.length) return;
        await openJsonFile(jsonFileInput.files[0]);
        jsonFileInput.value = ''; // allow re-opening the same file
    });

    // Drag and drop support
    uploadArea.addEventListener('dragover', e => { e.preventDefault(); uploadArea.classList.add('dragover'); });
    uploadArea.addEventListener('dragleave', e => { e.preventDefault(); uploadArea.classList.remove('dragover'); });
    uploadArea.addEventListener('drop', async function(e) {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        const file = e.dataTransfer.files[0];
        if (file && file.name.toLowerCase().endsWith('.json')) {
            await openJsonFile(file);
        } else {
            showAlert('Please drop a .json file.', 'warning');
        }
    });

    async function openJsonFile(file) {
        try {
            const content = await file.text();
            await duplicatesReady;
            const jsonData = parseJsonText(content);
            await showJsonEditor(jsonData, file.name);
        } catch (e) {
            showAlert('Invalid JSON file: ' + e.message, 'danger');
        }
    }

    // Open a file the native/server picker resolved to an absolute path (read server-side).
    async function openJsonFileFromPath(path) {
        try {
            const response = await fetchWithApiFallback(`/editor/api/open-path?path=${encodeURIComponent(path)}`);
            const result = await response.json();
            if (!response.ok || !result.success) {
                showAlert(result.error || 'Could not open the selected file.', 'danger');
                return;
            }
            await showJsonEditor(result.data, result.filename);
        } catch (e) {
            showAlert('Error opening file: ' + e.message, 'danger');
        }
    }

    async function showJsonEditor(jsonData, fileName) {
        fileOpenCard.style.display = 'none';
        editorSection.style.display = 'block';
        editorFileName.textContent = fileName;
        await renderJSONForm(jsonData, fileName);
    }

    // Load a file by type from the current project via backend API
    async function loadFileFromProject(fileType) {
        try {
            const response = await fetchWithApiFallback(`/editor/api/file/${fileType}`);
            if (!response.ok) {
                showAlert(`File ${fileType}.json not found in current project.`, 'warning');
                return;
            }
            const result = await response.json();
            if (result.success) {
                await renderJSONForm(result.data, `${fileType}.json`);
                showAlert(`Loaded ${fileType}.json from project`, 'success');
            } else {
                showAlert(result.error || 'Failed to load file', 'danger');
            }
        } catch (error) {
            showAlert('Error loading file: ' + error.message, 'danger');
        }
    }

    // Collect the current form's edits back into a plain JSON object.
    // Shared by both "Save to Project" and "Download Copy".
    function collectFormJson(fileType) {
        let updatedJson;

        if (fileType === 'participants') {
            updatedJson = {};
            document.querySelectorAll('[data-json-path]').forEach(textarea => {
                const path = textarea.dataset.jsonPath;
                const raw = textarea.value;
                try {
                    let parsed;
                    if (raw.trim().startsWith('{') || raw.trim().startsWith('[')) parsed = parseJsonText(raw);
                    else if (raw === 'true' || raw === 'false') parsed = JSON.parse(raw);
                    else if (raw === 'null') parsed = null;
                    else if (!isNaN(raw) && raw !== '') parsed = Number(raw);
                    else parsed = raw;
                    const parts = path.split('.');
                    let cur = updatedJson;
                    for (let i = 0; i < parts.length - 1; i++) {
                        if (!cur[parts[i]]) cur[parts[i]] = {};
                        cur = cur[parts[i]];
                    }
                    cur[parts[parts.length - 1]] = parsed;
                } catch (e) {
                    showAlert(`Invalid value for "${path}": ${e.message}`, 'warning');
                }
            });
        } else {
            const editor = document.getElementById('jsonEditor');
            if (editor) {
                updatedJson = parseJsonText(editor.value);
            } else {
                showAlert('No data to save', 'warning');
                return null;
            }
        }

        return updatedJson;
    }

    // Known project file (dataset_description/participants/samples/task-*):
    // overwrite it in place (POST /editor/api/file/<type>).
    async function saveKnownProjectFile(fileType, fileName, updatedJson) {
        const response = await fetchWithApiFallback(`/editor/api/file/${fileType}`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(updatedJson),
        });
        const result = await response.json().catch(() => ({
            success: false,
            error: 'Server returned an invalid response.',
        }));

        if (!response.ok || !result.success) {
            showAlert(result.error || `Could not save ${fileName} to the project.`, 'danger');
            return;
        }

        showAlert(`Saved ${fileName} to the current project.`, 'success');
        if (Array.isArray(result.validation_errors) && result.validation_errors.length) {
            showAlert(
                `Saved, but validation found issues: ${result.validation_errors.join('; ')}`,
                'warning'
            );
        }
    }

    // New/custom file: ask where to put it (native Save As dialog, starting at
    // the project root -- e.g. to save under derivatives/), then write it there
    // (POST /editor/api/save-path).
    async function saveToChosenPath(fileName, updatedJson) {
        const browseSaveFile = await loadBrowseSaveFileWithFallback();
        const savePath = await browseSaveFile(fetchWithApiFallback, {
            title: `Choose where to save ${fileName}`,
            defaultName: fileName,
            startPath: projectRoot
        });
        if (!savePath) return;

        const response = await fetchWithApiFallback('/editor/api/save-path', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ path: savePath, data: updatedJson }),
        });
        const result = await response.json().catch(() => ({
            success: false,
            error: 'Server returned an invalid response.',
        }));

        if (!response.ok || !result.success) {
            showAlert(result.error || `Could not save ${fileName}.`, 'danger');
            return;
        }

        showAlert(`Saved to ${result.path || savePath}.`, 'success');
    }

    document.getElementById('saveToProjectBtn').addEventListener('click', async function() {
        const btn = this;
        try {
            const fileName = (window.currentFilePath || 'file.json').split('/').pop();
            const fileType = fileName.replace('.json', '');
            const updatedJson = collectFormJson(fileType);
            if (updatedJson === null) return;

            const originalHtml = btn.innerHTML;
            btn.disabled = true;
            btn.innerHTML = '<i class="fas fa-spinner fa-spin me-1"></i>Saving...';

            try {
                if (isKnownProjectFileType(fileType)) {
                    await saveKnownProjectFile(fileType, fileName, updatedJson);
                } else {
                    await saveToChosenPath(fileName, updatedJson);
                }
            } finally {
                btn.disabled = false;
                btn.innerHTML = originalHtml;
            }
        } catch (error) {
            showAlert('Error: ' + error.message, 'danger');
        }
    });

    // Download Copy: exports the edited JSON as a local file download only
    // (does not touch the project on disk).
    document.getElementById('saveBtn').addEventListener('click', async function() {
        try {
            const fileName = (window.currentFilePath || 'file.json').split('/').pop();
            const fileType = fileName.replace('.json', '');
            const updatedJson = collectFormJson(fileType);
            if (updatedJson === null) return;

            const blob = new Blob([JSON.stringify(updatedJson, null, 2)], { type: 'application/json' });
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = fileName;
            document.body.appendChild(a);
            a.click();
            document.body.removeChild(a);
            URL.revokeObjectURL(url);
            showAlert(`Downloaded: ${fileName}`, 'success');
        } catch (error) {
            showAlert('Error: ' + error.message, 'danger');
        }
    });

    // Render the JSON data as an editable form
    async function renderJSONForm(jsonData, filePath) {
        await duplicatesReady; // saving what is rendered here parses it again
        const formContainer = document.getElementById('formContainer');
        try {
            window.currentFilePath = filePath;
            window.currentFileData = jsonData;
            const fileName = filePath.split('/').pop();
            const fileType = fileName.replace('.json', '');

            const saveHint = document.getElementById('saveToProjectHint');
            if (saveHint) {
                saveHint.textContent = isKnownProjectFileType(fileType)
                    ? `"Save to Project" overwrites ${fileName} in the current project.`
                    : `"Save to Project" will ask where to save ${fileName} (starting from the project root).`;
            }

            formContainer.innerHTML = '';

            if (fileType === 'participants') {
                renderParticipantsForm(jsonData, fileName, formContainer);
            } else {
                // Generic textarea editor, with wrapped lines and JSON keys
                // highlighted (via a synced <pre> overlay, since a plain
                // <textarea> can't color individual characters).
                const jsonString = JSON.stringify(jsonData, null, 2);
                formContainer.innerHTML = `
                    <div class="mb-3">
                        <label for="jsonEditor" class="form-label">
                            <i class="fas fa-file-code me-2"></i>${fileName}
                        </label>
                        <style>
                            /* ID selectors, not a shared class: the page's .studio-theme
                               .form-control rule (specificity 0,2,0) would otherwise beat
                               a class-based override and silently swap the textarea back
                               to the UI's sans-serif font, throwing off the pixel-for-pixel
                               alignment this overlay depends on. */
                            #jsonEditorHighlight, #jsonEditor {
                                font-family: 'Courier New', monospace;
                                font-size: 13px;
                                line-height: 1.5;
                                white-space: pre-wrap;
                                overflow-wrap: break-word;
                                padding: 0.375rem 0.75rem;
                                border: 1px solid #ced4da;
                                border-radius: 0.375rem;
                                box-sizing: border-box;
                                margin: 0;
                            }
                            #jsonEditorHighlight {
                                position: absolute;
                                inset: 0;
                                overflow: hidden;
                                pointer-events: none;
                                background: #fff;
                                border-color: transparent;
                                color: #212529;
                            }
                            #jsonEditorHighlight .json-key { color: #8250df; font-weight: 600; }
                            #jsonEditor {
                                position: relative;
                                background: transparent;
                                color: transparent;
                                caret-color: #212529;
                            }
                        </style>
                        <div style="position:relative;">
                            <pre id="jsonEditorHighlight" aria-hidden="true"></pre>
                            <textarea id="jsonEditor" class="form-control" rows="25" spellcheck="false"></textarea>
                        </div>
                        <small class="text-muted d-block mt-2">
                            <i class="fas fa-info-circle me-1"></i>
                            Edit the JSON — click Save / Download when done.
                            <span style="color:#8250df;font-weight:600;">Keys</span> are highlighted for reference.
                        </small>
                    </div>
                `;
                const jsonEditor = document.getElementById('jsonEditor');
                const jsonEditorHighlight = document.getElementById('jsonEditorHighlight');
                jsonEditor.value = jsonString;
                setupJsonEditorKeyHighlight(jsonEditor, jsonEditorHighlight);
                showAlert(`Loaded: ${fileName}`, 'success');
            }
        } catch (error) {
            formContainer.innerHTML = `
                <div class="alert alert-danger">
                    <i class="fas fa-exclamation-circle me-2"></i>Error rendering form: ${error.message}
                </div>`;
        }
    }

    // Participants.json — nested collapsible key/value form
    function renderParticipantsForm(jsonData, fileName, formContainer) {
        formContainer.innerHTML = `
            <div class="mb-3">
                <h5>${fileName}</h5>
                <p class="text-muted small">Edit JSON values. All keys are fixed.</p>
                <div id="participantsContainer"></div>
            </div>
        `;
        const container = document.getElementById('participantsContainer');

        function buildNestedForm(obj, parentKey = '', depth = 0) {
            const wrapper = document.createElement('div');
            Object.entries(obj).forEach(([key, value]) => {
                const fieldDiv = document.createElement('div');
                fieldDiv.className = 'mb-1';
                fieldDiv.style.paddingLeft = (depth * 15) + 'px';

                if (typeof value === 'object' && value !== null && !Array.isArray(value)) {
                    const headerDiv = document.createElement('div');
                    headerDiv.className = 'd-flex align-items-center gap-2';
                    headerDiv.style.cssText = 'cursor:pointer;user-select:none;padding:0.25rem 0;';

                    const toggleBtn = document.createElement('i');
                    toggleBtn.className = 'fas fa-chevron-right';
                    toggleBtn.style.cssText = 'font-size:11px;color:#666;min-width:12px;text-align:center;';

                    const keyLabel = document.createElement('label');
                    keyLabel.className = 'form-label mb-0';
                    keyLabel.style.cssText = `font-weight:${depth === 0 ? '600' : 'normal'};font-size:${depth === 0 ? '13px' : '12px'};cursor:pointer;`;
                    keyLabel.textContent = key;

                    headerDiv.appendChild(toggleBtn);
                    headerDiv.appendChild(keyLabel);
                    fieldDiv.appendChild(headerDiv);

                    const contentDiv = document.createElement('div');
                    contentDiv.style.cssText = 'display:none;border-left:1px solid #dee2e6;margin-left:6px;padding-left:10px;margin-top:0.25rem;';
                    contentDiv.appendChild(buildNestedForm(value, `${parentKey}${key}.`, depth + 1));
                    fieldDiv.appendChild(contentDiv);

                    headerDiv.addEventListener('click', () => {
                        const isHidden = contentDiv.style.display === 'none';
                        contentDiv.style.display = isHidden ? 'block' : 'none';
                        toggleBtn.className = isHidden ? 'fas fa-chevron-down' : 'fas fa-chevron-right';
                        toggleBtn.style.color = isHidden ? '#0d6efd' : '#666';
                    });
                } else {
                    const labelDiv = document.createElement('div');
                    labelDiv.className = 'mb-1';
                    const keyLabel = document.createElement('label');
                    keyLabel.className = 'form-label mb-1';
                    keyLabel.style.cssText = 'font-size:12px;font-weight:500;';
                    keyLabel.textContent = key;
                    labelDiv.appendChild(keyLabel);
                    fieldDiv.appendChild(labelDiv);

                    const textarea = document.createElement('textarea');
                    textarea.className = 'form-control form-control-sm';
                    textarea.style.cssText = "font-family:'Courier New',monospace;font-size:11px;";
                    if (Array.isArray(value)) {
                        textarea.rows = 2;
                        textarea.style.whiteSpace = 'pre';
                        textarea.value = JSON.stringify(value, null, 2);
                    } else {
                        textarea.rows = (typeof value === 'string' && value.length > 50) ? 2 : 1;
                        textarea.value = value === null ? 'null' : String(value);
                    }
                    textarea.dataset.jsonPath = `${parentKey}${key}`;
                    fieldDiv.appendChild(textarea);
                }

                wrapper.appendChild(fieldDiv);
            });
            return wrapper;
        }

        Object.entries(jsonData).forEach(([colKey, colValue]) => {
            const section = document.createElement('div');
            section.className = 'mb-4 p-3 rounded';
            section.style.cssText = 'background-color:#f8f9fa;border:1px solid #dee2e6;';
            const header = document.createElement('h6');
            header.className = 'mb-3';
            header.style.cssText = 'font-weight:bold;color:#212529;';
            header.textContent = colKey;
            section.appendChild(header);
            section.appendChild(buildNestedForm(colValue, `${colKey}.`, 0));
            container.appendChild(section);
        });

        showAlert(`Loaded: ${fileName}`, 'info');
    }

    // Colors JSON keys in the read-only <pre> that sits behind the (text-transparent)
    // raw-editor textarea, and keeps it in sync as the user types/scrolls.
    function setupJsonEditorKeyHighlight(textarea, pre) {
        function escapeHtml(str) {
            return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
        }
        function refresh() {
            const escaped = escapeHtml(textarea.value);
            pre.innerHTML = escaped.replace(/("(?:[^"\\]|\\.)*")(\s*:)/g, '<span class="json-key">$1</span>$2') + '\n';
            pre.scrollTop = textarea.scrollTop;
            pre.scrollLeft = textarea.scrollLeft;
        }
        textarea.addEventListener('input', refresh);
        textarea.addEventListener('scroll', refresh);
        refresh();
    }

    function showAlert(message, type = 'info') {
        const icons = { success: 'check-circle', danger: 'exclamation-circle', warning: 'exclamation-triangle', info: 'info-circle' };
        const alert = document.createElement('div');
        alert.className = `alert alert-${type} alert-dismissible fade show`;
        alert.role = 'alert';
        // message may echo file content (e.g. a JSON parse error): text only, never HTML.
        alert.innerHTML = `<i class="fas fa-${icons[type] || 'info-circle'} me-2"></i><span class="alert-message"></span><button type="button" class="btn-close" data-bs-dismiss="alert"></button>`;
        alert.querySelector('.alert-message').textContent = message;
        alertContainer.appendChild(alert);
        if (type !== 'danger') setTimeout(() => { if (alert.parentNode) alert.remove(); }, 5000);
    }

    if (fromProject && autoloadFile) {
        fileOpenCard.style.display = 'none';
        editorSection.style.display = 'block';
        editorFileName.textContent = autoloadFile + '.json';
        await loadFileFromProject(autoloadFile);
    }
});
