/**
 * Recipe Builder – interactive recipe authoring UI.  v2
 *
 * State:
 *   state.allItems        – all item IDs from selected template (string[])
 *   state.inverted        – Set of items that are reverse-coded (global, across all scales)
 *   state.invertMin/Max   – inversion scale range
 *   state.selectedItems   – Set of items checked in pool (multi-select)
 *   state.currentVariation– "" for default, or a VersionedScores key
 *   state.scales          – { [variation]: Scale[] }
 *
 * Scale: { id, name, method, description, items: string[] }
 *
 * Items are EXCLUSIVE per variation: once placed in any scale of the
 * current variation they disappear from the pool.  Removing a chip
 * returns the item to the pool.
 */

'use strict';

const recipeBuilderScriptUrl = document.currentScript?.src || window.location.href;

function _escHtml(s) {
    return String(s || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

document.addEventListener('DOMContentLoaded', function () {

    const sharedApiModuleUrl = new URL('./shared/api.js', recipeBuilderScriptUrl).href;
    let sharedFetchWithApiFallbackPromise = null;

    // Pure Invert-scale resolution logic (see modules/recipe-builder/
    // scale-fallback.js for why it must never fabricate a range). Fail
    // closed -- "no detected range" -- rather than reintroducing the old
    // hardcoded-1-7 bug, in the unlikely case a caller runs before this
    // dynamic import resolves.
    let resolveInvertScale = () => null;
    let buildInvertTransform = (items) => ({ transform: null, itemsWithoutRange: items || [] });
    import(new URL('./modules/recipe-builder/scale-fallback.js', recipeBuilderScriptUrl).href)
        .then(mod => {
            resolveInvertScale = mod.resolveInvertScale;
            buildInvertTransform = mod.buildInvertTransform;
        })
        .catch(() => {});

    // Plain-language missing-data rules (see modules/recipe-builder/missing-data.js).
    // Awaited before a recipe is imported, so a saved Missing/MinValid can never
    // be read with the wrong (default) rules and then dropped on save.
    let POLICY, MISSING_MEANING, policyFromScore, applyPolicyToScore,
        describeMissingHandling, describeReverseCoding, describeIrv, defaultPolicyFor;
    const missingDataReady = import(
        new URL('./modules/recipe-builder/missing-data.js', recipeBuilderScriptUrl).href
    ).then(mod => {
        ({
            POLICY, MISSING_MEANING, policyFromScore, applyPolicyToScore,
            describeMissingHandling, describeReverseCoding, describeIrv, defaultPolicyFor,
        } = mod);
    });

    // Per-language score Label (modules/recipe-builder/score-label.js).
    let buildLabel, labelInputsFromScore, labelProblem;
    const scoreLabelReady = import(
        new URL('./modules/recipe-builder/score-label.js', recipeBuilderScriptUrl).href
    ).then(mod => {
        ({ buildLabel, labelInputsFromScore, labelProblem } = mod);
    });

    // What the modality list says: failed vs. empty (modules/recipe-builder/modality-state.js).
    let modalityListState, modalityOptions;
    const modalityStateReady = import(
        new URL('./modules/recipe-builder/modality-state.js', recipeBuilderScriptUrl).href
    ).then(mod => {
        ({ modalityListState, modalityOptions } = mod);
    });
    let modalityState = { text: '', disabled: false };

    // Assembles the saved JSON on top of the loaded recipe so nothing the builder
    // does not edit is lost (modules/recipe-builder/recipe-merge.js).
    let buildRecipe, metadataFieldText, splitIrvScore;
    // Formula scores and Transforms.Derived (modules/recipe-builder/formula-score.js).
    let scoreLockReasons, scoreHasFormula, derivedToEntry, derivedForSave, DERIVED_METHODS,
        insertAtCursor, addItemOnce, debounce, latest, mountChipArea;
    const formulaScoreReady = Promise.all([
        import(new URL('./modules/recipe-builder/formula-score.js', recipeBuilderScriptUrl).href),
        import(new URL('./modules/projects/chip-list.js', recipeBuilderScriptUrl).href),
    ]).then(([mod, chips]) => {
        ({ scoreLockReasons, scoreHasFormula, derivedToEntry, derivedForSave, DERIVED_METHODS,
            insertAtCursor, addItemOnce, debounce, latest } = mod);
        ({ mountChipArea } = chips);
        document.getElementById('rbAddDerivedBtn')?.removeAttribute('disabled');
    });
    const recipeMergeReady = import(
        new URL('./modules/recipe-builder/recipe-merge.js', recipeBuilderScriptUrl).href
    ).then(mod => {
        ({ buildRecipe, metadataFieldText, splitIrvScore } = mod);
    });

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

    // Reads a picked recipe file (modules/recipe-builder/recipe-file.js).
    let parseRecipeFile;
    const recipeFileReady = import(
        new URL('./modules/recipe-builder/recipe-file.js', recipeBuilderScriptUrl).href
    ).then(mod => {
        ({ parseRecipeFile } = mod);
    });

    const root = document.getElementById('recipeBuilderRoot');
    if (!root) return;

    // ── Element refs ──────────────────────────────────────────────────────
    const modalityPicker     = document.getElementById('rbModalityPicker');
    const surveyPicker       = document.getElementById('rbSurveyPicker');
    const includeGlobalToggle= document.getElementById('rbIncludeGlobal');
    const importRecipeBtn    = document.getElementById('rbImportRecipeBtn');
    const importRecipeFile   = document.getElementById('rbImportRecipeFile');
    const importStatus       = document.getElementById('rbImportStatus');
    const variationRow       = document.getElementById('rbVariationRow');
    const variationSelect    = document.getElementById('rbVariationSelect');
    const addVariationBtn    = document.getElementById('rbAddVariationBtn');
    const removeVariationBtn = document.getElementById('rbRemoveVariationBtn');
    const inversionBox        = document.getElementById('rbInversionBox');
    const inversionToggle    = document.getElementById('rbInversionToggle');
    const inversionBody      = document.getElementById('rbInversionBody');
    const infoLangWrap       = document.getElementById('rbInfoLangWrap');
    const infoLangSelect     = document.getElementById('rbInfoLangSelect');
    const invertScaleDisplay = document.getElementById('rbScaleRangeDisplay');
    const invertSearch       = document.getElementById('rbInvertSearch');
    const invertClearBtn     = document.getElementById('rbInvertClearBtn');
    const invertItemList     = document.getElementById('rbInvertItemList');
    const invertedCountBadge = document.getElementById('rbInvertedCount');
    const builderArea        = document.getElementById('rbBuilderArea');
    const itemList           = document.getElementById('rbItemList');
    const itemCount          = document.getElementById('rbItemCount');
    const itemSearch         = document.getElementById('rbItemSearch');
    const selectionHint      = document.getElementById('rbSelectionHint');
    const selectAllBtn       = document.getElementById('rbSelectAllBtn');
    const scaleCanvas        = document.getElementById('rbScaleCanvas');
    const addScaleBtn        = document.getElementById('rbAddScaleBtn');
    const saveBtn            = document.getElementById('rbSaveBtn');
    const previewBtn         = document.getElementById('rbPreviewBtn');
    const statusEl           = document.getElementById('rbStatus');
    const emptyState         = document.getElementById('rbEmptyState');
    const emptyStateText     = emptyState ? emptyState.querySelector('.rb-empty-text') : null;
    const compatibilityNotice= document.getElementById('rbCompatibilityNotice');

    const jsonModal          = new bootstrap.Modal(document.getElementById('rbJsonModal'));
    const jsonPreview        = document.getElementById('rbJsonPreview');
    const copyJsonBtn        = document.getElementById('rbCopyJsonBtn');

    const variationModal     = new bootstrap.Modal(document.getElementById('rbVariationModal'));
    const variationNameInput = document.getElementById('rbVariationName');
    const variationConfirmBtn= document.getElementById('rbVariationConfirmBtn');

    const scaleNameModal     = new bootstrap.Modal(document.getElementById('rbScaleNameModal'));
    const scaleNameInput     = document.getElementById('rbScaleNameInput');
    const scaleNameConfirm   = document.getElementById('rbScaleNameConfirmBtn');

    // ── State ─────────────────────────────────────────────────────────────
    let projectPath  = (window.currentProjectPath || root.dataset.currentProjectPath || '').trim();
    let selectedTask = '';
    let surveyListRequestToken = 0;
    let loadRequestToken = 0;

    const state = {
        allItems:         [],           // string[]
        participantVariables: [],       // participants.tsv columns, offered in formulas
        inverted:         new Set(),    // globally reverse-coded item IDs
        invertMin:        null,          // null until a range is detected -- never a fabricated default
        invertMax:        null,
        scaleRanges:      {},           // { [variantId]: {min, max} } — auto-detected from template
        itemRanges:       {},           // { itemId: { "": {min,max}, variantId: {min,max} } }
        itemDescriptions: {},           // { itemId: "full question text" }
        itemDescriptionsI18n: {},       // { itemId: { lang: "question text" } }
        itemDescriptionLanguages: [],    // language keys available in template descriptions
        itemInfoLanguage: '',            // selected language key for hover info
        loadedRecipe:     null,         // the saved recipe as loaded (null for a new one)
        derived:          null,         // Transforms.Derived entries; null = not loaded, saved as loaded
        selectedItems:    new Set(),    // items checked in the item pool
        activeScaleId:    null,         // id of the currently focused scale card (or null)
        expandedScaleIds: new Set(),    // scale cards manually expanded for visual comparison
        currentVariation: '',
        scales:           { '': [] },   // { [variation]: Scale[] }
    };

    let _idCounter = 0;
    function newId() { return ++_idCounter; }
    function cloneJson(value) { return structuredClone(value || {}); }


    async function fetchWithApiFallback(
        url,
        options = {},
        fallbackMessage = 'Cannot reach PRISM backend API. Please restart PRISM Studio and try again.'
    ) {
        const sharedFetchWithApiFallback = await loadSharedFetchWithApiFallback();
        return sharedFetchWithApiFallback(url, options, fallbackMessage);
    }

    async function parseApiJsonResponse(response, defaultMessage) {
        let payload = null;
        try {
            payload = await response.json();
        } catch (_error) {
            payload = null;
        }

        if (!response.ok) {
            const error = new Error((payload && payload.error) ? payload.error : defaultMessage);
            error.payload = payload;
            throw error;
        }

        return payload || {};
    }

    // ── Helpers ───────────────────────────────────────────────────────────
    function getCurrentProjectPath() {
        if (typeof window.resolveCurrentProjectPath === 'function') {
            return String(window.resolveCurrentProjectPath() || '').trim();
        }
        if (typeof window.currentProjectPath === 'string') {
            return window.currentProjectPath.trim();
        }
        return String(projectPath || root.dataset.currentProjectPath || '').trim();
    }

    function resolveProjectPath() {
        projectPath = getCurrentProjectPath();
        return projectPath;
    }

    function selectedModality() {
        return String((modalityPicker && modalityPicker.value) || '').trim().toLowerCase();
    }

    function selectedInfoKey() {
        return selectedModality() === 'biometrics' ? 'Biometrics' : 'Survey';
    }

    function selectedTaskKey() {
        return selectedModality() === 'biometrics' ? 'BiometricName' : 'TaskName';
    }

    function modalityTemplateLabel() {
        return selectedModality() || 'modality';
    }

    function updateEmptyStateCopy() {
        if (!emptyStateText) return;
        emptyStateText.textContent =
            'Select a ' + modalityTemplateLabel() + ' template above to start building a recipe.';
    }

    function resetBuilderState() {
        selectedTask = '';
        state.allItems = [];
        state.inverted = new Set();
        state.invertMin = null;
        state.invertMax = null;
        state.scaleRanges = {};
        state.itemRanges = {};
        state.itemDescriptions = {};
        state.itemDescriptionsI18n = {};
        state.itemDescriptionLanguages = [];
        state.itemInfoLanguage = '';
        state.loadedRecipe = null;
        state.derived = null;
        renderDerivedSection();
        document.getElementById('rbIncludeIrv').checked = false;
        state.selectedItems = new Set();
        state.activeScaleId = null;
        state.expandedScaleIds = new Set();
        state.currentVariation = '';
        state.scales = { '': [] };

        surveyPicker.value = '';
        itemList.innerHTML = '';
        scaleCanvas.innerHTML = '';
        itemCount.textContent = '0';
        selectionHint.textContent = '';
        statusEl.innerHTML = '';
        compatibilityNotice.style.display = 'none';
        compatibilityNotice.innerHTML = '';
        document.getElementById('rbMetaName').value = '';
        document.getElementById('rbMetaDesc').value = '';
        document.getElementById('rbMetaCitation').value = '';
        const metaNote = document.getElementById('rbMetaFromTemplate');
        if (metaNote) metaNote.classList.add('d-none');
        resetVariationSelect();
        setInversionExpanded(false);
        renderInversionBox();
        showBuilderArea(false);
        updateEmptyStateCopy();
    }

    function showStatus(msg, type = 'success') {
        statusEl.innerHTML = `<div class="alert alert-${type} py-1 px-2 small">${msg}</div>`;
        if (type === 'success') setTimeout(() => { statusEl.innerHTML = ''; }, 10000);
    }

    function normalizeLang(value) {
        return String(value || '').trim().toLowerCase();
    }

    function languageBase(value) {
        return normalizeLang(value).split(/[-_]/)[0] || '';
    }

    function findBestLanguageMatch(candidates, desired) {
        if (!Array.isArray(candidates) || candidates.length === 0) return '';
        const target = normalizeLang(desired);
        if (!target) return '';

        let exact = candidates.find(lang => normalizeLang(lang) === target);
        if (exact) return exact;

        const targetBase = languageBase(target);
        if (!targetBase) return '';
        exact = candidates.find(lang => languageBase(lang) === targetBase);
        return exact || '';
    }

    function configureItemInfoLanguageSelector(templateLanguageHint) {
        if (!infoLangWrap || !infoLangSelect) return;

        const languages = (state.itemDescriptionLanguages || [])
            .map(lang => String(lang || '').trim())
            .filter(Boolean);
        const uniqueLanguages = [...new Set(languages)];

        infoLangSelect.innerHTML = '';

        if (uniqueLanguages.length <= 1) {
            infoLangWrap.style.display = 'none';
            state.itemInfoLanguage = uniqueLanguages[0] || '';
            return;
        }

        uniqueLanguages.forEach(lang => {
            const opt = document.createElement('option');
            opt.value = lang;
            opt.textContent = lang.toUpperCase();
            infoLangSelect.appendChild(opt);
        });

        const preferred =
            findBestLanguageMatch(uniqueLanguages, state.itemInfoLanguage) ||
            findBestLanguageMatch(uniqueLanguages, String(templateLanguageHint || '').split(/[;,\s]+/)[0]) ||
            findBestLanguageMatch(uniqueLanguages, 'en') ||
            uniqueLanguages[0];

        state.itemInfoLanguage = preferred;
        infoLangSelect.value = preferred;
        infoLangWrap.style.display = '';
    }

    function resolveItemDescription(itemId) {
        const perLanguage = state.itemDescriptionsI18n[itemId];
        if (perLanguage && typeof perLanguage === 'object') {
            const entries = Object.entries(perLanguage)
                .filter(([lang, text]) => String(lang || '').trim() && String(text || '').trim());

            if (entries.length > 0) {
                const selected = state.itemInfoLanguage;
                if (selected) {
                    const exact = entries.find(([lang]) => normalizeLang(lang) === normalizeLang(selected));
                    if (exact) return String(exact[1] || '').trim();

                    const selectedBase = languageBase(selected);
                    const baseMatch = entries.find(([lang]) => languageBase(lang) === selectedBase);
                    if (baseMatch) return String(baseMatch[1] || '').trim();
                }

                const english = entries.find(([lang]) => normalizeLang(lang) === 'en');
                if (english) return String(english[1] || '').trim();

                return String(entries[0][1] || '').trim();
            }
        }
        return String(state.itemDescriptions[itemId] || '').trim();
    }

    function allScales() {
        return Object.values(state.scales).flat();
    }

    function currentActiveScale() {
        return state.activeScaleId != null
            ? currentScales().find(s => s.id === state.activeScaleId) || null
            : null;
    }

    function lockedScales() {
        return allScales().filter(scale => scale.isLocked);
    }

    function renderCompatibilityNotice() {
        if (!compatibilityNotice) return;
        const locked = lockedScales();
        if (!locked.length) {
            compatibilityNotice.style.display = 'none';
            compatibilityNotice.innerHTML = '';
            return;
        }

        const count = locked.length;
        compatibilityNotice.innerHTML =
            `<i class="fas fa-lock me-2"></i>${count} score${count === 1 ? '' : 's'} ` +
            `use advanced recipe fields that are read-only in Recipe Builder. ` +
            `They will be preserved unchanged when you save.`;
        compatibilityNotice.style.display = '';
    }

    // ── "What happens when this recipe runs" ───────────────────────────────
    function renderRunSummary() {
        const box = document.getElementById('rbRunSummary');
        if (!box || !describeMissingHandling) return;   // module not loaded yet

        const inverted = [...state.inverted];
        const { itemsWithoutRange } = buildInvertTransform(inverted, getItemRange);
        const scales = currentScales();

        const scaleRows = scales.length === 0
            ? '<li class="text-muted">No scores yet: add a scale to see how it treats missing answers.</li>'
            : scales.map(scale =>
                '<li><code>' + _escHtml(scale.name || 'unnamed scale') + '</code> (' +
                _escHtml(scale.method) + ' of ' + scale.items.length + ' item' +
                (scale.items.length === 1 ? '' : 's') + '): ' +
                _escHtml(describeMissingHandling({
                    method: scale.method,
                    itemCount: scale.items.length,
                    policy: scale.policy,
                    minValid: scale.minValid,
                })) + '</li>'
            ).join('');

        const irvOn = document.getElementById('rbIncludeIrv')?.checked;
        const irvRow = irvOn
            ? '<li><strong>Response variability (IRV):</strong> ' + _escHtml(describeIrv(state.allItems.length)) + '</li>'
            : '';

        box.innerHTML =
            '<ul class="ps-3 mb-0">' +
            '<li><strong>Your data:</strong> the raw responses are never changed. ' +
            'Scores are written to a separate <em>derivatives</em> folder each time you create outputs.</li>' +
            '<li><strong>Reverse coding:</strong> ' +
            _escHtml(describeReverseCoding(inverted, itemsWithoutRange)) + '</li>' +
            '<li><strong>Missing answers:</strong> ' + _escHtml(MISSING_MEANING) + '<ul class="ps-3">' +
            scaleRows + '</ul></li>' +
            irvRow +
            '</ul>';
    }

    /** Items assigned to any scale in the current variation. */
    function assignedItems() {
        const s = new Set();
        (state.scales[state.currentVariation] || []).forEach(sc => sc.items.forEach(it => s.add(it)));
        return s;
    }

    /** Items available in the pool, optionally filtered.
     *  When a scale is active, items already in that scale are hidden.
     *  If no scale is active, all items are shown. */
    function poolItems(filter) {
        const lc = (filter || '').toLowerCase();
        const activeScale = currentActiveScale();
        const excluded = activeScale ? new Set(activeScale.items) : new Set();
        return state.allItems.filter(it => !excluded.has(it) && (!lc || it.toLowerCase().includes(lc)));
    }

    function currentScales() {
        const v = state.currentVariation;
        if (!state.scales[v]) state.scales[v] = [];
        return state.scales[v];
    }

    function showBuilderArea(visible) {
        if (visible) {
            builderArea.style.removeProperty('display');
            inversionBox.style.removeProperty('display');
            variationRow.style.removeProperty('display');
            emptyState.style.display = 'none';
        } else {
            builderArea.style.setProperty('display', 'none', 'important');
            inversionBox.style.display = 'none';
            variationRow.style.setProperty('display', 'none', 'important');
            emptyState.style.display = '';
        }
    }

    // ── Modality picker: the project's modalities (data or templates), from the backend ──
    async function loadModalities(carried) {
        await modalityStateReady;
        const path = resolveProjectPath();
        const keep = carried || modalityPicker.value;
        let modalities = [];
        if (path) {
            try {
                const response = await fetchWithApiFallback('/api/recipe-builder/modalities?dataset_path=' + encodeURIComponent(path));
                modalities = (await parseApiJsonResponse(response, 'Failed to load modalities.')).modalities || [];
            } catch (_error) {
                modalities = null; // shown as a failure, not as an empty project
            }
        }
        modalityState = modalityListState(modalities, !!path);
        const options = path ? modalityOptions(modalities || [], carried) : [];
        modalityPicker.innerHTML = '';
        options.forEach(m => {
            const opt = document.createElement('option');
            opt.value = m.value;
            opt.textContent = m.label;
            modalityPicker.appendChild(opt);
        });
        if (modalityState.disabled && !options.length) {
            const opt = document.createElement('option');
            opt.value = '';
            opt.textContent = modalityState.text;
            opt.disabled = true;
            opt.selected = true;
            modalityPicker.appendChild(opt);
        }
        modalityPicker.disabled = modalityState.disabled && !options.length;
        if (options.some(m => m.value === keep)) modalityPicker.value = keep;
    }

    async function reloadAll() {
        await loadModalities();
        await loadSurveyList();
    }

    // ── Survey picker ─────────────────────────────────────────────────────
    async function loadSurveyList() {
        const path = resolveProjectPath();
        const modality = selectedModality();
        const modalityLabel = modalityTemplateLabel();
        if (!path) {
            surveyPicker.innerHTML = '<option value="" disabled selected>— no project loaded —</option>';
            return;
        }
        if (!modalityPicker.value) {
            surveyPicker.innerHTML = '';
            const note = document.createElement('option');
            note.value = '';
            note.textContent = modalityState.text;
            note.disabled = true;
            note.selected = true;
            surveyPicker.appendChild(note);
            return;
        }
        const includeGlobal = includeGlobalToggle && includeGlobalToggle.checked ? '&include_global=1' : '';
        const modalityQuery = '&modality=' + encodeURIComponent(modality);
        const requestToken = ++surveyListRequestToken;

        surveyPicker.innerHTML = '<option value="" disabled selected>— loading ' + modalityLabel + ' templates —</option>';

        try {
            const response = await fetchWithApiFallback(
                '/api/recipe-builder/surveys?dataset_path=' + encodeURIComponent(path) + includeGlobal + modalityQuery
            );
            const data = await parseApiJsonResponse(response, 'Failed to load templates.');
            if (requestToken !== surveyListRequestToken) return;

            const surveys = data.surveys || [];
            surveyPicker.innerHTML = '';
            if (surveys.length === 0) {
                const opt = document.createElement('option');
                opt.value    = '';
                opt.textContent = '— no ' + modalityLabel + ' templates found in project library —';
                opt.disabled = true;
                opt.selected = true;
                surveyPicker.appendChild(opt);
            } else {
                const placeholder = document.createElement('option');
                placeholder.value       = '';
                placeholder.textContent = '— select a ' + modalityLabel + ' template —';
                surveyPicker.appendChild(placeholder);
                // Group by source if mixed
                const hasOfficial = surveys.some(s => s.source === 'official');
                const hasProject  = surveys.some(s => s.source === 'project');
                if (hasOfficial && hasProject) {
                    const projGroup = document.createElement('optgroup');
                    projGroup.label = 'Project library';
                    const offGroup  = document.createElement('optgroup');
                    offGroup.label  = 'Official library';
                    surveys.forEach(s => {
                        const opt = document.createElement('option');
                        opt.value       = s.task;
                        opt.textContent = s.task + '  (' + s.file + ')';
                        (s.source === 'official' ? offGroup : projGroup).appendChild(opt);
                    });
                    if (projGroup.children.length) surveyPicker.appendChild(projGroup);
                    if (offGroup.children.length)  surveyPicker.appendChild(offGroup);
                } else {
                    surveys.forEach(s => {
                        const opt = document.createElement('option');
                        opt.value       = s.task;
                        opt.textContent = s.task + '  (' + s.file + ')';
                        surveyPicker.appendChild(opt);
                    });
                }
            }
            // Do NOT auto-load — user must explicitly pick a template
        } catch (_error) {
            if (requestToken !== surveyListRequestToken) return;
            surveyPicker.innerHTML = '<option value="" disabled selected>— failed to load templates —</option>';
        }
    }

    surveyPicker.addEventListener('change', function () {
        loadRequestToken += 1;
        selectedTask = this.value;
        if (!selectedTask) { showBuilderArea(false); return; }
        loadItemsAndRecipe(selectedTask);
    });

    includeGlobalToggle && includeGlobalToggle.addEventListener('change', () => {
        surveyListRequestToken += 1;
        loadRequestToken += 1;
        resetBuilderState();
        loadSurveyList();
    });

    window.addEventListener('prism-project-changed', function () {
        surveyListRequestToken += 1;
        loadRequestToken += 1;
        projectPath = getCurrentProjectPath();
        resetBuilderState();
        reloadAll();
    });

    async function loadItemsAndRecipe(task) {
        const path = resolveProjectPath();
        const modality = selectedModality();
        const includeGlobal = includeGlobalToggle && includeGlobalToggle.checked ? '&include_global=1' : '';
        const modalityQuery = '&modality=' + encodeURIComponent(modality);
        const requestToken = ++loadRequestToken;

        // Immediately clear the builder to avoid stale state showing briefly
        showBuilderArea(false);
        scaleCanvas.innerHTML = '';
        itemList.innerHTML    = '';
        compatibilityNotice.style.display = 'none';
        compatibilityNotice.innerHTML = '';

        try {
            await Promise.all([missingDataReady, recipeMergeReady, formulaScoreReady, scoreLabelReady]);
            const [itemsResponse, recipeResponse] = await Promise.all([
                fetchWithApiFallback(
                    '/api/recipe-builder/items?task=' + encodeURIComponent(task) +
                    '&dataset_path=' + encodeURIComponent(path) + includeGlobal + modalityQuery
                ),
                fetchWithApiFallback(
                    '/api/recipe-builder/load?task=' + encodeURIComponent(task) +
                    '&dataset_path=' + encodeURIComponent(path) + modalityQuery
                ),
            ]);

            const [itemsData, recipeData] = await Promise.all([
                parseApiJsonResponse(itemsResponse, 'Failed to load recipe builder template items.'),
                parseApiJsonResponse(recipeResponse, 'Failed to load existing recipe.'),
            ]);

            if (requestToken !== loadRequestToken || task !== selectedTask) return;

            // Full state reset
            state.allItems         = itemsData.items || [];
            state.participantVariables = itemsData.participant_variables || [];
            state.inverted         = new Set();
            state.scaleRanges      = itemsData.scale_ranges || {};
            state.itemRanges       = itemsData.item_ranges  || {};
            state.itemDescriptions = itemsData.item_descriptions || {};
            state.itemDescriptionsI18n = itemsData.item_descriptions_i18n || {};
            state.itemDescriptionLanguages = itemsData.item_description_languages || [];
            state.itemInfoLanguage = '';
            state.selectedItems    = new Set();
            state.activeScaleId    = null;
            state.expandedScaleIds = new Set();
            state.currentVariation = '';
            state.scales           = { '': [] };
            _applyScaleForVariation('');

            // Clear metadata fields
            document.getElementById('rbMetaName').value     = '';
            document.getElementById('rbMetaDesc').value     = '';
            document.getElementById('rbMetaCitation').value = '';
            const metaFromTemplateNote = document.getElementById('rbMetaFromTemplate');
            if (metaFromTemplateNote) metaFromTemplateNote.classList.add('d-none');

            state.loadedRecipe = recipeData.recipe || null;

            // Import recipe BEFORE any rendering
            if (recipeData.recipe) {
                importRecipe(recipeData.recipe);
                showStatus('<i class="fas fa-file-import me-1"></i>Existing recipe loaded.', 'info');
            } else {
                statusEl.innerHTML = '';
                prefillMetadataFromTemplate(itemsData.template_metadata);
            }

            const missingRangeItems = itemsData.items_missing_ranges || [];
            if (missingRangeItems.length > 0) {
                const preview = missingRangeItems.slice(0, 5).join(', ');
                const more = missingRangeItems.length > 5 ? ', ...' : '';
                showStatus(
                    'Template warning: MinValue/MaxValue missing for ' +
                    missingRangeItems.length + ' item(s): ' +
                    _escHtml(preview + more) +
                    '. Reverse scoring may be unreliable for these items.',
                    'warning'
                );
            }

            // what the backend says about the template of a recipe not written yet (it wins over the above)
            if (!recipeData.recipe && (itemsData.warnings || []).length) {
                showStatus(itemsData.warnings.map(_escHtml).join('<br>'), 'warning');
            }

            configureItemInfoLanguageSelector(itemsData.template_language || '');

            // Now render with fully populated state
            resetVariationSelect();
            setInversionExpanded(state.inverted.size > 0);
            renderInversionBox();
            renderItemList();
            renderScaleCanvas();
            showBuilderArea(true);
        } catch (error) {
            if (requestToken !== loadRequestToken || task !== selectedTask) return;
            showStatus(_escHtml(error.message || 'Failed to load template data.'), 'danger');
        }
    }

    // A NEW recipe starts from what the template already says about the instrument
    // (an existing recipe keeps exactly its own values).
    function prefillMetadataFromTemplate(templateMetadata) {
        const values = templateMetadata || {};
        let filled = 0;
        [
            ['rbMetaName', 'name'],
            ['rbMetaDesc', 'description'],
            ['rbMetaCitation', 'citation'],
        ].forEach(([fieldId, key]) => {
            const value = String(values[key] || '').trim();
            if (!value) return;
            document.getElementById(fieldId).value = value;
            filled += 1;
        });
        const note = document.getElementById('rbMetaFromTemplate');
        if (note) note.classList.toggle('d-none', filled === 0);
    }

    // ── Import existing recipe ────────────────────────────────────────────
    function importRecipe(recipe) {
        const s = recipe.Biometrics || recipe.Survey || {};
        document.getElementById('rbMetaName').value     = metadataFieldText(s.Name);
        document.getElementById('rbMetaDesc').value     = metadataFieldText(s.Description);
        document.getElementById('rbMetaCitation').value = metadataFieldText(s.Citation);

        const inv = (recipe.Transforms || {}).Invert || {};
        // Scale range is auto-detected from the template — ignore recipe's stored Scale
        (inv.Items || []).forEach(it => state.inverted.add(it));
        state.derived = ((recipe.Transforms || {}).Derived || []).map(derivedToEntry);
        renderDerivedSection();

        const { scores: ownScores, hasIrv } = splitIrvScore(recipe.Scores);
        document.getElementById('rbIncludeIrv').checked = hasIrv;
        renderRunSummary();
        state.scales[''] = ownScores.map(scoreToScale);

        const vs = recipe.VersionedScores || {};
        Object.entries(vs).forEach(([key, scores]) => {
            state.scales[key] = scores.map(scoreToScale);
        });
    }

    function scoreToScale(score) {
        const rawScore = cloneJson(score);
        const method = String(rawScore.Method || 'mean').trim().toLowerCase() || 'mean';
        const { policy, minValid } = policyFromScore(rawScore);
        const lockReasons = scoreLockReasons(rawScore, method);

        return {
            id:          newId(),
            name:        rawScore.Name        || '',
            method:      method,
            description: rawScore.Description || '',
            label:       labelInputsFromScore(rawScore),
            formula:     rawScore.Formula     || '',
            items:       Array.isArray(rawScore.Items) ? [...rawScore.Items] : [],
            policy:      policy,
            minValid:    minValid,
            isLocked:    lockReasons.length > 0,
            lockReason:  lockReasons.join(' '),
            originalScore: rawScore,
        };
    }

    function clampScaleMinValid(scale) {
        if (!Number.isInteger(scale.minValid) || scale.minValid < 1) {
            scale.minValid = null;
            return;
        }
        if (scale.items.length > 0 && scale.minValid > scale.items.length) {
            scale.minValid = scale.items.length;
        }
    }

    function scaleToScore(scale) {
        // Read-only scores are saved exactly as they were loaded.
        if (scale.isLocked && scale.originalScore) return cloneJson(scale.originalScore);
        clampScaleMinValid(scale);
        let score = scale.originalScore ? cloneJson(scale.originalScore) : {};
        score.Name = scale.name;
        score.Method = scale.method;
        score.Items = [...scale.items];
        if (scoreHasFormula(score)) {
            score.Formula = scale.formula;
            // the formula engine leaves a score empty when an item is missing; Missing/MinValid stay as loaded
        } else {
            delete score.Formula;
            score = applyPolicyToScore(score, { policy: scale.policy, minValid: scale.minValid });
        }
        if (scale.description) score.Description = scale.description;
        else delete score.Description;
        const label = buildLabel(scale.label);
        if (label) score.Label = label;
        else delete score.Label;
        return score;
    }

    // ── Variation dropdown ────────────────────────────────────────────────
    function resetVariationSelect() {
        variationSelect.innerHTML = '';
        addVariationOption('', 'default');
        Object.keys(state.scales).filter(k => k !== '').forEach(k => addVariationOption(k, k));
        // Update DOM only, no re-render (caller will render after this)
        state.currentVariation = '';
        variationSelect.value  = '';
        removeVariationBtn.style.display = 'none';
    }

    function addVariationOption(key, label) {
        const opt       = document.createElement('option');
        opt.value       = key;
        opt.textContent = label;
        variationSelect.appendChild(opt);
    }

    function setActiveVariation(key) {
        state.currentVariation  = key;
        state.activeScaleId     = null;
        state.expandedScaleIds  = new Set();
        if (!state.scales[key]) state.scales[key] = [];
        variationSelect.value   = key;
        removeVariationBtn.style.display = key !== '' ? '' : 'none';
        state.selectedItems.clear();
        _applyScaleForVariation(key);
        renderInversionBox();
        setInversionExpanded(state.inverted.size > 0);
        renderItemList();
        renderScaleCanvas();
    }

    variationSelect.addEventListener('change', function () {
        setActiveVariation(this.value);
    });

    addVariationBtn.addEventListener('click', () => {
        variationNameInput.value = '';
        variationNameInput.classList.remove('is-invalid');
        variationModal.show();
        setTimeout(() => variationNameInput.focus(), 300);
    });

    variationConfirmBtn.addEventListener('click', () => {
        const name = variationNameInput.value.trim();
        if (!name || state.scales[name] !== undefined) {
            variationNameInput.classList.add('is-invalid');
            return;
        }
        state.scales[name] = [];
        addVariationOption(name, name);
        variationModal.hide();
        setActiveVariation(name);
    });

    document.getElementById('rbVariationModal').addEventListener('keydown', e => {
        if (e.key === 'Enter') variationConfirmBtn.click();
    });

    removeVariationBtn.addEventListener('click', () => {
        const key = state.currentVariation;
        if (!key) return;
        if (!confirm('Remove variation "' + key + '"?')) return;
        delete state.scales[key];
        const opt = variationSelect.querySelector('option[value="' + CSS.escape(key) + '"]');
        if (opt) opt.remove();
        setActiveVariation('');
    });

    // ── Inversion box ─────────────────────────────────────────────────────
    function setInversionExpanded(expanded) {
        inversionBody.classList.toggle('d-none', !expanded);
        inversionBox.classList.toggle('rb-scale-card--expanded', expanded);
        inversionToggle.setAttribute('aria-expanded', expanded ? 'true' : 'false');
        inversionToggle.title = expanded ? 'Hide inversion' : 'Show inversion';
    }
    inversionToggle.addEventListener('click', () => {
        setInversionExpanded(inversionToggle.getAttribute('aria-expanded') !== 'true');
    });

    function renderInversionBox() {
        const filter = (invertSearch ? invertSearch.value : '').toLowerCase();
        const items  = state.allItems.filter(it => !filter || it.toLowerCase().includes(filter));
        invertItemList.innerHTML = '';
        items.forEach(item => {
            const label = document.createElement('label');
            label.className = 'rb-invert-item' + (state.inverted.has(item) ? ' is-inverted' : '');
            label.title = itemTitle(item);

            const cb  = document.createElement('input');
            cb.type    = 'checkbox';
            cb.checked = state.inverted.has(item);
            cb.addEventListener('change', () => {
                if (cb.checked) state.inverted.add(item); else state.inverted.delete(item);
                label.classList.toggle('is-inverted', cb.checked);
                label.title = itemTitle(item);
                updateInvertedBadge();
                renderScaleCanvas(); // refresh chip colours
            });

            const text       = document.createElement('span');
            text.textContent = item;
            label.append(cb, text);
            invertItemList.appendChild(label);
        });
        updateInvertedBadge();
        renderRunSummary();
    }

    // Tooltip for any item: shows range; if inverted, shows the mapping.
    function itemTitle(itemId) {
        const parts = [];
        const description = resolveItemDescription(itemId);
        if (description) parts.push(description);
        const r = getItemRange(itemId);
        if (state.inverted.has(itemId)) parts.push(invertedTitle(itemId));
        else if (r) parts.push('Range: ' + r.min + '–' + r.max);
        return parts.join('\n');
    }

    function updateInvertedBadge() {
        if (invertedCountBadge) invertedCountBadge.textContent = state.inverted.size + ' inverted';
    }

    infoLangSelect && infoLangSelect.addEventListener('change', () => {
        state.itemInfoLanguage = infoLangSelect.value || '';
        renderInversionBox();
        renderItemList();
        renderScaleCanvas();
    });

    invertSearch  && invertSearch.addEventListener('input',  () => renderInversionBox());

    invertClearBtn.addEventListener('click', () => {
        state.inverted.clear();
        renderInversionBox();
        renderScaleCanvas();
    });

    function _updateScaleDisplay() {
        if (!invertScaleDisplay) return;
        // If items have varying ranges for this variation, show 'varies by item'
        const vid = state.currentVariation;
        const ranges = state.allItems.map(id => {
            const ir = state.itemRanges[id] || {};
            return ir[vid] || ir[''] || null;
        }).filter(Boolean);
        const unique = new Set(ranges.map(r => r.min + ',' + r.max));
        if (unique.size > 1) {
            invertScaleDisplay.textContent = 'varies by item';
        } else if (state.invertMin == null || state.invertMax == null) {
            invertScaleDisplay.textContent = 'unknown (no detected range)';
        } else {
            invertScaleDisplay.textContent = state.invertMin + ' – ' + state.invertMax;
        }
    }

    // Return the range for a specific item under the active variation.
    function getItemRange(itemId) {
        const vid = state.currentVariation;
        const ir  = state.itemRanges[itemId] || {};
        return ir[vid] || ir[''] || null;
    }

    // Build an inversion preview title for an item (e.g. "Inverted (1–5): 1→5, 2→4, ...").
    function invertedTitle(itemId) {
        const r = getItemRange(itemId);
        if (!r) return 'Inverted';
        const {min, max} = r;
        const steps = max - min;
        if (steps >= 1 && steps <= 10 && Number.isInteger(min) && Number.isInteger(max)) {
            const parts = [];
            for (let i = min; i <= max; i++) parts.push(i + '→' + (min + max - i));
            return 'Inverted (' + min + '–' + max + '): ' + parts.join(', ');
        }
        return 'Inverted (' + min + '–' + max + '): ' + min + '+' + max + '−value';
    }

    function _applyScaleForVariation(key) {
        const sr = resolveInvertScale(state.scaleRanges, key);
        // No hardcoded fallback: null means "no range was actually detected"
        // and must not be presented as though it were.
        state.invertMin = sr ? sr.min : null;
        state.invertMax = sr ? sr.max : null;
        _updateScaleDisplay();
    }

    // ── Item pool ─────────────────────────────────────────────────────────
    function renderItemList() {
        const filter  = itemSearch ? itemSearch.value : '';
        const visible = poolItems(filter);
        const activeScale = currentActiveScale();
        const isReadOnlyPool = Boolean(activeScale && activeScale.isLocked);

        // Remove selections that dropped out of the pool
        const poolSet = new Set(poolItems());
        state.selectedItems.forEach(it => { if (!poolSet.has(it)) state.selectedItems.delete(it); });
        if (isReadOnlyPool) state.selectedItems.clear();

        itemCount.textContent = visible.length;
        itemList.innerHTML    = '';
        selectAllBtn.disabled = isReadOnlyPool;

        // Hint when no scale is active
        if (state.activeScaleId == null && currentScales().length > 0) {
            const hint = document.createElement('li');
            hint.className = 'text-muted small fst-italic px-1 py-2';
            hint.textContent = 'Click a scale to filter available items.';
            itemList.appendChild(hint);
        } else if (isReadOnlyPool) {
            const hint = document.createElement('li');
            hint.className = 'text-muted small fst-italic px-1 py-2';
            hint.textContent = 'This score is read-only.';
            itemList.appendChild(hint);
        }

        visible.forEach(item => {
            const li        = document.createElement('li');
            li.className    = 'rb-item' + (state.selectedItems.has(item) ? ' rb-item--selected' : '');
            li.dataset.item = item;
            li.draggable    = !isReadOnlyPool;
            li.title        = itemTitle(item);

            const cb      = document.createElement('input');
            cb.type       = 'checkbox';
            cb.className  = 'rb-item-cb';
            cb.checked    = state.selectedItems.has(item);
            cb.disabled   = isReadOnlyPool;
            cb.addEventListener('change', e => {
                if (isReadOnlyPool) return;
                e.stopPropagation();
                if (cb.checked) state.selectedItems.add(item); else state.selectedItems.delete(item);
                li.classList.toggle('rb-item--selected', cb.checked);
                updateSelectionHint();
            });

            const name       = document.createElement('span');
            name.className   = 'rb-item-name';
            name.textContent = item;
            name.title       = itemTitle(item);

            // Clicking the row toggles the checkbox
            li.addEventListener('click', e => {
                if (isReadOnlyPool) return;
                if (e.target === cb) return;
                cb.checked = !cb.checked;
                cb.dispatchEvent(new Event('change'));
            });

            // Drag: carry selected set, or this single item if not selected
            li.addEventListener('dragstart', e => {
                if (isReadOnlyPool) {
                    e.preventDefault();
                    return;
                }
                const items = state.selectedItems.has(item) ? [...state.selectedItems] : [item];
                e.dataTransfer.setData('application/rb-items', JSON.stringify(items));
                e.dataTransfer.setData('text/plain', item);
                e.dataTransfer.effectAllowed = 'move';
            });

            li.append(cb, name);
            itemList.appendChild(li);
        });

        updateSelectionHint();
    }

    function updateSelectionHint() {
        if (currentActiveScale() && currentActiveScale().isLocked) {
            if (selectionHint) selectionHint.textContent = 'read-only';
            return;
        }
        const n = state.selectedItems.size;
        if (selectionHint) selectionHint.textContent = n > 0 ? n + ' selected' : '';
    }

    itemSearch  && itemSearch.addEventListener('input', () => {
        state.selectedItems.clear();
        renderItemList();
    });

    selectAllBtn.addEventListener('click', () => {
        const filter  = itemSearch ? itemSearch.value : '';
        const visible = poolItems(filter);
        const allSel  = visible.every(it => state.selectedItems.has(it));
        if (allSel) {
            visible.forEach(it => state.selectedItems.delete(it));
        } else {
            visible.forEach(it => state.selectedItems.add(it));
        }
        renderItemList();
    });

    // ── Formula box (text, item pull-down, example values, check line, rendered math) ──
    // Nothing here parses or evaluates a formula: the text goes to the backend and its answer is shown.
    const FORMULA_DEBOUNCE_MS = 300;

    function derivedNames() {
        return (state.derived || []).map(d => d.name).filter(Boolean);
    }

    async function postFormula(url, body) {
        const response = await fetchWithApiFallback(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        });
        return parseApiJsonResponse(response, 'Formula request failed.');
    }

    // One item picker: a pull-down of `options()` minus the chosen items, the chosen ones as green chips below.
    // `get()`/`set(items)` read and write the owner's item list; `onAdd(name)` runs after a pick.
    function mountItemPicker(picker, chips, { options, get, set, label = (name) => name, onAdd = () => {}, onChange = () => {} }) {
        const fill = () => {
            picker.innerHTML = '';
            const first = document.createElement('option');
            first.value = '';
            first.textContent = 'Add an item…';
            picker.appendChild(first);
            options().filter((name, i, all) => !get().includes(name) && all.indexOf(name) === i).forEach(name => {
                const opt = document.createElement('option');
                opt.value = name;
                opt.textContent = label(name);
                picker.appendChild(opt);
            });
        };
        const area = mountChipArea(chips, { onChange: (values) => { set([...values]); fill(); onChange(); } });
        picker.addEventListener('mousedown', fill); // options may have changed since the card was built
        picker.addEventListener('change', () => {
            const name = picker.value;
            if (!name) return;
            set(addItemOnce(get(), name));
            area.setValues(get());
            fill();
            onAdd(name);
            onChange();
        });
        fill();
        area.setValues(get());
        return fill;
    }

    function buildFormulaBox(scale) {
        const el = document.createElement('div');
        el.className = 'rb-formula-box mt-2';

        const textarea = document.createElement('textarea');
        textarea.className = 'form-control form-control-sm font-monospace';
        textarea.rows = 2;
        textarea.placeholder = '({LEFT_1}+{LEFT_2})/{RIGHT_1}';
        textarea.value = scale.formula || '';
        textarea.disabled = scale.isLocked;

        const picker = document.createElement('select');
        picker.className = 'form-select form-select-sm mt-1';
        picker.disabled = scale.isLocked;
        picker.setAttribute('aria-label', 'Insert an item into the formula');
        const chips = document.createElement('div');
        chips.className = 'mt-1';
        const fillPicker = mountItemPicker(picker, chips, {
            options: () => [...state.allItems, ...derivedNames(), ...state.participantVariables],
            label: (name) => (state.participantVariables.includes(name) ? name + ' (participant)' : name),
            get: () => scale.items,
            set: (items) => { scale.items = items; },
            onAdd: (name) => {
                const { text, cursor } = insertAtCursor(textarea.value, textarea.selectionStart, textarea.selectionEnd, name);
                textarea.value = text;
                textarea.setSelectionRange(cursor, cursor);
                scale.formula = text;
                textarea.focus();
            },
            onChange: () => { refresh(); renderItemList(); },
        });

        const samples = document.createElement('div');
        samples.className = 'd-flex flex-wrap gap-1 mt-1';
        const sampleValues = {};

        const checkLine = document.createElement('div');
        checkLine.className = 'small mt-1';
        const math = document.createElement('div');
        math.className = 'rb-formula-math mt-1';

        function fillSamples() {
            samples.innerHTML = '';
            if (!scale.items.length) return;
            const heading = document.createElement('div');
            heading.className = 'form-text w-100 mb-0';
            heading.textContent = 'Example values (to test the formula; the check below uses them)';
            samples.appendChild(heading);
            scale.items.forEach(name => {
                const label = document.createElement('label');
                label.className = 'small d-flex flex-column';
                label.textContent = name;
                const input = document.createElement('input');
                input.type = 'text';
                input.className = 'form-control form-control-sm';
                input.setAttribute('aria-label', 'Example value for ' + name);
                input.value = sampleValues[name] || '';
                input.addEventListener('input', () => { sampleValues[name] = input.value; runCheck(); });
                label.appendChild(input);
                samples.appendChild(label);
            });
        }

        const showError = (error) => ({ ok: false, message: error.message });
        const runLatex = latest(
            async () => {
                if (!textarea.value.trim()) return null;
                return postFormula('/api/recipe-builder/formula-latex', { formula: textarea.value }).catch(showError);
            },
            (data) => {
                if (!data) math.textContent = '';
                else if (data.ok && window.katex) window.katex.render(String(data.latex), math, { throwOnError: false });
                else math.textContent = String(data.ok ? data.latex : data.message || '');
            },
        );
        const runCheck = latest(
            async () => {
                if (!textarea.value.trim()) return null;
                return postFormula('/api/recipe-builder/formula-check', {
                    formula: textarea.value, items: scale.items, values: sampleValues,
                }).catch(showError);
            },
            (data) => {
                checkLine.className = 'small mt-1 ' + (data && data.ok ? 'text-success' : 'text-danger');
                checkLine.textContent = !data ? '' : data.ok ? 'Result: ' + data.result : String(data.message || '');
            },
        );
        const runCheckSoon = debounce(runCheck, FORMULA_DEBOUNCE_MS);
        const runLatexSoon = debounce(runLatex, FORMULA_DEBOUNCE_MS);

        function refresh() {
            fillPicker();
            fillSamples();
            runCheckSoon();
            runLatexSoon();
        }

        textarea.addEventListener('input', () => {
            scale.formula = textarea.value;
            runCheckSoon();
            runLatexSoon();
        });
        el.append(textarea, picker, chips, samples, checkLine, math);
        return { el, refresh };
    }

    // ── Best-of-N section (Transforms.Derived: max/min of several items, usable as items in formulas) ──
    function renderDerivedSection() {
        const host = document.getElementById('rbDerivedList');
        if (!host) return;
        host.innerHTML = '';
        (state.derived || []).forEach((entry, index) => {
            const row = document.createElement('div');
            row.className = 'd-flex flex-wrap align-items-start gap-1 mb-2';

            const remove = document.createElement('button');
            remove.type = 'button';
            remove.className = 'btn btn-sm btn-outline-danger';
            remove.title = 'Remove this entry';
            remove.innerHTML = '<i class="fas fa-times"></i>';
            remove.addEventListener('click', () => { state.derived.splice(index, 1); renderDerivedSection(); });

            if (entry.readOnly) { // other methods are kept exactly as loaded
                const note = document.createElement('span');
                note.className = 'small text-muted flex-grow-1';
                note.textContent = entry.name + ' (' + String(entry.method) + ', kept as loaded)';
                row.append(note, remove);
                host.appendChild(row);
                return;
            }

            const name = document.createElement('input');
            name.type = 'text';
            name.className = 'form-control form-control-sm';
            name.style.width = '150px';
            name.placeholder = 'name';
            name.value = entry.name;
            name.addEventListener('input', () => { entry.name = name.value; });

            const method = document.createElement('select');
            method.className = 'form-select form-select-sm';
            method.style.width = 'auto';
            DERIVED_METHODS.forEach(m => {
                const opt = document.createElement('option');
                opt.value = m;
                opt.textContent = m;
                opt.selected = m === entry.method;
                method.appendChild(opt);
            });
            method.addEventListener('change', () => { entry.method = method.value; });

            const picker = document.createElement('select');
            picker.className = 'form-select form-select-sm';
            picker.style.width = 'auto';
            const chips = document.createElement('div');
            chips.className = 'flex-grow-1';
            mountItemPicker(picker, chips, {
                options: () => state.allItems,
                get: () => entry.items,
                set: (items) => { entry.items = items; },
            });

            row.append(name, method, picker, chips, remove);
            host.appendChild(row);
        });
    }

    document.getElementById('rbAddDerivedBtn')?.addEventListener('click', () => {
        if (!derivedToEntry) return; // module still loading
        if (!state.derived) state.derived = [];
        state.derived.push(derivedToEntry({ Name: '', Method: DERIVED_METHODS[0], Items: [] }));
        renderDerivedSection();
    });

    // ── Scale canvas ──────────────────────────────────────────────────────
    function renderScaleCanvas() {
        scaleCanvas.innerHTML = '';
        currentScales().forEach(scale => renderScaleCard(scale));
        initSortable();
        renderCompatibilityNotice();
        renderRunSummary();
    }

    function isScaleExpanded(scaleId) {
        return state.activeScaleId === scaleId || state.expandedScaleIds.has(scaleId);
    }

    function initSortable() {
        if (typeof Sortable === 'undefined') return;
        Sortable.create(scaleCanvas, {
            animation: 150,
            handle: '.rb-scale-drag-handle',
            onEnd: () => {
                const ids = [...scaleCanvas.querySelectorAll('.rb-scale-card')]
                    .map(c => parseInt(c.dataset.scaleId, 10));
                const scales    = currentScales();
                state.scales[state.currentVariation] = ids
                    .map(id => scales.find(s => s.id === id))
                    .filter(Boolean);
            },
        });
    }

    function renderScaleCard(scale) {
        const card      = document.createElement('div');
        card.className  = 'rb-scale-card mb-2';
        card.dataset.scaleId = scale.id;

        if (state.activeScaleId === scale.id) card.classList.add('rb-scale-card--active');
        if (isScaleExpanded(scale.id)) card.classList.add('rb-scale-card--expanded');
        if (scale.isLocked) card.classList.add('rb-scale-card--locked');

        // ── Full-width accordion-style header (entire bar is click target) ──
        const header   = document.createElement('div');
        header.className = 'rb-scale-header';
        header.title   = 'Click to select — item pool will show only items available for this scale';

        header.addEventListener('click', e => {
            if (e.target.closest('button')) return;   // only let the × button through
            const wasActive = state.activeScaleId === scale.id;
            state.activeScaleId = wasActive ? null : scale.id;
            scaleCanvas.querySelectorAll('.rb-scale-card').forEach(c => {
                c.classList.toggle('rb-scale-card--active', +c.dataset.scaleId === state.activeScaleId);
            });
            state.selectedItems.clear();
            renderItemList();
        });

        const dragHandle = document.createElement('span');
        dragHandle.className = 'rb-scale-drag-handle text-muted flex-shrink-0';
        dragHandle.style.cursor = 'grab';
        dragHandle.innerHTML = '<i class="fas fa-grip-vertical"></i>';

        // Name shown as plain text in header (editing moved to body)
        const nameLabel = document.createElement('span');
        nameLabel.className = 'rb-scale-name-label flex-grow-1 fw-semibold text-truncate';
        nameLabel.textContent = scale.name || 'unnamed scale';

        const lockedBadge = document.createElement('span');
        lockedBadge.className = 'badge text-bg-warning text-dark flex-shrink-0';
        lockedBadge.textContent = 'read-only';

        const chevron = document.createElement('button');
        chevron.type = 'button';
        chevron.className = 'rb-scale-chevron btn btn-sm btn-link text-muted ms-auto me-1 p-0 flex-shrink-0';
        chevron.title = isScaleExpanded(scale.id)
            ? 'Collapse scale body'
            : 'Expand scale body without changing the selected scale';
        chevron.setAttribute('aria-expanded', isScaleExpanded(scale.id) ? 'true' : 'false');
        chevron.innerHTML = '<i class="fas fa-chevron-down fa-xs"></i>';
        chevron.addEventListener('click', e => {
            e.stopPropagation();
            if (state.expandedScaleIds.has(scale.id)) {
                state.expandedScaleIds.delete(scale.id);
            } else {
                state.expandedScaleIds.add(scale.id);
            }
            card.classList.toggle('rb-scale-card--expanded', isScaleExpanded(scale.id));
            chevron.title = isScaleExpanded(scale.id)
                ? 'Collapse scale body'
                : 'Expand scale body without changing the selected scale';
            chevron.setAttribute('aria-expanded', isScaleExpanded(scale.id) ? 'true' : 'false');
        });

        const removeBtn      = document.createElement('button');
        removeBtn.className  = 'btn btn-sm btn-link text-danger p-0 flex-shrink-0';
        removeBtn.title      = 'Remove scale';
        removeBtn.innerHTML  = '<i class="fas fa-times"></i>';
        removeBtn.addEventListener('click', () => {
            const idx = currentScales().findIndex(s => s.id === scale.id);
            if (idx !== -1) currentScales().splice(idx, 1);
            if (state.activeScaleId === scale.id) state.activeScaleId = null;
            state.expandedScaleIds.delete(scale.id);
            card.remove();
            renderItemList();
            renderCompatibilityNotice();
        });

        if (scale.isLocked) {
            removeBtn.disabled = true;
            removeBtn.title = scale.lockReason || 'This score is read-only in Recipe Builder';
        }

        header.append(dragHandle, nameLabel);
        if (scale.isLocked) header.appendChild(lockedBadge);
        header.append(chevron, removeBtn);

        // ── Body ──
        const body      = document.createElement('div');
        body.className  = 'rb-scale-body';

        // Name input at top of body
        const nameRow = document.createElement('div');
        nameRow.className = 'rb-scale-name-row';
        const nameInput      = document.createElement('input');
        nameInput.type       = 'text';
        nameInput.className  = 'form-control form-control-sm rb-scale-name-input';
        nameInput.placeholder = 'scale_name';
        nameInput.value      = scale.name;
        nameInput.disabled   = scale.isLocked;
        nameInput.addEventListener('input', () => {
            scale.name = nameInput.value;
            nameLabel.textContent = nameInput.value || 'unnamed scale';
        });
        nameRow.appendChild(nameInput);

        // Method row
        const methodRow = document.createElement('div');
        methodRow.className = 'rb-scale-method-row';

        const methodLabel = document.createElement('span');
        methodLabel.className = 'text-muted small';
        methodLabel.textContent = 'Method:';

        const methodSelect   = document.createElement('select');
        methodSelect.className = 'form-select form-select-sm rb-scale-method';
        const methodOptions = ['mean', 'sum', 'formula'];
        if (scale.method && !methodOptions.includes(scale.method)) methodOptions.unshift(scale.method);
        methodOptions.forEach(m => {
            const opt   = document.createElement('option');
            opt.value   = m;
            opt.textContent = m;
            if (m === scale.method) opt.selected = true;
            methodSelect.appendChild(opt);
        });
        methodSelect.disabled = scale.isLocked;
        methodSelect.addEventListener('change', () => { scale.method = methodSelect.value; });

        // ── "If answers are missing" (one plain choice for Missing/MinValid) ──
        const policyWrap = document.createElement('div');
        policyWrap.className = 'd-flex align-items-center gap-1 ms-auto flex-wrap';

        const policyLabel = document.createElement('span');
        policyLabel.className = 'text-muted small';
        policyLabel.textContent = 'If answers are missing:';

        const policySelect = document.createElement('select');
        policySelect.className = 'form-select form-select-sm rb-scale-policy';
        policySelect.style.width = 'auto';
        [
            [POLICY.USE_ANSWERED, 'Use the answered items'],
            [POLICY.REQUIRE_N, 'Require at least…'],
            [POLICY.REQUIRE_ALL, 'Require all items'],
        ].forEach(([value, label]) => {
            const opt = document.createElement('option');
            opt.value = value;
            opt.textContent = label;
            if (value === scale.policy) opt.selected = true;
            policySelect.appendChild(opt);
        });
        policySelect.disabled = scale.isLocked;

        const minValidInput = document.createElement('input');
        minValidInput.type = 'number';
        minValidInput.className = 'form-control form-control-sm';
        minValidInput.style.width = '70px';
        minValidInput.min = '1';
        minValidInput.step = '1';
        minValidInput.disabled = scale.isLocked;
        minValidInput.title = 'Minimum number of answered items required before this score is computed.';

        const missingNote = document.createElement('div');
        missingNote.className = 'rb-scale-missing-note text-muted small mt-1';

        function syncMissingUi() {
            clampScaleMinValid(scale);
            minValidInput.max = String(Math.max(scale.items.length, 1));
            minValidInput.style.display = scale.policy === POLICY.REQUIRE_N ? '' : 'none';
            minValidInput.value = scale.minValid ? String(scale.minValid) : '';
            missingNote.textContent = describeMissingHandling({
                method: scale.method,
                itemCount: scale.items.length,
                policy: scale.policy,
                minValid: scale.minValid,
            });
            renderRunSummary();
        }

        policySelect.addEventListener('change', () => {
            scale.policy = policySelect.value;
            if (scale.policy === POLICY.REQUIRE_N && !scale.minValid) {
                scale.minValid = scale.items.length > 1 ? scale.items.length - 1 : 1;
            }
            syncMissingUi();
        });
        minValidInput.addEventListener('input', () => {
            const parsed = Number.parseInt(String(minValidInput.value || '').trim(), 10);
            scale.minValid = Number.isInteger(parsed) && parsed >= 1 ? parsed : 1;
            syncMissingUi();
        });
        let shownMethod = scale.method;
        methodSelect.addEventListener('change', () => {
            // an untouched default follows the method: a sum needs every item, a mean uses the answered ones
            if (scale.method !== 'formula' && scale.policy === defaultPolicyFor(shownMethod)) {
                scale.policy = defaultPolicyFor(scale.method);
                policySelect.value = scale.policy;
            }
            shownMethod = scale.method;
            syncMissingUi();
        });
        syncMissingUi();
        policyWrap.append(policyLabel, policySelect, minValidInput);

        methodRow.append(methodLabel, methodSelect, policyWrap);

        const dropZone  = document.createElement('div');
        dropZone.className = 'rb-scale-drop-zone';
        if (scale.isLocked) dropZone.classList.add('rb-scale-drop-zone--locked');
        scale.items.forEach(item => appendChip(dropZone, scale, item, () => {
            clampScaleMinValid(scale);
            syncMissingUi();
        }));

        if (!scale.isLocked) {
            dropZone.addEventListener('dragover', e => {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'move';
                dropZone.classList.add('drag-over');
            });
            dropZone.addEventListener('dragleave', () => dropZone.classList.remove('drag-over'));
            dropZone.addEventListener('drop', e => {
                e.preventDefault();
                dropZone.classList.remove('drag-over');
                let items;
                try   { items = JSON.parse(e.dataTransfer.getData('application/rb-items')); }
                catch { const p = e.dataTransfer.getData('text/plain'); items = p ? [p] : []; }
                items.forEach(item => {
                    if (!scale.items.includes(item)) {
                        scale.items.push(item);
                        appendChip(dropZone, scale, item, () => {
                            clampScaleMinValid(scale);
                            syncMissingUi();
                        });
                    }
                });
                clampScaleMinValid(scale);
                syncMissingUi();
                state.selectedItems.clear();
                renderItemList();
            });
        }

        // "Add selected" button
        const addSelBtn     = document.createElement('button');
        addSelBtn.type      = 'button';
        addSelBtn.className = 'rb-add-selected-btn btn btn-sm btn-outline-primary w-100 mt-1';
        addSelBtn.innerHTML = '<i class="fas fa-plus me-1"></i>Add selected';
        addSelBtn.disabled = scale.isLocked;
        addSelBtn.addEventListener('click', () => {
            if (scale.isLocked) return;
            const toAdd = [...state.selectedItems].filter(it => !scale.items.includes(it));
            toAdd.forEach(item => {
                scale.items.push(item);
                appendChip(dropZone, scale, item, () => {
                    clampScaleMinValid(scale);
                    syncMissingUi();
                });
            });
            clampScaleMinValid(scale);
            syncMissingUi();
            state.selectedItems.clear();
            renderItemList();
        });

        const descInput     = document.createElement('input');
        descInput.type      = 'text';
        descInput.className = 'form-control form-control-sm rb-scale-desc-input mt-1';
        descInput.placeholder = 'Scale description (optional)';
        descInput.value     = scale.description;
        descInput.disabled  = scale.isLocked;
        descInput.addEventListener('input', () => { scale.description = descInput.value; });

        const formulaBox = buildFormulaBox(scale);
        const syncMethodView = () => {
            const isFormula = scale.method === 'formula';
            formulaBox.el.classList.toggle('d-none', !isFormula);
            [policyWrap, missingNote, dropZone, addSelBtn].forEach(el => el.classList.toggle('d-none', isFormula));
            if (isFormula) formulaBox.refresh();
        };
        methodSelect.addEventListener('change', syncMethodView);
        syncMethodView();

        body.append(nameRow, methodRow, missingNote, formulaBox.el, dropZone, addSelBtn, descInput, buildLabelRow(scale));
        if (scale.isLocked && scale.lockReason) {
            const lockNote = document.createElement('div');
            lockNote.className = 'rb-scale-lock-note';
            lockNote.textContent = scale.lockReason;
            body.appendChild(lockNote);
        }
        card.append(header, body);
        scaleCanvas.appendChild(card);
    }

    // One text input per template language; English is required for a Label.
    function buildLabelRow(scale) {
        const row = document.createElement('div');
        row.className = 'rb-scale-label mt-1';
        const title = document.createElement('div');
        title.className = 'form-text';
        row.appendChild(title);
        scale.label = scale.label || {};
        // also the languages the recipe already has, or one could never be cleared
        const langs = [...new Set(['en', ...(state.itemDescriptionLanguages || []).map(l => String(l || '').trim()).filter(Boolean), ...Object.keys(scale.label)])];
        const syncNote = () => {
            const hasOther = Object.entries(scale.label).some(([l, t]) => l !== 'en' && String(t || '').trim());
            title.textContent = (!buildLabel(scale.label) && hasOther)
                ? 'Label: English is needed, otherwise no Label is saved.'
                : 'Label (shown instead of the score name; English required)';
        };
        langs.forEach(lang => {
            const input = document.createElement('input');
            input.type = 'text';
            input.className = 'form-control form-control-sm rb-scale-label-input mt-1';
            input.placeholder = `Label (${lang.toUpperCase()})${lang === 'en' ? ' - required' : ''}`;
            input.value = scale.label[lang] || '';
            input.disabled = scale.isLocked;
            input.addEventListener('input', () => { scale.label[lang] = input.value; syncNote(); });
            row.appendChild(input);
        });
        syncNote();
        return row;
    }

    function appendChip(dropZone, scale, item, onItemsChanged) {
        const chip      = document.createElement('span');
        chip.className  = 'rb-chip' + (state.inverted.has(item) ? ' rb-chip--inverted' : '');
        chip.title = itemTitle(item);

        const label       = document.createElement('span');
        label.textContent = item;
        label.title = itemTitle(item);

        const removeBtn     = document.createElement('button');
        removeBtn.className = 'rb-chip-remove';
        removeBtn.innerHTML = '&times;';
        removeBtn.title     = 'Remove item';
        removeBtn.disabled  = scale.isLocked;
        removeBtn.addEventListener('click', () => {
            if (scale.isLocked) return;
            const idx = scale.items.indexOf(item);
            if (idx !== -1) scale.items.splice(idx, 1);
            if (typeof onItemsChanged === 'function') onItemsChanged();
            chip.remove();
            renderItemList(); // return item to pool
        });

        chip.append(label, removeBtn);
        dropZone.appendChild(chip);
    }

    let nameDialogOpening = false;
    document.getElementById('rbScaleNameModal').addEventListener('shown.bs.modal', () => { nameDialogOpening = false; });

    addScaleBtn.addEventListener('click', () => {
        scaleNameInput.value = '';
        scaleNameInput.classList.remove('is-invalid');
        nameDialogOpening = true;
        scaleNameModal.show();
        setTimeout(() => scaleNameInput.focus(), 300);
    });

    scaleNameConfirm.addEventListener('click', () => {
        const name = scaleNameInput.value.trim();
        if (!name) { scaleNameInput.classList.add('is-invalid'); return; }
        const scale = {
            id: newId(),
            name,
            method: 'mean',
            description: '',
            items: [],
            policy: 'use_answered',
            minValid: null,
            isLocked: false,
            lockReason: '',
            originalScore: null,
        };
        currentScales().push(scale);
        state.expandedScaleIds.add(scale.id);
        renderScaleCard(scale);
        const newCard = scaleCanvas.querySelector('[data-scale-id="' + scale.id + '"]');
        if (newCard) {
            // Scroll once the modal is gone (an open modal locks the page scroll).
            document.getElementById('rbScaleNameModal').addEventListener('hidden.bs.modal', () =>
                newCard.scrollIntoView({ block: 'nearest', behavior: 'smooth' }), { once: true });
        }
        initSortable();
        renderCompatibilityNotice();
        // Bootstrap ignores hide() while the dialog still fades in: close it once it is there.
        if (nameDialogOpening) {
            document.getElementById('rbScaleNameModal').addEventListener('shown.bs.modal', () => scaleNameModal.hide(), { once: true });
        } else {
            scaleNameModal.hide();
        }
    });

    document.getElementById('rbScaleNameModal').addEventListener('keydown', e => {
        if (e.key === 'Enter') scaleNameConfirm.click();
    });

    // ── Build recipe JSON ─────────────────────────────────────────────────
    function buildRecipeJSON() {
        const modality = selectedModality();

        let invertTransform = null;
        if (state.inverted.size > 0) {
            const { transform, itemsWithoutRange } = buildInvertTransform([...state.inverted], getItemRange);
            // Items with no auto-detected MinValue/MaxValue are excluded from
            // the emitted Invert.Items rather than silently defaulted to a
            // hardcoded 1-7 range -- see modules/recipe-builder/scale-fallback.js.
            if (itemsWithoutRange.length > 0) {
                showStatus(
                    'Skipped reverse-scoring for item(s) with no detected range: ' +
                    _escHtml(itemsWithoutRange.join(', ')) +
                    '. Set MinValue/MaxValue on the template to enable it.',
                    'warning'
                );
            }
            invertTransform = transform;
        }

        const versionedScores = {};
        Object.keys(state.scales)
            .filter(k => k !== '' && (state.scales[k] || []).length > 0)
            .forEach(k => { versionedScores[k] = state.scales[k].map(scaleToScore); });

        return buildRecipe({
            loaded: state.loadedRecipe,
            modality,
            infoKey: selectedInfoKey(),
            taskKey: selectedTaskKey(),
            task: selectedTask,
            metadata: {
                name: document.getElementById('rbMetaName').value.trim(),
                description: document.getElementById('rbMetaDesc').value.trim(),
                citation: document.getElementById('rbMetaCitation').value.trim(),
            },
            invertTransform,
            derivedTransform: state.derived && derivedForSave(state.derived),
            scores: (state.scales[''] || []).map(scaleToScore),
            irvItems: document.getElementById('rbIncludeIrv').checked ? state.allItems : null,
            versionedScores,
        });
    }

    // ── Preview ───────────────────────────────────────────────────────────
    previewBtn.addEventListener('click', () => {
        jsonPreview.textContent = JSON.stringify(buildRecipeJSON(), null, 2);
        jsonModal.show();
    });

    copyJsonBtn.addEventListener('click', () => {
        navigator.clipboard.writeText(jsonPreview.textContent)
            .then(() => {
                copyJsonBtn.innerHTML = '<i class="fas fa-check me-1"></i>Copied!';
                setTimeout(() => { copyJsonBtn.innerHTML = '<i class="fas fa-copy me-1"></i>Copy'; }, 2000);
            })
            .catch(() => {});
    });

    // The summary describes the IRV column only while it is switched on.
    document.getElementById('rbIncludeIrv').addEventListener('change', renderRunSummary);

    // ── Save ──────────────────────────────────────────────────────────────
    saveBtn.addEventListener('click', async () => {
        const path = resolveProjectPath();
        if (!path)         { showStatus('No project loaded.', 'warning');   return; }
        if (!selectedTask) {
            showStatus('No ' + modalityTemplateLabel() + ' selected.', 'warning');
            return;
        }

        for (const scales of Object.values(state.scales)) {
            for (const sc of scales) {
                const problem = !sc.isLocked && labelProblem(sc.label);
                if (problem) { showStatus(`Score ${_escHtml(sc.name || '(unnamed)')}: ${problem}`, 'danger'); return; }
            }
        }

        const recipe = buildRecipeJSON();
        const modality = selectedModality();
        saveBtn.disabled = true;

        try {
            const response = await fetchWithApiFallback('/api/recipe-builder/save', {
                method:  'POST',
                headers: { 'Content-Type': 'application/json' },
                body:    JSON.stringify({ dataset_path: path, task: selectedTask, modality, recipe }),
            });
            const data = await parseApiJsonResponse(response, 'Failed to save recipe.');
            const warnings = Array.isArray(data.warnings) ? data.warnings : [];
            const warningHtml = warnings.length
                ? '<div class="small mt-1">' + warnings.map(_escHtml).join('<br>') + '</div>'
                : '';
            showStatus(
                '<strong>Recipe saved.</strong> It is stored in your project. To score your data with it, ' +
                'open <em>Analysis Outputs</em> and click <em>Create Output</em>.' +
                '<div class="text-muted mt-1">File: <code>' + _escHtml(data.path || '') + '</code></div>' +
                warningHtml,
                warnings.length ? 'warning' : 'success'
            );
        } catch (error) {
            showStatus(saveErrorHtml(error, 'Network error while saving.'), 'danger');
        } finally {
            saveBtn.disabled = false;
        }
    });

    function saveErrorHtml(error, fallbackMessage) {
        const details = Array.isArray(error.payload && error.payload.validation_errors)
            ? error.payload.validation_errors
            : [];
        const detailHtml = details.length
            ? '<div class="small mt-1">' + details.slice(0, 3).map(_escHtml).join('<br>') + (details.length > 3 ? '<br>…' : '') + '</div>'
            : '';
        return 'Error: ' + _escHtml(error.message || fallbackMessage) + detailHtml;
    }

    // ── Import recipe file ────────────────────────────────────────────────
    // Same save endpoint (and validation) as the Save button / `recipes save` CLI.
    function showImportStatus(html, type) {
        importStatus.innerHTML = '<div class="alert alert-' + type + ' py-2 mb-0">' + html + '</div>';
    }

    importRecipeBtn && importRecipeBtn.addEventListener('click', () => importRecipeFile.click());

    importRecipeFile && importRecipeFile.addEventListener('change', async () => {
        const file = importRecipeFile.files[0];
        importRecipeFile.value = '';
        if (!file) return;
        importStatus.innerHTML = '';
        const path = resolveProjectPath();
        if (!path) { showImportStatus('No project loaded.', 'warning'); return; }

        try {
            await recipeFileReady;
            const { recipe, modality, task } = parseRecipeFile(await file.text(), selectedModality());
            const response = await fetchWithApiFallback('/api/recipe-builder/save', {
                method:  'POST',
                headers: { 'Content-Type': 'application/json' },
                body:    JSON.stringify({ dataset_path: path, task, modality, recipe }),
            });
            await parseApiJsonResponse(response, 'Failed to import recipe.');

            await loadModalities(modality);
            resetBuilderState();
            await loadSurveyList();
            if (![...surveyPicker.options].some(o => o.value === task)) {
                // The template only exists in the official library.
                includeGlobalToggle.checked = true;
                await loadSurveyList();
            }
            surveyPicker.value = task;
            selectedTask = task;
            loadItemsAndRecipe(task);
        } catch (error) {
            showImportStatus(saveErrorHtml(error, 'Could not import the recipe.'), 'danger');
        }
    });

    // ── Init ──────────────────────────────────────────────────────────────
    showBuilderArea(false);
    updateEmptyStateCopy();
    reloadAll();

    modalityPicker && modalityPicker.addEventListener('change', () => {
        surveyListRequestToken += 1;
        loadRequestToken += 1;
        resetBuilderState();
        loadSurveyList();
    });
});
