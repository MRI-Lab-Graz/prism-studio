import { fetchWithApiFallback } from '../../shared/api.js';
import { resolveCurrentProjectPath } from '../../shared/project-state.js';
import { isSameProjectPath } from '../../shared/project-state.js';
import { escapeHtml } from '../../shared/dom.js';
import { carryForwardColumnEdits } from './neurobagel-session-state.js';
import { createJobRunController } from './job-run-controller.js';
import { createAnnotationGate } from './participants-annotation-gate.js';
import { createPollingRunState, isPollingAbortError } from './polling-run-state.js';
import { pollJobStatus } from '../../shared/job-polling.js';
import { pickServerFile } from './server-picker.js';
import { createParticipantsSourcedataQuickSelectController } from './participants-sourcedata-quick-select.js';
import { createParticipantsMergeConflictDownloadController } from './participants-merge-conflict-download.js';
import {
    createSessionChoiceState,
    sessionChoiceBlockReasonForRoute,
    sessionChoiceCardVisible,
    sessionChoiceFormFields,
    setSessionChoiceColumn,
    setSessionChoiceMode,
    setSessionChoiceSession,
} from './participants-session-choice.js';
import { createSessionMapPanel } from './session-map-panel.js';
import { createParticipantsMergePreviewRefreshController } from './participants-merge-preview-refresh.js';
import { applyLinkToSchema, criterionOptionsHtml, effectiveLink, savedLink, unitMismatch } from './eligibility-link.js';
import {
    REPLACE_CONFIRMATION_MESSAGE,
    discardsExistingSchema,
    effectiveSelectedCase,
} from './participants-replace-policy.js';
import { createParticipantsMergeSummaryController } from './participants-merge-summary.js';
import { initParticipantsCopiesCheck } from './participants-copies.js';
import {
    appendScreeningOnlyIds,
    defaultScreeningTicks,
    needsScreeningChoice,
    screeningRowsHtml,
} from './participants-screening-only.js';
import {
    getParticipantsMergeHarmonizationDecisions as getParticipantsMergeHarmonizationDecisionsPayload,
    appendParticipantsMergeHarmonizationDecisions as appendParticipantsMergeHarmonizationDecisionsPayload,
    appendParticipantsMergeSessionResolutionDecisions as appendParticipantsMergeSessionResolutionDecisionsPayload,
} from './participants-merge-decision-payload.js';

export function initParticipants() {
    initParticipantsCopiesCheck();
    const participantsPanel = document.getElementById('participants-panel');
    if (!participantsPanel) return;
    // null = no choice offered (the group column is left alone); else the ticked participant ids
    let participantsScreeningTicks = null;

    const neurobagelWidgetUrl = participantsPanel.dataset.neurobagelWidgetUrl || '/static/neurobagel_widget.html';

    const neurobagelCollapseEl = document.getElementById('neurobagelCollapse');
    const neurobagelChevron = document.getElementById('neurobagelChevron');
    if (neurobagelCollapseEl && neurobagelChevron) {
        neurobagelCollapseEl.addEventListener('shown.bs.collapse', function() {
            neurobagelChevron.classList.replace('fa-chevron-down', 'fa-chevron-up');
        });
        neurobagelCollapseEl.addEventListener('hidden.bs.collapse', function() {
            neurobagelChevron.classList.replace('fa-chevron-up', 'fa-chevron-down');
        });
    }
    const neurobagelHeader = document.querySelector('#neurobagelSection .card-header[data-bs-toggle="collapse"]');
    neurobagelHeader?.addEventListener('keydown', function(event) {
        if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            neurobagelHeader.click();
        }
    });
    // Track whether preview has been completed
    let participantsPreviewCompleted = false;
    // The annotation widget loads after the preview; confirming before it is there has nothing to confirm.
    let participantsAnnotationWidgetReady = false;
    // Annotation is a required stage: Create/Replace stays blocked until the user confirms it.
    const participantsAnnotationGate = createAnnotationGate();

    // Result messages live below the Create/Replace button, away from the buttons that raise
    // them (e.g. step 1): bring any message into view the moment it is shown.
    // keepScrollY is set while a preview re-run (after removing a variable) is in flight:
    // the re-run must not move the viewport, so message auto-scroll is paused.
    let keepScrollY = null;
    const participantsMessageObserver = new MutationObserver((records) => {
        if (keepScrollY !== null) return;
        records.forEach(({ target }) => {
            if (!target.classList.contains('d-none')) target.scrollIntoView({ behavior: 'smooth', block: 'center' });
        });
    });
    ['participantsError', 'participantsInfo', 'participantsSuccess'].forEach((id) => {
        const el = document.getElementById(id);
        if (el) participantsMessageObserver.observe(el, { attributes: true, attributeFilter: ['class'] });
    });
    let participantsExcelSheetCount = null;
    let participantsShowSheetSelector = null;
    let participantsSheetMetadataPending = false;
    let participantsIdSelectionRequired = false;
    let participantsRememberedIdColumn = '';
    let participantsExistingFilesInfo = {
        exists: false,
        files: {},
        has_participants_tsv: false,
        has_participants_json: false,
        can_modify_existing: false,
        workflow: {
            state: 'import_required',
            available_cases: ['1'],
            requires_case_selection: false,
            default_case: '1',
            show_case_guide: false,
            mode_options: ['file'],
            file_actions: ['replace'],
            metadata_without_tsv: false,
        },
    };
    let participantsWorkflowMode = 'file';
    let participantsFileAction = 'replace';
    let participantsSelectedCaseId = '1';
    // The workflow card the user actually clicked, per project. The default above is not a choice.
    let participantsExplicitCase = { projectPath: '', caseId: '' };
    let participantsServerFilePath = '';
    let participantsOverwriteWarningRequested = false;
    const runController = createJobRunController();
    const pollingRunState = createPollingRunState();

    const participantsSourcedataQuickSelectController = createParticipantsSourcedataQuickSelectController({
        getFileInput: () => document.getElementById('participantsDataFile'),
        clearServerFilePath: () => {
            participantsServerFilePath = '';
        },
        onClearSelectedFile: () => clearParticipantsSelectedFile(),
        onResetPanelState: () => resetParticipantsPanelState(),
        onUpdateButtonState: () => updateParticipantsButtonState(),
        setErrorMessage: (message) => {
            const participantsError = document.getElementById('participantsError');
            if (participantsError) {
                participantsError.textContent = message;
                participantsError.classList.remove('d-none');
            }
        },
    });

    const participantsMergeConflictDownloadController = createParticipantsMergeConflictDownloadController({
        getPreviewData: () => window.lastParticipantsPreviewData,
        getWorkflowMode: () => getParticipantsWorkflowMode(),
        getFileAction: () => getParticipantsFileAction(),
        buildConflictFormData: () => {
            const formData = new FormData();
            appendParticipantsFileImportFields(formData);
            appendParticipantsMergeHarmonizationDecisions(formData);
            appendParticipantsMergeSessionResolutionDecisions(formData);
            return formData;
        },
        parseJsonResponse: (response) => parseParticipantsJsonResponse(response),
    });

    const participantsMergePreviewRefreshController = createParticipantsMergePreviewRefreshController();
    const participantsMergeSummaryController = createParticipantsMergeSummaryController({
        assessMergeHarmonizationState: (previewData) => assessParticipantsMergeHarmonizationState(previewData),
        canApplyParticipantsConversion: () => canApplyParticipantsConversion(),
        scheduleMergePreviewRefresh: () => {
            participantsMergePreviewRefreshController.schedule();
        },
        updateMergeApplyStatusBadge: (previewData) => updateParticipantsMergeApplyStatusBadge(previewData),
        isMergePreviewRefreshPending: () => participantsMergePreviewRefreshController.isPending(),
    });

    const PARTICIPANTS_CASE_CONFIG = {
        '1': { mode: 'file', fileAction: 'replace' },
        '2': { mode: 'existing', fileAction: 'replace' },
        '3': { mode: 'file', fileAction: 'merge' },
    };

    function getParticipantsSelectedLocalFile() {
        const fileInput = document.getElementById('participantsDataFile');
        return (fileInput && fileInput.files && fileInput.files[0]) ? fileInput.files[0] : null;
    }

    function getParticipantsSelectedServerFilePath() {
        return String(participantsServerFilePath || '').trim();
    }

    function resolveParticipantsFileName(fileOrPath) {
        if (!fileOrPath) {
            return '';
        }
        if (typeof fileOrPath === 'string') {
            const normalized = fileOrPath.replace(/\\/g, '/');
            const tokens = normalized.split('/');
            return tokens[tokens.length - 1] || normalized;
        }
        if (fileOrPath && typeof fileOrPath.name === 'string') {
            return fileOrPath.name;
        }
        return '';
    }

    function normalizeParticipantColumnName(value) {
        return String(value || '').toLowerCase().replace(/_/g, '').trim();
    }

    function hasParticipantsFileSelection() {
        return Boolean(getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath());
    }

    function clearParticipantsSelectedFile({ resetSourcedataSelection = false } = {}) {
        participantsServerFilePath = '';
        updateParticipantsSessionCandidates([]);
        updateParticipantsSessionMapPanel([]);

        const fileInput = document.getElementById('participantsDataFile');
        if (fileInput) {
            fileInput.value = '';
            if (typeof DataTransfer === 'function') {
                try {
                    const emptySelection = new DataTransfer();
                    fileInput.files = emptySelection.files;
                } catch (_error) {
                    // Keep the value reset fallback when file lists are read-only.
                }
            }
        }

        if (resetSourcedataSelection) {
            participantsSourcedataQuickSelectController.clearSelectedFile();
        }
    }

    function normalizeParticipantsCaseId(value) {
        const normalized = String(value || '').trim();
        return Object.prototype.hasOwnProperty.call(PARTICIPANTS_CASE_CONFIG, normalized)
            ? normalized
            : null;
    }

    function getParticipantsWorkflowState() {
        const workflow = participantsExistingFilesInfo && typeof participantsExistingFilesInfo.workflow === 'object'
            ? participantsExistingFilesInfo.workflow
            : null;
        if (workflow) {
            return workflow;
        }

        return {
            state: canModifyExistingParticipants() ? 'case_selection_required' : 'import_required',
            available_cases: canModifyExistingParticipants() ? ['1', '2', '3'] : ['1'],
            requires_case_selection: canModifyExistingParticipants(),
            default_case: canModifyExistingParticipants() ? null : '1',
            show_case_guide: canModifyExistingParticipants(),
            mode_options: canModifyExistingParticipants() ? ['file', 'existing'] : ['file'],
            file_actions: canModifyExistingParticipants() ? ['replace', 'merge'] : ['replace'],
            metadata_without_tsv: Boolean(
                participantsExistingFilesInfo && participantsExistingFilesInfo.has_participants_json && !participantsExistingFilesInfo.has_participants_tsv
            ),
        };
    }

    function getAvailableParticipantsCases() {
        const availableCases = getParticipantsWorkflowState().available_cases;
        if (!Array.isArray(availableCases) || availableCases.length === 0) {
            return ['1'];
        }
        return availableCases
            .map(normalizeParticipantsCaseId)
            .filter(Boolean);
    }

    function requiresParticipantsCaseSelection() {
        return Boolean(getParticipantsWorkflowState().requires_case_selection);
    }

    function hasParticipantsSelectedCase() {
        if (!requiresParticipantsCaseSelection()) {
            return true;
        }
        return Boolean(
            participantsSelectedCaseId
            && getAvailableParticipantsCases().includes(participantsSelectedCaseId)
        );
    }

    function getParticipantsWorkflowMode() {
        return participantsWorkflowMode;
    }

    function setParticipantsWorkflowMode(mode) {
        const normalized = String(mode || '').trim().toLowerCase() === 'existing' ? 'existing' : 'file';
        participantsWorkflowMode = normalized;
    }

    function canModifyExistingParticipants() {
        return Boolean(
            participantsExistingFilesInfo
            && (
                participantsExistingFilesInfo.can_modify_existing
                || participantsExistingFilesInfo.has_participants_tsv
            )
        );
    }

    // Replace over existing files starts from a clean annotation state.
    function currentReplaceDiscardsSchema() {
        return discardsExistingSchema({
            mode: getParticipantsWorkflowMode(),
            fileAction: getParticipantsFileAction(),
            hasParticipantsTsv: Boolean(
                participantsExistingFilesInfo && participantsExistingFilesInfo.has_participants_tsv
            ),
        });
    }

    function getParticipantsFileAction() {
        if (participantsFileAction === 'merge' && canModifyExistingParticipants()) {
            return 'merge';
        }
        return 'replace';
    }

    function setParticipantsFileAction(action) {
        const normalized = String(action || '').trim().toLowerCase() === 'merge' ? 'merge' : 'replace';
        participantsFileAction = normalized;
    }

    function applyParticipantsWorkflowCase(caseId) {
        const normalizedCaseId = normalizeParticipantsCaseId(caseId);
        const caseConfig = normalizedCaseId ? PARTICIPANTS_CASE_CONFIG[normalizedCaseId] : null;
        if (!caseConfig) {
            participantsSelectedCaseId = null;
            setParticipantsWorkflowMode('file');
            setParticipantsFileAction('replace');
            return false;
        }

        participantsSelectedCaseId = normalizedCaseId;
        setParticipantsWorkflowMode(caseConfig.mode);
        setParticipantsFileAction(caseConfig.fileAction);
        return true;
    }

    function syncParticipantsWorkflowSelection() {
        const availableCases = getAvailableParticipantsCases();
        const defaultCase = normalizeParticipantsCaseId(getParticipantsWorkflowState().default_case);

        if (!requiresParticipantsCaseSelection()) {
            applyParticipantsWorkflowCase(
                defaultCase && availableCases.includes(defaultCase)
                    ? defaultCase
                    : (availableCases[0] || '1')
            );
            return;
        }

        const chosenCaseId = isSameProjectPath(
            participantsExplicitCase.projectPath,
            resolveCurrentProjectPath()
        )
            ? participantsExplicitCase.caseId
            : '';
        const keptCaseId = effectiveSelectedCase({
            requiresSelection: true,
            availableCases,
            selectedCaseId: participantsSelectedCaseId,
            chosenCaseId,
        });
        if (keptCaseId === null) {
            participantsSelectedCaseId = null;
            setParticipantsWorkflowMode('file');
            setParticipantsFileAction('replace');
        }
    }

    function getExistingParticipantFileNames() {
        return Object.values(participantsExistingFilesInfo.files || {})
            .filter((value) => value !== null)
            .map((value) => String(value || '').split('/').pop())
            .filter(Boolean);
    }

    function assessParticipantsMergeHarmonizationState(previewData = window.lastParticipantsPreviewData) {
        const candidates = Array.isArray(previewData?.harmonization_candidates)
            ? previewData.harmonization_candidates
            : [];

        if (!previewData || !previewData.merge_mode || candidates.length === 0) {
            return {
                hasInvalidKeepBoth: false,
                invalidByColumn: {},
                keepBothCount: 0,
            };
        }

        const decisions = getParticipantsMergeHarmonizationDecisionsPayload(
            window.participantsMergeHarmonizationDecisions
        );
        const serverDecisions = (previewData.harmonization_decisions && typeof previewData.harmonization_decisions === 'object')
            ? previewData.harmonization_decisions
            : {};
        const serverKeepBothColumns = new Set(
            Object.values(serverDecisions)
                .filter((entry) => entry && typeof entry === 'object' && String(entry.action || '').trim() === 'keep_both')
                .map((entry) => String(entry.new_column || '').trim())
                .filter(Boolean)
        );
        const reservedColumns = new Set(
            (Array.isArray(previewData.columns) ? previewData.columns : [])
                .map((columnName) => String(columnName || '').trim())
                .filter((columnName) => Boolean(columnName) && !serverKeepBothColumns.has(columnName))
        );

        const usedKeepBothColumns = new Map();
        const invalidByColumn = {};
        let keepBothCount = 0;

        candidates.forEach((candidate) => {
            const columnName = String(candidate?.column || '').trim();
            if (!columnName) {
                return;
            }

            const decision = decisions[columnName] && typeof decisions[columnName] === 'object'
                ? decisions[columnName]
                : { action: 'keep_existing', new_column: '' };
            const action = String(decision.action || 'keep_existing').trim();
            if (action !== 'keep_both') {
                return;
            }

            keepBothCount += 1;

            const selectedColumn = String(decision.new_column || '').trim();
            if (!selectedColumn) {
                invalidByColumn[columnName] = 'Enter a new column name for Keep both.';
                return;
            }

            if (reservedColumns.has(selectedColumn)) {
                invalidByColumn[columnName] = `Column name "${selectedColumn}" already exists.`;
                return;
            }

            const existingOwner = usedKeepBothColumns.get(selectedColumn);
            if (existingOwner && existingOwner !== columnName) {
                invalidByColumn[columnName] = `Column name "${selectedColumn}" is already used by ${existingOwner}.`;
                return;
            }
            usedKeepBothColumns.set(selectedColumn, columnName);
        });

        return {
            hasInvalidKeepBoth: Object.keys(invalidByColumn).length > 0,
            invalidByColumn,
            keepBothCount,
        };
    }

    // Why a plain file import cannot be applied yet ('' when nothing blocks).
    // Plain file import (not the merge route, not editing the existing file).
    function participantsUsesPlainFileRoute() {
        const mode = getParticipantsWorkflowMode();
        const fileAction = mode === 'file' ? getParticipantsFileAction() : 'replace';
        return mode === 'file' && !(fileAction === 'merge' && canModifyExistingParticipants());
    }

    function participantsSessionBlockReason() {
        const mode = getParticipantsWorkflowMode();
        const useMergeRoute = mode === 'file' && !participantsUsesPlainFileRoute();
        const choiceReason = sessionChoiceBlockReasonForRoute(
            { mode, useMergeRoute },
            participantsRepeatConflicts,
            participantsSessionCandidates,
            participantsSessionChoice
        );
        if (choiceReason) return choiceReason;
        if (participantsUsesPlainFileRoute() && participantsSessionMapPanel && participantsSessionMapPanel.isPending()) {
            return 'Map the session name first (Session mapping panel above).';
        }
        // Errors found in the source table by the preview (the backend refuses them too).
        const dataErrors = window.lastParticipantsPreviewData?.data_errors;
        if (Array.isArray(dataErrors) && dataErrors.length) {
            return 'Fix the errors in the source file (listed under the preview), then choose it again.';
        }
        return '';
    }

    function canApplyParticipantsConversion() {
        if (!participantsPreviewCompleted || !participantsAnnotationGate.isConfirmed()) {
            return false;
        }

        if (participantsSessionBlockReason()) {
            return false;
        }

        if (!hasParticipantsResolvedIdSelection()) {
            return false;
        }

        const previewData = window.lastParticipantsPreviewData;
        if (previewData && previewData.merge_mode) {
            const harmonizationState = assessParticipantsMergeHarmonizationState(previewData);
            return Boolean(previewData.can_apply) && !harmonizationState.hasInvalidKeepBoth;
        }

        return true;
    }

    function participantsConvertReadyHint() {
        return participantsAnnotationGate.isConfirmed()
            ? getParticipantsWorkflowUiCopy().convertReadyHint
            : 'Confirm the annotation (step 3) first';
    }

    function updateParticipantsMergeApplyStatusBadge(previewData = window.lastParticipantsPreviewData) {
        const badge = document.getElementById('participantsMergeApplyStatusBadge');
        if (!badge) {
            return;
        }

        const isMergePreview = Boolean(previewData && previewData.merge_mode);
        if (!participantsPreviewCompleted || !isMergePreview) {
            badge.classList.add('d-none');
            badge.textContent = '';
            badge.className = 'badge d-none';
            return;
        }

        const harmonizationState = assessParticipantsMergeHarmonizationState(previewData);
        const conflictCount = Number(previewData.conflict_count || 0);
        const sessionResolutionRequired = Boolean(previewData.session_resolution_required);

        badge.classList.remove('d-none', 'bg-success', 'bg-warning', 'bg-danger', 'bg-secondary', 'text-dark');

        if (!hasParticipantsResolvedIdSelection()) {
            badge.classList.add('bg-warning', 'text-dark');
            badge.textContent = 'Apply blocked: choose ID column';
            return;
        }

        if (harmonizationState.hasInvalidKeepBoth) {
            badge.classList.add('bg-danger');
            badge.textContent = 'Apply blocked: invalid Keep both names';
            return;
        }

        if (conflictCount > 0) {
            badge.classList.add('bg-warning', 'text-dark');
            badge.textContent = 'Apply blocked: unresolved conflicts';
            return;
        }

        if (sessionResolutionRequired) {
            badge.classList.add('bg-warning', 'text-dark');
            badge.textContent = 'Apply blocked: choose session resolution';
            return;
        }

        if (Boolean(previewData.can_apply)) {
            badge.classList.add('bg-success');
            badge.textContent = 'Apply ready';
            return;
        }

        badge.classList.add('bg-secondary');
        badge.textContent = 'Apply blocked';
    }

    function getParticipantsCaseDetails(caseId) {
        const hasAnyParticipantFile = Boolean(participantsExistingFilesInfo && participantsExistingFilesInfo.exists);

        if (caseId === '2') {
            return {
                caseId: '2',
                title: 'Modify',
                subtitle: 'In-place update',
                description: 'Current participant files stay the source of truth.',
                useCaseHint: 'Edit the saved participant files in place.',
                actionLabel: 'Modify',
                iconClass: 'fas fa-pen-to-square',
                iconToneClass: 'participants-case-card-icon-existing',
                badgeClass: 'bg-success',
                borderClass: 'border-success',
            };
        }

        if (caseId === '3') {
            return {
                caseId: '3',
                title: 'Merge',
                subtitle: 'Safe merge',
                description: 'Adds missing values, new participants, and new columns safely.',
                useCaseHint: 'Import one table without overwriting conflicts.',
                actionLabel: 'Merge',
                iconClass: 'fas fa-code-branch',
                iconToneClass: 'participants-case-card-icon-merge',
                badgeClass: 'bg-warning text-dark',
                borderClass: 'border-warning',
            };
        }

        return {
            caseId: '1',
            title: 'Replace',
            subtitle: 'Full replace',
            description: 'Current participant files are replaced from one import.',
            useCaseHint: 'Imported table becomes the new source of truth.',
            actionLabel: 'Replace',
            iconClass: 'fas fa-file-import',
            iconToneClass: 'participants-case-card-icon-import',
            badgeClass: 'bg-primary',
            borderClass: 'border-primary',
        };
    }

    function getParticipantsWorkflowUiCopy() {
        const mode = getParticipantsWorkflowMode();
        const hasSelectedCase = hasParticipantsSelectedCase();
        const hasAnyParticipantFile = Boolean(participantsExistingFilesInfo && participantsExistingFilesInfo.exists);
        const canModify = canModifyExistingParticipants();
        const fileAction = mode === 'file' && canModify ? getParticipantsFileAction() : 'replace';
        const willReplaceExisting = mode === 'file' && fileAction === 'replace' && hasAnyParticipantFile;

        if (requiresParticipantsCaseSelection() && !hasSelectedCase) {
            return {
                previewLabel: '1. Choose Workflow',
                previewHint: 'Select Replace, Modify, or Merge to continue.',
                mappingHint: 'Choose a workflow first. Import-based options unlock additional source columns after review.',
                convertLabel: '4. Save Participant Files',
                convertPendingHint: 'Choose a workflow to continue',
                convertReadyHint: 'Choose a workflow to continue',
                workflowSummaryOutput: 'Output: choose a workflow to see how participant files will be updated',
            };
        }

        if (mode === 'existing') {
            return {
                previewLabel: '1. Review Existing Participant Files',
                previewHint: 'Review the current participants.tsv and participants.json from the active project.',
                mappingHint: 'Use Merge if you need to bring back a removed variable from another source file.',
                convertLabel: '2. Save Existing Participant Files',
                convertPendingHint: 'Run step 1 to review current participant files',
                convertReadyHint: 'Ready to update existing files in project',
                workflowSummaryOutput: 'Output: update participants.tsv + participants.json in project',
            };
        }

        if (fileAction === 'merge' && canModify) {
            return {
                previewLabel: '1. Preview Merge',
                previewHint: 'Check matches, fills, new participants, and conflicts before applying the merge.',
                mappingHint: 'Include non-core fields from the imported source file.',
                convertLabel: '4. Apply Merge',
                convertPendingHint: 'Run step 1 to preview the merge',
                convertReadyHint: 'Ready to apply conflict-free merge',
                workflowSummaryOutput: 'Output: apply safe in-place merge to participants.tsv + participants.json',
            };
        }

        if (willReplaceExisting) {
            return {
                previewLabel: '1. Review Replacement File',
                previewHint: 'Check the imported columns and sample values before replacing the current participant files.',
                mappingHint: 'Include non-core fields from the imported source file.',
                convertLabel: '4. Replace Participant Files',
                convertPendingHint: 'Run step 1 to review the replacement file',
                convertReadyHint: 'Ready to replace existing files in project',
                workflowSummaryOutput: 'Output: replace participants.tsv + participants.json in project',
            };
        }

        return {
            previewLabel: '1. Review Participant Fields',
            previewHint: 'Check detected columns and sample values before creating participant files.',
            mappingHint: 'Include non-core fields from the imported source file.',
            convertLabel: '4. Create Participant Files',
            convertPendingHint: 'Run step 1 first',
            convertReadyHint: 'Ready to create files in project',
            workflowSummaryOutput: 'Output: create participants.tsv + participants.json in project',
        };
    }

    function getParticipantsGuidanceCopy() {
        const workflowState = getParticipantsWorkflowState();
        const activeCase = getParticipantsActiveCaseState();
        const hasAnyParticipantFile = Boolean(participantsExistingFilesInfo && participantsExistingFilesInfo.exists);
        const existingFiles = getExistingParticipantFileNames();
        const fileListText = existingFiles.length > 0 ? existingFiles.join(', ') : 'participants.tsv';

        if (!requiresParticipantsCaseSelection()) {
            return {
                introTitle: 'Use this tab to create the dataset-level sociodemographics files.',
                introBody: workflowState.metadata_without_tsv
                    ? 'participants.json exists, but participants.tsv is still missing. Start from one imported table so PRISM can rebuild the participant files from a single source of truth.'
                    : 'No participant files are available yet. Start from one imported table and let PRISM create participants.tsv plus participants.json from that source.',
                modeHint: workflowState.metadata_without_tsv
                    ? 'participants.json was detected without participants.tsv. Import mode is required until a participants.tsv exists.'
                    : 'No participants.tsv found yet. Import a participant table to create the first participant files.',
                caseGuideHint: '',
                checklist: [
                    'Choose the participant source file and confirm the detected ID column.',
                    'Run the review step to confirm sample values and output columns.',
                    'Add the columns you need beyond the standard ones (e.g. IQ), then adjust metadata.',
                    hasAnyParticipantFile
                        ? 'Create or rebuild the participant files from the imported source of truth.'
                        : 'Create participants.tsv and participants.json in the current project.',
                ],
            };
        }

        if (!activeCase) {
            return {
                introTitle: 'Use this tab to update existing participant files.',
                introBody: 'participants.tsv is already present. Choose the workflow that matches your intent before PRISM enables review or save.',
                modeHint: `Detected existing participant files: ${fileListText}. Choose a workflow to continue.`,
                caseGuideHint: 'Nothing is preselected. Choose the workflow that matches your goal before preview or save.',
                checklist: [
                    'Choose Replace to import a new source of truth, Modify to review saved files in place, or Merge to safe-merge an imported table.',
                    'If you choose Replace or Merge, select the participant source file and confirm the detected ID column.',
                    'Run the review step to confirm sample values and output columns before saving.',
                    'Save only after the selected workflow matches your intent.',
                ],
            };
        }

        if (activeCase.caseId === '2') {
            return {
                introTitle: 'Modify workflow selected.',
                introBody: 'PRISM will keep the current participants.tsv and participants.json as the source of truth and save your updates in place.',
                modeHint: 'Modify selected. Review the saved participant files and update their metadata in place.',
                caseGuideHint: 'Modify works directly on the current project files. Use Merge if you need to bring back a removed variable from another source file.',
                checklist: [
                    'Review the current participants.tsv and participants.json from the active project.',
                    'Optional: adjust metadata or normalize the saved files in place.',
                    'Save the existing participant files when the preview matches your intent.',
                ],
            };
        }

        if (activeCase.caseId === '3') {
            return {
                introTitle: 'Merge workflow selected.',
                introBody: 'PRISM will preview a safe merge from an imported table into the current participants.tsv. Conflicts must be resolved before apply.',
                modeHint: 'Merge selected. Choose the participant source file and confirm the detected ID column before previewing the merge.',
                caseGuideHint: 'Merge only fills missing values, adds new participants, and adds new columns. Conflicting non-empty overlaps block apply.',
                checklist: [
                    'Choose the incoming participant source file and confirm the detected ID column.',
                    'Preview the merge to inspect matches, fills, new participants, and conflicts.',
                    'Optional: adjust metadata for newly included columns.',
                    'Apply the merge only after the preview is conflict-free.',
                ],
            };
        }

        return {
            introTitle: hasAnyParticipantFile ? 'Replace workflow selected.' : 'Create participant files from an imported source.',
            introBody: hasAnyParticipantFile
                ? 'PRISM will use one imported table as the new source of truth and replace the current participant files.'
                : 'PRISM will use one imported table as the source of truth to create the first participant files for this project.',
            modeHint: 'Replace selected. Choose the participant source file and confirm the detected ID column before review.',
            caseGuideHint: 'Replace uses one imported table as the source of truth.',
            checklist: [
                'Choose the participant source file and confirm the detected ID column.',
                'Run the review step to confirm sample values and output columns.',
                'Add the columns you need beyond the standard ones (e.g. IQ), then adjust metadata.',
                hasAnyParticipantFile
                    ? 'Replace the current participant files with the imported source of truth.'
                    : 'Create participants.tsv and participants.json in the current project.',
            ],
        };
    }

    function renderParticipantsQuickChecklist(items) {
        const quickChecklist = document.getElementById('participantsQuickChecklist');
        if (!quickChecklist) {
            return;
        }

        if (!Array.isArray(items) || items.length === 0) {
            quickChecklist.textContent = 'No checklist is available yet.';
            return;
        }

        quickChecklist.innerHTML = items.map((item, index) => `
            <div class="small d-flex align-items-start${index < items.length - 1 ? ' mb-2' : ''}">
                <i class="fas fa-check-circle text-success me-2 mt-1"></i>
                <span>${escapeHtml(String(item || ''))}</span>
            </div>
        `).join('');
    }

    function updateParticipantsIntroUi() {
        const introTitle = document.getElementById('participantsIntroTitle');
        const introBody = document.getElementById('participantsIntroBody');
        const guidanceCopy = getParticipantsGuidanceCopy();

        if (introTitle) {
            introTitle.textContent = guidanceCopy.introTitle;
        }
        if (introBody) {
            introBody.textContent = guidanceCopy.introBody;
        }

        renderParticipantsQuickChecklist(guidanceCopy.checklist);
    }

    function getParticipantsActiveCaseState() {
        if (!hasParticipantsSelectedCase()) {
            return null;
        }

        const activeCaseId = normalizeParticipantsCaseId(participantsSelectedCaseId)
            || normalizeParticipantsCaseId(getParticipantsWorkflowState().default_case)
            || '1';

        return getParticipantsCaseDetails(activeCaseId);
    }

    function updateParticipantsCaseGuideUi() {
        const caseGuide = document.getElementById('participantsCaseGuide');
        const caseGuideHint = document.getElementById('participantsCaseGuideHint');
        const activeBadge = document.getElementById('participantsActiveCaseBadge');
        const activeDescription = document.getElementById('participantsActiveCaseDescription');
        const cardsContainer = document.getElementById('participantsCaseGuideCards');
        if (!caseGuide || !caseGuideHint || !activeBadge || !activeDescription || !cardsContainer) {
            return;
        }

        const workflowState = getParticipantsWorkflowState();
        const guidanceCopy = getParticipantsGuidanceCopy();
        const availableCases = getAvailableParticipantsCases();
        const activeCase = getParticipantsActiveCaseState();

        if (!workflowState.show_case_guide || availableCases.length === 0) {
            caseGuide.classList.add('d-none');
            caseGuideHint.textContent = '';
            activeBadge.textContent = 'Choose a workflow';
            activeBadge.className = 'badge bg-secondary';
            activeDescription.textContent = '';
            activeDescription.classList.add('d-none');
            cardsContainer.innerHTML = '';
            return;
        }

        caseGuide.classList.remove('d-none');
        caseGuideHint.textContent = guidanceCopy.caseGuideHint || 'Choose the workflow that matches your goal before preview or save.';

        if (activeCase) {
            activeBadge.innerHTML = `
                <i class="${escapeHtml(activeCase.iconClass)}" aria-hidden="true"></i>
                <span>Current: ${escapeHtml(activeCase.actionLabel)}</span>
            `;
            activeBadge.className = `badge ${activeCase.badgeClass} d-inline-flex align-items-center gap-1`;
            activeDescription.textContent = '';
            activeDescription.classList.add('d-none');
        } else {
            activeBadge.textContent = 'Choose a workflow';
            activeBadge.className = 'badge bg-secondary';
            activeDescription.textContent = 'Pick the workflow that matches your goal. Review and save stay disabled until you choose.';
            activeDescription.classList.remove('d-none');
        }

        cardsContainer.innerHTML = availableCases.map((caseId) => {
            const caseDetails = getParticipantsCaseDetails(caseId);
            const isSelected = Boolean(activeCase && activeCase.caseId === caseId);
            const cardClasses = isSelected
                ? `${caseDetails.borderClass} bg-light shadow-sm`
                : 'border-secondary';
            const badgeClass = isSelected ? caseDetails.badgeClass : 'bg-secondary';
            const badgeText = isSelected ? 'Current' : 'Select';

            return `
                <div class="col-md-4">
                    <button
                        type="button"
                        class="btn p-0 text-start border-0 bg-transparent w-100 h-100 participants-case-select"
                        data-participants-case-id="${escapeHtml(caseId)}"
                        aria-pressed="${isSelected ? 'true' : 'false'}"
                    >
                        <div class="participants-case-card border rounded p-3 h-100 text-dark ${cardClasses}">
                            <div class="d-flex justify-content-between align-items-start gap-2">
                                <div class="d-flex align-items-start gap-3">
                                    <span class="participants-case-card-icon ${escapeHtml(caseDetails.iconToneClass)}" aria-hidden="true">
                                        <i class="${escapeHtml(caseDetails.iconClass)}"></i>
                                    </span>
                                    <div>
                                        <div class="participants-case-card-title">${escapeHtml(caseDetails.title)}</div>
                                        <div class="participants-case-card-label small text-muted">${escapeHtml(caseDetails.subtitle)}</div>
                                        <div class="participants-case-card-hint small">${escapeHtml(caseDetails.useCaseHint)}</div>
                                    </div>
                                </div>
                                <span class="badge ${badgeClass}">${escapeHtml(badgeText)}</span>
                            </div>
                            <div class="participants-case-card-detail small mt-3">${escapeHtml(caseDetails.description)}</div>
                        </div>
                    </button>
                </div>
            `;
        }).join('');
    }

    function updateParticipantsWorkflowModeUi() {
        const fileSection = document.getElementById('participantsFileInputSection');
        const previewActionCol = document.getElementById('participantsPreviewActionCol');
        const mappingActionCol = document.getElementById('participantsMappingActionCol');
        const previewBtnLabel = document.getElementById('participantsPreviewBtnLabel');
        const previewHint = document.getElementById('participantsPreviewHint');
        const mappingHint = document.getElementById('participantsMappingHint');
        const convertBtnLabel = document.getElementById('participantsConvertBtnLabel');
        const convertHint = document.getElementById('convertBtnHint');
        const summaryOutput = document.getElementById('participantsWorkflowSummaryOutput');

        const mode = getParticipantsWorkflowMode();
        const hasSelectedCase = hasParticipantsSelectedCase();
        const showMappingAction = mode === 'file' && hasSelectedCase;
        if (fileSection) {
            fileSection.classList.toggle('d-none', mode !== 'file' || !hasSelectedCase);
        }

        if (mappingActionCol) {
            mappingActionCol.classList.toggle('d-none', !showMappingAction);
        }

        [previewActionCol].forEach((column) => {
            if (!column) {
                return;
            }
            column.classList.remove('col-md-4', 'col-md-6');
            column.classList.add(showMappingAction ? 'col-md-4' : 'col-md-6');
        });

        if (!showMappingAction) {
            setParticipantsAdditionalVariablesEnabled(false);
        }

        const workflowUiCopy = getParticipantsWorkflowUiCopy();

        if (previewBtnLabel) {
            previewBtnLabel.textContent = workflowUiCopy.previewLabel;
        }
        if (previewHint) {
            previewHint.textContent = workflowUiCopy.previewHint;
        }
        if (convertBtnLabel) {
            convertBtnLabel.textContent = workflowUiCopy.convertLabel;
        }
        if (mappingHint) {
            mappingHint.textContent = workflowUiCopy.mappingHint;
        }
        if (convertHint && !participantsPreviewCompleted) {
            convertHint.textContent = workflowUiCopy.convertPendingHint;
        }
        if (summaryOutput) {
            summaryOutput.textContent = workflowUiCopy.workflowSummaryOutput;
        }

        updateParticipantsIntroUi();
        updateParticipantsCaseGuideUi();
    }
    
    function updateParticipantsSelectedFileName() {
        const fileNameField = document.getElementById('participantsSelectedFileName');
        if (!fileNameField) return;

        const selected = resolveParticipantsFileName(
            getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath()
        );
        fileNameField.value = selected || 'No file selected';
    }
    
    function resetParticipantsPanelState({ preserveImportConfig = false } = {}) {
        participantsPreviewCompleted = false;
        participantsAnnotationGate.reset();
        if (!preserveImportConfig) {
            participantsSessionsFromDate = false;
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;
        }
    
        const previewResults = document.getElementById('participantsPreviewResults');
        const schemaPreview = document.getElementById('neurobagelSchemaPreview');
        const conversionProgress = document.getElementById('participantsConversionProgress');
        const conversionLog = document.getElementById('participantsConversionLog');
        const errorDiv = document.getElementById('participantsError');
        const infoDiv = document.getElementById('participantsInfo');
        const successDiv = document.getElementById('participantsSuccess');
        const availabilityInfo = document.getElementById('participantsPreviewAvailabilityInfo');
        const warningDiv = document.getElementById('participantsExistingFilesWarning');
        const workflowSummary = document.getElementById('participantsWorkflowSummary');
        const mergeSummary = document.getElementById('participantsMergeSummary');
        const forceOverwrite = document.getElementById('participantsForceOverwrite');
        const convertBtn = document.getElementById('participantsConvertBtn');
        const convertHint = document.getElementById('convertBtnHint');
        const applyStatusBadge = document.getElementById('participantsMergeApplyStatusBadge');
        const confirmAnnotBtn = document.getElementById('participantsAnnotationConfirmBtn');
        const previewTableHead = document.querySelector('#participantsPreviewTable thead');
        const previewTableBody = document.querySelector('#participantsPreviewTable tbody');
        const previewCount = document.getElementById('participantsPreviewCount');
        const schemaJsonCode = document.getElementById('schemaJsonCode');
        const sheetInput = document.getElementById('participantsSheet');
        const separator = document.getElementById('participantsSeparator');
        const idGroup = document.getElementById('participantsIdColumnGroup');
    
        if (previewResults) previewResults.classList.add('d-none');
        if (schemaPreview) schemaPreview.classList.add('d-none');
        if (conversionProgress) conversionProgress.classList.add('d-none');
        if (conversionLog) conversionLog.innerHTML = '';
        if (errorDiv) {
            errorDiv.classList.add('d-none');
            errorDiv.textContent = '';
        }
        if (infoDiv) {
            infoDiv.classList.add('d-none');
            infoDiv.innerHTML = '';
        }
        if (successDiv) {
            successDiv.classList.add('d-none');
            successDiv.innerHTML = '';
        }
        if (availabilityInfo) availabilityInfo.classList.add('d-none');
        participantsOverwriteWarningRequested = false;
        if (warningDiv) warningDiv.classList.add('d-none');
        if (workflowSummary) workflowSummary.classList.add('d-none');
        if (mergeSummary) mergeSummary.classList.add('d-none');
        if (forceOverwrite) forceOverwrite.checked = false;
    
        if (convertBtn) {
            convertBtn.disabled = true;
            convertBtn.classList.remove('btn-success');
            convertBtn.classList.add('btn-outline-secondary');
        }
        if (convertHint) convertHint.textContent = getParticipantsWorkflowUiCopy().convertPendingHint;
        if (applyStatusBadge) {
            applyStatusBadge.className = 'badge d-none';
            applyStatusBadge.textContent = '';
        }
        if (confirmAnnotBtn) confirmAnnotBtn.disabled = true;
    
        if (previewTableHead) previewTableHead.innerHTML = '';
        if (previewTableBody) previewTableBody.innerHTML = '';
        if (previewCount) previewCount.textContent = '0 participants';
        if (schemaJsonCode) schemaJsonCode.textContent = '';
    
        if (!preserveImportConfig) {
            if (sheetInput) sheetInput.value = '';
            if (separator) separator.value = 'auto';
            clearRememberedParticipantsIdColumn();
            setParticipantsIdColumnOptions([], 'auto', true);
            setParticipantsIdSelectionRequired(false);
            if (idGroup) idGroup.classList.add('d-none');
        }
    
        window.lastParticipantsPreviewData = null;
        window.neurobagelSchema = null;
        window.existingParticipantsData = null;
        window.participantsTsvData = null;
        window.pendingAdditionalParticipantColumns = [];
        window.currentAdditionalParticipantColumns = [];
        window.excludedParticipantColumns = [];
        window.participantsMergeHarmonizationDecisions = {};
        window.participantsMergeSessionResolutionDecisions = {};
        participantsScreeningTicks = null;
        setParticipantsAdditionalVariablesEnabled(false);
    
        const widgetContainer = document.getElementById('neurobagelWidgetContainer');
        if (widgetContainer) widgetContainer.innerHTML = '';
    }
    
    async function parseParticipantsJsonResponse(response) {
        const rawText = await response.text();
    
        try {
            return JSON.parse(rawText);
        } catch (strictErr) {
            // Some backends may emit non-standard JSON tokens like NaN/Infinity.
            // Normalize them to null so the preview flow can continue.
            const normalized = rawText
                .replace(/\bNaN\b/g, 'null')
                .replace(/\b-Infinity\b/g, 'null')
                .replace(/\bInfinity\b/g, 'null');
    
            try {
                return JSON.parse(normalized);
            } catch (lenientErr) {
                throw strictErr;
            }
        }
    }
    
    function isExcelParticipantsFile(fileOrPath) {
        const name = resolveParticipantsFileName(fileOrPath).toLowerCase();
        return Boolean(name && name.endsWith('.xlsx'));
    }

    function isDelimitedParticipantsFile(fileOrPath) {
        const name = resolveParticipantsFileName(fileOrPath).toLowerCase();
        return name.endsWith('.csv') || name.endsWith('.tsv');
    }

    function isSupportedParticipantsImportFile(fileOrPath) {
        const name = resolveParticipantsFileName(fileOrPath).toLowerCase();
        if (!name) {
            return false;
        }
        return (
            name.endsWith('.xlsx')
            || name.endsWith('.csv')
            || name.endsWith('.tsv')
            || name.endsWith('.sav')
            || name.endsWith('.rds')
            || name.endsWith('.rdata')
            || name.endsWith('.rda')
            || name.endsWith('.lsa')
        );
    }
    
    function updateParticipantsSheetMetadata(metadata = null) {
        const sheetInput = document.getElementById('participantsSheet');
        const parsedCount = metadata && metadata.non_empty_sheet_count !== undefined && metadata.non_empty_sheet_count !== null
            ? Number(metadata.non_empty_sheet_count)
            : metadata && metadata.sheet_count !== undefined && metadata.sheet_count !== null
                ? Number(metadata.sheet_count)
            : Number.NaN;
        const hasExplicitShowValue = metadata && typeof metadata.show_sheet_selector === 'boolean';
    
        participantsExcelSheetCount = Number.isFinite(parsedCount) ? parsedCount : null;
        participantsShowSheetSelector = hasExplicitShowValue ? Boolean(metadata.show_sheet_selector) : null;
        participantsSheetMetadataPending = false;
    
        if (sheetInput && participantsShowSheetSelector === false) {
            sheetInput.value = '';
        }
    
        updateParticipantsInputVisibility();
    }
    
    function updateParticipantsInputVisibility() {
        const mode = getParticipantsWorkflowMode();
        const hasSelectedCase = hasParticipantsSelectedCase();
        const fileSection = document.getElementById('participantsFileInputSection');
        const sheetGroup = document.getElementById('participantsSheetGroup');
        const idGroup = document.getElementById('participantsIdColumnGroup');
        const separatorGroup = document.getElementById('participantsSeparatorGroup');
        const separatorSelect = document.getElementById('participantsSeparator');

        if (fileSection) {
            fileSection.classList.toggle('d-none', mode !== 'file' || !hasSelectedCase);
        }

        if (mode !== 'file' || !hasSelectedCase) {
            if (sheetGroup) sheetGroup.classList.add('d-none');
            if (separatorGroup) separatorGroup.classList.add('d-none');
            if (idGroup) idGroup.classList.add('d-none');
            if (separatorSelect) separatorSelect.value = 'auto';
            return;
        }
    
        const selectedSource = getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath();
        const isExcel = isExcelParticipantsFile(selectedSource);
        const isDelimited = isDelimitedParticipantsFile(selectedSource);
        const showSheetGroup = isExcel
            && !participantsSheetMetadataPending
            && (
                participantsShowSheetSelector !== null
                    ? participantsShowSheetSelector
                    : (participantsExcelSheetCount === null || participantsExcelSheetCount > 1)
            );
    
        if (sheetGroup) {
            sheetGroup.classList.toggle('d-none', !showSheetGroup);
        }
    
        if (separatorGroup) {
            separatorGroup.classList.toggle('d-none', !isDelimited);
        }
        if (!isDelimited && separatorSelect) {
            separatorSelect.value = 'auto';
        }
    
        if (!selectedSource && idGroup) {
            idGroup.classList.add('d-none');
        }
    }
    
    function setParticipantsIdSelectionRequired(isRequired) {
        participantsIdSelectionRequired = Boolean(isRequired);
        const idLabel = document.getElementById('participantsIdColumnLabel');
        const idHint = document.getElementById('participantsIdColumnHint');

        if (idLabel) {
            idLabel.innerHTML = isRequired
                ? 'ID Column <span class="badge bg-danger ms-1">REQUIRED</span>'
                : 'ID Column';
        }

        if (idHint) {
            idHint.textContent = isRequired
                ? 'Select the source ID column. It will be renamed to participant_id.'
                : 'Detected source ID column. It will be renamed to participant_id in output.';
        }
    }

    function clearRememberedParticipantsIdColumn() {
        participantsRememberedIdColumn = '';
    }

    function rememberParticipantsIdColumn(value) {
        const cleanedValue = String(value || '').trim();
        participantsRememberedIdColumn = cleanedValue && cleanedValue !== 'auto'
            ? cleanedValue
            : '';
        return participantsRememberedIdColumn;
    }

    function getRememberedParticipantsIdColumn(columns = null) {
        const cleanedValue = String(participantsRememberedIdColumn || '').trim();
        if (!cleanedValue) {
            return '';
        }

        if (!Array.isArray(columns) || columns.length === 0) {
            return cleanedValue;
        }

        return columns.some((columnName) => String(columnName || '').trim() === cleanedValue)
            ? cleanedValue
            : '';
    }

    function getCurrentParticipantsIdColumnValue(columns = null) {
        const currentValue = String(document.getElementById('participantsIdColumn')?.value || '').trim();
        if (currentValue && currentValue !== 'auto') {
            rememberParticipantsIdColumn(currentValue);
            return currentValue;
        }

        return getRememberedParticipantsIdColumn(columns);
    }

    function hasParticipantsResolvedIdSelection() {
        if (getParticipantsWorkflowMode() !== 'file') {
            return true;
        }

        if (!hasParticipantsFileSelection()) {
            return false;
        }

        if (!participantsIdSelectionRequired) {
            return true;
        }

        const idColumn = getCurrentParticipantsIdColumnValue();
        return Boolean(idColumn && idColumn !== 'auto');
    }

    function setParticipantsIdColumnOptions(columns, selectedValue = 'auto', allowAutoOption = true) {
        const idSelect = document.getElementById('participantsIdColumn');
        if (!idSelect) return;
    
        idSelect.innerHTML = '';
    
        if (allowAutoOption) {
            const autoOpt = document.createElement('option');
            autoOpt.value = 'auto';
            autoOpt.textContent = 'Auto-detect';
            idSelect.appendChild(autoOpt);
        } else {
            const placeholderOpt = document.createElement('option');
            placeholderOpt.value = '';
            placeholderOpt.textContent = 'Select ID column...';
            placeholderOpt.disabled = true;
            placeholderOpt.selected = true;
            idSelect.appendChild(placeholderOpt);
        }
    
        if (Array.isArray(columns)) {
            columns.forEach((col) => {
                const colName = String(col || '').trim();
                if (!colName) return;
                const opt = document.createElement('option');
                opt.value = colName;
                opt.textContent = colName;
                idSelect.appendChild(opt);
            });
        }
    
        const normalized = String(selectedValue || '').trim();
        if (normalized && [...idSelect.options].some((opt) => opt.value === normalized)) {
            idSelect.value = normalized;
        } else if (allowAutoOption && [...idSelect.options].some((opt) => opt.value === 'auto')) {
            idSelect.value = 'auto';
        } else if (!allowAutoOption && [...idSelect.options].some((opt) => opt.value === '')) {
            idSelect.value = '';
        } else if (idSelect.options.length > 0) {
            idSelect.value = idSelect.options[0].value;
        } else {
            idSelect.value = '';
        }

        const resolvedValue = String(idSelect.value || '').trim();
        if (resolvedValue && resolvedValue !== 'auto') {
            rememberParticipantsIdColumn(resolvedValue);
        }
    }
    
    async function autoDetectParticipantsIdColumn() {
        const idGroup = document.getElementById('participantsIdColumnGroup');
        const idSelect = document.getElementById('participantsIdColumn');
        const idHint = document.getElementById('participantsIdColumnHint');
        const sheetInput = document.getElementById('participantsSheet');

        const selectedFile = getParticipantsSelectedLocalFile();
        const selectedServerPath = getParticipantsSelectedServerFilePath();
        const selectedSource = selectedFile || selectedServerPath;
        if (!selectedSource) {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;
            clearRememberedParticipantsIdColumn();
            setParticipantsIdColumnOptions([], 'auto', true);
            setParticipantsIdSelectionRequired(false);
            updateParticipantsInputVisibility();
            if (idGroup) idGroup.classList.add('d-none');
            return;
        }

        if (!isSupportedParticipantsImportFile(selectedSource)) {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;
            clearRememberedParticipantsIdColumn();
            updateParticipantsInputVisibility();
            setParticipantsIdColumnOptions([], '', false);
            setParticipantsIdSelectionRequired(true);
            if (idHint) {
                idHint.textContent = 'Unsupported file format. Use .xlsx, .csv, .tsv, .sav, .rds, .rdata, .rda, or .lsa.';
            }
            if (idGroup) idGroup.classList.remove('d-none');
            return;
        }
    
        try {
            const formData = new FormData();
            if (selectedFile) {
                formData.append('file', selectedFile);
            } else {
                formData.append('source_file_path', selectedServerPath);
            }

            if (isExcelParticipantsFile(selectedSource) && sheetInput && sheetInput.value) {
                formData.append('sheet', sheetInput.value);
            }
            const separator = document.getElementById('participantsSeparator')?.value || 'auto';
            formData.append('separator', separator);
            appendLimesurveyFlag(formData);
    
            const response = await fetchWithApiFallback('/api/participants-detect-id', {
                method: 'POST',
                body: formData
            });
            const data = await parseParticipantsJsonResponse(response);
    
            if (!response.ok) {
                throw new Error(data.error || 'ID detection failed');
            }
    
            updateParticipantsSheetMetadata(data);

                const availableSourceColumns = Array.isArray(data.columns) ? data.columns : [];
                const preservedId = getCurrentParticipantsIdColumnValue(availableSourceColumns);
                const idSelectionRequired = Boolean(data.id_selection_required);
                const detectedId = String(data.source_id_column || data.suggested_id_column || data.id_column || '').trim();
                const selectedId = preservedId || detectedId;

            setParticipantsIdSelectionRequired(idSelectionRequired);
            setParticipantsIdColumnOptions(
                    availableSourceColumns,
                selectedId,
                false
            );

            if (idSelectionRequired) {
                if (idHint) idHint.textContent = 'Select the source ID column manually. It will be renamed to participant_id.';
            } else {
                if (idSelect && selectedId) idSelect.value = selectedId;
                if (idHint) idHint.textContent = 'Confirm or change the detected source ID column. It will be renamed to participant_id in output.';
            }
            if (selectedId) {
                rememberParticipantsIdColumn(selectedId);
            } else if (idSelectionRequired) {
                clearRememberedParticipantsIdColumn();
            }
            if (idGroup) idGroup.classList.remove('d-none');
        } catch (error) {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;
            updateParticipantsInputVisibility();
            console.warn('Participants ID auto-detection failed:', error);
            clearRememberedParticipantsIdColumn();
            setParticipantsIdColumnOptions([], '', false);
            setParticipantsIdSelectionRequired(true);
            if (idHint) idHint.textContent = error?.message || 'Automatic detection unavailable. Select the source ID column manually.';
            if (idGroup) idGroup.classList.remove('d-none');
        }
    }
    
    // Enable/disable buttons based on file selection and preview state
    function updateParticipantsButtonState({ skipIdAutoDetect = false } = {}) {
        const mode = getParticipantsWorkflowMode();
        const hasSelectedCase = hasParticipantsSelectedCase();
        const selectedSource = getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath();
        const hasFile = Boolean(selectedSource);
        
        const previewBtn = document.getElementById('participantsPreviewBtn');
        const convertBtn = document.getElementById('participantsConvertBtn');
        const confirmAnnotBtn = document.getElementById('participantsAnnotationConfirmBtn');

        if (!hasSelectedCase) {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;

            if (previewBtn) previewBtn.disabled = true;
            if (convertBtn) convertBtn.disabled = true;
            if (confirmAnnotBtn) confirmAnnotBtn.disabled = true;
            renderParticipantsOverwriteWarning(false);
            updateParticipantsInputVisibility();
            updateParticipantsSelectedFileName();
            updateParticipantsMergeApplyStatusBadge();
            return;
        }

        if (mode === 'existing') {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;

            if (previewBtn) previewBtn.disabled = !canModifyExistingParticipants();
            if (convertBtn) convertBtn.disabled = !canApplyParticipantsConversion();
            if (confirmAnnotBtn) confirmAnnotBtn.disabled = !participantsPreviewCompleted || !participantsAnnotationWidgetReady;
            renderParticipantsOverwriteWarning(false);
            updateParticipantsInputVisibility();
            updateParticipantsSelectedFileName();
            updateParticipantsMergeApplyStatusBadge();
            return;
        }

        if (hasFile) {
            if (!skipIdAutoDetect) {
                participantsExcelSheetCount = null;
                participantsShowSheetSelector = null;
                participantsSheetMetadataPending = isExcelParticipantsFile(selectedSource);
            }
            if (previewBtn) previewBtn.disabled = false;
            // Convert is only enabled if preview has been completed
            if (convertBtn) convertBtn.disabled = !canApplyParticipantsConversion();
            if (confirmAnnotBtn) confirmAnnotBtn.disabled = !participantsPreviewCompleted || !participantsAnnotationWidgetReady;
            // Re-apply the last requested show/hide state instead of forcing it closed -
            // this runs from the convert button's `finally` block too, which previously
            // clobbered the warning right after it was shown.
            renderParticipantsOverwriteWarning(participantsOverwriteWarningRequested);
            updateParticipantsInputVisibility();
            if (!skipIdAutoDetect) {
                autoDetectParticipantsIdColumn();
            }
        } else {
            participantsExcelSheetCount = null;
            participantsShowSheetSelector = null;
            participantsSheetMetadataPending = false;
            if (previewBtn) previewBtn.disabled = true;
            if (convertBtn) convertBtn.disabled = true;
            if (confirmAnnotBtn) confirmAnnotBtn.disabled = true;
            participantsPreviewCompleted = false;
            updateParticipantsInputVisibility();
        }
    
        updateParticipantsSelectedFileName();
        updateParticipantsMergeApplyStatusBadge();
    }

    function setParticipantsPrimaryActionButtonsDisabled(disabled) {
        const previewBtn = document.getElementById('participantsPreviewBtn');
        const convertBtn = document.getElementById('participantsConvertBtn');
        if (previewBtn) previewBtn.disabled = disabled;
        if (convertBtn) convertBtn.disabled = disabled;
    }
    
    // Attach event listener
    const fileInput = document.getElementById('participantsDataFile');
    if (fileInput) {
        fileInput.addEventListener('change', function() {
            participantsServerFilePath = '';
            resetParticipantsPanelState();
            updateParticipantsButtonState();
        });
    }

    if (fileInput) {
        participantsSourcedataQuickSelectController.initialize();
    }
    
    const participantsBrowseFileBtn = document.getElementById('participantsBrowseFileBtn');
    if (participantsBrowseFileBtn) {
        participantsBrowseFileBtn.addEventListener('click', async function() {
            const pickedPath = await pickServerFile({
                title: 'Select Participants File on Server',
                confirmLabel: 'Use This File',
                extensions: '.xlsx,.csv,.tsv,.sav,.rds,.rdata,.rda,.lsa',
                startPath: getParticipantsSelectedServerFilePath(),
            });
            if (!pickedPath) {
                return;
            }

            participantsServerFilePath = String(pickedPath || '').trim();
            if (fileInput) {
                fileInput.value = '';
            }

            resetParticipantsPanelState();
            updateParticipantsButtonState();
        });
    }
    
    const participantsClearFileBtn = document.getElementById('participantsClearFileBtn');
    if (participantsClearFileBtn && fileInput) {
        participantsClearFileBtn.addEventListener('click', function() {
            clearParticipantsSelectedFile({ resetSourcedataSelection: true });
            resetParticipantsPanelState();
            updateParticipantsButtonState();
        });
    }

    const participantsIdColumn = document.getElementById('participantsIdColumn');
    if (participantsIdColumn) {
        participantsIdColumn.addEventListener('change', function() {
            rememberParticipantsIdColumn(this.value);
            resetParticipantsPanelState({ preserveImportConfig: true });
            updateParticipantsButtonState({ skipIdAutoDetect: true });
        });
    }
    
    const sheetInput = document.getElementById('participantsSheet');
    if (sheetInput) {
        sheetInput.addEventListener('change', function() {
            const selectedSource = getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath();
            if (isExcelParticipantsFile(selectedSource)) {
                autoDetectParticipantsIdColumn();
            }
        });
    }
    
    // the column names change with it, so the ID column is detected again
    document.getElementById('participantsLimesurvey')?.addEventListener('change', () => {
        if (getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath()) {
            autoDetectParticipantsIdColumn();
        }
    });

    const participantsSeparator = document.getElementById('participantsSeparator');
    if (participantsSeparator) {
        participantsSeparator.addEventListener('change', function() {
            const selectedSource = getParticipantsSelectedLocalFile() || getParticipantsSelectedServerFilePath();
            if (isDelimitedParticipantsFile(selectedSource)) {
                autoDetectParticipantsIdColumn();
            }
        });
    }

    if (!window.__participantsProjectChangeListenerBound) {
        window.addEventListener('prism-project-changed', function() {
            pollingRunState.abortActive('Participants polling aborted due to project change.');
            resetParticipantsPanelState();
            updateParticipantsButtonState();
            participantsSourcedataQuickSelectController.refresh(resolveCurrentProjectPath());
        });
        window.__participantsProjectChangeListenerBound = true;
    }

    const participantsCaseGuideCards = document.getElementById('participantsCaseGuideCards');
    if (participantsCaseGuideCards) {
        participantsCaseGuideCards.addEventListener('click', function(event) {
            const trigger = event.target.closest('[data-participants-case-id]');
            if (!trigger) {
                return;
            }

            const caseId = trigger.getAttribute('data-participants-case-id');
            if (!caseId || participantsSelectedCaseId === caseId) {
                return;
            }

            const chosenCase = PARTICIPANTS_CASE_CONFIG[normalizeParticipantsCaseId(caseId)];
            if (
                chosenCase
                && discardsExistingSchema({
                    mode: chosenCase.mode,
                    fileAction: chosenCase.fileAction,
                    hasParticipantsTsv: Boolean(
                        participantsExistingFilesInfo && participantsExistingFilesInfo.has_participants_tsv
                    ),
                })
                && !window.confirm(REPLACE_CONFIRMATION_MESSAGE)
            ) {
                return;
            }

            applyParticipantsWorkflowCase(caseId);
            participantsExplicitCase = {
                projectPath: resolveCurrentProjectPath(),
                caseId: participantsSelectedCaseId || '',
            };
            resetParticipantsPanelState();
            updateParticipantsWorkflowModeUi();
            updateParticipantsButtonState();
            renderParticipantsOverwriteWarning(false);
        });
    }
    
    // Run immediately
    updateParticipantsInputVisibility();
    updateParticipantsButtonState();
    updateParticipantsButtonState();
    setParticipantsAdditionalVariablesEnabled(false);

    function renderParticipantsOverwriteWarning(showWarning = false) {
        participantsOverwriteWarningRequested = Boolean(showWarning);

        const warningDiv = document.getElementById('participantsExistingFilesWarning');
        const messageSpan = document.getElementById('participantsExistingFilesMessage');
        if (!warningDiv || !messageSpan) {
            return;
        }

        const mode = getParticipantsWorkflowMode();
        const show = Boolean(showWarning)
            && mode === 'file'
            && getParticipantsFileAction() === 'replace'
            && participantsExistingFilesInfo
            && participantsExistingFilesInfo.exists;

        if (!show) {
            warningDiv.classList.add('d-none');
            return;
        }

        const files = getExistingParticipantFileNames();
        messageSpan.textContent = files.length > 0
            ? `Found existing files: ${files.join(', ')}`
            : 'Existing participant files will be overwritten.';
        warningDiv.classList.remove('d-none');
    }
    
    // Check for existing participant files
    async function checkExistingParticipantFiles(options = {}) {
        const showOverwriteWarning = Boolean(options && options.showOverwriteWarning);
        try {
            const response = await fetchWithApiFallback('/api/participants-check');
            const data = await response.json();
            const canModify = Boolean(data && (data.can_modify_existing || data.has_participants_tsv));

            participantsExistingFilesInfo = {
                exists: Boolean(data && data.exists),
                files: (data && typeof data.files === 'object' && data.files) ? data.files : {},
                has_participants_tsv: Boolean(data && data.has_participants_tsv),
                has_participants_json: Boolean(data && data.has_participants_json),
                can_modify_existing: canModify,
                workflow: (data && typeof data.workflow === 'object' && data.workflow)
                    ? data.workflow
                    : {
                        state: canModify ? 'case_selection_required' : 'import_required',
                        available_cases: canModify ? ['1', '2', '3'] : ['1'],
                        requires_case_selection: canModify,
                        default_case: canModify ? null : '1',
                        show_case_guide: canModify,
                        mode_options: canModify ? ['file', 'existing'] : ['file'],
                        file_actions: canModify ? ['replace', 'merge'] : ['replace'],
                        metadata_without_tsv: Boolean(data && data.has_participants_json && !data.has_participants_tsv),
                    },
            };

            syncParticipantsWorkflowSelection();
            updateParticipantsWorkflowModeUi();
            updateParticipantsButtonState();
            renderParticipantsOverwriteWarning(showOverwriteWarning);
            return participantsExistingFilesInfo;
        } catch (error) {
            console.error('Error checking existing files:', error);
            participantsExistingFilesInfo = {
                exists: false,
                files: {},
                has_participants_tsv: false,
                has_participants_json: false,
                can_modify_existing: false,
                workflow: {
                    state: 'import_required',
                    available_cases: ['1'],
                    requires_case_selection: false,
                    default_case: '1',
                    show_case_guide: false,
                    mode_options: ['file'],
                    file_actions: ['replace'],
                    metadata_without_tsv: false,
                },
            };
            syncParticipantsWorkflowSelection();
            updateParticipantsWorkflowModeUi();
            updateParticipantsButtonState();
            renderParticipantsOverwriteWarning(false);
            return participantsExistingFilesInfo;
        }
    }

    checkExistingParticipantFiles({ showOverwriteWarning: false });

    function normalizeParticipantAdditionalColumn(value) {
        return String(value || '').trim().toLowerCase().replace(/[^a-z0-9]+/g, '');
    }

    function ensureExcludedParticipantColumnsState() {
        if (!Array.isArray(window.excludedParticipantColumns)) {
            window.excludedParticipantColumns = [];
        }
        return window.excludedParticipantColumns;
    }

    function getUniqueExcludedParticipantColumns() {
        return Array.isArray(window.excludedParticipantColumns)
            ? [...new Set(window.excludedParticipantColumns.map((columnName) => String(columnName || '').trim()).filter(Boolean))]
            : [];
    }

    function appendExcludedParticipantColumns(formData) {
        const excludedColumns = getUniqueExcludedParticipantColumns();
        if (excludedColumns.length > 0) {
            formData.append('excluded_columns', JSON.stringify(excludedColumns));
        }
    }

    function collectExcludedParticipantAdditionalColumns(previewColumns = []) {
        const excluded = new Set(
            (Array.isArray(previewColumns) ? previewColumns : [])
                .map(normalizeParticipantAdditionalColumn)
                .filter(Boolean)
        );

        const liveColumns = [
            ...(Array.isArray(window.currentAdditionalParticipantColumns) ? window.currentAdditionalParticipantColumns : []),
            ...(Array.isArray(window.pendingAdditionalParticipantColumns) ? window.pendingAdditionalParticipantColumns : []),
        ];

        liveColumns.forEach((columnName) => {
            const normalized = normalizeParticipantAdditionalColumn(columnName);
            if (normalized) {
                excluded.add(normalized);
            }
        });

        return excluded;
    }

    function setParticipantsAdditionalVariablesEnabled(hasAdditionalVariables) {
        const createParticipantMappingBtn = document.getElementById('createParticipantMappingBtn');
        if (!createParticipantMappingBtn) {
            return;
        }
        createParticipantMappingBtn.disabled = !Boolean(hasAdditionalVariables);
    }

    window.setParticipantsAdditionalVariablesEnabled = setParticipantsAdditionalVariablesEnabled;

    function getProtectedParticipantVariableColumns(previewData = window.lastParticipantsPreviewData) {
        const protectedColumns = new Set(['participantid']);
        const selectedSourceId = String(
            getCurrentParticipantsIdColumnValue(
                Array.isArray(previewData?.source_columns) ? previewData.source_columns : null
            )
            || previewData?.source_id_column
            || ''
        ).trim();
        const normalizedSourceId = normalizeParticipantAdditionalColumn(selectedSourceId);
        if (normalizedSourceId) {
            protectedColumns.add(normalizedSourceId);
        }
        return protectedColumns;
    }

    window.canRemoveParticipantVariable = function(variableName) {
        const normalizedTarget = normalizeParticipantAdditionalColumn(variableName);
        if (!normalizedTarget) {
            return false;
        }

        // Never allow deleting the required participant ID column or its active source alias.
        const protectedColumns = getProtectedParticipantVariableColumns();
        if (protectedColumns.has(normalizedTarget)) {
            return false;
        }

        const previewColumns = Array.isArray(window.lastParticipantsPreviewData?.columns)
            ? window.lastParticipantsPreviewData.columns
            : [];
        const participantsColumnMap =
            window.participantsTsvData && typeof window.participantsTsvData === 'object'
                ? window.participantsTsvData
                : {};
        const knownTsvColumns = previewColumns.length > 0
            ? previewColumns
            : Object.keys(participantsColumnMap);
        const knownWidgetColumns =
            window.neurobagelWidgetState
                && typeof window.neurobagelWidgetState === 'object'
                && window.neurobagelWidgetState.allColumns
                && typeof window.neurobagelWidgetState.allColumns === 'object'
                ? Object.keys(window.neurobagelWidgetState.allColumns)
                : [];
        return [...knownTsvColumns, ...knownWidgetColumns].some((columnName) => (
            normalizeParticipantAdditionalColumn(columnName) === normalizedTarget
        ));
    };

    function applyExcludedColumnsToParticipantsPreviewData(previewData) {
        if (!previewData || typeof previewData !== 'object') {
            return previewData;
        }

        const excludedColumns = getUniqueExcludedParticipantColumns()
            .map(normalizeParticipantAdditionalColumn)
            .filter(Boolean);
        if (excludedColumns.length === 0) {
            return previewData;
        }

        const protectedColumns = getProtectedParticipantVariableColumns(previewData);
        const excludedColumnSet = new Set(
            excludedColumns.filter((columnName) => !protectedColumns.has(columnName))
        );
        if (excludedColumnSet.size === 0) {
            return previewData;
        }

        const previewColumns = Array.isArray(previewData.columns)
            ? previewData.columns.filter((columnName) => {
                const normalized = normalizeParticipantAdditionalColumn(columnName);
                return !normalized || !excludedColumnSet.has(normalized);
            })
            : [];
        const allowedColumns = new Set(
            previewColumns.map(normalizeParticipantAdditionalColumn).filter(Boolean)
        );

        previewData.columns = previewColumns;
        previewData.extracted_columns = previewColumns.length;

        if (previewData.column_values && typeof previewData.column_values === 'object') {
            previewData.column_values = Object.fromEntries(
                Object.entries(previewData.column_values).filter(([columnName]) => {
                    const normalized = normalizeParticipantAdditionalColumn(columnName);
                    return !normalized || allowedColumns.has(normalized);
                })
            );
        }

        if (Array.isArray(previewData.preview_rows)) {
            previewData.preview_rows = previewData.preview_rows.map((row) => {
                if (!row || typeof row !== 'object') {
                    return row;
                }

                const filteredRow = {};
                previewColumns.forEach((columnName) => {
                    filteredRow[columnName] = row[columnName];
                });
                return filteredRow;
            });
        }

        if (previewData.neurobagel_schema && typeof previewData.neurobagel_schema === 'object') {
            previewData.neurobagel_schema = Object.fromEntries(
                Object.entries(previewData.neurobagel_schema).filter(([columnName]) => {
                    const normalized = normalizeParticipantAdditionalColumn(columnName);
                    return !normalized || allowedColumns.has(normalized);
                })
            );
        }

        return previewData;
    }

    function refreshParticipantsPreviewAfterAdditionalVariableChange() {
        const previewBtn = document.getElementById('participantsPreviewBtn');
        if (!previewBtn || previewBtn.disabled) {
            return false;
        }

        const mode = getParticipantsWorkflowMode();
        if (mode === 'file' && !hasParticipantsFileSelection()) {
            return false;
        }
        if (mode === 'existing' && !canModifyExistingParticipants()) {
            return false;
        }
        if (!window.lastParticipantsPreviewData) {
            return false;
        }

        keepScrollY = window.scrollY;
        window.setTimeout(() => {
            try {
                previewBtn.click();
            } catch (error) {
                console.warn('Could not refresh participants preview after additional variable change:', error);
            }
        }, 0);

        return true;
    }

    window.refreshParticipantsPreviewAfterAdditionalVariableChange = refreshParticipantsPreviewAfterAdditionalVariableChange;

    const createParticipantMappingBtn = document.getElementById('createParticipantMappingBtn');
    if (createParticipantMappingBtn) {
        createParticipantMappingBtn.addEventListener('click', function() {
            const currentProjectPath = resolveCurrentProjectPath();
            if (!currentProjectPath) {
                alert('Please load a project first to add additional variables. Projects are managed in the Projects page.');
                return;
            }

            document.getElementById('mappingColumnsContainer').classList.remove('d-none');
            document.getElementById('mappingSuccess').classList.add('d-none');
            document.getElementById('mappingError').classList.add('d-none');
            document.getElementById('saveMappingBtn').classList.remove('d-none');
            document.getElementById('cancelMappingBtn').classList.remove('d-none');
            document.getElementById('closeMappingBtn').classList.add('d-none');

            const modal = new bootstrap.Modal(document.getElementById('participantMappingModal'));
            let mappingCandidates = [];

            if (window.lastParticipantsPreviewData && Array.isArray(window.lastParticipantsPreviewData.columns)) {
                const p = window.lastParticipantsPreviewData;
                const idCol = p.source_id_column || p.id_column;
                const idColNormalized = normalizeParticipantAdditionalColumn(idCol);
                const schema = p.neurobagel_schema || {};
                const defaultPreviewCols = Array.isArray(p.columns) ? p.columns : [];
                const excludedColumns = collectExcludedParticipantAdditionalColumns(defaultPreviewCols);
                const participantColumns = Array.isArray(p.source_columns) && p.source_columns.length > 0
                    ? p.source_columns
                    : p.columns;
                const previewRows = Array.isArray(p.preview_rows) ? p.preview_rows : [];

                function inferReason(colName, values) {
                    const lower = String(colName || '').toLowerCase();
                    const cleaned = (values || [])
                        .map(v => String(v ?? '').trim())
                        .filter(v => v.length > 0);

                    if (['date', 'time', 'timestamp', 'datetime'].some(t => lower.includes(t))) {
                        return 'Inferred as date/time from column name';
                    }

                    const dateLikeRegex = /^(\d{1,2}[./-]\d{1,2}[./-]\d{2,4}|\d{4}[./-]\d{1,2}[./-]\d{1,2})(\s+\d{1,2}:\d{2}(:\d{2})?)?$/;
                    const dateLikeCount = cleaned.filter(v => dateLikeRegex.test(v) || !Number.isNaN(Date.parse(v))).length;
                    if (cleaned.length > 0 && (dateLikeCount / cleaned.length) >= 0.6) {
                        return 'Inferred as date/time from values';
                    }

                    const uniqueCount = new Set(cleaned).size;
                    const numericValues = cleaned.map(v => Number(v)).filter(v => !Number.isNaN(v));
                    const numericRatio = cleaned.length ? (numericValues.length / cleaned.length) : 0;

                    if (numericRatio > 0.8 && uniqueCount > 10) {
                        return 'Inferred as continuous (mostly numeric with many unique values)';
                    }
                    if (uniqueCount <= 10) {
                        return 'Inferred as categorical (few unique values)';
                    }
                    return 'Inferred as text/string (default)';
                }

                const questionnaireColSet = new Set(Array.isArray(p.questionnaire_like_columns) ? p.questionnaire_like_columns : []);
                mappingCandidates = participantColumns
                    .filter(col => {
                        const normalized = normalizeParticipantAdditionalColumn(col);
                        return normalized !== idColNormalized
                            && !questionnaireColSet.has(col)
                            && normalized
                            && !excludedColumns.has(normalized);
                    })
                    .map(col => ({
                        field_code: col,
                        description: schema[col]?.Description || '',
                        infer_reason: inferReason(
                            col,
                            previewRows
                                .map(row => row ? row[col] : null)
                                .filter(v => v !== null && v !== undefined && String(v).trim() !== '')
                        )
                    }));
            } else if (window.lastPreviewData && window.lastPreviewData.participants_tsv) {
                const tsv = window.lastPreviewData.participants_tsv;
                mappingCandidates = tsv.unused_columns || [];
            }

            if (mappingCandidates.length > 0) {
                renderParticipantMappingForm(mappingCandidates);
            } else {
                document.getElementById('saveMappingBtn').disabled = true;
                document.getElementById('mappingColumnsContainer').innerHTML =
                    '<div class="alert alert-warning"><i class="fas fa-exclamation-triangle me-2"></i>No preview data available. Please run a preview first.</div>';
            }

            modal.show();
        });
    }

    function renderParticipantMappingForm(unusedCols) {
        const container = document.getElementById('mappingColumnsContainer');

        if (!unusedCols || unusedCols.length === 0) {
            container.innerHTML = '<div class="alert alert-info"><i class="fas fa-info-circle me-2"></i>No additional variables available to add.</div>';
            document.getElementById('saveMappingBtn').disabled = true;
            return;
        }

        let html = `
            <div class="mb-3">
                <h6>Select columns to include in participants.tsv (on next Extract & Convert):</h6>
                <div class="form-check-list" style="max-height: 300px; overflow-y: auto;">
        `;

        unusedCols.forEach((item, idx) => {
            const fieldCode = typeof item === 'object' ? item.field_code : item;
            const description = typeof item === 'object' ? (item.description || '') : '';
            const inferReason = typeof item === 'object' ? (item.infer_reason || '') : '';
            const safeFieldCode = escapeHtml(fieldCode || '');
            const safeDescription = escapeHtml(description || '');
            const safeInferReason = escapeHtml(String(inferReason || ''));
            const inferIcon = inferReason
                ? `<i class="fas fa-circle-info text-muted ms-1" title="${safeInferReason}"></i>`
                : '';

            html += `
                <div class="form-check mb-2">
                    <input class="form-check-input col-selector" type="checkbox" id="col_${idx}" value="${safeFieldCode}" data-description="${safeDescription}">
                    <label class="form-check-label" for="col_${idx}">
                        <strong>${safeFieldCode}</strong>${inferIcon}
                        ${safeDescription ? `<br><small class="text-muted">→ ${safeDescription}</small>` : ''}
                    </label>
                </div>
            `;
        });

        html += `
                </div>
            </div>
        `;

        container.innerHTML = html;

        const checkboxes = document.querySelectorAll('.col-selector');
        const updateSaveBtn = () => {
            const hasSelection = Array.from(checkboxes).some(cb => cb.checked);
            document.getElementById('saveMappingBtn').disabled = !hasSelection;
        };

        checkboxes.forEach(cb => {
            cb.addEventListener('change', updateSaveBtn);
        });
    }

    const saveMappingBtn = document.getElementById('saveMappingBtn');
    if (saveMappingBtn) {
        saveMappingBtn.addEventListener('click', async function() {
            const selected = Array.from(document.querySelectorAll('.col-selector:checked'));

            if (selected.length === 0) {
                alert('Please select at least one column');
                return;
            }

            const mapping = {
                version: '1.0',
                description: 'Additional variables mapping created from PRISM web UI',
                mappings: {}
            };
            const selectedColumnsForNeurobagel = [];
            selected.forEach(checkbox => {
                const fieldCode = String(checkbox.value || '').trim();
                if (!fieldCode) return;

                const description = String(checkbox.getAttribute('data-description') || '').trim();
                mapping.mappings[fieldCode] = {
                    source_column: fieldCode,
                    standard_variable: fieldCode,
                    type: 'string'
                };
                if (description) {
                    mapping.mappings[fieldCode].description = description;
                }

                selectedColumnsForNeurobagel.push({
                    name: fieldCode,
                    description: description,
                });
            });

            const libraryPath = document.getElementById('convertLibraryPath')?.value || '';

            try {
                const response = await fetchWithApiFallback('/api/save-participant-mapping', {
                    method: 'POST',
                    headers: {
                        'Content-Type': 'application/json'
                    },
                    body: JSON.stringify({
                        mapping: mapping,
                        library_path: libraryPath
                    })
                });

                const result = await response.json();

                if (!response.ok) {
                    throw new Error(result.error || 'Failed to save additional variables selection');
                }

                exposeAdditionalVariablesToNeurobagel(selectedColumnsForNeurobagel);
                showMappingSuccess();
            } catch (err) {
                showMappingError(err.message);
            }
        });
    }

    function exposeAdditionalVariablesToNeurobagel(selectedColumns) {
        if (!Array.isArray(selectedColumns) || selectedColumns.length === 0) {
            return;
        }

        const pendingNames = new Set(
            Array.isArray(window.pendingAdditionalParticipantColumns)
                ? window.pendingAdditionalParticipantColumns.map(v => String(v || '').trim()).filter(Boolean)
                : []
        );

        if (!window.currentAdditionalParticipantColumns || !Array.isArray(window.currentAdditionalParticipantColumns)) {
            window.currentAdditionalParticipantColumns = [];
        }
        if (!window.currentAdditionalParticipantDescriptions || typeof window.currentAdditionalParticipantDescriptions !== 'object') {
            window.currentAdditionalParticipantDescriptions = {};
        }

        selectedColumns.forEach(({ name }) => {
            const cleanedName = String(name || '').trim();
            if (cleanedName) {
                pendingNames.add(cleanedName);
                if (!window.currentAdditionalParticipantColumns.includes(cleanedName)) {
                    window.currentAdditionalParticipantColumns.push(cleanedName);
                }
            }
        });

        const excludedColumns = ensureExcludedParticipantColumnsState();
        window.excludedParticipantColumns = excludedColumns.filter((columnName) => {
            const normalizedColumn = normalizeParticipantAdditionalColumn(columnName);
            return !selectedColumns.some(({ name }) => normalizeParticipantAdditionalColumn(name) === normalizedColumn);
        });

        selectedColumns.forEach(({ name, description }) => {
            const cleanedName = String(name || '').trim();
            if (!cleanedName) return;
            window.currentAdditionalParticipantDescriptions[cleanedName] = String(description || '').trim();
        });

        window.pendingAdditionalParticipantColumns = Array.from(pendingNames);

        const participantsTsvData = (window.participantsTsvData && typeof window.participantsTsvData === 'object')
            ? window.participantsTsvData
            : {};

        selectedColumns.forEach(({ name }) => {
            const cleanedName = String(name || '').trim();
            if (cleanedName && !Object.prototype.hasOwnProperty.call(participantsTsvData, cleanedName)) {
                participantsTsvData[cleanedName] = [];
            }
        });
        window.participantsTsvData = participantsTsvData;

        if (!window.existingParticipantsData || typeof window.existingParticipantsData !== 'object') {
            window.existingParticipantsData = {};
        }
        selectedColumns.forEach(({ name, description }) => {
            const cleanedName = String(name || '').trim();
            if (!cleanedName) return;

            const existingDef = window.existingParticipantsData[cleanedName];
            if (!existingDef || typeof existingDef !== 'object') {
                window.existingParticipantsData[cleanedName] = {
                    Description: description || ''
                };
            } else if (!existingDef.Description && description) {
                existingDef.Description = description;
            }
        });

        if (typeof window.renderNeurobagelWidget === 'function') {
            window.renderNeurobagelWidget().catch((error) => {
                console.warn('Could not re-render NeuroBagel widget after adding variables:', error);
            });
        }
    }

    window.removeAdditionalParticipantVariable = async function(variableName) {
        const cleanedName = String(variableName || '').trim();
        if (!cleanedName) return;

        const normalizedTarget = normalizeParticipantAdditionalColumn(cleanedName);
        const protectedColumns = getProtectedParticipantVariableColumns();
        if (normalizedTarget && protectedColumns.has(normalizedTarget)) {
            return;
        }

        if (Array.isArray(window.pendingAdditionalParticipantColumns)) {
            window.pendingAdditionalParticipantColumns = window.pendingAdditionalParticipantColumns
                .map(v => String(v || '').trim())
                .filter(v => v && v !== cleanedName);
        }

        if (Array.isArray(window.currentAdditionalParticipantColumns)) {
            window.currentAdditionalParticipantColumns = window.currentAdditionalParticipantColumns
                .map(v => String(v || '').trim())
                .filter(v => v && v !== cleanedName);
        }

        if (window.currentAdditionalParticipantDescriptions && typeof window.currentAdditionalParticipantDescriptions === 'object') {
            delete window.currentAdditionalParticipantDescriptions[cleanedName];
        }

        const excludedColumns = ensureExcludedParticipantColumnsState()
            .map(v => String(v || '').trim())
            .filter(Boolean);
        if (!excludedColumns.includes(cleanedName)) {
            excludedColumns.push(cleanedName);
        }
        window.excludedParticipantColumns = excludedColumns;

        const mapping = {
            version: '1.0',
            description: 'Additional variables mapping created from PRISM web UI',
            mappings: {}
        };

        const allAdditional = Array.isArray(window.currentAdditionalParticipantColumns)
            ? window.currentAdditionalParticipantColumns
            : [];

        allAdditional.forEach((columnName) => {
            const normalized = String(columnName || '').trim();
            if (!normalized) return;
            const desc = window.currentAdditionalParticipantDescriptions
                ? String(window.currentAdditionalParticipantDescriptions[normalized] || '').trim()
                : '';

            mapping.mappings[normalized] = {
                source_column: normalized,
                standard_variable: normalized,
                type: 'string'
            };
            if (desc) {
                mapping.mappings[normalized].description = desc;
            }
        });

        const libraryPath = document.getElementById('convertLibraryPath')?.value || '';
        const response = await fetchWithApiFallback('/api/save-participant-mapping', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                mapping,
                library_path: libraryPath
            })
        });

        if (!response.ok) {
            const payload = await response.json().catch(() => ({}));
            throw new Error(payload.error || 'Failed to update additional variables mapping');
        }
    };

    function showMappingSuccess() {
        document.getElementById('mappingColumnsContainer').classList.add('d-none');
        document.getElementById('mappingSuccess').classList.remove('d-none');
        document.getElementById('mappingError').classList.add('d-none');

        document.getElementById('saveMappingBtn').classList.add('d-none');
        document.getElementById('cancelMappingBtn').classList.add('d-none');
        document.getElementById('closeMappingBtn').classList.remove('d-none');

        const mappingModalEl = document.getElementById('participantMappingModal');
        const mappingModal = mappingModalEl ? bootstrap.Modal.getInstance(mappingModalEl) : null;
        if (mappingModal) {
            setTimeout(() => {
                mappingModal.hide();

                refreshParticipantsPreviewAfterAdditionalVariableChange();
                // loadNeurobagelWidget() is intentionally not called here –
                // refreshParticipantsPreviewAfterAdditionalVariableChange() triggers a
                // full preview which ends with displayNeurobagelSchema() →
                // loadNeurobagelWidget().  Calling it twice here causes a race
                // condition that wipes in-session NeuroBagel enrichments before the
                // user's Map click is reflected in the sidebar.

                const neurobagelSection = document.getElementById('neurobagelSection');
                if (neurobagelSection) {
                    const collapseEl = document.getElementById('neurobagelCollapse');
                    if (collapseEl && !collapseEl.classList.contains('show')) {
                        bootstrap.Collapse.getOrCreateInstance(collapseEl).show();
                    }
                    neurobagelSection.scrollIntoView({ behavior: 'smooth', block: 'start' });
                }
            }, 350);
        }
    }

    function showMappingError(message) {
        document.getElementById('mappingError').classList.remove('d-none');
        document.getElementById('mappingErrorText').textContent = message;
        document.getElementById('mappingSuccess').classList.add('d-none');
    }
    
    function renderParticipantsPreviewTable(previewData, schemaOverride = null) {
        if (!previewData) return;
    
        const table = document.getElementById('participantsPreviewTable');
        if (!table) return;
        const thead = table.querySelector('thead');
        const tbody = table.querySelector('tbody');
        if (!thead || !tbody) return;
    
        const tsvColumns = Array.isArray(previewData.columns) ? previewData.columns : [];
        const tsvColumnSet = new Set(tsvColumns.map(c => String(c).toLowerCase()));
    
        // Only show columns explicitly added by the user in this session via the
        // "Additional Variables" modal. Avoid pulling in columns from a previously
        // saved participants.tsv (which get merged into window.participantsTsvData
        // when the widget opens and would falsely appear as CUSTOM).
        const userAdded = [
            ...(window.pendingAdditionalParticipantColumns || []),
            ...(window.currentAdditionalParticipantColumns || [])
        ];
        const seen = new Set();
        const extraColumns = userAdded
            .map(c => String(c || '').trim())
            .filter(c => c && !tsvColumnSet.has(c.toLowerCase()) && !seen.has(c.toLowerCase()) && seen.add(c.toLowerCase()));
    
        const columns = [...tsvColumns, ...extraColumns];
        const previewRows = Array.isArray(previewData.preview_rows) ? previewData.preview_rows : [];
        const idColumn = previewData.id_column;
        const schema = schemaOverride || previewData.neurobagel_schema || {};
    
        // Returns the HTML-escaped raw source value for display in the preview.
        function formatPreviewCell(colName, rawValue) {
            if (rawValue === null || rawValue === undefined) {
                return '';
            }
            const rawText = String(rawValue).trim();
            return rawText.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
        }
    
        thead.innerHTML = '';
        tbody.innerHTML = '';
    
        const headerRow = document.createElement('tr');
        columns.forEach(col => {
            const th = document.createElement('th');
            th.textContent = col;
    
            const nbField = schema?.[col];
            // Use live widget state as the authoritative source for NeuroBagel mapping
            // to avoid showing stale badges from a previously saved participants.json.
            // Only flag as NeuroBagel if the term/variable matches a known concept.
            const widgetColState = window.neurobagelWidgetState?.allColumns?.[col];
            const knownMappings = Object.values(window.neurobagelCommonMappings || {});
            const isKnownNBConcept = (colState) => {
                if (!colState) return false;
                const sv = String(colState.standardized_variable || '').trim().toLowerCase();
                const tu = String(colState.term_url || '').trim().toLowerCase();
                if (!sv && !tu) return false;
                return knownMappings.some(m => m && (
                    (sv && String(m.standardized_variable || '').trim().toLowerCase() === sv) ||
                    (tu && String(m.term_url || '').trim().toLowerCase() === tu)
                ));
            };
            const hasNeurobagelMapping = widgetColState
                ? isKnownNBConcept(widgetColState)
                : !!nbField?.Annotations?.IsAbout;
            const variableType = widgetColState?.data_type || nbField?.Annotations?.VariableType;
    
            if (col === idColumn) {
                th.innerHTML += ' <span class="badge bg-primary">ID</span>';
            }
            if (extraColumns.includes(col)) {
                th.innerHTML += ' <span class="badge bg-secondary" title="Custom column (not in source file)">CUSTOM</span>';
            }
            if (hasNeurobagelMapping) {
                th.innerHTML += ' <span class="badge bg-info">NB</span>';
            }
            if (variableType) {
                const normalizedType = String(variableType).toLowerCase();
                const typeLabel = normalizedType === 'continuous'
                    ? 'CONT'
                    : (normalizedType === 'categorical' ? 'CAT' : String(variableType).toUpperCase());
                const typeClass = normalizedType === 'continuous'
                    ? 'bg-success'
                    : (normalizedType === 'categorical' ? 'bg-warning text-dark' : 'bg-secondary');
                th.innerHTML += ` <span class="badge ${typeClass}">${typeLabel}</span>`;
            }
            headerRow.appendChild(th);
        });
        thead.appendChild(headerRow);
    
        // Merge preview only: git-diff style marks for new rows and changed cells.
        const diff = previewData.preview_diff || {};
        const newParticipants = new Set(diff.new_participants || []);
        const cellChanges = diff.cells || {};
        const legend = document.getElementById('participantsPreviewDiffLegend');
        if (legend) {
            legend.classList.toggle(
                'd-none',
                newParticipants.size === 0 && Object.keys(cellChanges).length === 0
            );
        }

        previewRows.forEach(row => {
            const tr = document.createElement('tr');
            const participantId = String(row[idColumn] ?? row.participant_id ?? '').trim();
            const isNewRow = newParticipants.has(participantId);
            if (isNewRow) tr.classList.add('prism-diff-new-row');
            columns.forEach(col => {
                const td = document.createElement('td');
                const rawVal = row[col];
                const hasData = rawVal !== null && rawVal !== undefined && String(rawVal).trim() !== '';
                const change = cellChanges[participantId]?.[col];
                if (change && change.kind === 'conflict') {
                    td.classList.add('prism-diff-conflict');
                    td.innerHTML = `<del>${formatPreviewCell(col, change.existing_value)}</del> <ins>${formatPreviewCell(col, change.incoming_value)}</ins>`;
                    td.title = `Conflict: the project has "${change.existing_value}", the incoming file has "${change.incoming_value}". The project value is kept and the merge is blocked until this is resolved.`;
                } else if (change && change.kind === 'filled') {
                    td.classList.add('prism-diff-filled');
                    td.innerHTML = formatPreviewCell(col, rawVal);
                    td.title = 'Value filled in by this merge';
                } else if (extraColumns.includes(col) && !hasData) {
                    // Custom column with no data in this preview row
                    td.innerHTML = '<span class="text-muted" style="font-size:.8em">—</span>';
                    td.title = 'Not present in source file for this row';
                } else {
                    td.innerHTML = formatPreviewCell(col, rawVal);
                }
                if (isNewRow && col === idColumn) {
                    td.innerHTML += ' <span class="badge bg-success">NEW</span>';
                }
                tr.appendChild(td);
            });
            tbody.appendChild(tr);
        });
    
        refreshParticipantsWorkflowSummary();
    }
    
    /** Names of the source columns that are not imported yet (empty when the payload has no column list). */
    function listAvailableAdditionalParticipantColumns(previewData) {
        const names = Array.isArray(previewData?.source_columns) ? previewData.source_columns : [];
        const excluded = new Set([
            ...(previewData?.columns || []),
            ...(previewData?.questionnaire_like_columns || []),
            previewData?.source_id_column || previewData?.id_column,
        ].map(col => String(col || '').trim()));
        return [...new Set(names.map(col => String(col || '').trim()).filter(col => col && !excluded.has(col)))];
    }

    function countAvailableAdditionalParticipantColumns(previewData) {
        if (!previewData || typeof previewData !== 'object') {
            return 0;
        }
    
        const sourceColumns = Array.isArray(previewData.source_columns)
            ? previewData.source_columns.map(col => String(col || '').trim()).filter(Boolean)
            : [];
        const defaultPreviewCols = new Set(
            (Array.isArray(previewData.columns) ? previewData.columns : [])
                .map(col => String(col || '').trim())
                .filter(Boolean)
        );
        const questionnaireColSet = new Set(
            (Array.isArray(previewData.questionnaire_like_columns) ? previewData.questionnaire_like_columns : [])
                .map(col => String(col || '').trim())
                .filter(Boolean)
        );
        const idCol = String(previewData.source_id_column || previewData.id_column || '').trim();
    
        if (sourceColumns.length > 0) {
            const candidates = sourceColumns.filter(col => (
                col
                && col !== idCol
                && !defaultPreviewCols.has(col)
                && !questionnaireColSet.has(col)
            ));
            return new Set(candidates).size;
        }
    
        // Fallback for legacy payloads that do not expose source/questionnaire columns.
        const totalSourceColumns = Number(previewData.total_source_columns || 0);
        const extractedColumns = Number(previewData.extracted_columns || 0);
        return Math.max(0, totalSourceColumns - extractedColumns);
    }
    
    function refreshParticipantsWorkflowSummary() {
        const summary = document.getElementById('participantsWorkflowSummary');
        const columnsBadge = document.getElementById('participantsSummaryColumns');
        const mappedBadge = document.getElementById('participantsSummaryMapped');
        const recodesBadge = document.getElementById('participantsSummaryRecodes');
        const outputNote = document.getElementById('participantsWorkflowSummaryOutput');
    
        if (!summary || !columnsBadge || !mappedBadge || !recodesBadge) {
            return;
        }

        if (outputNote) {
            outputNote.textContent = getParticipantsWorkflowUiCopy().workflowSummaryOutput;
        }
    
        const previewData = window.lastParticipantsPreviewData;
        const previewColumns = Array.isArray(previewData && previewData.columns)
            ? previewData.columns.map(col => String(col || '').trim()).filter(Boolean)
            : [];
    
        if (previewColumns.length === 0) {
            summary.classList.add('d-none');
            return;
        }
    
        const allColumns = window.neurobagelWidgetState?.allColumns || {};
        const knownMappings = Object.values(window.neurobagelCommonMappings || {});
    
        function findColumnState(colName) {
            if (Object.prototype.hasOwnProperty.call(allColumns, colName)) {
                return allColumns[colName];
            }
                const target = normalizeParticipantColumnName(colName);
                const matchedKey = Object.keys(allColumns).find(key => normalizeParticipantColumnName(key) === target);
            return matchedKey ? allColumns[matchedKey] : null;
        }
    
        function isKnownNBConcept(colState) {
            if (!colState) return false;
            const sv = String(colState.standardized_variable || '').trim().toLowerCase();
            const tu = String(colState.term_url || '').trim().toLowerCase();
            if (!sv && !tu) return false;
            return knownMappings.some(m => m && (
                (sv && String(m.standardized_variable || '').trim().toLowerCase() === sv) ||
                (tu && String(m.term_url || '').trim().toLowerCase() === tu)
            ));
        }
    
        let mappedCount = 0;
        let recodeCount = 0;
    
        previewColumns.forEach(colName => {
            const colState = findColumnState(colName);
            if (!colState) return;
    
            if (isKnownNBConcept(colState)) {
                mappedCount += 1;
            }
    
            const rewriteMap = (colState && typeof colState.level_key_mappings === 'object')
                ? colState.level_key_mappings
                : null;
            if (!rewriteMap) return;
    
            Object.entries(rewriteMap).forEach(([sourceValue, targetValue]) => {
                const src = String(sourceValue || '').trim();
                const dst = String(targetValue || '').trim();
                if (src && dst && src !== dst) {
                    recodeCount += 1;
                }
            });
        });
    
        columnsBadge.textContent = `${previewColumns.length} column${previewColumns.length === 1 ? '' : 's'}`;
        mappedBadge.textContent = `${mappedCount} annotated`;
        recodesBadge.textContent = `${recodeCount} value recode${recodeCount === 1 ? '' : 's'}`;
        summary.classList.remove('d-none');
    }

    function renderParticipantsMergeSummary(previewData) {
        participantsMergeSummaryController.render(previewData);
        renderParticipantsScreeningOnly(previewData);
    }

    function renderParticipantsScreeningOnly(previewData) {
        const section = document.getElementById('participantsMergeScreeningSection');
        const body = document.getElementById('participantsMergeScreeningRows');
        if (!section || !body) return;
        const candidates = Array.isArray(previewData?.screening_candidates) ? previewData.screening_candidates : [];
        const offered = Boolean(previewData?.merge_mode) && needsScreeningChoice(candidates);
        section.classList.toggle('d-none', !offered);
        if (!offered) {
            participantsScreeningTicks = null;
            return;
        }
        if (!participantsScreeningTicks) participantsScreeningTicks = defaultScreeningTicks(candidates);
        body.innerHTML = screeningRowsHtml(candidates, participantsScreeningTicks);
    }

    // like the global button guard: a focus change on press re-renders above and drops the click
    const screeningRows = document.getElementById('participantsMergeScreeningRows');
    screeningRows?.addEventListener('mousedown', (event) => event.preventDefault());
    screeningRows?.addEventListener('change', (event) => {
        const id = event.target?.dataset?.screeningId;
        if (!id || !participantsScreeningTicks) return;
        if (event.target.checked) participantsScreeningTicks.add(id);
        else participantsScreeningTicks.delete(id);
    });

    // Longitudinal source file: the user says so and picks ONE session for everybody.
    let participantsSessionCandidates = [];
    let participantsRepeatConflicts = [];
    // Set from the card (files without a session column, e.g. LimeSurvey); reset with a new file.
    let participantsSessionsFromDate = false;
    let participantsSessionChoice = createSessionChoiceState();

    // Longitudinal project: the user names the session being imported (default 1, 2, 3 pre-filled and editable).
    const participantsSessionMapPanelEl = document.getElementById('participantsSessionMapPanel');
    const participantsSessionMapPanel = participantsSessionMapPanelEl
        ? createSessionMapPanel({
            root: participantsSessionMapPanelEl,
            save: async (entries) => {
                const response = await fetchWithApiFallback('/api/session-map', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ project_path: resolveCurrentProjectPath() || '', entries }),
                });
                const data = await response.json().catch(() => ({}));
                if (!response.ok) throw new Error(data.error || 'Could not save the session map.');
            },
            suggest: async (labels) => {
                const query = new URLSearchParams({ project_path: resolveCurrentProjectPath() || '' });
                labels.forEach((label) => query.append('label', label));
                const response = await fetchWithApiFallback(`/api/session-map?${query}`);
                return (await response.json().catch(() => ({}))).suggested;
            },
            onSaved: () => document.getElementById('participantsPreviewBtn')?.click(),
            onChange: () => refreshParticipantsConvertButtonForSessionChoice(),
        })
        : null;

    function updateParticipantsSessionMapPanel(labels) {
        if (!participantsSessionMapPanel) return;
        const list = Array.isArray(labels) ? labels : [];
        if (list.length > 0 && participantsUsesPlainFileRoute()) {
            participantsSessionMapPanel.show(list);
        } else {
            participantsSessionMapPanel.hide();
        }
    }

    function renderParticipantsSessionChoice() {
        const card = document.getElementById('participantsSessionChoiceCard');
        if (!card) return;
        const state = participantsSessionChoice;
        const hasSessionColumn = participantsSessionCandidates.length > 0;
        card.classList.toggle(
            'd-none',
            !sessionChoiceCardVisible(participantsRepeatConflicts, participantsSessionCandidates, state)
        );
        const conflictText = document.getElementById('participantsSessionConflictText');
        if (conflictText && participantsRepeatConflicts.length > 0) {
            conflictText.textContent = `${participantsRepeatConflicts.join(', ')} differ between rows of the same participant, `
                + 'but participants.tsv has exactly one row per participant.';
        }
        document.getElementById('participantsSessionDateOption')
            ?.classList.toggle('d-none', hasSessionColumn);
        document.getElementById('participantsSessionModeGroup')
            ?.classList.toggle('d-none', !hasSessionColumn);

        [['participantsSessionModeOne', 'one'], ['participantsSessionModeSplit', 'split']].forEach(([id, mode]) => {
            const button = document.getElementById(id);
            const chosen = state.mode === mode;
            button?.classList.toggle('btn-primary', chosen);
            button?.classList.toggle('btn-outline-secondary', !chosen);
        });
        document.getElementById('participantsSessionPickers')
            ?.classList.toggle('d-none', state.mode === '');
        document.getElementById('participantsSessionValueGroup')
            ?.classList.toggle('d-none', state.mode !== 'one');
        document.getElementById('participantsSessionSplitHint')
            ?.classList.toggle('d-none', state.mode !== 'split');

        const columnSelect = document.getElementById('participantsSessionColumn');
        const valueSelect = document.getElementById('participantsSessionValue');
        if (!columnSelect || !valueSelect) return;
        const option = (value, label, selected) => {
            const el = document.createElement('option');
            el.value = value;
            el.textContent = label;
            el.selected = selected;
            return el;
        };
        columnSelect.replaceChildren(
            option('', 'Select column...', state.column === ''),
            ...participantsSessionCandidates.map((c) => option(c.column, c.column, c.column === state.column))
        );
        const chosen = participantsSessionCandidates.find((c) => c.column === state.column);
        valueSelect.replaceChildren(
            option('', 'Select session...', state.session === ''),
            ...(chosen ? chosen.values : []).map((v) => option(v, v, v === state.session))
        );
    }

    function updateParticipantsSessionCandidates(candidates, conflicts = []) {
        const next = Array.isArray(candidates) ? candidates : [];
        if (JSON.stringify(next) !== JSON.stringify(participantsSessionCandidates)) {
            participantsSessionCandidates = next;
            participantsSessionChoice = createSessionChoiceState();
        }
        // After "keep one session" the preview has no conflicts left; the choice itself keeps the card.
        participantsRepeatConflicts = Array.isArray(conflicts) ? conflicts : [];
        renderParticipantsSessionChoice();
    }

    function refreshParticipantsPreviewAfterSessionChoice() {
        const previewResults = document.getElementById('participantsPreviewResults');
        if (previewResults && !previewResults.classList.contains('d-none')) {
            document.getElementById('participantsPreviewBtn')?.click();
        }
    }

    // Answering does not always change what is sent (e.g. "No"), so no preview refresh follows;
    // keep the Convert button and its hint in step with the answer.
    function refreshParticipantsConvertButtonForSessionChoice() {
        if (!participantsPreviewCompleted) return;
        if (window.lastParticipantsPreviewData && window.lastParticipantsPreviewData.merge_mode) return;
        const convertBtn = document.getElementById('participantsConvertBtn');
        const convertHint = document.getElementById('convertBtnHint');
        const reason = participantsSessionBlockReason();
        if (convertBtn) convertBtn.disabled = !canApplyParticipantsConversion();
        if (convertHint && reason) convertHint.textContent = reason;
        else if (convertHint) convertHint.textContent = participantsConvertReadyHint();
    }

    function applyParticipantsSessionChoice(nextState) {
        const before = JSON.stringify(sessionChoiceFormFields(participantsSessionChoice));
        participantsSessionChoice = nextState;
        renderParticipantsSessionChoice();
        refreshParticipantsConvertButtonForSessionChoice();
        if (JSON.stringify(sessionChoiceFormFields(participantsSessionChoice)) !== before) {
            refreshParticipantsPreviewAfterSessionChoice();
        }
    }

    document.getElementById('participantsSessionModeOne')?.addEventListener('click', () => {
        applyParticipantsSessionChoice(setSessionChoiceMode(participantsSessionChoice, 'one', participantsSessionCandidates));
    });
    document.getElementById('participantsSessionModeSplit')?.addEventListener('click', () => {
        applyParticipantsSessionChoice(setSessionChoiceMode(participantsSessionChoice, 'split', participantsSessionCandidates));
    });
    document.getElementById('participantsSessionByDateBtn')?.addEventListener('click', () => {
        participantsSessionsFromDate = true;
        refreshParticipantsPreviewAfterSessionChoice();
    });
    document.getElementById('participantsSessionColumn')?.addEventListener('change', (event) => {
        applyParticipantsSessionChoice(
            setSessionChoiceColumn(participantsSessionChoice, event.target.value, participantsSessionCandidates)
        );
    });
    document.getElementById('participantsSessionValue')?.addEventListener('change', (event) => {
        applyParticipantsSessionChoice(setSessionChoiceSession(participantsSessionChoice, event.target.value));
    });

    function appendLimesurveyFlag(formData) {
        if (document.getElementById('participantsLimesurvey')?.checked) {
            formData.append('limesurvey', '1');
        }
    }

    function appendParticipantsFileImportFields(formData) {
        const localFile = getParticipantsSelectedLocalFile();
        const sourceFilePath = getParticipantsSelectedServerFilePath();
        if (!localFile && !sourceFilePath) {
            throw new Error('Please select a file.');
        }
        if (localFile) {
            formData.append('file', localFile);
        } else {
            formData.append('source_file_path', sourceFilePath);
        }

        const selectedSource = localFile || sourceFilePath;

        const sheet = document.getElementById('participantsSheet')?.value || '';
        const idColumn = getCurrentParticipantsIdColumnValue(
            Array.isArray(window.lastParticipantsPreviewData?.source_columns)
                ? window.lastParticipantsPreviewData.source_columns
                : null
        );
        const separator = document.getElementById('participantsSeparator')?.value || 'auto';
        const idSelectionRequired = participantsIdSelectionRequired;

        if (sheet && isExcelParticipantsFile(selectedSource)) {
            formData.append('sheet', sheet);
        }
        if (idSelectionRequired && (!idColumn || idColumn === 'auto')) {
            throw new Error('Please select the ID column. It will be renamed to participant_id.');
        }
        if (idColumn && (idColumn !== 'auto' || idSelectionRequired)) {
            formData.append('id_column', idColumn);
        }
        formData.append('separator', separator);
        appendLimesurveyFlag(formData);
        if (participantsSessionsFromDate) {
            formData.append('sessions_from_date', 'startdate');
        }
        Object.entries(sessionChoiceFormFields(participantsSessionChoice)).forEach(([key, value]) => {
            formData.append(key, value);
        });

        const allExtra = [
            ...(window.pendingAdditionalParticipantColumns || []),
            ...(window.currentAdditionalParticipantColumns || []),
        ].map((columnName) => String(columnName || '').trim()).filter(Boolean);
        if (allExtra.length > 0) {
            formData.append('extra_columns', JSON.stringify([...new Set(allExtra)]));
        }

        appendExcludedParticipantColumns(formData);

        return selectedSource;
    }

    function appendParticipantsMergeHarmonizationDecisions(formData) {
        appendParticipantsMergeHarmonizationDecisionsPayload(
            formData,
            window.participantsMergeHarmonizationDecisions
        );
    }

    function appendParticipantsMergeSessionResolutionDecisions(formData) {
        appendParticipantsMergeSessionResolutionDecisionsPayload(
            formData,
            window.participantsMergeSessionResolutionDecisions
        );
    }

    function setNeurobagelEligibility(criteria) {
        window.neurobagelEligibility = {
            criteria: Array.isArray(criteria) ? criteria : [],
            effectiveLink,
            unitMismatch,
            criterionOptionsHtml,
        };
    }

    function getParticipantsProjectSchemaUrl(projectPath = resolveCurrentProjectPath()) {
        return projectPath
            ? `/api/projects/participants?project_path=${encodeURIComponent(projectPath)}`
            : '/api/projects/participants';
    }
    
    async function buildEffectivePreviewSchema(previewData) {
        const baseSchema = (previewData && previewData.neurobagel_schema && typeof previewData.neurobagel_schema === 'object')
            ? { ...previewData.neurobagel_schema }
            : {};
        const projectPath = resolveCurrentProjectPath();

        if (!projectPath || currentReplaceDiscardsSchema()) {
            return baseSchema;
        }
    
        try {
            const response = await fetchWithApiFallback(getParticipantsProjectSchemaUrl(projectPath));
            const payload = await response.json();
            if (response.ok && payload.success && payload.exists && payload.schema && typeof payload.schema === 'object') {
                const projectSchema = payload.schema;
                const merged = { ...baseSchema };
    
                Object.entries(projectSchema).forEach(([fieldName, fieldSchema]) => {
                    if (!fieldName || typeof fieldSchema !== 'object') return;
                    const current = (merged[fieldName] && typeof merged[fieldName] === 'object') ? merged[fieldName] : {};
                    merged[fieldName] = { ...current, ...fieldSchema };
                });
    
                return merged;
            }
        } catch (error) {
            console.warn('Could not load project participants schema for preview merge:', error);
        }
    
        return baseSchema;
    }
    
    // Preview button handler
    document.getElementById('participantsPreviewBtn')?.addEventListener('click', async function() {
        const previewResults = document.getElementById('participantsPreviewResults');
        const errorDiv = document.getElementById('participantsError');
        let previewStage = 'starting preview';
        
        errorDiv.classList.add('d-none');
        previewResults.classList.add('d-none');
        participantsAnnotationGate.reset();

        if (!runController.tryStartRun()) {
            keepScrollY = null;
            return;
        }
        setParticipantsPrimaryActionButtonsDisabled(true);
        // The previous preview no longer counts: confirming it now would unlock step 4, whose
        // click is dropped silently while this run holds the lock.
        participantsPreviewCompleted = false;
        const confirmAnnotBtn = document.getElementById('participantsAnnotationConfirmBtn');
        if (confirmAnnotBtn) confirmAnnotBtn.disabled = true;
        
        try {
            previewStage = 'syncing annotation editor';
            if (typeof window.syncNeurobagelActiveEditorToState === 'function') {
                window.syncNeurobagelActiveEditorToState();
            }

            if (!hasParticipantsSelectedCase()) {
                throw new Error('Choose Replace, Modify, or Merge before previewing participant data.');
            }
    
            previewStage = 'validating participants workflow mode';
            const mode = getParticipantsWorkflowMode();
            const fileAction = mode === 'file' ? getParticipantsFileAction() : 'replace';
            const previewEndpoint = mode === 'file' && fileAction === 'merge' && canModifyExistingParticipants()
                ? '/api/participants-merge'
                : '/api/participants-preview';
            const formData = new FormData();
            formData.append('mode', mode);

            if (mode === 'file') {
                appendParticipantsFileImportFields(formData);
                if (previewEndpoint === '/api/participants-merge') {
                    appendParticipantsMergeHarmonizationDecisions(formData);
                    appendParticipantsMergeSessionResolutionDecisions(formData);
                    appendScreeningOnlyIds(formData, participantsScreeningTicks);
                }
            } else {
                if (!canModifyExistingParticipants()) {
                    throw new Error('Modify existing mode requires an existing participants.tsv in the current project.');
                }
                appendExcludedParticipantColumns(formData);
            }
    
            previewStage = 'requesting participants preview';
            const response = await fetchWithApiFallback(previewEndpoint, {
                method: 'POST',
                body: formData
            });
            
            previewStage = 'parsing preview response';
            const data = await response.json();
            
            if (!response.ok) {
                if (response.status === 409 && data.error === 'id_column_required') {
                    const idGroup = document.getElementById('participantsIdColumnGroup');
                    const idHint = document.getElementById('participantsIdColumnHint');
                    const currentIdValue = getCurrentParticipantsIdColumnValue(data.columns || []);
                    const suggestedId = String(data.suggested_id_column || '').trim();
                    setParticipantsIdSelectionRequired(true);
                    setParticipantsIdColumnOptions(
                        data.columns || [],
                        currentIdValue || suggestedId,
                        false
                    );
                    if (idHint) idHint.textContent = 'Select the source ID column manually. It will be renamed to participant_id.';
                    if (idGroup) idGroup.classList.remove('d-none');
                }
                let errorMessage = data.error || 'Preview failed';
                if (String(errorMessage).trim().toLowerCase() === 'the string did not match the expected pattern.') {
                    const stageLabel = data.error_stage ? ` (${data.error_stage})` : '';
                    errorMessage = `Preview failed due to invalid value patterns${stageLabel}. Please manually fix mixed timing formats in the source file (use one format per column, e.g. all HH:MM or all numeric minutes) and avoid ambiguous values like "4-6h" or "10 30".`;
                }
                if (data.error_stage || data.error_type) {
                    const meta = [data.error_stage, data.error_type].filter(Boolean).join(' | ');
                    if (meta) {
                        errorMessage += ` [${meta}]`;
                    }
                }
                throw new Error(errorMessage);
            }

            applyExcludedColumnsToParticipantsPreviewData(data);
    
            if (data.id_column) {
                const idSelect = document.getElementById('participantsIdColumn');
                const idGroup = document.getElementById('participantsIdColumnGroup');
                const idHint = document.getElementById('participantsIdColumnHint');
                const availableSourceColumns = Array.isArray(data.source_columns)
                    ? data.source_columns
                    : (Array.isArray(data.columns) ? data.columns : []);
                const currentIdValue = getCurrentParticipantsIdColumnValue(availableSourceColumns);
                const selectedSourceId = currentIdValue || data.source_id_column || data.suggested_id_column || data.id_column;
                const idSelectionRequired = participantsIdSelectionRequired || Boolean(data.id_selection_required);
                setParticipantsIdSelectionRequired(idSelectionRequired);
                setParticipantsIdColumnOptions(
                    availableSourceColumns,
                    selectedSourceId || (idSelectionRequired ? '' : 'auto'),
                    !idSelectionRequired
                );
                if (idSelect && selectedSourceId) idSelect.value = selectedSourceId;
                if (selectedSourceId && selectedSourceId !== 'participant_id') {
                    rememberParticipantsIdColumn(selectedSourceId);
                }
                if (idHint) {
                    idHint.textContent = idSelectionRequired
                        ? 'Confirm the source ID column. It will be renamed to participant_id in output.'
                        : 'ID column is already participant_id in source file.';
                }
                if (idGroup) idGroup.classList.toggle('d-none', !idSelectionRequired);
            }
    
            previewStage = 'building effective schema';
            const effectiveSchema = await buildEffectivePreviewSchema(data);
            data.neurobagel_schema = effectiveSchema;
    
            // Make participants preview available to shared mapping modal logic
            window.lastParticipantsPreviewData = data;
            // Project eligibility criteria for the annotation panel's link select
            setNeurobagelEligibility(data.eligibility_criteria);
            // Keep NeuroBagel editor in sync with the latest preview schema/types
            if (effectiveSchema) {
                window.existingParticipantsData = effectiveSchema;
            }

            renderParticipantsMergeSummary(data);
            
            // Display preview
            const countBadge = document.getElementById('participantsPreviewCount');
            countBadge.textContent = `${data.participant_count} participants`;
    
            const availabilityInfo = document.getElementById('participantsPreviewAvailabilityInfo');
            const availabilityText = document.getElementById('participantsPreviewAvailabilityText');
            const sourceLabel = mode === 'existing' ? 'existing participants.tsv' : 'source file';
            const hiddenColumns = mode === 'existing'
                ? 0
                : countAvailableAdditionalParticipantColumns(data);
            setParticipantsAdditionalVariablesEnabled(hiddenColumns > 0);
    
            if (hiddenColumns > 0 && availabilityInfo && availabilityText) {
                const names = listAvailableAdditionalParticipantColumns(data);
                const listed = names.length ? `: ${names.slice(0, 8).join(', ')}${names.length > 8 ? ', …' : ''}` : '';
                availabilityText.textContent = `Standard sociodemographics (age, sex, handedness, …) are imported automatically. ${hiddenColumns} other column(s) in the ${sourceLabel} are NOT imported yet${listed}. Anything else you need (e.g. IQ, VO2max) has to be added with "2. Add Your Own Columns"; columns you leave out stay out of the dataset.`;
                availabilityInfo.classList.remove('d-none');
            } else if (availabilityInfo) {
                availabilityInfo.classList.add('d-none');
            }
            
            const infoDiv = document.getElementById('participantsInfo');
            const formatWarnings = Array.isArray(data.format_warnings)
                ? data.format_warnings.filter(Boolean)
                : [];
            const problemColumns = Array.isArray(data.problem_columns)
                ? data.problem_columns
                    .filter(entry => entry && entry.column)
                    .map(entry => ({
                        column: String(entry.column),
                        examples: Array.isArray(entry.examples)
                            ? entry.examples.map(v => String(v)).filter(Boolean).slice(0, 2)
                            : []
                    }))
                : [];
            const dataWarnings = Array.isArray(data.data_warnings)
                ? data.data_warnings.filter(Boolean)
                : [];
            const dataErrors = Array.isArray(data.data_errors) ? data.data_errors.filter(Boolean) : [];
            const escapeHtml = (value) => String(value)
                .replace(/&/g, '&amp;')
                .replace(/</g, '&lt;')
                .replace(/>/g, '&gt;')
                .replace(/"/g, '&quot;')
                .replace(/'/g, '&#39;');
            const dataWarningsHtml = dataWarnings
                .map(message => `<div class="mt-2"><i class="fas fa-triangle-exclamation me-2"></i>${escapeHtml(message)}</div>`)
                .join('');
            const dataErrorsHtml = dataErrors
                .map(message => `<div class="mt-2"><i class="fas fa-circle-xmark me-2"></i>${escapeHtml(message)}</div>`)
                .join('');
            // Warnings get the amber style (alert-info is green in this theme); errors red.
            const hasWarnings = formatWarnings.length > 0 || dataWarnings.length > 0;
            infoDiv.classList.toggle('alert-danger', dataErrors.length > 0);
            infoDiv.classList.toggle('alert-warning', hasWarnings && dataErrors.length === 0);
            infoDiv.classList.toggle('alert-info', !hasWarnings && dataErrors.length === 0);
            if (formatWarnings.length > 0) {    
                const columnListHtml = problemColumns.length > 0
                    ? `
                        <div class="mt-2"><strong>Affected columns:</strong></div>
                        <ul class="mb-2 mt-1">
                            ${problemColumns.map(item => {
                                const examples = item.examples.length > 0
                                    ? ` (examples: ${item.examples.map(ex => `'${escapeHtml(ex)}'`).join(', ')})`
                                    : '';
                                return `<li><strong>${escapeHtml(item.column)}</strong>${examples}</li>`;
                            }).join('')}
                        </ul>
                    `
                    : '';
    
                infoDiv.innerHTML = `
                    <i class="fas fa-circle-info me-2"></i>
                    <strong>Data format warning:</strong>
                    ${columnListHtml}
                    <div class="mb-0">
                        Please fix the listed columns manually in the source file before import.
                        Use one consistent format per column (recommended: all HH:MM or all numeric minutes).
                    </div>
                    ${dataErrorsHtml}
                    ${dataWarningsHtml}
                `;
                infoDiv.classList.remove('d-none');
            } else if (dataWarnings.length > 0 || dataErrors.length > 0) {
                infoDiv.innerHTML = `
                    <i class="fas fa-circle-info me-2"></i>
                    <strong>Data check:</strong>
                    ${dataErrorsHtml}
                    ${dataWarningsHtml}
                `;
                infoDiv.classList.remove('d-none');
            } else {
                infoDiv.classList.add('d-none');
            }
            
            previewStage = 'rendering preview table';
            try {
                renderParticipantsPreviewTable(data, effectiveSchema || null);
            } catch (renderError) {
                console.error('Participants preview table rendering failed:', renderError);
                throw new Error(`Preview table rendering failed: ${renderError.message || renderError}`);
            }
    
            // Make preview columns immediately available to the NeuroBagel quick editor
            // so users can map uploaded TSV fields before conversion.
            const previewColumnValues = {};
            const responseColumnValues = (data && typeof data.column_values === 'object' && data.column_values)
                ? data.column_values
                : null;

            if (responseColumnValues) {
                Object.entries(responseColumnValues).forEach(([col, rawValues]) => {
                    const cleanedName = String(col || '').trim();
                    if (!cleanedName) return;
                    const cleanedValues = Array.isArray(rawValues)
                        ? rawValues.map(v => String(v ?? '').trim()).filter(Boolean)
                        : [];
                    previewColumnValues[cleanedName] = [...new Set(cleanedValues)].slice(0, 50);
                });
            }

            data.columns.forEach(col => {
                const cleanedName = String(col || '').trim();
                if (!cleanedName || Object.prototype.hasOwnProperty.call(previewColumnValues, cleanedName)) {
                    return;
                }

                const values = [];
                data.preview_rows.forEach(row => {
                    const raw = row[col];
                    if (raw !== null && raw !== undefined && String(raw).trim() !== '') {
                        values.push(String(raw));
                    }
                });
                previewColumnValues[cleanedName] = [...new Set(values)].slice(0, 50);
            });
            window.participantsTsvData = previewColumnValues;
            updateParticipantsSessionCandidates(data.session_candidates, data.repeat_conflicts);
            updateParticipantsSessionMapPanel(data.unmapped_session_labels);
            if (Array.isArray(window.pendingAdditionalParticipantColumns) && window.pendingAdditionalParticipantColumns.length > 0) {
                window.pendingAdditionalParticipantColumns.forEach((columnName) => {
                    const cleanedName = String(columnName || '').trim();
                    if (cleanedName && !Object.prototype.hasOwnProperty.call(window.participantsTsvData, cleanedName)) {
                        window.participantsTsvData[cleanedName] = [];
                    }
                });
            }
            console.log('✅ Set window.participantsTsvData from preview:', Object.keys(window.participantsTsvData));
            
            previewResults.classList.remove('d-none');
            
            // Display NeuroBagel schema if available
            if (effectiveSchema) {
                previewStage = 'updating annotation widget';
                try {
                    displayNeurobagelSchema(effectiveSchema);
                } catch (widgetError) {
                    // Non-fatal: preview is ready even if optional annotation widget fails to initialize.
                    console.error('NeuroBagel widget update failed:', widgetError);
                    const infoDiv = document.getElementById('participantsInfo');
                    if (infoDiv) {
                        infoDiv.innerHTML = `<i class="fas fa-circle-info me-2"></i>Preview loaded, but annotation widget could not be updated (${String(widgetError.message || widgetError)}). You can still review and convert data.`;
                        infoDiv.classList.remove('d-none');
                    }
                }
            }
            
        } catch (error) {
            const rawMessage = String(error && error.message ? error.message : error || 'Preview failed');
            const normalized = rawMessage.trim().toLowerCase();
            const genericPatternMessage = normalized === 'the string did not match the expected pattern.';
            const nonUniqueSelectedIdMessage = normalized.includes('non-unique values for the selected id column');
    
            if (genericPatternMessage) {
                errorDiv.textContent = `Preview failed in UI stage "${previewStage}" due to an invalid value pattern. Please retry once, and if it persists, keep separator on Semicolon and use ID column "ID" manually.`;
            } else if (nonUniqueSelectedIdMessage) {
                errorDiv.textContent = rawMessage;
            } else {
                errorDiv.textContent = `${rawMessage} [${previewStage}]`;
            }
            errorDiv.classList.remove('d-none');
    
            const availabilityInfo = document.getElementById('participantsPreviewAvailabilityInfo');
            if (availabilityInfo) availabilityInfo.classList.add('d-none');

            setParticipantsAdditionalVariablesEnabled(false);
    
            const workflowSummary = document.getElementById('participantsWorkflowSummary');
            if (workflowSummary) workflowSummary.classList.add('d-none');
            renderParticipantsMergeSummary(null);
        } finally {
            runController.finishRun();
            updateParticipantsButtonState({ skipIdAutoDetect: true });
            if (keepScrollY !== null) {
                window.scrollTo(0, keepScrollY);
                requestAnimationFrame(() => {
                    window.scrollTo(0, keepScrollY);
                    keepScrollY = null;
                });
            }
        }
    });

    participantsMergeConflictDownloadController.bind();
    
    function displayNeurobagelSchema(schema, previewData = window.lastParticipantsPreviewData) {
        const schemaPreview = document.getElementById('neurobagelSchemaPreview');
        const schemaJsonCode = document.getElementById('schemaJsonCode');
        
        // Store schema globally for use during conversion
        window.neurobagelSchema = schema;
        
        // Show JSON preview
        schemaJsonCode.textContent = JSON.stringify(schema, null, 2);
        schemaPreview.classList.remove('d-none');
        
        // Mark preview as complete and enable Convert button
        participantsPreviewCompleted = true;
        const convertBtn = document.getElementById('participantsConvertBtn');
        const convertHint = document.getElementById('convertBtnHint');
        const canConvert = canApplyParticipantsConversion();
        const workflowUiCopy = getParticipantsWorkflowUiCopy();
        if (convertBtn) {
            convertBtn.disabled = !canConvert;
            convertBtn.classList.remove('btn-outline-secondary', 'btn-success');
            convertBtn.classList.add(canConvert ? 'btn-success' : 'btn-outline-secondary');
            if (previewData && previewData.merge_mode) {
                const harmonizationState = assessParticipantsMergeHarmonizationState(previewData);
                if (!participantsAnnotationGate.isConfirmed()) {
                    convertHint.textContent = participantsConvertReadyHint();
                } else if (harmonizationState.hasInvalidKeepBoth) {
                    convertHint.textContent = 'Fix Keep both column names before applying merge';
                } else if (Boolean(previewData.session_resolution_required) && Number(previewData.conflict_count || 0) === 0) {
                    convertHint.textContent = 'Choose session resolution before applying merge';
                } else {
                    convertHint.textContent = canConvert
                        ? 'Ready to apply conflict-free merge'
                        : 'Resolve merge conflicts first';
                }
            } else {
                convertHint.textContent = participantsSessionBlockReason() || participantsConvertReadyHint();
            }
        }

        updateParticipantsMergeApplyStatusBadge(previewData);
    
        const confirmAnnotBtn = document.getElementById('participantsAnnotationConfirmBtn');
        participantsAnnotationWidgetReady = false;
        if (confirmAnnotBtn) {
            confirmAnnotBtn.disabled = true;
        }
    
        refreshParticipantsWorkflowSummary();
    
        // Annotation is the next required stage: open it as soon as step 1 completes.
        const annotationCollapse = document.getElementById('neurobagelCollapse');
        if (annotationCollapse) bootstrap.Collapse.getOrCreateInstance(annotationCollapse, { toggle: false }).show();
        const confirmHint = document.getElementById('participantsAnnotationConfirmHint');
        if (confirmHint) confirmHint.textContent = 'Check every column, then confirm to unlock step 4.';

        // Keep annotation view in sync with latest preview/schema as soon as step 1 completes.
        loadNeurobagelWidget().finally(() => {
            participantsAnnotationWidgetReady = true; // also after a failed load: the page then says so, the button must not stay stuck
            updateParticipantsButtonState({ skipIdAutoDetect: true });
        });
    }
    
    function buildAnnotatedParticipantsSchemaFromWidgetState() {
        const widgetState = window.neurobagelWidgetState || {};
        const allColumns = widgetState.allColumns || {};
    
        const annotatedData = {};
    
        // Keep only columns present in current preview/local participants context.
        const tsvColumnMap = window.participantsTsvData || {};
        const tsvColumns = Object.keys(tsvColumnMap);
    
        function normalizeSchemaToken(value) {
            return String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, '').trim();
        }
    
        function isParticipantIdMappedColumn(colData) {
            if (!colData || typeof colData !== 'object') return false;
    
            const standardizedVariable = normalizeSchemaToken(colData.standardized_variable);
            const termUrl = String(colData.term_url || '').trim().toLowerCase();
            const label = normalizeSchemaToken(colData.label);
    
            return standardizedVariable === 'participantid'
                || termUrl === 'nb:participantid'
                || label === 'participantid'
                || label === 'subjectid';
        }
    
        function resolveCanonicalLevelKeyForSave(colData, rawKey, rawLevelData) {
            // Preserve source keys as-is; keys must match TSV source values.
            return String(rawKey || '').trim();
        }

        function isOpenClinicalField(colData, targetColumnName) {
            const standardizedVariable = normalizeSchemaToken(colData?.standardized_variable);
            const termUrl = String(colData?.term_url || '').trim().toLowerCase();
            const label = normalizeSchemaToken(colData?.label);
            const normalizedTargetColumn = normalizeSchemaToken(targetColumnName);

            const openTokens = new Set(['group', 'participantgroup', 'diagnosis']);
            return openTokens.has(standardizedVariable)
                || openTokens.has(label)
                || openTokens.has(normalizedTargetColumn)
                || termUrl === 'nb:group'
                || termUrl === 'nb:participantgroup'
                || termUrl === 'nb:diagnosis';
        }

        function getObservedLevelTokens(columnName) {
            const rawValues = Array.isArray(tsvColumnMap[columnName])
                ? tsvColumnMap[columnName]
                : [];
            return new Set(
                rawValues
                    .map((value) => normalizeSchemaToken(value))
                    .filter(Boolean)
            );
        }
    
        for (const [colName, colData] of Object.entries(allColumns)) {
            const colNameNormalized = normalizeParticipantColumnName(colName);
            const matchedTsvColumn = tsvColumns.find(c => {
                const cNorm = normalizeParticipantColumnName(c);
                return cNorm === colNameNormalized || cNorm === String(colName || '').toLowerCase();
            });
    
            if (!matchedTsvColumn) {
                continue;
            }
    
            const normalizedType = String(colData.data_type || '').toLowerCase();
            const isCategorical = normalizedType === 'categorical';
    
            let retainedLevels = [];
            if (isCategorical) {
                const rawLevels = (colData.levels && typeof colData.levels === 'object')
                    ? Object.entries(colData.levels)
                    : [];
    
                const normalizedLevelMap = {};
                rawLevels.forEach(([levelKey, levelData]) => {
                    const sourceKey = String(levelKey || '').trim();
                    if (!sourceKey) return;
    
                    const key = resolveCanonicalLevelKeyForSave(colData, sourceKey, levelData) || sourceKey;
                    const nextLevel = {
                        label: (levelData && levelData.label) ? levelData.label : key,
                        description: (levelData && levelData.description) ? levelData.description : '',
                        uri: (levelData && levelData.uri) ? levelData.uri : null,
                    };
    
                    if (!normalizedLevelMap[key]) {
                        normalizedLevelMap[key] = nextLevel;
                        return;
                    }
    
                    if (!normalizedLevelMap[key].description && nextLevel.description) {
                        normalizedLevelMap[key].description = nextLevel.description;
                    }
                    if (!normalizedLevelMap[key].uri && nextLevel.uri) {
                        normalizedLevelMap[key].uri = nextLevel.uri;
                    }
                });
    
                retainedLevels = Object.entries(normalizedLevelMap);
            }
    
            const targetColumnName = isParticipantIdMappedColumn(colData)
                ? 'participant_id'
                : matchedTsvColumn;

            if (isCategorical && retainedLevels.length > 0 && isOpenClinicalField(colData, targetColumnName)) {
                const observedTokens = getObservedLevelTokens(matchedTsvColumn);
                retainedLevels = retainedLevels.filter(([levelKey]) => (
                    observedTokens.has(normalizeSchemaToken(levelKey))
                ));
            }
    
            annotatedData[targetColumnName] = {
                Description: colData.description || colData.Description || ""
            };
            applyLinkToSchema(
                annotatedData,
                targetColumnName,
                savedLink(colData, window.neurobagelEligibility?.criteria || [])
            );
    
            if (isCategorical && retainedLevels.length > 0) {
                annotatedData[targetColumnName].Levels = {};
                for (const [levelKey, levelData] of retainedLevels) {
                    annotatedData[targetColumnName].Levels[levelKey] = levelData.label || levelKey;
                }
            }
    
            const knownNBMappings = Object.values(window.neurobagelCommonMappings || {});
            const isKnownNBTerm = (sv, tu) => knownNBMappings.some(m => m && (
                (sv && String(m.standardized_variable || '').trim().toLowerCase() === String(sv).trim().toLowerCase()) ||
                (tu && String(m.term_url || '').trim().toLowerCase() === String(tu).trim().toLowerCase())
            ));
            const hasNeurobagelMapping = isKnownNBTerm(colData.standardized_variable, colData.term_url);
            const hasManualType = !!colData.data_type;
            if (hasNeurobagelMapping || hasManualType) {
                const annotations = {};
                if (hasNeurobagelMapping) {
                    const termUrl = colData.term_url || (colData.standardized_variable ? `nb:${colData.standardized_variable}` : null);
                    const termLabel = colData.label || colData.standardized_variable || null;
                    if (termUrl || termLabel) {
                        annotations.IsAbout = {
                            "TermURL": termUrl,
                            "Label": termLabel
                        };
                    }
                }
    
                if (colData.data_type) {
                    const normalizedVarType = {
                        'categorical': 'Categorical',
                        'continuous': 'Continuous',
                        'text': 'Text',
                        'string': 'Text',
                        'identifier': 'Text',
                    };
                    annotations.VariableType = normalizedVarType[String(colData.data_type).toLowerCase()] ||
                        (colData.data_type.charAt(0).toUpperCase() + colData.data_type.slice(1));
                }
    
                if (colData.data_type === 'continuous' && colData.unit) {
                    annotatedData[targetColumnName].Units = colData.unit;
                    annotations.Format = {
                        "TermURL": "nb:FromFloat",
                        "Label": "Float"
                    };
                }
    
                if (isCategorical && retainedLevels.length > 0) {
                    const annotationLevels = {};
                    for (const [levelKey, levelData] of retainedLevels) {
                        if (levelData.uri) {
                            annotationLevels[levelKey] = {
                                "TermURL": levelData.uri,
                                "Label": levelData.label || levelKey
                            };
                        }
                    }
                    // Empty Levels replace the old terms, so send them only after an explicit Harmonize To choice.
                    const harmonized = Object.values(colData.level_key_mappings || {}).some(Boolean);
                    if (harmonized || Object.keys(annotationLevels).length > 0) {
                        annotations.Levels = annotationLevels;
                    }
                }
    
                if (Object.keys(annotations).length > 0) {
                    annotatedData[targetColumnName].Annotations = annotations;
                }
            }
        }
    
        return annotatedData;
    }

    async function runParticipantsConvertJob(formData, logDiv) {
        const startResponse = await fetchWithApiFallback('/api/participants-convert-start', {
            method: 'POST',
            body: formData,
        });
        const startData = await startResponse.json().catch(() => ({}));
        if (!startResponse.ok) {
            if (logDiv && Array.isArray(startData.log)) {
                startData.log.forEach((entry) => {
                    const line = document.createElement('div');
                    line.textContent = `[${entry.level}] ${entry.message}`;
                    line.className = entry.level === 'ERROR' ? 'text-danger' : (entry.level === 'WARNING' ? 'text-warning' : 'text-success');
                    logDiv.appendChild(line);
                });
            }
            throw new Error(startData.error || 'Conversion failed');
        }
        const jobId = startData.job_id;
        if (!jobId) {
            throw new Error('Conversion did not return a job id');
        }
        runController.setActiveJobId(jobId);

        const activePollController = pollingRunState.start();
        try {
            const statusData = await pollJobStatus({
                fetchStatus: async (cursor) => {
                    const statusResponse = await fetchWithApiFallback(
                        `/api/participants-convert-status/${encodeURIComponent(jobId)}?cursor=${cursor}`
                    );
                    if (!statusResponse.ok) {
                        const statusErr = await statusResponse.json().catch(() => null);
                        throw new Error(statusErr && statusErr.error ? statusErr.error : 'Failed to retrieve conversion status');
                    }
                    return statusResponse.json();
                },
                onLogs: (newLogs) => {
                    if (!logDiv) return;
                    newLogs.forEach((entry) => {
                        const line = document.createElement('div');
                        line.textContent = `[${entry.level}] ${entry.message}`;
                        line.className = entry.level === 'ERROR' ? 'text-danger' : (entry.level === 'WARNING' ? 'text-warning' : 'text-success');
                        logDiv.appendChild(line);
                    });
                },
                intervalMs: 700,
                timeoutMs: 600000,
                signal: activePollController.signal,
                abortErrorMessage: 'Participants polling aborted due to project change.',
                timeoutErrorMessage: 'Participants conversion status timed out. Please review logs and retry.',
                statusFailureMessage: 'Failed to retrieve conversion status after multiple attempts.',
                failureMessage: 'Conversion failed',
            });
            return statusData.result || {};
        } finally {
            pollingRunState.clear(activePollController);
        }
    }

    // Convert button handler
    document.getElementById('participantsConvertBtn')?.addEventListener('click', async function() {
        const errorDiv = document.getElementById('participantsError');
        const successDiv = document.getElementById('participantsSuccess');
        const progressDiv = document.getElementById('participantsConversionProgress');
        const logDiv = document.getElementById('participantsConversionLog');
        const warningDiv = document.getElementById('participantsExistingFilesWarning');
        const mode = getParticipantsWorkflowMode();
        const fileAction = mode === 'file' ? getParticipantsFileAction() : 'replace';
        const useMergeRoute = mode === 'file' && fileAction === 'merge' && canModifyExistingParticipants();
        
        errorDiv.classList.add('d-none');
        successDiv.classList.add('d-none');

        if (!hasParticipantsSelectedCase()) {
            errorDiv.textContent = 'Choose Replace, Modify, or Merge before saving participant files.';
            errorDiv.classList.remove('d-none');
            return;
        }

        if (!runController.tryStartRun()) {
            return;
        }
        setParticipantsPrimaryActionButtonsDisabled(true);

        try {
            const sessionBlockReason = participantsSessionBlockReason();
            if (sessionBlockReason) {
                errorDiv.textContent = sessionBlockReason;
                errorDiv.classList.remove('d-none');
                return;
            }

            // Check existing files only when starting real conversion.
            const existingCheck = await checkExistingParticipantFiles({
                showOverwriteWarning: mode === 'file' && fileAction === 'replace'
            });
            if (mode === 'file' && !useMergeRoute && existingCheck && existingCheck.exists) {
                const checkbox = document.getElementById('participantsForceOverwrite');
                if (!checkbox.checked) {
                    errorDiv.textContent = 'Existing participants files detected. Confirm overwrite to continue conversion.';
                    errorDiv.classList.remove('d-none');
                    return;
                }
            }
            if (useMergeRoute && (!existingCheck || !existingCheck.has_participants_tsv)) {
                errorDiv.textContent = 'Merge requires an existing participants.tsv in the current project.';
                errorDiv.classList.remove('d-none');
                return;
            }
            if (useMergeRoute && window.lastParticipantsPreviewData && !window.lastParticipantsPreviewData.can_apply) {
                errorDiv.textContent = 'Resolve merge blockers first (conflicts or missing session resolution). An apply-ready merge preview is required before apply.';
                errorDiv.classList.remove('d-none');
                return;
            }
            if (mode === 'existing' && !canModifyExistingParticipants()) {
                errorDiv.textContent = 'Modify existing mode requires an existing participants.tsv in the current project.';
                errorDiv.classList.remove('d-none');
                return;
            }

            progressDiv.classList.remove('d-none');
            logDiv.innerHTML = '';

            if (mode === 'file' && !hasParticipantsFileSelection()) {
                throw new Error('Please select a file');
            }
    
            if (typeof window.syncNeurobagelActiveEditorToState === 'function') {
                window.syncNeurobagelActiveEditorToState();
            }
    
            const liveAnnotatedSchema = buildAnnotatedParticipantsSchemaFromWidgetState();
            if (liveAnnotatedSchema && Object.keys(liveAnnotatedSchema).length > 0) {
                window.neurobagelSchema = liveAnnotatedSchema;
            }
            
            const formData = new FormData();
            formData.append('mode', mode);

            if (mode === 'file') {
                appendParticipantsFileImportFields(formData);
                if (!useMergeRoute) {
                    formData.append('force_overwrite', document.getElementById('participantsForceOverwrite')?.checked || false);
                }

                if (useMergeRoute) {
                    appendParticipantsMergeHarmonizationDecisions(formData);
                    appendParticipantsMergeSessionResolutionDecisions(formData);
                    appendScreeningOnlyIds(formData, participantsScreeningTicks);
                    formData.append('apply', 'true');
                }
            } else {
                // Existing mode always writes back into the same files.
                formData.append('force_overwrite', 'true');
                appendExcludedParticipantColumns(formData);
            }
            
            // Include the modified neurobagel_schema if available
            if (window.neurobagelSchema) {
                formData.append('neurobagel_schema', JSON.stringify(window.neurobagelSchema));
            }
    
            let data;
            if (useMergeRoute) {
                const response = await fetchWithApiFallback('/api/participants-merge', {
                    method: 'POST',
                    body: formData
                });

                data = await response.json();

                // Display log
                if (data.log) {
                    data.log.forEach(entry => {
                        const line = document.createElement('div');
                        line.textContent = `[${entry.level}] ${entry.message}`;
                        line.className = entry.level === 'ERROR' ? 'text-danger' : (entry.level === 'WARNING' ? 'text-warning' : 'text-success');
                        logDiv.appendChild(line);
                    });
                }

                if (!response.ok) {
                    throw new Error(data.error || 'Conversion failed');
                }
            } else {
                data = await runParticipantsConvertJob(formData, logDiv);
            }

            const writtenFiles = Array.isArray(data.files_created) ? data.files_created : [];
            const outputDirectory = typeof data.output_directory === 'string' ? data.output_directory.trim() : '';
            const backupFiles = Array.isArray(data.backup_files) ? data.backup_files : [];
            const mergeQuality = (data.merge_quality && typeof data.merge_quality === 'object')
                ? data.merge_quality
                : {};
            const replacedExisting = mode === 'file' && !useMergeRoute && Boolean(data.overwrote_existing);
            const updatedExisting = mode === 'existing';
            const successTitle = data.merge_mode
                ? 'Merge applied!'
                : (updatedExisting
                    ? 'Existing participant files updated!'
                    : (replacedExisting ? 'Participant files replaced!' : 'Participant files created!'));
            const successVerb = data.merge_mode
                ? 'Updated'
                : (replacedExisting ? 'Replaced' : 'Wrote');
            const operationNote = data.merge_mode
                ? '<div class="mt-2 small text-muted">Existing participants files were updated in place after a conflict-free merge.</div>'
                : (updatedExisting
                    ? '<div class="mt-2 small text-muted">Existing participants.tsv and participants.json were normalized and saved back into the project.</div>'
                    : (replacedExisting
                        ? '<div class="mt-2 small text-muted">Existing participant files were replaced from the imported source file.</div>'
                        : ''));
            const backupNote = data.merge_mode && backupFiles.length > 0
                ? `<div class="mt-1 small text-muted">Backups created: ${backupFiles.map(f => `<code>${escapeHtml(String(f).split('/').pop())}</code>`).join(', ')}</div>`
                : '';
            const locationNote = outputDirectory
                ? `<div class="mt-1 small text-muted">Written to: <code>${escapeHtml(outputDirectory)}</code></div>`
                : '';
            const mergeConfirmationNote = data.merge_mode
                ? `<div class="mt-2"><strong>Merge completed successfully.</strong> participants.tsv and participants.json were updated in the current project.</div>`
                : '';
            const incomingTotalCells = Number(mergeQuality.incoming_new_participant_total_value_cells || 0);
            const incomingMissingCells = Number(mergeQuality.incoming_new_participant_missing_value_cells || 0);
            const incomingAllMissingRows = Number(mergeQuality.incoming_new_participants_all_missing_values || 0);
            const sparseMergeNote = data.merge_mode && incomingTotalCells > 0 && incomingMissingCells > 0
                ? `<div class="mt-2 small text-muted"><i class="fas fa-circle-info me-1"></i>Imported rows already contained many empty values (${incomingMissingCells}/${incomingTotalCells} missing cells${incomingAllMissingRows > 0 ? `; ${incomingAllMissingRows} row(s) fully empty` : ''}). Merge preserves these missing values and only fills where source data exists.</div>`
                : '';

            // Show success
            successDiv.innerHTML = `
                <i class="fas fa-check-circle me-2"></i>
                <strong>${successTitle}</strong> ${successVerb} ${writtenFiles.length} file(s):
                <ul class="mb-0 mt-2">
                    ${writtenFiles.map(f => `<li><code>${escapeHtml(f.split('/').pop())}</code></li>`).join('')}
                </ul>
                ${mergeConfirmationNote}
                ${operationNote}
                ${backupNote}
                ${sparseMergeNote}
                ${locationNote}
                <div class="mt-2 small text-muted">Refreshing preview…</div>
            `;
            successDiv.classList.remove('d-none');
    
            // Conversion created/updated participants files. Clear stale preview schema
            // so Annotate Participants loads from the saved project participants.json.
            window.lastParticipantsPreviewData = null;
    
            // Refresh local participants.tsv columns cache used by the annotation widget.
            const projectPath = resolveCurrentProjectPath();
            if (projectPath) {
                try {
                    const tsvResponse = await fetchWithApiFallback(`/api/neurobagel/local-participants?project_path=${encodeURIComponent(projectPath)}`);
                    const tsvData = await tsvResponse.json();
                    if (tsvData.columns) {
                        window.participantsTsvData = tsvData.columns;
                    }
                } catch (error) {
                    console.warn('Could not refresh participants TSV columns after conversion:', error);
                }
            }
            
            // Hide warning
            participantsOverwriteWarningRequested = false;
            warningDiv.classList.add('d-none');
    
            // Auto-refresh preview so users immediately see updated participant columns.
            const previewBtn = document.getElementById('participantsPreviewBtn');
            const canRefreshPreview = mode === 'existing'
                || hasParticipantsFileSelection();
            if (previewBtn && canRefreshPreview) {
                setTimeout(() => {
                    try {
                        previewBtn.click();
                    } catch (e) {
                        console.warn('Could not auto-refresh participants preview:', e);
                    }
                }, 100);
            }
            
        } catch (error) {
            errorDiv.textContent = error.message;
            errorDiv.classList.remove('d-none');
        } finally {
            runController.finishRun();
            updateParticipantsButtonState({ skipIdAutoDetect: true });
            progressDiv.classList.add('d-none');
        }
    });
    
    // ===== NEUROBAGEL ANNOTATION HANDLERS =====

    // Stage 3 -> 4: the user confirms the annotation; Create/Replace unlocks below.
    document.getElementById('participantsAnnotationConfirmBtn')?.addEventListener('click', function() {
        const errorDiv = document.getElementById('participantsError');
        if (errorDiv) {
            errorDiv.classList.add('d-none');
            errorDiv.textContent = '';
        }

        if (typeof window.syncNeurobagelActiveEditorToState === 'function') {
            window.syncNeurobagelActiveEditorToState();
        }
        const annotatedData = buildAnnotatedParticipantsSchemaFromWidgetState();
        if (!annotatedData || Object.keys(annotatedData).length === 0) {
            if (errorDiv) {
                errorDiv.textContent = 'No participant annotation data available. Run step 1 first.';
                errorDiv.classList.remove('d-none');
            }
            return;
        }
        window.neurobagelSchema = annotatedData;
        participantsAnnotationGate.confirm();

        const convertBtn = document.getElementById('participantsConvertBtn');
        const convertHint = document.getElementById('convertBtnHint');
        const canConvert = canApplyParticipantsConversion();
        if (convertBtn) {
            convertBtn.disabled = !canConvert;
            convertBtn.classList.remove('btn-outline-secondary', 'btn-success');
            convertBtn.classList.add(canConvert ? 'btn-success' : 'btn-outline-secondary');
        }
        if (convertHint) {
            convertHint.textContent = canConvert
                ? getParticipantsWorkflowUiCopy().convertReadyHint
                : (participantsSessionBlockReason() || 'Resolve the items above before continuing');
        }
        updateParticipantsMergeApplyStatusBadge();
        document.getElementById('participantsConvertActionCol')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    });
    
    window.carryForwardColumnEdits = carryForwardColumnEdits;

    window.loadNeurobagelWidget = async function() {
        const container = document.getElementById('neurobagelWidgetContainer');
        if (!container) return;
        const projectPath = resolveCurrentProjectPath();
    
        const mergeParticipantColumnMaps = (baseMap, incomingMap) => {
            const merged = (baseMap && typeof baseMap === 'object') ? { ...baseMap } : {};
            if (!incomingMap || typeof incomingMap !== 'object') return merged;
    
            Object.entries(incomingMap).forEach(([columnName, values]) => {
                const cleanedName = String(columnName || '').trim();
                if (!cleanedName) return;
    
                const baseValues = Array.isArray(merged[cleanedName]) ? merged[cleanedName] : [];
                const incomingValues = Array.isArray(values) ? values : [];
                merged[cleanedName] = Array.from(
                    new Set([
                        ...baseValues.map(v => String(v ?? '').trim()).filter(Boolean),
                        ...incomingValues.map(v => String(v ?? '').trim()).filter(Boolean),
                    ])
                ).slice(0, 50);
            });
    
            return merged;
        };
    
        // Keep preview-derived columns (including newly added variables) as baseline.
        const hasActivePreview = !!(window.participantsTsvData && typeof window.participantsTsvData === 'object' && Object.keys(window.participantsTsvData).length > 0);
        let participantsColumnMap = hasActivePreview
            ? { ...window.participantsTsvData }
            : {};
    
        const hasPreviewSchema = !!(window.lastParticipantsPreviewData && window.lastParticipantsPreviewData.neurobagel_schema);
    
        // Prefer currently saved project participants.json (important after conversion).
        // (Replace over existing files skips this: the old annotations are discarded.)
        let loadedProjectSchema = false;
        try {
            const schemaResponse = await fetchWithApiFallback(getParticipantsProjectSchemaUrl(projectPath));
            const schemaData = await schemaResponse.json();
            // The project's criteria are not annotations: Replace does not discard them.
            if (!hasActivePreview) setNeurobagelEligibility(schemaData.eligibility_criteria);
            if (!currentReplaceDiscardsSchema() && schemaData.success && schemaData.exists && schemaData.schema) {
                window.existingParticipantsData = schemaData.schema;
                loadedProjectSchema = true;
            }
        } catch (error) {
            console.warn('Could not load existing participants schema:', error);
        }

        // Fallback to current preview schema only if no saved project schema exists yet.
        if (!loadedProjectSchema && hasPreviewSchema) {
            window.existingParticipantsData = window.lastParticipantsPreviewData.neurobagel_schema;
        }
    
        // Only fetch project participants.tsv columns when there is NO active preview.
        // When a preview is active, the uploaded file's columns are the source of truth
        // for AVAILABLE/UNANNOTATED — merging stale on-disk columns would falsely show
        // columns as AVAILABLE that aren't in the current upload.
        if (!hasActivePreview) {
            console.log('🔄 No active preview — fetching participants TSV columns from project...');
            try {
                const tsvResponse = await fetchWithApiFallback(`/api/neurobagel/local-participants?project_path=${encodeURIComponent(projectPath)}`);
                console.log('📡 TSV columns response status:', tsvResponse.status);
                const tsvData = await tsvResponse.json();
                console.log('📊 TSV columns data:', tsvData);
                if (tsvData.columns) {
                    participantsColumnMap = mergeParticipantColumnMaps(participantsColumnMap, tsvData.columns);
                } else if (tsvData.error) {
                    console.error('❌ API returned error:', tsvData.error);
                }
            } catch (error) {
                console.error('❌ Could not load participants TSV columns:', error);
            }
        } else {
            console.log('🔄 Active preview present — using preview columns only for AVAILABLE detection.');
        }
    
        if (Array.isArray(window.pendingAdditionalParticipantColumns) && window.pendingAdditionalParticipantColumns.length > 0) {
            window.pendingAdditionalParticipantColumns.forEach((columnName) => {
                const cleanedName = String(columnName || '').trim();
                if (cleanedName && !Object.prototype.hasOwnProperty.call(participantsColumnMap, cleanedName)) {
                    participantsColumnMap[cleanedName] = [];
                }
            });
        }
    
        window.participantsTsvData = participantsColumnMap;
        console.log('✅ Set window.participantsTsvData:', Object.keys(window.participantsTsvData));
        
        // Check if widget is already loaded
        if (container.querySelector('#neurobagelAnnotationWidget')) {
            // Just re-render to update with latest TSV data if needed
            if (window.renderNeurobagelWidget) {
                await window.renderNeurobagelWidget();
            }
            return;
        }
        
        try {
            // Load the neurobagel widget HTML
            const response = await fetch(neurobagelWidgetUrl);
            if (response.ok) {
                const html = await response.text();
                
                // Parse HTML to separate markup from scripts
                const parser = new DOMParser();
                const doc = parser.parseFromString(html, 'text/html');
                
                // Find and remove scripts
                const scripts = doc.querySelectorAll('script');
                const scriptTexts = [];
                scripts.forEach(script => {
                    scriptTexts.push(script.textContent);
                    script.remove();
                });
                
                // Insert the HTML without scripts
                container.innerHTML = doc.body.innerHTML;
                
                // Execute scripts in order
                scriptTexts.forEach(scriptText => {
                    try {
                        new Function(scriptText)();
                    } catch (err) {
                        console.error('Error executing widget script:', err);
                    }
                });
                
                // Initialize widget after a short delay
                await new Promise(resolve => setTimeout(resolve, 100));
                if (window.renderNeurobagelWidget) {
                    await window.renderNeurobagelWidget();
                }
    
                // Wrap renderNeurobagelSidebar so custom column additions/removals
                // are immediately reflected in the preview table.
                const _origSidebar = window.renderNeurobagelSidebar;
                if (typeof _origSidebar === 'function') {
                    window.renderNeurobagelSidebar = function() {
                        _origSidebar.apply(this, arguments);
                        if (window.lastParticipantsPreviewData) {
                            renderParticipantsPreviewTable(
                                window.lastParticipantsPreviewData,
                                window.neurobagelWidgetState?.schemaOverride || null
                            );
                        }
                    };
                }
            } else {
                container.innerHTML = `
                    <div class="alert alert-info">
                        <i class="fas fa-info-circle me-2"></i>
                        Use the <a href="https://annotate.neurobagel.org/" target="_blank">NeuroBagel Annotation Tool</a> 
                        to annotate your participants.json file, then import it back here.
                    </div>
                `;
            }
        } catch (error) {
            console.error('Error loading NeuroBagel widget:', error);
            container.innerHTML = `
                <div class="alert alert-warning">
                    <i class="fas fa-exclamation-triangle me-2"></i>
                    Could not load embedded widget (${error.message}). Use the external 
                    <a href="https://annotate.neurobagel.org/" target="_blank">NeuroBagel Annotation Tool</a>.
                </div>
            `;
        }
    }
    
}
