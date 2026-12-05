/**
 * PyCraft: Personal AI Coding Agent
 * Frontend Application Logic
 *
 * Features:
 * - Persistent saved chats in localStorage (survive refresh, switch, rename, delete with confirmation)
 * - Dark and Light themes persisted in localStorage
 * - Functional Application Menubar (File, Edit, View, Help)
 * - Collapsible sidebar (closed by default)
 * - Safe Workspace browser & file previewer with clean loading/error state isolation
 * - Multi-turn conversation awareness with Gemini agent loop & tool calling
 */

document.addEventListener("DOMContentLoaded", () => {
  // -------------------------------------------------------------------------
  // DOM Elements
  // -------------------------------------------------------------------------

  // Layout & Navigation
  const sidebarToggleBtn = document.getElementById("sidebar-toggle-btn");
  const appSidebar = document.getElementById("app-sidebar");
  const sidebarCloseBtn = document.getElementById("sidebar-close-btn");
  const sidebarBackdrop = document.getElementById("sidebar-backdrop");
  const activeChatTitleBadge = document.getElementById("active-chat-title-badge");
  const themeToggleBtn = document.getElementById("theme-toggle-btn");
  const themeIcon = document.getElementById("theme-icon");
  const headerNewChatBtn = document.getElementById("header-new-chat-btn");
  const sidebarNewChatBtn = document.getElementById("sidebar-new-chat-btn");
  const savedChatsList = document.getElementById("saved-chats-list");
  const chatsEmptyState = document.getElementById("chats-empty-state");
  const sidebarWorkspaceBtn = document.getElementById("sidebar-workspace-btn");
  const sidebarWorkspaceBadge = document.getElementById("sidebar-workspace-badge");

  // Views
  const chatView = document.getElementById("chat-view");
  const workspaceView = document.getElementById("workspace-view");
  const factoryView = document.getElementById("factory-view");

  // Factory Entry & Elements
  const headerFactoryBtn = document.getElementById("header-factory-btn");
  const sidebarFactoryBtn = document.getElementById("sidebar-factory-btn");
  const sidebarFactoryBadge = document.getElementById("sidebar-factory-badge");
  const factoryCloseBtn = document.getElementById("factory-close-btn");
  const factoryRefreshBtn = document.getElementById("factory-refresh-btn");
  const factoryNewProjectBtn = document.getElementById("factory-new-project-btn");
  const factoryStartProjectBtn = document.getElementById("factory-start-project-btn");
  const factoryLoading = document.getElementById("factory-loading");
  const factoryLoadingText = document.getElementById("factory-loading-text");
  const factorySuccess = document.getElementById("factory-success");
  const factorySuccessText = document.getElementById("factory-success-text");
  const factorySuccessDismiss = document.getElementById("factory-success-dismiss");
  const factoryError = document.getElementById("factory-error");
  const factoryErrorText = document.getElementById("factory-error-text");
  const factoryErrorDismiss = document.getElementById("factory-error-dismiss");
  const factoryCountBadge = document.getElementById("factory-count-badge");
  const factoryProjectList = document.getElementById("factory-project-list");
  const factoryEmptyList = document.getElementById("factory-empty-list");
  const factoryEmptySelection = document.getElementById("factory-empty-selection");
  const factoryCreatePanel = document.getElementById("factory-create-panel");
  const factoryCreateForm = document.getElementById("factory-create-form");
  const factoryNameInput = document.getElementById("factory-name-input");
  const factoryIdeaInput = document.getElementById("factory-idea-input");
  const factoryCreateCancelBtn = document.getElementById("factory-create-cancel-btn");
  const factoryCreateSubmitBtn = document.getElementById("factory-create-submit-btn");
  const factoryProjectDetail = document.getElementById("factory-project-detail");
  const factoryDetailName = document.getElementById("factory-detail-name");
  const factoryDetailMeta = document.getElementById("factory-detail-meta");
  const factoryReqStatusBadge = document.getElementById("factory-req-status-badge");
  const factoryCurrentStageCard = document.getElementById("factory-current-stage-card");
  const factoryCurrentStageDesc = document.getElementById("factory-current-stage-desc");
  const factoryStagePillRequirements = document.getElementById("factory-stage-pill-requirements");
  const factoryAdvanceRequirementsBtn = document.getElementById("factory-advance-requirements-btn");
  const factoryRequirementsCard = document.getElementById("factory-requirements-card");
  const factoryNextStageCard = document.getElementById("factory-next-stage-card");
  const factoryNextStageNote = document.getElementById("factory-next-stage-note");
  const factoryStagePillDesign = document.getElementById("factory-stage-pill-design");
  const factoryAdvanceDesignBtn = document.getElementById("factory-advance-design-btn");
  const factoryCodingStageCard = document.getElementById("factory-coding-stage-card");
  const factoryCodingStageNote = document.getElementById("factory-coding-stage-note");
  const factoryStagePillCoding = document.getElementById("factory-stage-pill-coding");
  const factoryAdvanceCodingBtn = document.getElementById("factory-advance-coding-btn");
  const factoryTestingStageCard = document.getElementById("factory-testing-stage-card");
  const factoryTestingStageNote = document.getElementById("factory-testing-stage-note");
  const factoryStagePillTesting = document.getElementById("factory-stage-pill-testing");
  const factoryAdvanceTestingBtn = document.getElementById("factory-advance-testing-btn");
  const factoryDebuggingStageCard = document.getElementById("factory-debugging-stage-card");
  const factoryDebuggingStageNote = document.getElementById("factory-debugging-stage-note");
  const factoryStagePillDebugging = document.getElementById("factory-stage-pill-debugging");
  const factoryAdvanceDebuggingBtn = document.getElementById("factory-advance-debugging-btn");
  const factoryDocumentationStageCard = document.getElementById("factory-documentation-stage-card");
  const factoryDocumentationStageNote = document.getElementById("factory-documentation-stage-note");
  const factoryStagePillDocumentation = document.getElementById("factory-stage-pill-documentation");
  const factoryAdvanceDocumentationBtn = document.getElementById("factory-advance-documentation-btn");
  const factoryEditIdeaBtn = document.getElementById("factory-edit-idea-btn");
  const factoryDetailIdeaText = document.getElementById("factory-detail-idea-text");
  const factoryDetailIdeaEditor = document.getElementById("factory-detail-idea-editor");
  const factoryDetailIdeaInput = document.getElementById("factory-detail-idea-input");
  const factoryCancelIdeaBtn = document.getElementById("factory-cancel-idea-btn");
  const factorySaveIdeaBtn = document.getElementById("factory-save-idea-btn");
  const factoryGenerateBtn = document.getElementById("factory-generate-btn");
  const factoryEditReqBtn = document.getElementById("factory-edit-req-btn");
  const factoryApproveBtn = document.getElementById("factory-approve-btn");
  const factoryReqEmpty = document.getElementById("factory-req-empty");
  const factoryReqView = document.getElementById("factory-req-view");
  const reqViewProblem = document.getElementById("req-view-problem");
  const reqViewUsers = document.getElementById("req-view-users");
  const reqViewFunctional = document.getElementById("req-view-functional");
  const reqViewNonFunctional = document.getElementById("req-view-nonfunctional");
  const reqViewAssumptions = document.getElementById("req-view-assumptions");
  const reqViewQuestions = document.getElementById("req-view-questions");
  const factoryReqEditForm = document.getElementById("factory-req-edit-form");
  const reqEditProblem = document.getElementById("req-edit-problem");
  const reqEditUsers = document.getElementById("req-edit-users");
  const reqEditFunctional = document.getElementById("req-edit-functional");
  const reqEditNonFunctional = document.getElementById("req-edit-nonfunctional");
  const reqEditAssumptions = document.getElementById("req-edit-assumptions");
  const reqEditQuestions = document.getElementById("req-edit-questions");
  const factoryCancelEditBtn = document.getElementById("factory-cancel-edit-btn");
  const factorySaveReqBtn = document.getElementById("factory-save-req-btn");
  const factoryDesignCard = document.getElementById("factory-design-card");
  const factoryDesignStatusBadge = document.getElementById("factory-design-status-badge");
  const factoryDesignMeta = document.getElementById("factory-design-meta");
  const factoryGenerateDesignBtn = document.getElementById("factory-generate-design-btn");
  const factoryEditDesignBtn = document.getElementById("factory-edit-design-btn");
  const factoryApproveDesignBtn = document.getElementById("factory-approve-design-btn");
  const factoryDesignStaleBanner = document.getElementById("factory-design-stale-banner");
  const factoryDesignStaleText = document.getElementById("factory-design-stale-text");
  const factoryDesignLocked = document.getElementById("factory-design-locked");
  const factoryDesignEmpty = document.getElementById("factory-design-empty");
  const factoryDesignView = document.getElementById("factory-design-view");
  const designViewSummary = document.getElementById("design-view-summary");
  const designViewComponents = document.getElementById("design-view-components");
  const designViewDataFlow = document.getElementById("design-view-data-flow");
  const designViewTasks = document.getElementById("design-view-tasks");
  const designViewRisks = document.getElementById("design-view-risks");
  const designViewAssumptions = document.getElementById("design-view-assumptions");
  const designViewDecisions = document.getElementById("design-view-decisions");
  const designViewMermaidBlock = document.getElementById("design-view-mermaid-block");
  const designViewMermaid = document.getElementById("design-view-mermaid");
  const factoryDesignEditForm = document.getElementById("factory-design-edit-form");
  const designEditSummary = document.getElementById("design-edit-summary");
  const designAddComponentBtn = document.getElementById("design-add-component-btn");
  const designEditComponentsList = document.getElementById("design-edit-components-list");
  const designEditDataFlow = document.getElementById("design-edit-data-flow");
  const designAddTaskBtn = document.getElementById("design-add-task-btn");
  const designEditTasksList = document.getElementById("design-edit-tasks-list");
  const designEditRisks = document.getElementById("design-edit-risks");
  const designEditAssumptions = document.getElementById("design-edit-assumptions");
  const designEditDecisions = document.getElementById("design-edit-decisions");
  const designEditMermaid = document.getElementById("design-edit-mermaid");
  const factoryCancelDesignEditBtn = document.getElementById("factory-cancel-design-edit-btn");
  const factorySaveDesignBtn = document.getElementById("factory-save-design-btn");
  const factoryCodingCard = document.getElementById("factory-coding-card");
  const factoryCodingStatusBadge = document.getElementById("factory-coding-status-badge");
  const factoryCodingMeta = document.getElementById("factory-coding-meta");
  const factoryProposeCodingBtn = document.getElementById("factory-propose-coding-btn");
  const factoryCodingStaleBanner = document.getElementById("factory-coding-stale-banner");
  const factoryCodingStaleText = document.getElementById("factory-coding-stale-text");
  const factoryCodingLocked = document.getElementById("factory-coding-locked");
  const factoryCodingUnlocked = document.getElementById("factory-coding-unlocked");
  const codingSelectedTaskSummary = document.getElementById("coding-selected-task-summary");
  const factoryCodingTaskList = document.getElementById("factory-coding-task-list");
  const factoryCodingApplyReport = document.getElementById("factory-coding-apply-report");
  const codingReportTitle = document.getElementById("coding-report-title");
  const codingReportBadge = document.getElementById("coding-report-badge");
  const codingReportMessage = document.getElementById("coding-report-message");
  const codingReportLists = document.getElementById("coding-report-lists");
  const factoryCodingEmpty = document.getElementById("factory-coding-empty");
  const factoryCodingProposalPanel = document.getElementById("factory-coding-proposal-panel");
  const codingProposalTaskHeading = document.getElementById("coding-proposal-task-heading");
  const codingProposalStatusBadge = document.getElementById("coding-proposal-status-badge");
  const codingProposalMeta = document.getElementById("coding-proposal-meta");
  const factoryCancelProposalBtn = document.getElementById("factory-cancel-proposal-btn");
  const factoryApplyProposalBtn = document.getElementById("factory-apply-proposal-btn");
  const codingProposalApproach = document.getElementById("coding-proposal-approach");
  const codingProposalContextBlock = document.getElementById("coding-proposal-context-block");
  const codingProposalContextFiles = document.getElementById("coding-proposal-context-files");
  const codingProposalFilesList = document.getElementById("coding-proposal-files-list");
  const codingProposalNotesBlock = document.getElementById("coding-proposal-notes-block");
  const codingProposalNotes = document.getElementById("coding-proposal-notes");
  const factoryTestingCard = document.getElementById("factory-testing-card");
  const factoryTestingStatusBadge = document.getElementById("factory-testing-status-badge");
  const factoryTestingMeta = document.getElementById("factory-testing-meta");
  const factoryGenerateTestPlanBtn = document.getElementById("factory-generate-test-plan-btn");
  const factoryTestingStaleBanner = document.getElementById("factory-testing-stale-banner");
  const factoryTestingStaleText = document.getElementById("factory-testing-stale-text");
  const factoryTestingLocked = document.getElementById("factory-testing-locked");
  const factoryTestingUnlocked = document.getElementById("factory-testing-unlocked");
  const testingSelectedTaskSummary = document.getElementById("testing-selected-task-summary");
  const factoryTestingTaskList = document.getElementById("factory-testing-task-list");
  const factoryTestingPlanEmpty = document.getElementById("factory-testing-plan-empty");
  const factoryTestingPlanPanel = document.getElementById("factory-testing-plan-panel");
  const testingPlanHeading = document.getElementById("testing-plan-heading");
  const testingPlanStatusBadge = document.getElementById("testing-plan-status-badge");
  const testingPlanMeta = document.getElementById("testing-plan-meta");
  const factoryApproveTestPlanBtn = document.getElementById("factory-approve-test-plan-btn");
  const testingPlanObjective = document.getElementById("testing-plan-objective");
  const testingPlanSummary = document.getElementById("testing-plan-summary");
  const testingPlanContextBlock = document.getElementById("testing-plan-context-block");
  const testingPlanContextFiles = document.getElementById("testing-plan-context-files");
  const testingPlanCasesList = document.getElementById("testing-plan-cases-list");
  const testingPlanNotesBlock = document.getElementById("testing-plan-notes-block");
  const testingPlanNotes = document.getElementById("testing-plan-notes");
  const factoryTestingFilesReport = document.getElementById("factory-testing-files-report");
  const testingFilesReportTitle = document.getElementById("testing-files-report-title");
  const testingFilesReportBadge = document.getElementById("testing-files-report-badge");
  const testingFilesReportMessage = document.getElementById("testing-files-report-message");
  const testingFilesReportLists = document.getElementById("testing-files-report-lists");
  const factoryTestingFilesPanel = document.getElementById("factory-testing-files-panel");
  const testingFilesHeading = document.getElementById("testing-files-heading");
  const testingFilesStatusBadge = document.getElementById("testing-files-status-badge");
  const factoryCancelTestFilesBtn = document.getElementById("factory-cancel-test-files-btn");
  const factoryApplyTestFilesBtn = document.getElementById("factory-apply-test-files-btn");
  const testingProposedFilesList = document.getElementById("testing-proposed-files-list");
  const factoryTestingExecutionPanel = document.getElementById("factory-testing-execution-panel");
  const testingStackBadge = document.getElementById("testing-stack-badge");
  const testingStackReason = document.getElementById("testing-stack-reason");
  const testingRefreshPresetsBtn = document.getElementById("testing-refresh-presets-btn");
  const testingExecUnavailableBox = document.getElementById("testing-exec-unavailable-box");
  const testingExecUnavailableText = document.getElementById("testing-exec-unavailable-text");
  const testingExecControls = document.getElementById("testing-exec-controls");
  const testingPresetSelect = document.getElementById("testing-preset-select");
  const testingWorkdirInput = document.getElementById("testing-workdir-input");
  const testingApplyWorkdirBtn = document.getElementById("testing-apply-workdir-btn");
  const testingWorkdirDisplay = document.getElementById("testing-workdir-display");
  const testingCommandPreview = document.getElementById("testing-command-preview");
  const testingExecutionWarning = document.getElementById("testing-execution-warning");
  const testingApproveExecCheckbox = document.getElementById("testing-approve-exec-checkbox");
  const factoryRunTestsBtn = document.getElementById("factory-run-tests-btn");
  const factoryTestingResultsPanel = document.getElementById("factory-testing-results-panel");
  const testingRunStatusBadge = document.getElementById("testing-run-status-badge");
  const testingRunMeta = document.getElementById("testing-run-meta");
  const testingRunCommandLabel = document.getElementById("testing-run-command-label");
  const testingRunFlagsNote = document.getElementById("testing-run-flags-note");
  const testingRunOutputPre = document.getElementById("testing-run-output-pre");
  const testingRunOutputCode = document.getElementById("testing-run-output-code");
  const testingRunHistoryBlock = document.getElementById("testing-run-history-block");
  const testingRunHistoryList = document.getElementById("testing-run-history-list");
  const factoryDebuggingCard = document.getElementById("factory-debugging-card");
  const factoryDebuggingStatusBadge = document.getElementById("factory-debugging-status-badge");
  const factoryDebuggingMeta = document.getElementById("factory-debugging-meta");
  const factoryInvestigateFailureBtn = document.getElementById("factory-investigate-failure-btn");
  const factoryDebuggingStaleBanner = document.getElementById("factory-debugging-stale-banner");
  const factoryDebuggingStaleText = document.getElementById("factory-debugging-stale-text");
  const factoryDebuggingRetestBanner = document.getElementById("factory-debugging-retest-banner");
  const factoryDebuggingRetestBtn = document.getElementById("factory-debugging-retest-btn");
  const factoryDebuggingLocked = document.getElementById("factory-debugging-locked");
  const factoryDebuggingLockedText = document.getElementById("factory-debugging-locked-text");
  const factoryDebuggingUnlocked = document.getElementById("factory-debugging-unlocked");
  const debuggingRunStatusBadge = document.getElementById("debugging-run-status-badge");
  const debuggingRunEvidenceMeta = document.getElementById("debugging-run-evidence-meta");
  const debuggingRunCommandLabel = document.getElementById("debugging-run-command-label");
  const debuggingTestOutputCode = document.getElementById("debugging-test-output-code");
  const debuggingFocusCasesBlock = document.getElementById("debugging-focus-cases-block");
  const debuggingFocusCasesList = document.getElementById("debugging-focus-cases-list");
  const factoryDebuggingDiagnosisPanel = document.getElementById("factory-debugging-diagnosis-panel");
  const debuggingDiagnosisHeading = document.getElementById("debugging-diagnosis-heading");
  const debuggingDiagnosisBadge = document.getElementById("debugging-diagnosis-badge");
  const debuggingDiagnosisMeta = document.getElementById("debugging-diagnosis-meta");
  const debuggingProblemSummary = document.getElementById("debugging-problem-summary");
  const debuggingEvidenceList = document.getElementById("debugging-evidence-list");
  const debuggingHypothesesList = document.getElementById("debugging-hypotheses-list");
  const debuggingAffectedFiles = document.getElementById("debugging-affected-files");
  const debuggingTraceLinks = document.getElementById("debugging-trace-links");
  const debuggingContextBlock = document.getElementById("debugging-context-block");
  const debuggingContextFiles = document.getElementById("debugging-context-files");
  const debuggingRecommendedRepair = document.getElementById("debugging-recommended-repair");
  const debuggingVerificationSteps = document.getElementById("debugging-verification-steps");
  const debuggingConfidenceBlock = document.getElementById("debugging-confidence-block");
  const debuggingConfidenceNotes = document.getElementById("debugging-confidence-notes");
  const factoryDebuggingApplyReport = document.getElementById("factory-debugging-apply-report");
  const debuggingReportTitle = document.getElementById("debugging-report-title");
  const debuggingReportBadge = document.getElementById("debugging-report-badge");
  const debuggingReportMessage = document.getElementById("debugging-report-message");
  const debuggingReportLists = document.getElementById("debugging-report-lists");
  const factoryDebuggingProposalPanel = document.getElementById("factory-debugging-proposal-panel");
  const debuggingProposalHeading = document.getElementById("debugging-proposal-heading");
  const debuggingProposalStatusBadge = document.getElementById("debugging-proposal-status-badge");
  const debuggingProposalMeta = document.getElementById("debugging-proposal-meta");
  const factoryCancelRepairBtn = document.getElementById("factory-cancel-repair-btn");
  const factoryApplyRepairBtn = document.getElementById("factory-apply-repair-btn");
  const debuggingProposalApproach = document.getElementById("debugging-proposal-approach");
  const debuggingProposalFilesList = document.getElementById("debugging-proposal-files-list");
  const debuggingProposalNotesBlock = document.getElementById("debugging-proposal-notes-block");
  const debuggingProposalNotes = document.getElementById("debugging-proposal-notes");

  const factoryDocumentationCard = document.getElementById("factory-documentation-card");
  const factoryDocStatusBadge = document.getElementById("factory-doc-status-badge");
  const factoryDocMeta = document.getElementById("factory-doc-meta");
  const docTargetPathInput = document.getElementById("doc-target-path-input");
  const factoryGenerateDocBtn = document.getElementById("factory-generate-doc-btn");
  const factoryDocStaleBanner = document.getElementById("factory-doc-stale-banner");
  const factoryDocStaleText = document.getElementById("factory-doc-stale-text");
  const factoryDocLocked = document.getElementById("factory-doc-locked");
  const factoryDocLockedText = document.getElementById("factory-doc-locked-text");
  const factoryDocUnlocked = document.getElementById("factory-doc-unlocked");
  const factoryDocApplyReport = document.getElementById("factory-doc-apply-report");
  const docReportTitle = document.getElementById("doc-report-title");
  const docReportBadge = document.getElementById("doc-report-badge");
  const docReportMessage = document.getElementById("doc-report-message");
  const docReportLists = document.getElementById("doc-report-lists");
  const docOpenInWorkspaceBtn = document.getElementById("doc-open-in-workspace-btn");
  const factoryDocEmpty = document.getElementById("factory-doc-empty");
  const factoryDocProposalPanel = document.getElementById("factory-doc-proposal-panel");
  const docProposalHeading = document.getElementById("doc-proposal-heading");
  const docProposalStatusBadge = document.getElementById("doc-proposal-status-badge");
  const docProposalMeta = document.getElementById("doc-proposal-meta");
  const factoryEditDocBtn = document.getElementById("factory-edit-doc-btn");
  const factoryCancelDocBtn = document.getElementById("factory-cancel-doc-btn");
  const factoryApplyDocBtn = document.getElementById("factory-apply-doc-btn");
  const docProposalTargetPath = document.getElementById("doc-proposal-target-path");
  const docProposalOpBadge = document.getElementById("doc-proposal-op-badge");
  const docContextBlock = document.getElementById("doc-context-block");
  const docContextFiles = document.getElementById("doc-context-files");
  const docVerifiedSetupBlock = document.getElementById("doc-verified-setup-block");
  const docVerifiedSetupFiles = document.getElementById("doc-verified-setup-files");
  const docUnconfirmedNotesBlock = document.getElementById("doc-unconfirmed-notes-block");
  const docUnconfirmedNotes = document.getElementById("doc-unconfirmed-notes");
  const docTraceBlock = document.getElementById("doc-trace-block");
  const docTraceLinks = document.getElementById("doc-trace-links");
  const docProposalViewBody = document.getElementById("doc-proposal-view-body");
  const docProposalSummary = document.getElementById("doc-proposal-summary");
  const docProposalContentPreview = document.getElementById("doc-proposal-content-preview");
  const factoryDocEditForm = document.getElementById("factory-doc-edit-form");
  const docEditTargetPath = document.getElementById("doc-edit-target-path");
  const docEditTitle = document.getElementById("doc-edit-title");
  const docEditSummary = document.getElementById("doc-edit-summary");
  const docEditMarkdown = document.getElementById("doc-edit-markdown");
  const factoryCancelDocEditBtn = document.getElementById("factory-cancel-doc-edit-btn");
  const factorySaveDocEditBtn = document.getElementById("factory-save-doc-edit-btn");

  // Chat View Elements
  const chatMain = document.getElementById("chat-main");
  const emptyState = document.getElementById("empty-state");
  const messagesList = document.getElementById("messages-list");
  const chatForm = document.getElementById("chat-form");
  const messageInput = document.getElementById("message-input");
  const sendButton = document.getElementById("send-button");
  const errorBanner = document.getElementById("error-banner");
  const errorBannerText = document.getElementById("error-banner-text");
  const dismissErrorBtn = document.getElementById("dismiss-error-btn");

  // Workspace Elements
  const workspaceCloseBtn = document.getElementById("workspace-close-btn");
  const workspaceRefreshBtn = document.getElementById("workspace-refresh-btn");
  const workspaceCountBadge = document.getElementById("workspace-count-badge");
  const workspaceLoading = document.getElementById("workspace-loading");
  const workspaceError = document.getElementById("workspace-error");
  const workspaceErrorText = document.getElementById("workspace-error-text");
  const workspaceRetryBtn = document.getElementById("workspace-retry-btn");
  const workspaceListView = document.getElementById("workspace-list-view");
  const workspaceFileList = document.getElementById("workspace-file-list");
  const workspaceEmpty = document.getElementById("workspace-empty");
  const workspaceViewer = document.getElementById("workspace-viewer");
  const viewerBackBtn = document.getElementById("viewer-back-btn");
  const viewerCloseBtn = document.getElementById("viewer-close-btn");
  const viewerFilePath = document.getElementById("viewer-file-path");
  const viewerFileSize = document.getElementById("viewer-file-size");
  const viewerLoading = document.getElementById("viewer-loading");
  const viewerError = document.getElementById("viewer-error");
  const viewerErrorText = document.getElementById("viewer-error-text");
  const viewerCode = document.getElementById("viewer-code");

  // Modal Elements
  const appModal = document.getElementById("app-modal");
  const modalTitle = document.getElementById("modal-title");
  const modalBody = document.getElementById("modal-body");
  const modalFooter = document.getElementById("modal-footer");
  const modalCloseBtn = document.getElementById("modal-close-btn");
  const modalCancelBtn = document.getElementById("modal-cancel-btn");
  const modalConfirmBtn = document.getElementById("modal-confirm-btn");

  // Menu Dropdown Triggers
  const menuTriggers = [
    { trigger: document.getElementById("menu-file-trigger"), dropdown: document.getElementById("menu-file-dropdown") },
    { trigger: document.getElementById("menu-edit-trigger"), dropdown: document.getElementById("menu-edit-dropdown") },
    { trigger: document.getElementById("menu-view-trigger"), dropdown: document.getElementById("menu-view-dropdown") },
    { trigger: document.getElementById("menu-help-trigger"), dropdown: document.getElementById("menu-help-dropdown") },
  ];

  // Menu Action Buttons
  const actionFileNewChat = document.getElementById("action-file-new-chat");
  const actionFileOpenWorkspace = document.getElementById("action-file-open-workspace");
  const actionEditCopyResponse = document.getElementById("action-edit-copy-response");
  const actionEditClearChat = document.getElementById("action-edit-clear-chat");
  const actionViewToggleSidebar = document.getElementById("action-view-toggle-sidebar");
  const actionViewShowWorkspace = document.getElementById("action-view-show-workspace");
  const actionViewDarkTheme = document.getElementById("action-view-dark-theme");
  const actionViewLightTheme = document.getElementById("action-view-light-theme");
  const actionHelpHowTo = document.getElementById("action-help-how-to");
  const actionHelpAbout = document.getElementById("action-help-about");

  // -------------------------------------------------------------------------
  // Application State
  // -------------------------------------------------------------------------
  let activeChatId = null;
  let savedChats = [];
  let currentTheme = "dark";
  let currentSelectedFile = null;
  let isSendingMessage = false;
  let factoryProjects = [];
  let activeFactoryProjectId = null;
  let activeFactoryProject = null;
  let selectedCodingTaskId = null;
  let selectedTestingTaskId = null;
  let selectedDebuggingFocusCases = new Set();
  let docTargetPathSyncedProjectId = null;
  let testingPresetsState = null;
  let testingPresetsProjectId = null;
  let testingPresetsWorkingDir = ".";
  let workspaceFilesCache = [];
  let isFactoryBusy = false;

  const STORAGE_KEYS = {
    THEME: "pycraft_theme",
    CHATS: "pycraft_saved_chats",
    ACTIVE_CHAT: "pycraft_active_chat_id",
    ACTIVE_FACTORY_PROJECT: "pycraft_active_factory_project_id",
  };

  // -------------------------------------------------------------------------
  // Theme Management
  // -------------------------------------------------------------------------

  function initTheme() {
    try {
      const storedTheme = localStorage.getItem(STORAGE_KEYS.THEME);
      if (storedTheme === "light" || storedTheme === "dark") {
        currentTheme = storedTheme;
      } else {
        currentTheme = "dark";
      }
    } catch {
      currentTheme = "dark";
    }
    applyTheme(currentTheme);
  }

  function createUiIcon(name, size = 16) {
    const svgNs = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNs, "svg");
    svg.setAttribute("class", "ui-icon");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "1.8");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("width", String(size));
    svg.setAttribute("height", String(size));
    svg.setAttribute("aria-hidden", "true");

    const addShape = (tag, attrs) => {
      const el = document.createElementNS(svgNs, tag);
      Object.entries(attrs).forEach(([k, v]) => el.setAttribute(k, v));
      svg.appendChild(el);
    };

    if (name === "sun") {
      addShape("circle", { cx: "12", cy: "12", r: "4" });
      [
        ["12", "2", "12", "4"],
        ["12", "20", "12", "22"],
        ["4.93", "4.93", "6.34", "6.34"],
        ["17.66", "17.66", "19.07", "19.07"],
        ["2", "12", "4", "12"],
        ["20", "12", "22", "12"],
        ["6.34", "17.66", "4.93", "19.07"],
        ["19.07", "4.93", "17.66", "6.34"],
      ].forEach(([x1, y1, x2, y2]) => addShape("line", { x1, y1, x2, y2 }));
    } else if (name === "moon") {
      addShape("path", { d: "M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" });
    } else if (name === "pencil") {
      addShape("path", { d: "M12 20h9" });
      addShape("path", { d: "M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z" });
    } else if (name === "trash") {
      addShape("polyline", { points: "3 6 5 6 21 6" });
      addShape("path", {
        d: "M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2",
      });
    } else if (name === "file") {
      addShape("path", { d: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" });
      addShape("polyline", { points: "14 2 14 8 20 8" });
    }
    return svg;
  }

  function applyTheme(theme) {
    currentTheme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    if (themeIcon) {
      themeIcon.replaceChildren(createUiIcon(theme === "dark" ? "sun" : "moon", 18));
    }
    if (themeToggleBtn) {
      const nextLabel = theme === "dark" ? "Switch to Light Theme" : "Switch to Dark Theme";
      themeToggleBtn.title = nextLabel;
      themeToggleBtn.setAttribute("aria-label", nextLabel);
    }
    try {
      localStorage.setItem(STORAGE_KEYS.THEME, theme);
    } catch (e) {
      console.warn("Could not save theme to localStorage:", e);
    }
  }

  function toggleTheme() {
    const nextTheme = currentTheme === "dark" ? "light" : "dark";
    applyTheme(nextTheme);
  }

  if (themeToggleBtn) {
    themeToggleBtn.addEventListener("click", toggleTheme);
  }

  // -------------------------------------------------------------------------
  // Saved Chats Management (localStorage)
  // -------------------------------------------------------------------------

  function loadSavedChatsFromStorage() {
    try {
      const raw = localStorage.getItem(STORAGE_KEYS.CHATS);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (Array.isArray(parsed)) {
          savedChats = parsed.filter(
            (c) => c && typeof c.id === "string" && Array.isArray(c.messages)
          );
        }
      }
    } catch (err) {
      console.error("Failed to parse saved chats from storage:", err);
      savedChats = [];
    }

    // Try restoring active chat ID or create a fresh one if empty
    try {
      const storedActiveId = localStorage.getItem(STORAGE_KEYS.ACTIVE_CHAT);
      if (storedActiveId && savedChats.some((c) => c.id === storedActiveId)) {
        activeChatId = storedActiveId;
      }
    } catch { }

    if (!activeChatId || !savedChats.some((c) => c.id === activeChatId)) {
      if (savedChats.length > 0) {
        activeChatId = savedChats[0].id;
      } else {
        createNewChat();
        return; // createNewChat handles render
      }
    }

    renderSavedChatsList();
    renderActiveChatMessages();
  }

  function saveChatsToStorage() {
    try {
      localStorage.setItem(STORAGE_KEYS.CHATS, JSON.stringify(savedChats));
      if (activeChatId) {
        localStorage.setItem(STORAGE_KEYS.ACTIVE_CHAT, activeChatId);
      }
    } catch (err) {
      console.warn("Failed to persist chats to localStorage:", err);
    }
  }

  function getActiveChat() {
    return savedChats.find((c) => c.id === activeChatId) || null;
  }

  function createNewChat() {
    const newId = "chat_" + Date.now() + "_" + Math.random().toString(36).substring(2, 7);
    const newChat = {
      id: newId,
      title: "New Chat",
      createdAt: Date.now(),
      messages: [],
    };
    savedChats.unshift(newChat);
    activeChatId = newId;
    saveChatsToStorage();

    // Show Chat view in case workspace was open
    showChatView();

    renderSavedChatsList();
    renderActiveChatMessages();

    // On mobile, close sidebar after starting a chat
    if (window.innerWidth <= 768) {
      closeSidebar();
    }

    messageInput.focus();
  }

  function switchChat(chatId) {
    if (chatId === activeChatId) {
      showChatView();
      if (window.innerWidth <= 768) closeSidebar();
      return;
    }

    activeChatId = chatId;
    saveChatsToStorage();

    showChatView();
    renderSavedChatsList();
    renderActiveChatMessages();

    if (window.innerWidth <= 768) {
      closeSidebar();
    }
  }

  function renameChatPrompt(chatId) {
    const chat = savedChats.find((c) => c.id === chatId);
    if (!chat) return;

    showModal({
      title: "Rename Chat",
      bodyHtml: `
        <div style="display: flex; flex-direction: column; gap: 8px;">
          <label for="rename-input" style="font-size: 0.85rem; color: var(--text-muted);">Enter new title for this conversation:</label>
          <input type="text" id="rename-input" value="${escapeHtml(chat.title)}" style="padding: 8px; border-radius: 6px; border: 1px solid var(--border-subtle); background: var(--bg-surface-elevated); color: var(--text-main); font-size: 0.9rem;" maxlength="50" />
        </div>
      `,
      confirmText: "Rename",
      confirmVariant: "primary",
      onConfirm: () => {
        const input = document.getElementById("rename-input");
        if (input) {
          const newTitle = input.value.trim();
          if (newTitle) {
            chat.title = newTitle;
            saveChatsToStorage();
            renderSavedChatsList();
            updateActiveChatTitleBadge();
          }
        }
      },
    });

    // Auto focus the input after modal renders
    setTimeout(() => {
      const input = document.getElementById("rename-input");
      if (input) {
        input.focus();
        input.select();
      }
    }, 50);
  }

  function deleteChatPrompt(chatId) {
    const chat = savedChats.find((c) => c.id === chatId);
    if (!chat) return;

    showModal({
      title: "Delete Conversation?",
      bodyHtml: `<p>Are you sure you want to delete <strong>${escapeHtml(chat.title)}</strong>? This action cannot be undone.</p>`,
      confirmText: "Delete",
      confirmVariant: "danger",
      onConfirm: () => {
        savedChats = savedChats.filter((c) => c.id !== chatId);
        if (activeChatId === chatId) {
          if (savedChats.length > 0) {
            activeChatId = savedChats[0].id;
          } else {
            createNewChat();
            return;
          }
        }
        saveChatsToStorage();
        renderSavedChatsList();
        renderActiveChatMessages();
      },
    });
  }

  function clearCurrentChatPrompt() {
    const activeChat = getActiveChat();
    if (!activeChat || activeChat.messages.length === 0) return;

    showModal({
      title: "Clear Current Chat?",
      bodyHtml: `<p>Clear all messages in <strong>${escapeHtml(activeChat.title)}</strong>? Conversation history for this chat will be reset.</p>`,
      confirmText: "Clear Messages",
      confirmVariant: "danger",
      onConfirm: () => {
        activeChat.messages = [];
        saveChatsToStorage();
        renderActiveChatMessages();
      },
    });
  }

  function updateActiveChatTitleBadge() {
    const activeChat = getActiveChat();
    const title = activeChat ? activeChat.title : "PyCraft";
    if (activeChatTitleBadge) {
      activeChatTitleBadge.textContent = title;
    }
  }

  function renderSavedChatsList() {
    if (!savedChatsList) return;
    savedChatsList.innerHTML = "";

    if (savedChats.length === 0) {
      if (chatsEmptyState) chatsEmptyState.hidden = false;
      return;
    }

    if (chatsEmptyState) chatsEmptyState.hidden = true;

    savedChats.forEach((chat) => {
      const li = document.createElement("li");
      li.className = `chat-list-item${chat.id === activeChatId ? " active" : ""}`;
      li.setAttribute("role", "button");
      li.setAttribute("tabindex", "0");
      li.setAttribute("title", chat.title);

      const titleSpan = document.createElement("span");
      titleSpan.className = "chat-item-title";
      titleSpan.textContent = chat.title;

      const actionsDiv = document.createElement("div");
      actionsDiv.className = "chat-item-actions";

      // Rename button
      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "chat-item-btn";
      renameBtn.title = "Rename chat";
      renameBtn.setAttribute("aria-label", "Rename chat");
      renameBtn.appendChild(createUiIcon("pencil", 13));
      renameBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        renameChatPrompt(chat.id);
      });

      // Delete button
      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "chat-item-btn";
      deleteBtn.title = "Delete chat";
      deleteBtn.setAttribute("aria-label", "Delete chat");
      deleteBtn.appendChild(createUiIcon("trash", 13));
      deleteBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        deleteChatPrompt(chat.id);
      });

      actionsDiv.appendChild(renameBtn);
      actionsDiv.appendChild(deleteBtn);

      li.appendChild(titleSpan);
      li.appendChild(actionsDiv);

      li.addEventListener("click", () => switchChat(chat.id));
      li.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          switchChat(chat.id);
        }
      });

      savedChatsList.appendChild(li);
    });

    updateActiveChatTitleBadge();
  }

  function renderActiveChatMessages() {
    const activeChat = getActiveChat();
    messagesList.innerHTML = "";

    if (!activeChat || activeChat.messages.length === 0) {
      emptyState.hidden = false;
      return;
    }

    emptyState.hidden = true;

    activeChat.messages.forEach((msg) => {
      appendMessageToDOM(msg.role, msg.content, msg.isError || false);
    });

    scrollToBottom();
  }

  function appendMessageToDOM(role, text, isError = false) {
    const messageRow = document.createElement("div");
    messageRow.className = `message-row ${role}${isError ? " error" : ""}`;

    const bubble = document.createElement("div");
    bubble.className = "message-bubble";
    const safeText = typeof text === "string" ? text : String(text ?? "");

    if (
      role === "assistant" &&
      !isError &&
      window.PyCraftMarkdown &&
      typeof window.PyCraftMarkdown.renderSafeMarkdownElement === "function"
    ) {
      bubble.classList.add("formatted-markdown");
      bubble.appendChild(window.PyCraftMarkdown.renderSafeMarkdownElement(safeText, document));
    } else {
      bubble.textContent = safeText; // Safe plain text rendering
    }

    // Check if the assistant message is prompting to delete a file
    if (role === "assistant" && !isError) {
      const deleteMatch = safeText.match(/delete\s+[`"']?([a-zA-Z0-9_\-\.\/]+)[`"']?\s*\?\s*this cannot be undone/i);
      if (deleteMatch && deleteMatch[1]) {
        const targetFile = deleteMatch[1];
        const actionGroup = document.createElement("div");
        actionGroup.className = "chat-action-group";

        const deleteBtn = document.createElement("button");
        deleteBtn.type = "button";
        deleteBtn.className = "chat-action-btn danger";
        deleteBtn.textContent = `Delete ${targetFile}`;
        deleteBtn.addEventListener("click", () => {
          confirmDeleteFile(targetFile);
        });

        const cancelBtn = document.createElement("button");
        cancelBtn.type = "button";
        cancelBtn.className = "chat-action-btn";
        cancelBtn.textContent = "Cancel";
        cancelBtn.addEventListener("click", () => {
          if (!isSendingMessage) {
            messageInput.value = `No, cancel deletion of ${targetFile}.`;
            chatForm.dispatchEvent(new Event("submit", { cancelable: true }));
          }
        });

        actionGroup.appendChild(deleteBtn);
        actionGroup.appendChild(cancelBtn);
        bubble.appendChild(actionGroup);
      }
    }

    messageRow.appendChild(bubble);
    messagesList.appendChild(messageRow);
  }

  function scrollToBottom() {
    requestAnimationFrame(() => {
      chatMain.scrollTop = chatMain.scrollHeight;
    });
  }

  // -------------------------------------------------------------------------
  // Sidebar Controls (Closed by Default)
  // -------------------------------------------------------------------------

  function openSidebar() {
    appSidebar.hidden = false;
    sidebarBackdrop.hidden = false;
    sidebarToggleBtn.setAttribute("aria-expanded", "true");
  }

  function closeSidebar() {
    appSidebar.hidden = true;
    sidebarBackdrop.hidden = true;
    sidebarToggleBtn.setAttribute("aria-expanded", "false");
  }

  function toggleSidebar() {
    if (appSidebar.hidden) {
      openSidebar();
    } else {
      closeSidebar();
    }
  }

  if (sidebarToggleBtn) sidebarToggleBtn.addEventListener("click", toggleSidebar);
  if (sidebarCloseBtn) sidebarCloseBtn.addEventListener("click", closeSidebar);
  if (sidebarBackdrop) sidebarBackdrop.addEventListener("click", closeSidebar);

  if (headerNewChatBtn) headerNewChatBtn.addEventListener("click", createNewChat);
  if (sidebarNewChatBtn) sidebarNewChatBtn.addEventListener("click", createNewChat);

  // -------------------------------------------------------------------------
  // Main View Switching: Chat vs. Workspace vs. Factory
  // -------------------------------------------------------------------------

  function updateHeaderFactoryState(isFactoryActive) {
    if (headerFactoryBtn) {
      headerFactoryBtn.classList.toggle("active", isFactoryActive);
      headerFactoryBtn.setAttribute("aria-pressed", isFactoryActive ? "true" : "false");
    }
  }

  function showChatView() {
    if (chatView) chatView.hidden = false;
    if (workspaceView) workspaceView.hidden = true;
    if (factoryView) factoryView.hidden = true;
    updateHeaderFactoryState(false);
  }

  function showWorkspaceView() {
    if (chatView) chatView.hidden = true;
    if (workspaceView) workspaceView.hidden = false;
    if (factoryView) factoryView.hidden = true;
    updateHeaderFactoryState(false);
    // Load or refresh workspace files
    loadWorkspaceFiles();
    // Close sidebar on small screens
    if (window.innerWidth <= 768) {
      closeSidebar();
    }
  }

  function showFactoryView() {
    if (chatView) chatView.hidden = true;
    if (workspaceView) workspaceView.hidden = true;
    if (factoryView) factoryView.hidden = false;
    updateHeaderFactoryState(true);
    loadFactoryProjects();
    if (window.innerWidth <= 768) {
      closeSidebar();
    }
  }

  if (sidebarWorkspaceBtn) {
    sidebarWorkspaceBtn.addEventListener("click", showWorkspaceView);
  }

  if (workspaceCloseBtn) {
    workspaceCloseBtn.addEventListener("click", showChatView);
  }

  if (headerFactoryBtn) {
    headerFactoryBtn.addEventListener("click", () => {
      if (factoryView && !factoryView.hidden) {
        showChatView();
      } else {
        showFactoryView();
      }
    });
  }

  if (sidebarFactoryBtn) {
    sidebarFactoryBtn.addEventListener("click", showFactoryView);
  }

  if (factoryCloseBtn) {
    factoryCloseBtn.addEventListener("click", showChatView);
  }

  // -------------------------------------------------------------------------
  // Menubar Actions (File, Edit, View, Help)
  // -------------------------------------------------------------------------

  let activeMenuIndex = -1;

  function closeAllDropdowns() {
    menuTriggers.forEach(({ trigger, dropdown }) => {
      if (dropdown) dropdown.hidden = true;
      if (trigger) {
        trigger.setAttribute("aria-expanded", "false");
        trigger.classList.remove("is-open");
      }
    });
    activeMenuIndex = -1;
  }

  function openMenu(index, focusFirst = false) {
    if (index < 0 || index >= menuTriggers.length) return;

    // Ensure all other menus are closed first
    closeAllDropdowns();

    const { trigger, dropdown } = menuTriggers[index];
    if (trigger && dropdown) {
      dropdown.hidden = false;
      trigger.setAttribute("aria-expanded", "true");
      trigger.classList.add("is-open");
      activeMenuIndex = index;

      if (focusFirst) {
        const firstBtn = dropdown.querySelector(".dropdown-action-btn:not([disabled])");
        if (firstBtn) firstBtn.focus();
      }
    }
  }

  function toggleMenu(index) {
    if (activeMenuIndex === index) {
      closeAllDropdowns();
    } else {
      openMenu(index);
    }
  }

  menuTriggers.forEach(({ trigger, dropdown }, index) => {
    if (!trigger || !dropdown) return;

    // Click trigger: opens or toggles menu
    trigger.addEventListener("click", (e) => {
      e.stopPropagation();
      toggleMenu(index);
    });

    // Hover trigger: if a menu is already open, hovering switches to this menu seamlessly
    trigger.addEventListener("mouseenter", () => {
      if (activeMenuIndex !== -1 && activeMenuIndex !== index) {
        openMenu(index);
      }
    });

    // Keyboard navigation on trigger button
    trigger.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        openMenu(index, true);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        const nextIndex = (index + 1) % menuTriggers.length;
        if (activeMenuIndex !== -1) {
          openMenu(nextIndex);
        }
        menuTriggers[nextIndex].trigger.focus();
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prevIndex = (index - 1 + menuTriggers.length) % menuTriggers.length;
        if (activeMenuIndex !== -1) {
          openMenu(prevIndex);
        }
        menuTriggers[prevIndex].trigger.focus();
      } else if (e.key === "Escape") {
        e.preventDefault();
        closeAllDropdowns();
      }
    });

    // Keyboard navigation inside dropdown menu items
    dropdown.addEventListener("keydown", (e) => {
      const items = Array.from(dropdown.querySelectorAll(".dropdown-action-btn:not([disabled])"));
      const currentIdx = items.indexOf(document.activeElement);

      if (e.key === "ArrowDown") {
        e.preventDefault();
        const next = (currentIdx + 1) % items.length;
        items[next]?.focus();
      } else if (e.key === "ArrowUp") {
        e.preventDefault();
        const prev = (currentIdx - 1 + items.length) % items.length;
        items[prev]?.focus();
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        const nextIndex = (index + 1) % menuTriggers.length;
        openMenu(nextIndex, true);
      } else if (e.key === "ArrowLeft") {
        e.preventDefault();
        const prevIndex = (index - 1 + menuTriggers.length) % menuTriggers.length;
        openMenu(prevIndex, true);
      } else if (e.key === "Escape") {
        e.preventDefault();
        closeAllDropdowns();
        trigger.focus();
      } else if (e.key === "Tab") {
        closeAllDropdowns();
      }
    });
  });

  // Clicking outside any dropdown menu closes it
  document.addEventListener("click", (e) => {
    if (!e.target.closest(".app-menu-nav")) {
      closeAllDropdowns();
    }
  });

  // Global Escape key handling
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if (activeMenuIndex !== -1) {
        const trigger = menuTriggers[activeMenuIndex]?.trigger;
        closeAllDropdowns();
        if (trigger) trigger.focus();
      } else {
        closeModal();
      }
    }
  });

  // Action: File -> New Chat
  if (actionFileNewChat) {
    actionFileNewChat.addEventListener("click", () => {
      closeAllDropdowns();
      createNewChat();
    });
  }

  // Action: File -> Open Workspace
  if (actionFileOpenWorkspace) {
    actionFileOpenWorkspace.addEventListener("click", () => {
      closeAllDropdowns();
      showWorkspaceView();
    });
  }

  // Action: Edit -> Copy Last Response
  if (actionEditCopyResponse) {
    actionEditCopyResponse.addEventListener("click", () => {
      closeAllDropdowns();
      const activeChat = getActiveChat();
      if (!activeChat) return;

      const assistantMsgs = activeChat.messages.filter((m) => m.role === "assistant");
      if (assistantMsgs.length > 0) {
        const lastResp = assistantMsgs[assistantMsgs.length - 1].content;
        navigator.clipboard.writeText(lastResp).then(() => {
          showNotification("Last response copied to clipboard!");
        }).catch(() => {
          showNotification("Could not access clipboard.");
        });
      } else {
        showNotification("No assistant response to copy.");
      }
    });
  }

  // Action: Edit -> Clear Current Chat
  if (actionEditClearChat) {
    actionEditClearChat.addEventListener("click", () => {
      closeAllDropdowns();
      clearCurrentChatPrompt();
    });
  }

  // Action: View -> Toggle Sidebar
  if (actionViewToggleSidebar) {
    actionViewToggleSidebar.addEventListener("click", () => {
      closeAllDropdowns();
      toggleSidebar();
    });
  }

  // Action: View -> Show Workspace
  if (actionViewShowWorkspace) {
    actionViewShowWorkspace.addEventListener("click", () => {
      closeAllDropdowns();
      showWorkspaceView();
    });
  }

  // Action: View -> Dark Theme
  if (actionViewDarkTheme) {
    actionViewDarkTheme.addEventListener("click", () => {
      closeAllDropdowns();
      applyTheme("dark");
    });
  }

  // Action: View -> Light Theme
  if (actionViewLightTheme) {
    actionViewLightTheme.addEventListener("click", () => {
      closeAllDropdowns();
      applyTheme("light");
    });
  }

  // Action: Help -> How to Use
  if (actionHelpHowTo) {
    actionHelpHowTo.addEventListener("click", () => {
      closeAllDropdowns();
      showModal({
        title: "How to use PyCraft",
        bodyHtml: `
          <div style="display: flex; flex-direction: column; gap: 10px;">
            <p><strong>PyCraft</strong> is your personal AI coding assistant equipped with safe workspace file tools.</p>
            <ul style="padding-left: 20px; display: flex; flex-direction: column; gap: 6px;">
              <li><strong>Chat:</strong> Ask questions, write code, or get explanations across all programming languages.</li>
              <li><strong>Workspace Tools:</strong> Ask PyCraft to inspect or create files (e.g. <em>"List my workspace files"</em> or <em>"Create palindrome.py"</em>).</li>
              <li><strong>Safety:</strong> Existing files are protected from accidental overwrite; PyCraft will ask for your confirmation before replacing any file.</li>
              <li><strong>Saved Chats:</strong> Conversations are automatically saved locally and can be reopened, renamed, or deleted from the sidebar menu button in the top-left corner.</li>
            </ul>
          </div>
        `,
        confirmText: "Got it",
        singleButton: true,
      });
    });
  }

  // Action: Help -> About
  if (actionHelpAbout) {
    actionHelpAbout.addEventListener("click", () => {
      closeAllDropdowns();
      showModal({
        title: "About PyCraft",
        bodyHtml: `
          <div style="display: flex; flex-direction: column; gap: 8px;">
            <p><strong>PyCraft: Your Personal AI Coding Agent</strong></p>
            <p style="color: var(--text-muted); font-size: 0.85rem;">Autonomous tool-calling, sandboxed workspace operations, and local conversation history.</p>
            <p style="font-size: 0.82rem; margin-top: 6px;">Version 0.5.0 &bull; Running on FastAPI &amp; Google Gemini</p>
          </div>
        `,
        confirmText: "Close",
        singleButton: true,
      });
    });
  }

  // -------------------------------------------------------------------------
  // Modal Dialog System
  // -------------------------------------------------------------------------

  let activeModalConfirmCallback = null;

  function showModal({
    title,
    bodyHtml,
    confirmText = "Confirm",
    cancelText = "Cancel",
    confirmVariant = "primary",
    singleButton = false,
    onConfirm = null,
  }) {
    if (!appModal) return;

    modalTitle.textContent = title;
    modalBody.innerHTML = bodyHtml;
    activeModalConfirmCallback = onConfirm;

    modalConfirmBtn.textContent = confirmText;
    modalConfirmBtn.className = `modal-btn ${confirmVariant === "danger" ? "danger-action" : "primary-btn"}`;

    if (singleButton) {
      modalCancelBtn.hidden = true;
    } else {
      modalCancelBtn.hidden = false;
      modalCancelBtn.textContent = cancelText;
    }

    appModal.hidden = false;
  }

  function closeModal() {
    if (appModal) appModal.hidden = true;
    activeModalConfirmCallback = null;
  }

  if (modalCloseBtn) modalCloseBtn.addEventListener("click", closeModal);
  if (modalCancelBtn) modalCancelBtn.addEventListener("click", closeModal);
  if (modalConfirmBtn) {
    modalConfirmBtn.addEventListener("click", () => {
      const cb = activeModalConfirmCallback;
      closeModal();
      if (cb) cb();
    });
  }

  // -------------------------------------------------------------------------
  // Workspace File Listing & Preview (Bug Fix & State Isolation)
  // -------------------------------------------------------------------------

  async function loadWorkspaceFiles() {
    // Isolated state management: clear previous errors and show list loading
    workspaceLoading.hidden = false;
    workspaceError.hidden = true;
    workspaceEmpty.hidden = true;

    try {
      const response = await fetch("/workspace/files", {
        headers: { "Accept": "application/json" },
      });

      if (!response.ok) {
        let errDetail = `Failed to list files (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) errDetail = errData.detail;
        } catch { }
        throw new Error(errDetail);
      }

      const data = await response.json();
      const files = Array.isArray(data.files) ? data.files : [];
      workspaceFilesCache = files;
      const count = typeof data.count === "number" ? data.count : files.length;

      // Update file count badges in header and sidebar
      if (workspaceCountBadge) {
        workspaceCountBadge.textContent = `${count} ${count === 1 ? "file" : "files"}`;
      }
      if (sidebarWorkspaceBadge) {
        sidebarWorkspaceBadge.textContent = String(count);
        sidebarWorkspaceBadge.hidden = count === 0;
      }

      workspaceFileList.innerHTML = "";

      if (files.length === 0) {
        workspaceEmpty.hidden = false;
      } else {
        files.forEach((filePath) => {
          const li = document.createElement("li");
          li.className = `workspace-file-item${filePath === currentSelectedFile ? " selected" : ""}`;
          li.setAttribute("role", "button");
          li.setAttribute("tabindex", "0");
          li.setAttribute("title", `View ${filePath}`);

          const iconSpan = document.createElement("span");
          iconSpan.className = "file-item-icon";
          iconSpan.setAttribute("aria-hidden", "true");
          iconSpan.appendChild(createUiIcon("file", 15));

          const nameSpan = document.createElement("span");
          nameSpan.className = "file-item-name";
          nameSpan.textContent = filePath; // Safe relative path rendering

          const actionSpan = document.createElement("span");
          actionSpan.className = "file-item-action";
          actionSpan.textContent = "Click to view →";

          const deleteBtn = document.createElement("button");
          deleteBtn.type = "button";
          deleteBtn.className = "file-item-delete-btn";
          deleteBtn.setAttribute("aria-label", `Delete ${filePath}`);
          deleteBtn.setAttribute("title", `Delete ${filePath}`);
          deleteBtn.appendChild(createUiIcon("trash", 14));
          deleteBtn.addEventListener("click", (e) => {
            e.stopPropagation();
            confirmDeleteFile(filePath);
          });

          li.appendChild(iconSpan);
          li.appendChild(nameSpan);
          li.appendChild(actionSpan);
          li.appendChild(deleteBtn);

          li.addEventListener("click", () => viewWorkspaceFile(filePath));
          li.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              viewWorkspaceFile(filePath);
            }
          });

          workspaceFileList.appendChild(li);
        });
      }
    } catch (err) {
      console.error("Workspace file list error:", err);
      workspaceErrorText.textContent = err.message || "Failed to load workspace files.";
      workspaceError.hidden = false;
    } finally {
      workspaceLoading.hidden = true;
    }
  }

  async function viewWorkspaceFile(filePath) {
    currentSelectedFile = filePath;

    // Highlight selected item in list
    document.querySelectorAll(".workspace-file-item").forEach((item) => {
      const name = item.querySelector(".file-item-name");
      if (name && name.textContent === filePath) {
        item.classList.add("selected");
      } else {
        item.classList.remove("selected");
      }
    });

    // Switch view to previewer and cleanly hide list state
    workspaceListView.hidden = true;
    workspaceViewer.hidden = false;

    // CRITICAL BUG FIX: Ensure list-level loading and error boxes are hidden while in previewer!
    workspaceLoading.hidden = true;
    workspaceError.hidden = true;

    // Reset viewer-specific states
    viewerFilePath.textContent = filePath;
    viewerFileSize.textContent = "";
    viewerCode.textContent = "";
    viewerError.hidden = true;
    viewerLoading.hidden = false;

    try {
      const response = await fetch(`/workspace/file?path=${encodeURIComponent(filePath)}`, {
        headers: { "Accept": "application/json" },
      });

      if (!response.ok) {
        let errDetail = `Could not read file (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) errDetail = errData.detail;
        } catch { }
        throw new Error(errDetail);
      }

      const data = await response.json();
      viewerFilePath.textContent = data.path; // Clean workspace-relative path
      viewerFileSize.textContent = formatBytes(data.size);
      viewerCode.textContent = data.content; // Safe textContent rendering
    } catch (err) {
      console.error("Error reading workspace file:", err);
      viewerErrorText.textContent = err.message || "Error reading file content.";
      viewerError.hidden = false;
    } finally {
      viewerLoading.hidden = true;
    }
  }

  function backToFileListView() {
    workspaceViewer.hidden = true;
    workspaceListView.hidden = false;

    // Clear viewer states
    viewerLoading.hidden = true;
    viewerError.hidden = true;
    viewerCode.textContent = "";
    viewerFilePath.textContent = "";
    viewerFileSize.textContent = "";
  }

  if (viewerBackBtn) viewerBackBtn.addEventListener("click", backToFileListView);
  if (viewerCloseBtn) viewerCloseBtn.addEventListener("click", showChatView);
  if (workspaceRefreshBtn) workspaceRefreshBtn.addEventListener("click", loadWorkspaceFiles);
  if (workspaceRetryBtn) workspaceRetryBtn.addEventListener("click", loadWorkspaceFiles);

  const viewerDeleteBtn = document.getElementById("viewer-delete-btn");
  if (viewerDeleteBtn) {
    viewerDeleteBtn.addEventListener("click", () => {
      if (currentSelectedFile) {
        confirmDeleteFile(currentSelectedFile);
      }
    });
  }

  function confirmDeleteFile(filePath) {
    if (!filePath) return;
    showModal({
      title: "Delete file?",
      bodyHtml: `<p>Delete <code>${escapeHtml(filePath)}</code>? This cannot be undone.</p>`,
      confirmText: "Delete file",
      cancelText: "Cancel",
      confirmVariant: "danger",
      showCancel: true,
      onConfirm: async () => {
        await executeDeleteWorkspaceFile(filePath);
      },
    });
  }

  async function executeDeleteWorkspaceFile(filePath) {
    try {
      const response = await fetch("/workspace/delete", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "application/json",
        },
        body: JSON.stringify({ path: filePath }),
      });

      if (!response.ok) {
        let errDetail = `Failed to delete file (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) errDetail = errData.detail;
        } catch { }
        throw new Error(errDetail);
      }

      const data = await response.json();
      const deletedPath = data.path || filePath;

      // Close preview if the deleted file was open
      if (currentSelectedFile === deletedPath || currentSelectedFile === filePath) {
        backToFileListView();
      }

      // Refresh workspace list
      await loadWorkspaceFiles();
      showNotification(`Deleted '${deletedPath}'.`);
    } catch (err) {
      console.error("Delete workspace file error:", err);
      showNotification(err.message || "Failed to delete file.");
    }
  }

  // -------------------------------------------------------------------------
  // Chat Messaging & Agent Tool Calling
  // -------------------------------------------------------------------------

  function showLoadingIndicator(activityText = "") {
    removeLoadingIndicator();

    const indicator = document.createElement("div");
    indicator.id = "active-loading-indicator";
    indicator.className = "loading-indicator";

    const dotsGroup = document.createElement("div");
    dotsGroup.className = "loading-dots-group";
    const dot1 = document.createElement("span");
    dot1.className = "typing-dot";
    const dot2 = document.createElement("span");
    dot2.className = "typing-dot";
    const dot3 = document.createElement("span");
    dot3.className = "typing-dot";
    dotsGroup.appendChild(dot1);
    dotsGroup.appendChild(dot2);
    dotsGroup.appendChild(dot3);
    indicator.appendChild(dotsGroup);

    const textSpan = document.createElement("span");
    textSpan.id = "active-activity-text";
    textSpan.className = "loading-activity-text";
    textSpan.textContent = activityText ? ` ${activityText}` : "";
    indicator.appendChild(textSpan);

    messagesList.appendChild(indicator);
    scrollToBottom();
  }

  function updateLoadingActivity(text) {
    const textSpan = document.getElementById("active-activity-text");
    if (textSpan) {
      textSpan.textContent = text ? ` ${text}` : "";
      scrollToBottom();
    }
  }

  function removeLoadingIndicator() {
    const indicator = document.getElementById("active-loading-indicator");
    if (indicator) indicator.remove();
  }

  function setComposerEnabled(enabled) {
    sendButton.disabled = !enabled;
    messageInput.disabled = !enabled;
    isSendingMessage = !enabled;
    if (enabled) {
      messageInput.focus();
    }
  }

  function adjustTextareaHeight() {
    messageInput.style.height = "auto";
    const newHeight = Math.min(messageInput.scrollHeight, 160);
    messageInput.style.height = `${newHeight}px`;
  }

  messageInput.addEventListener("input", adjustTextareaHeight);

  messageInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      chatForm.dispatchEvent(new Event("submit", { cancelable: true }));
    }
  });

  // Suggestion buttons click handler
  document.querySelectorAll(".suggestion-card").forEach((card) => {
    card.addEventListener("click", () => {
      const prompt = card.getAttribute("data-prompt");
      if (prompt) {
        messageInput.value = prompt;
        adjustTextareaHeight();
        chatForm.dispatchEvent(new Event("submit", { cancelable: true }));
      }
    });
  });

  // Submit Handler
  chatForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (isSendingMessage) return;

    const rawMessage = messageInput.value;
    const trimmedMessage = rawMessage.trim();

    if (!trimmedMessage) {
      showNotification("Please enter a message before sending.");
      messageInput.focus();
      return;
    }

    hideErrorBanner();

    const activeChat = getActiveChat();
    if (!activeChat) {
      createNewChat();
    }

    // Auto-generate title from first user message
    if (activeChat.messages.length === 0 && activeChat.title === "New Chat") {
      activeChat.title = trimmedMessage.slice(0, 32) + (trimmedMessage.length > 32 ? "..." : "");
      renderSavedChatsList();
    }

    // Append user message
    activeChat.messages.push({ role: "user", content: trimmedMessage });
    appendMessageToDOM("user", trimmedMessage);
    emptyState.hidden = true;
    saveChatsToStorage();

    messageInput.value = "";
    messageInput.style.height = "auto";

    setComposerEnabled(false);
    showLoadingIndicator();

    // Prepare multi-turn history strictly for current chat
    const historyPayload = activeChat.messages.slice(0, -1).map((m) => ({
      role: m.role === "user" ? "user" : "model",
      content: m.content,
    }));

    try {
      const response = await fetch("/chat", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "text/event-stream, application/json",
        },
        body: JSON.stringify({
          message: trimmedMessage,
          history: historyPayload,
        }),
      });

      const contentType = response.headers.get("content-type") || "";

      if (contentType.includes("text/event-stream") && response.body) {
        // SSE streaming mode
        const reader = response.body.getReader();
        const decoder = new TextDecoder("utf-8");
        let buffer = "";
        let finalReply = "";
        let filesModified = false;

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });

          const lines = buffer.split("\n\n");
          buffer = lines.pop();

          for (const block of lines) {
            const dataMatch = block.match(/data:\s*(.+)/s);
            if (!dataMatch) continue;
            try {
              const eventData = JSON.parse(dataMatch[1].trim());
              if (eventData.type === "activity") {
                updateLoadingActivity(eventData.activity);
              } else if (eventData.type === "done") {
                finalReply = eventData.reply;
                if (eventData.files_modified || eventData.files_deleted) filesModified = true;
                if (eventData.files_deleted && Array.isArray(eventData.deleted_files)) {
                  if (eventData.deleted_files.includes(currentSelectedFile)) {
                    backToFileListView();
                  }
                }
              } else if (eventData.type === "error") {
                removeLoadingIndicator();
                showNotification(eventData.detail);
                activeChat.messages.push({ role: "assistant", content: eventData.detail, isError: true });
                appendMessageToDOM("assistant", eventData.detail, true);
                saveChatsToStorage();
                return;
              }
            } catch (err) {
              console.warn("Failed to parse SSE payload:", err);
            }
          }
        }

        removeLoadingIndicator();

        if (finalReply) {
          activeChat.messages.push({ role: "assistant", content: finalReply });
          appendMessageToDOM("assistant", finalReply);
          saveChatsToStorage();

          // Refresh workspace list only if files were modified
          if (filesModified) {
            loadWorkspaceFiles();
          }
        } else {
          appendMessageToDOM("assistant", "The model completed the request without a response.");
        }
      } else {
        // Standard JSON fallback mode
        removeLoadingIndicator();

        if (!response.ok) {
          let errorMessage = `Server error (${response.status})`;
          try {
            const errorData = await response.json();
            if (errorData && errorData.detail) errorMessage = errorData.detail;
          } catch { }

          showNotification(errorMessage);
          activeChat.messages.push({ role: "assistant", content: errorMessage, isError: true });
          appendMessageToDOM("assistant", errorMessage, true);
          saveChatsToStorage();
          return;
        }

        const data = await response.json();
        if (data && typeof data.reply === "string") {
          activeChat.messages.push({ role: "assistant", content: data.reply });
          appendMessageToDOM("assistant", data.reply);
          saveChatsToStorage();

          if (data.files_deleted && Array.isArray(data.deleted_files)) {
            if (data.deleted_files.includes(currentSelectedFile)) {
              backToFileListView();
            }
          }

          if (data.files_modified || data.files_deleted) {
            loadWorkspaceFiles();
          }
        } else {
          throw new Error("Received an unexpected response format from the server.");
        }
      }
    } catch (error) {
      console.error("PyCraft chat request error:", error);
      removeLoadingIndicator();

      const networkMsg = "Unable to reach the PyCraft server. Please ensure the backend is running at http://127.0.0.1:8000.";
      showNotification(networkMsg);
      activeChat.messages.push({ role: "assistant", content: networkMsg, isError: true });
      appendMessageToDOM("assistant", networkMsg, true);
      saveChatsToStorage();
    } finally {
      setComposerEnabled(true);
      scrollToBottom();
    }
  });

  // -------------------------------------------------------------------------
  // Software Factory (Phase 1: Projects & Requirements Analyst)
  // -------------------------------------------------------------------------

  function showFactoryLoading(text = "Working...") {
    if (factoryLoadingText) factoryLoadingText.textContent = text;
    if (factoryLoading) factoryLoading.hidden = false;
  }

  function hideFactoryLoading() {
    if (factoryLoading) factoryLoading.hidden = true;
  }

  function showFactorySuccess(msg) {
    hideFactoryError();
    if (!msg) {
      hideFactorySuccess();
      return;
    }
    if (factorySuccessText) factorySuccessText.textContent = msg;
    if (factorySuccess) factorySuccess.hidden = false;
  }

  function hideFactorySuccess() {
    if (factorySuccess) factorySuccess.hidden = true;
    if (factorySuccessText) factorySuccessText.textContent = "";
  }

  function showFactoryError(msg) {
    hideFactorySuccess();
    if (!msg) {
      hideFactoryError();
      return;
    }
    if (factoryErrorText) factoryErrorText.textContent = msg;
    if (factoryError) {
      factoryError.hidden = false;
      if (typeof factoryError.scrollIntoView === "function") {
        factoryError.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
    }
  }

  function hideFactoryError() {
    if (factoryError) factoryError.hidden = true;
    if (factoryErrorText) factoryErrorText.textContent = "";
  }

  function setFactoryControlsBusy(busy) {
    isFactoryBusy = busy;
    const buttons = [
      factoryNewProjectBtn,
      factoryStartProjectBtn,
      factoryRefreshBtn,
      factoryCreateSubmitBtn,
      factoryGenerateBtn,
      factoryEditReqBtn,
      factorySaveReqBtn,
      factorySaveIdeaBtn,
      factoryEditDesignBtn,
      factorySaveDesignBtn,
      designAddComponentBtn,
      designAddTaskBtn,
    ];
    buttons.forEach((btn) => {
      if (btn) btn.disabled = busy;
    });
    if (factoryApproveBtn) {
      factoryApproveBtn.disabled =
        busy ||
        !activeFactoryProject ||
        !activeFactoryProject.requirements ||
        Boolean(activeFactoryProject.requirements_approved);
    }
    if (factoryGenerateDesignBtn) {
      factoryGenerateDesignBtn.disabled =
        busy || !activeFactoryProject || !activeFactoryProject.requirements_approved;
    }
    if (factoryApproveDesignBtn) {
      factoryApproveDesignBtn.disabled =
        busy ||
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design ||
        Boolean(activeFactoryProject.design_stale) ||
        Boolean(activeFactoryProject.design_approved);
    }
    if (factoryAdvanceDesignBtn) {
      factoryAdvanceDesignBtn.disabled =
        busy || !activeFactoryProject || !activeFactoryProject.requirements_approved;
    }
    const codingUnlocked = Boolean(
      activeFactoryProject &&
      activeFactoryProject.requirements_approved &&
      activeFactoryProject.design_approved &&
      !activeFactoryProject.design_stale &&
      activeFactoryProject.design &&
      Array.isArray(activeFactoryProject.design.implementation_tasks) &&
      activeFactoryProject.design.implementation_tasks.length > 0
    );
    if (factoryAdvanceCodingBtn) {
      factoryAdvanceCodingBtn.disabled = busy || !codingUnlocked;
    }
    if (factoryProposeCodingBtn) {
      factoryProposeCodingBtn.disabled = busy || !codingUnlocked || !selectedCodingTaskId;
    }
    if (factoryCancelProposalBtn) {
      factoryCancelProposalBtn.disabled =
        busy || !activeFactoryProject || !activeFactoryProject.pending_coding_proposal;
    }
    if (factoryApplyProposalBtn) {
      const pending = activeFactoryProject ? activeFactoryProject.pending_coding_proposal : null;
      factoryApplyProposalBtn.disabled =
        busy ||
        !codingUnlocked ||
        !pending ||
        Boolean(pending.stale) ||
        pending.status === "stale" ||
        pending.status === "applied" ||
        pending.status === "cancelled";
    }
    const testingUnlocked = codingUnlocked;
    const testingState = activeFactoryProject ? activeFactoryProject.testing_state : null;
    const currentPlan = testingState ? testingState.current_plan : null;
    const planIsStale = Boolean(currentPlan && currentPlan.stale);
    const pendingTestFiles = testingState ? testingState.pending_test_file_proposal : null;
    const testFilesIsStale = Boolean(
      pendingTestFiles && (pendingTestFiles.stale || pendingTestFiles.status === "stale")
    );

    if (factoryAdvanceTestingBtn) {
      factoryAdvanceTestingBtn.disabled = busy || !testingUnlocked;
    }
    if (factoryGenerateTestPlanBtn) {
      factoryGenerateTestPlanBtn.disabled = busy || !testingUnlocked || !selectedTestingTaskId;
    }
    if (factoryApproveTestPlanBtn) {
      factoryApproveTestPlanBtn.disabled =
        busy ||
        !testingUnlocked ||
        !currentPlan ||
        planIsStale ||
        Boolean(currentPlan.approved);
    }
    if (factoryCancelTestFilesBtn) {
      factoryCancelTestFilesBtn.disabled =
        busy ||
        !pendingTestFiles ||
        pendingTestFiles.status === "applied" ||
        pendingTestFiles.status === "cancelled";
    }
    if (factoryApplyTestFilesBtn) {
      factoryApplyTestFilesBtn.disabled =
        busy ||
        !testingUnlocked ||
        !pendingTestFiles ||
        testFilesIsStale ||
        pendingTestFiles.status === "applied" ||
        pendingTestFiles.status === "cancelled";
    }
    if (testingRefreshPresetsBtn) {
      testingRefreshPresetsBtn.disabled = busy || !activeFactoryProject;
    }
    if (testingApplyWorkdirBtn) {
      testingApplyWorkdirBtn.disabled = busy || !testingUnlocked;
    }

    const debugEligibility = typeof getDebuggingEligibility === "function"
      ? getDebuggingEligibility(activeFactoryProject)
      : { eligible: false, reason: "" };
    const ds = activeFactoryProject ? activeFactoryProject.debugging_state : null;
    const pendingRepair = ds ? ds.pending_repair_proposal : null;
    const repairStale = Boolean(
      (ds && ds.stale) || (pendingRepair && (pendingRepair.stale || pendingRepair.status === "stale"))
    );
    if (factoryAdvanceDebuggingBtn) {
      const canOpenDebug = Boolean(debugEligibility.eligible || (ds && ds.status && ds.status !== "unavailable"));
      factoryAdvanceDebuggingBtn.disabled = busy || !canOpenDebug;
    }
    if (factoryInvestigateFailureBtn) {
      factoryInvestigateFailureBtn.disabled = busy || !debugEligibility.eligible;
    }
    if (factoryCancelRepairBtn) {
      factoryCancelRepairBtn.disabled =
        busy || !pendingRepair || pendingRepair.status === "applied" || pendingRepair.status === "cancelled";
    }
    if (factoryApplyRepairBtn) {
      factoryApplyRepairBtn.disabled =
        busy ||
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design_approved ||
        Boolean(activeFactoryProject.design_stale) ||
        !pendingRepair ||
        repairStale ||
        pendingRepair.status !== "pending_review";
    }
    if (factoryDebuggingRetestBtn) {
      factoryDebuggingRetestBtn.disabled = busy || !testingUnlocked;
    }

    const docUnlocked = Boolean(
      activeFactoryProject &&
      activeFactoryProject.requirements_approved &&
      activeFactoryProject.design_approved &&
      !activeFactoryProject.design_stale &&
      activeFactoryProject.design
    );
    const docState = activeFactoryProject ? activeFactoryProject.documentation_state : null;
    const pendingDoc = docState ? docState.pending_proposal : null;
    const docIsStale = Boolean(
      (docState && docState.stale) || (pendingDoc && (pendingDoc.stale || pendingDoc.status === "stale"))
    );
    if (factoryAdvanceRequirementsBtn) {
      factoryAdvanceRequirementsBtn.disabled = busy || !activeFactoryProject;
    }
    if (factoryAdvanceDocumentationBtn) {
      factoryAdvanceDocumentationBtn.disabled = busy || !docUnlocked;
    }
    if (factoryGenerateDocBtn) {
      factoryGenerateDocBtn.disabled = busy || !docUnlocked;
    }
    if (docTargetPathInput) {
      docTargetPathInput.disabled = busy || !docUnlocked;
    }
    if (factoryEditDocBtn) {
      factoryEditDocBtn.disabled =
        busy || !docUnlocked || !pendingDoc || docIsStale || pendingDoc.status === "applied" || pendingDoc.status === "cancelled";
    }
    if (factoryCancelDocBtn) {
      factoryCancelDocBtn.disabled =
        busy || !pendingDoc || pendingDoc.status === "applied" || pendingDoc.status === "cancelled";
    }
    if (factoryApplyDocBtn) {
      factoryApplyDocBtn.disabled =
        busy || !docUnlocked || !pendingDoc || docIsStale || pendingDoc.status !== "pending_review";
    }
    if (factorySaveDocEditBtn) {
      factorySaveDocEditBtn.disabled = busy || !docUnlocked;
    }

    if (typeof updateRunTestsButtonState === "function") {
      updateRunTestsButtonState();
    }
  }

  if (factorySuccessDismiss) factorySuccessDismiss.addEventListener("click", hideFactorySuccess);
  if (factoryErrorDismiss) factoryErrorDismiss.addEventListener("click", hideFactoryError);

  function formatFactoryStatusLabel(statusVal) {
    if (statusVal === "approved") return "Approved";
    if (statusVal === "stale") return "Stale — Review Required";
    if (statusVal === "draft") return "Draft — Pending Approval";
    return "Not Generated";
  }

  function formatShortStatusLabel(statusVal) {
    if (statusVal === "approved") return "Approved";
    if (statusVal === "stale") return "Stale";
    if (statusVal === "draft") return "Draft";
    if (statusVal === "proposal_ready") return "Proposal";
    if (statusVal === "applied") return "Applied";
    if (statusVal === "partial_failure") return "Partial";
    if (statusVal === "failed") return "Failed";
    if (statusVal === "plan_needed") return "Plan Needed";
    if (statusVal === "plan_ready") return "Plan Ready";
    if (statusVal === "test_files_awaiting_approval") return "Test Files";
    if (statusVal === "ready_to_run") return "Ready to Run";
    if (statusVal === "running") return "Running";
    if (statusVal === "passed") return "Passed";
    if (statusVal === "timed_out") return "Timed Out";
    if (statusVal === "not_run") return "Not Run";
    if (statusVal === "ready_to_investigate") return "Investigate";
    if (statusVal === "diagnosis_ready") return "Diagnosed";
    if (statusVal === "repair_awaiting_approval") return "Repair Review";
    if (statusVal === "repair_cancelled") return "Cancelled";
    if (statusVal === "repair_applied") return "Re-test Needed";
    if (statusVal === "unavailable") return "Unavailable";
    if (statusVal === "awaiting_approval") return "Doc Review";
    if (statusVal === "not_started") return "Not Started";
    return "New";
  }

  function formatDocumentationStatusLabel(statusVal) {
    if (statusVal === "blocked") return "Blocked — Approve Upstream Stages";
    if (statusVal === "awaiting_approval") return "Draft — Approval Required";
    if (statusVal === "stale") return "Stale — Regenerate Needed";
    if (statusVal === "cancelled") return "Cancelled — Not Saved";
    if (statusVal === "applied") return "Saved to Workspace ✓";
    if (statusVal === "partial_failure" || statusVal === "failed") return "Save Failed";
    return "Not Started";
  }

  function setStagePill(el, classKey, text) {
    if (!el) return;
    el.className = `stage-status-pill status-${classKey} stage-step-pill`;
    el.textContent = text;
  }

  function formatDebuggingStatusLabel(statusVal) {
    if (statusVal === "ready_to_investigate") return "Ready to Investigate";
    if (statusVal === "diagnosis_ready") return "Diagnosis Ready";
    if (statusVal === "repair_awaiting_approval") return "Repair Proposal Awaiting Review";
    if (statusVal === "repair_cancelled") return "Repair Cancelled";
    if (statusVal === "repair_applied") return "Repair Applied — Needs New Test Run";
    if (statusVal === "partial_failure") return "Repair Partially Failed";
    if (statusVal === "failed") return "Repair Apply Failed";
    if (statusVal === "stale") return "Stale — Re-run Tests First";
    return "Unavailable";
  }

  function formatTestingStatusLabel(statusVal) {
    if (statusVal === "plan_needed") return "Plan Needed";
    if (statusVal === "plan_ready") return "Test Plan Ready — Approval Needed";
    if (statusVal === "test_files_awaiting_approval") return "Test Files Awaiting Approval";
    if (statusVal === "ready_to_run") return "Ready to Run Approved Tests";
    if (statusVal === "running") return "Running Tests...";
    if (statusVal === "passed") return "Tests Passed ✓";
    if (statusVal === "failed") return "Tests Failed";
    if (statusVal === "timed_out") return "Test Run Timed Out";
    if (statusVal === "not_run") return "Not Run (0 Tests)";
    if (statusVal === "stale") return "Stale — Re-check Needed";
    return "Not Started";
  }

  function formatCodingTaskStatusLabel(statusVal) {
    if (statusVal === "proposal_ready") return "Proposal Ready for Review";
    if (statusVal === "applied") return "Changes Applied ✓";
    if (statusVal === "partial_failure") return "Partially Applied — Incomplete";
    if (statusVal === "failed") return "Failed";
    if (statusVal === "stale") return "Stale — Update Needed";
    if (statusVal === "cancelled") return "Cancelled";
    return "Planned";
  }

  function formatIsoTimestamp(isoStr) {
    if (!isoStr) return "";
    try {
      const d = new Date(isoStr);
      if (Number.isNaN(d.getTime())) return isoStr;
      return d.toLocaleString();
    } catch {
      return isoStr;
    }
  }

  function renderFactoryProjectsList() {
    if (!factoryProjectList) return;
    factoryProjectList.innerHTML = "";

    const count = factoryProjects.length;
    if (factoryCountBadge) factoryCountBadge.textContent = String(count);
    if (sidebarFactoryBadge) {
      sidebarFactoryBadge.textContent = String(count);
      sidebarFactoryBadge.hidden = count === 0;
    }

    if (count === 0) {
      if (factoryEmptyList) factoryEmptyList.hidden = false;
      return;
    }

    if (factoryEmptyList) factoryEmptyList.hidden = true;

    factoryProjects.forEach((proj) => {
      const li = document.createElement("li");
      li.className = `factory-project-item${proj.id === activeFactoryProjectId ? " selected" : ""}`;
      li.setAttribute("role", "button");
      li.setAttribute("tabindex", "0");

      const topDiv = document.createElement("div");
      topDiv.className = "factory-project-item-top";

      const nameSpan = document.createElement("span");
      nameSpan.className = "factory-project-item-name";
      nameSpan.textContent = proj.name;

      const statusSpan = document.createElement("span");
      const hasDocState = proj.documentation_status && proj.documentation_status !== "not_started";
      const hasDebuggingState = proj.debugging_status && proj.debugging_status !== "unavailable";
      const hasTestingState = proj.testing_status && proj.testing_status !== "plan_needed";
      const hasCodingState = proj.coding_status && proj.coding_status !== "not_started";
      const hasDesignState = proj.design_status && proj.design_status !== "not_generated";
      const badgeStatus = hasDocState
        ? proj.documentation_status
        : hasDebuggingState
          ? proj.debugging_status
          : hasTestingState
            ? proj.testing_status
            : hasCodingState
              ? proj.coding_status
              : hasDesignState
                ? proj.design_status
                : proj.requirements_status || "not_generated";
      statusSpan.className = `stage-status-pill status-${badgeStatus.replace(/_/g, "-")}`;
      if (hasDocState) {
        statusSpan.textContent = `Docs: ${formatShortStatusLabel(proj.documentation_status)}`;
      } else if (hasDebuggingState) {
        statusSpan.textContent = `Debug: ${formatShortStatusLabel(proj.debugging_status)}`;
      } else if (hasTestingState) {
        statusSpan.textContent = `Testing: ${formatShortStatusLabel(proj.testing_status)}`;
      } else if (hasCodingState) {
        statusSpan.textContent = `Coding: ${formatShortStatusLabel(proj.coding_status)}`;
      } else if (hasDesignState) {
        statusSpan.textContent = `Design: ${formatShortStatusLabel(proj.design_status)}`;
      } else {
        statusSpan.textContent = formatShortStatusLabel(proj.requirements_status);
      }

      topDiv.appendChild(nameSpan);
      topDiv.appendChild(statusSpan);

      const metaDiv = document.createElement("div");
      metaDiv.className = "factory-project-item-meta";

      const stageSpan = document.createElement("span");
      stageSpan.textContent = `Stage: ${proj.current_stage || "requirements"}`;

      const dateSpan = document.createElement("span");
      dateSpan.textContent = formatIsoTimestamp(proj.updated_at);

      metaDiv.appendChild(stageSpan);
      metaDiv.appendChild(dateSpan);

      li.appendChild(topDiv);
      li.appendChild(metaDiv);

      li.addEventListener("click", () => openFactoryProject(proj.id));
      li.addEventListener("keydown", (e) => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          openFactoryProject(proj.id);
        }
      });

      factoryProjectList.appendChild(li);
    });
  }

  function populateUlList(ulEl, items, emptyLabel) {
    if (!ulEl) return;
    ulEl.innerHTML = "";
    if (!Array.isArray(items) || items.length === 0) {
      const li = document.createElement("li");
      li.className = "req-list-empty";
      li.textContent = emptyLabel;
      ulEl.appendChild(li);
      return;
    }
    items.forEach((item) => {
      const li = document.createElement("li");
      li.textContent = item;
      ulEl.appendChild(li);
    });
  }

  function renderActiveFactoryProject() {
    if (!activeFactoryProject) {
      if (factoryProjectDetail) factoryProjectDetail.hidden = true;
      if (factoryEmptySelection) factoryEmptySelection.hidden = false;
      return;
    }

    if (factoryEmptySelection) factoryEmptySelection.hidden = true;
    if (factoryCreatePanel) factoryCreatePanel.hidden = true;
    if (factoryProjectDetail) factoryProjectDetail.hidden = false;

    const p = activeFactoryProject;
    if (factoryDetailName) factoryDetailName.textContent = p.name;

    if (factoryDetailMeta) {
      let metaText = `Created ${formatIsoTimestamp(p.created_at)} • Updated ${formatIsoTimestamp(p.updated_at)}`;
      if (p.requirements_approved && p.approved_at) {
        metaText += ` • Req Approved ${formatIsoTimestamp(p.approved_at)}`;
      }
      if (p.design_approved && p.design_approved_at) {
        metaText += ` • Design Approved ${formatIsoTimestamp(p.design_approved_at)}`;
      }
      factoryDetailMeta.textContent = metaText;
    }

    if (factoryReqStatusBadge) {
      const statusKey = (p.requirements_status || "not_generated").replace(/_/g, "-");
      factoryReqStatusBadge.className = `stage-status-pill status-${statusKey}`;
      factoryReqStatusBadge.textContent = formatFactoryStatusLabel(p.requirements_status);
    }

    if (factoryCurrentStageCard) {
      factoryCurrentStageCard.className = p.requirements_approved
        ? "stage-step-card stage-complete"
        : p.requirements
          ? "stage-step-card stage-awaiting-review"
          : "stage-step-card stage-active";
    }
    setStagePill(
      factoryStagePillRequirements,
      p.requirements_approved ? "approved" : p.requirements ? "draft" : "not-generated",
      p.requirements_approved ? "Complete" : p.requirements ? "Awaiting Review" : "Not Started"
    );
    if (factoryAdvanceRequirementsBtn) {
      factoryAdvanceRequirementsBtn.disabled = isFactoryBusy;
      factoryAdvanceRequirementsBtn.textContent = p.requirements_approved
        ? "View Approved Requirements"
        : p.requirements
          ? "Review Requirements Draft"
          : "Generate Requirements";
    }

    if (factoryCurrentStageDesc) {
      factoryCurrentStageDesc.textContent = p.requirements_approved
        ? `Role: ${p.analyst_role || "Requirements Analyst"} • Requirements Approved`
        : p.requirements
          ? `Role: ${p.analyst_role || "Requirements Analyst"} • Draft Needs Approval`
          : `Role: ${p.analyst_role || "Requirements Analyst"} • Ready to Generate`;
    }

    if (factoryNextStageCard) {
      if (!p.requirements_approved) {
        factoryNextStageCard.className = "stage-step-card stage-locked";
      } else if (p.design_stale) {
        factoryNextStageCard.className = "stage-step-card stage-stale";
      } else if (p.design_approved) {
        factoryNextStageCard.className = "stage-step-card stage-complete";
      } else if (p.design) {
        factoryNextStageCard.className = "stage-step-card stage-awaiting-review";
      } else {
        factoryNextStageCard.className = "stage-step-card stage-active";
      }
    }
    setStagePill(
      factoryStagePillDesign,
      !p.requirements_approved
        ? "not-generated"
        : p.design_stale
          ? "stale"
          : p.design_approved
            ? "approved"
            : p.design
              ? "draft"
              : "not-generated",
      !p.requirements_approved
        ? "Blocked"
        : p.design_stale
          ? "Stale"
          : p.design_approved
            ? "Complete"
            : p.design
              ? "Awaiting Review"
              : "Not Started"
    );

    if (factoryNextStageNote) {
      if (!p.requirements_approved) {
        factoryNextStageNote.textContent = "Locked until requirements are explicitly approved.";
      } else if (p.design_stale) {
        factoryNextStageNote.textContent = `Role: ${p.design_role || "Design Agent"} • Design Stale (Update Needed)`;
      } else if (p.design_approved) {
        factoryNextStageNote.textContent = `Role: ${p.design_role || "Design Agent"} • Design Approved`;
      } else if (p.design) {
        factoryNextStageNote.textContent = `Role: ${p.design_role || "Design Agent"} • Draft Ready for Review`;
      } else {
        factoryNextStageNote.textContent = `Role: ${p.design_role || "Design Agent"} • Ready to Generate Design`;
      }
    }

    if (factoryAdvanceDesignBtn) {
      factoryAdvanceDesignBtn.disabled = isFactoryBusy || !p.requirements_approved;
      if (!p.requirements_approved) {
        factoryAdvanceDesignBtn.className = "stage-locked-btn";
        factoryAdvanceDesignBtn.textContent = "Design Stage Locked";
      } else if (p.design_approved && !p.design_stale) {
        factoryAdvanceDesignBtn.className = "stage-action-btn";
        factoryAdvanceDesignBtn.textContent = "View Approved Design";
      } else {
        factoryAdvanceDesignBtn.className = "stage-action-btn";
        factoryAdvanceDesignBtn.textContent = p.design ? "Review Design Draft" : "Open Design Stage";
      }
    }

    const codingUnlocked = Boolean(
      p.requirements_approved && p.design_approved && !p.design_stale && p.design
    );

    const totalCodingTasks =
      p.design && Array.isArray(p.design.implementation_tasks) ? p.design.implementation_tasks.length : 0;
    const appliedCodingTasks = Object.values(p.coding_task_states || {}).filter(
      (st) => st && st.status === "applied"
    ).length;

    if (factoryCodingStageCard) {
      if (!codingUnlocked) {
        factoryCodingStageCard.className = "stage-step-card stage-locked";
      } else if (p.coding_status === "stale") {
        factoryCodingStageCard.className = "stage-step-card stage-stale";
      } else if (p.pending_coding_proposal && p.pending_coding_proposal.status === "pending_review") {
        factoryCodingStageCard.className = "stage-step-card stage-awaiting-review";
      } else if (p.coding_status === "applied") {
        factoryCodingStageCard.className = "stage-step-card stage-complete";
      } else {
        factoryCodingStageCard.className = "stage-step-card stage-active";
      }
    }
    setStagePill(
      factoryStagePillCoding,
      !codingUnlocked
        ? "not-generated"
        : p.coding_status === "stale"
          ? "stale"
          : p.pending_coding_proposal && p.pending_coding_proposal.status === "pending_review"
            ? "draft"
            : (p.coding_status || "not-started").replace(/_/g, "-"),
      !codingUnlocked
        ? "Blocked"
        : p.coding_status === "stale"
          ? "Stale"
          : p.pending_coding_proposal && p.pending_coding_proposal.status === "pending_review"
            ? "Awaiting Review"
            : p.coding_status === "applied"
              ? "Complete"
              : p.coding_status === "partial_failure" || p.coding_status === "failed"
                ? "Failed"
                : "Not Started"
    );

    if (factoryCodingStageNote) {
      if (!codingUnlocked) {
        factoryCodingStageNote.textContent = "Approve both requirements and design first.";
      } else if (p.coding_status === "stale") {
        factoryCodingStageNote.textContent = `Role: ${p.coding_role || "Coding Agent"} • Coding Stale (Regenerate Proposal)`;
      } else if (p.pending_coding_proposal) {
        factoryCodingStageNote.textContent = `Role: ${p.coding_role || "Coding Agent"} • Proposal Ready (${p.pending_coding_proposal.task_id})`;
      } else if (p.coding_status === "partial_failure" || p.coding_status === "failed") {
        factoryCodingStageNote.textContent = `Role: ${p.coding_role || "Coding Agent"} • Task Incomplete (Check Errors)`;
      } else if (p.coding_status === "applied") {
        factoryCodingStageNote.textContent = `Role: ${p.coding_role || "Coding Agent"} • ${appliedCodingTasks}/${totalCodingTasks} task(s) applied`;
      } else {
        factoryCodingStageNote.textContent = `Role: ${p.coding_role || "Coding Agent"} • Ready (Select Task)`;
      }
    }

    if (factoryAdvanceCodingBtn) {
      factoryAdvanceCodingBtn.disabled = isFactoryBusy || !codingUnlocked;
      if (!codingUnlocked) {
        factoryAdvanceCodingBtn.className = "stage-locked-btn";
        factoryAdvanceCodingBtn.textContent = "Coding Stage Locked";
      } else if (p.pending_coding_proposal) {
        factoryAdvanceCodingBtn.className = "stage-action-btn";
        factoryAdvanceCodingBtn.textContent = "Review Pending Proposal";
      } else {
        factoryAdvanceCodingBtn.className = "stage-action-btn";
        factoryAdvanceCodingBtn.textContent = "Open Coding Stage";
      }
    }

    const testingState = p.testing_state || {};
    const testingStatus = testingState.status || "plan_needed";
    const testingAwaitingReview = Boolean(
      (testingState.current_plan && !testingState.current_plan.approved && !testingState.current_plan.stale) ||
      (testingState.pending_test_file_proposal && testingState.pending_test_file_proposal.status === "pending_review")
    );
    if (factoryTestingStageCard) {
      if (!codingUnlocked) {
        factoryTestingStageCard.className = "stage-step-card stage-locked";
      } else if (testingStatus === "stale") {
        factoryTestingStageCard.className = "stage-step-card stage-stale";
      } else if (testingStatus === "passed") {
        factoryTestingStageCard.className = "stage-step-card stage-complete";
      } else if (testingAwaitingReview) {
        factoryTestingStageCard.className = "stage-step-card stage-awaiting-review";
      } else {
        factoryTestingStageCard.className = "stage-step-card stage-active";
      }
    }
    setStagePill(
      factoryStagePillTesting,
      !codingUnlocked
        ? "not-generated"
        : testingStatus === "stale"
          ? "stale"
          : testingStatus === "passed"
            ? "approved"
            : testingAwaitingReview
              ? "draft"
              : testingStatus.replace(/_/g, "-"),
      !codingUnlocked
        ? "Blocked"
        : testingStatus === "stale"
          ? "Stale"
          : testingStatus === "passed"
            ? "Complete ✓"
            : testingAwaitingReview
              ? "Awaiting Review"
              : testingStatus === "ready_to_run"
                ? "Ready to Run"
                : testingStatus === "failed"
                  ? "Failed"
                  : testingStatus === "timed_out"
                    ? "Timed Out"
                    : testingStatus === "not_run"
                      ? "Not Run"
                      : "Not Started"
    );

    if (factoryTestingStageNote) {
      if (!codingUnlocked) {
        factoryTestingStageNote.textContent =
          "Requires approved requirements and approved non-stale design before testing.";
      } else if (testingStatus === "stale") {
        factoryTestingStageNote.textContent =
          "Testing artifacts are stale because upstream specs or code changed.";
      } else if (testingStatus === "passed") {
        factoryTestingStageNote.textContent =
          "Approved tests passed for the current project state.";
      } else if (testingStatus === "failed" || testingStatus === "timed_out") {
        factoryTestingStageNote.textContent =
          "Latest approved test run reported failures or timeout. Review output below.";
      } else if (
        testingState.pending_test_file_proposal &&
        testingState.pending_test_file_proposal.status === "pending_review"
      ) {
        factoryTestingStageNote.textContent =
          "Proposed automated test files await inspection and approval before saving.";
      } else if (testingState.current_plan && testingState.current_plan.approved) {
        factoryTestingStageNote.textContent =
          "Test plan approved. Inspect allowlisted runner command before running tests.";
      } else if (testingState.current_plan) {
        factoryTestingStageNote.textContent =
          "Test plan draft ready for review and explicit approval.";
      } else {
        factoryTestingStageNote.textContent =
          "Ready: select a task and prepare a traceable test plan.";
      }
    }

    if (factoryAdvanceTestingBtn) {
      factoryAdvanceTestingBtn.disabled = isFactoryBusy || !codingUnlocked;
      if (!codingUnlocked) {
        factoryAdvanceTestingBtn.className = "stage-locked-btn";
        factoryAdvanceTestingBtn.textContent = "Testing Stage Locked";
      } else if (
        testingState.pending_test_file_proposal &&
        testingState.pending_test_file_proposal.status === "pending_review"
      ) {
        factoryAdvanceTestingBtn.className = "stage-action-btn";
        factoryAdvanceTestingBtn.textContent = "Review Proposed Test Files";
      } else {
        factoryAdvanceTestingBtn.className = "stage-action-btn";
        factoryAdvanceTestingBtn.textContent = "Open Testing Stage";
      }
    }

    const debugElig = getDebuggingEligibility(p);
    const debugState = p.debugging_state || {};
    const debugStatus =
      debugState && debugState.status && debugState.status !== "unavailable"
        ? debugState.status
        : debugElig.eligible
          ? "ready_to_investigate"
          : "unavailable";
    const canOpenDebugStage = Boolean(debugElig.eligible || debugStatus !== "unavailable");

    if (factoryDebuggingStageCard) {
      if (!canOpenDebugStage) {
        factoryDebuggingStageCard.className = "stage-step-card stage-locked";
      } else if (debugStatus === "stale") {
        factoryDebuggingStageCard.className = "stage-step-card stage-stale";
      } else if (debugStatus === "repair_awaiting_approval") {
        factoryDebuggingStageCard.className = "stage-step-card stage-awaiting-review";
      } else if (debugStatus === "repair_applied") {
        factoryDebuggingStageCard.className = "stage-step-card stage-complete";
      } else {
        factoryDebuggingStageCard.className = "stage-step-card stage-active";
      }
    }
    setStagePill(
      factoryStagePillDebugging,
      !canOpenDebugStage
        ? (testingStatus === "passed" ? "approved" : "not-generated")
        : debugStatus === "stale"
          ? "stale"
          : debugStatus === "repair_awaiting_approval"
            ? "draft"
            : debugStatus.replace(/_/g, "-"),
      !canOpenDebugStage
        ? (testingStatus === "passed" ? "Not Needed" : "Unavailable")
        : debugStatus === "repair_awaiting_approval"
          ? "Awaiting Review"
          : debugStatus === "repair_applied"
            ? "Re-test Needed"
            : debugStatus === "diagnosis_ready"
              ? "Diagnosed"
              : debugStatus === "repair_cancelled"
                ? "Cancelled"
                : debugStatus === "stale"
                  ? "Stale"
                  : "Ready"
    );

    if (factoryDebuggingStageNote) {
      if (debugStatus === "repair_awaiting_approval") {
        factoryDebuggingStageNote.textContent =
          "Repair proposal awaits your inspection and explicit approval.";
      } else if (debugStatus === "repair_applied") {
        factoryDebuggingStageNote.textContent =
          "Repair applied. Run Stage 4 tests again to verify the fix.";
      } else if (debugStatus === "diagnosis_ready") {
        factoryDebuggingStageNote.textContent =
          "Diagnosis ready for review.";
      } else if (debugStatus === "repair_cancelled") {
        factoryDebuggingStageNote.textContent =
          "Repair cancelled cleanly. Workspace remains unchanged.";
      } else if (debugElig.eligible) {
        factoryDebuggingStageNote.textContent =
          "Unsuccessful test run ready for Debugging investigation.";
      } else {
        factoryDebuggingStageNote.textContent = debugElig.reason;
      }
    }

    if (factoryAdvanceDebuggingBtn) {
      factoryAdvanceDebuggingBtn.disabled = isFactoryBusy || !canOpenDebugStage;
      if (!canOpenDebugStage) {
        factoryAdvanceDebuggingBtn.className = "stage-locked-btn";
        factoryAdvanceDebuggingBtn.textContent = "Debugging Unavailable";
      } else if (debugStatus === "repair_awaiting_approval") {
        factoryAdvanceDebuggingBtn.className = "stage-action-btn";
        factoryAdvanceDebuggingBtn.textContent = "Review Repair Proposal";
      } else {
        factoryAdvanceDebuggingBtn.className = "stage-action-btn";
        factoryAdvanceDebuggingBtn.textContent = "Open Debugging Stage";
      }
    }

    const docElig = getDocumentationEligibility(p);
    const docState = p.documentation_state || {};
    const pendingDoc = docState.pending_proposal || null;
    const docStale = Boolean(
      docState.stale || (pendingDoc && (pendingDoc.stale || pendingDoc.status === "stale"))
    );
    const docStatus = !docElig.eligible
      ? "blocked"
      : docStale
        ? "stale"
        : pendingDoc && pendingDoc.status === "pending_review"
          ? "awaiting_approval"
          : docState.status || "not_started";

    if (factoryDocumentationStageCard) {
      if (!docElig.eligible) {
        factoryDocumentationStageCard.className = "stage-step-card stage-locked";
      } else if (docStatus === "stale") {
        factoryDocumentationStageCard.className = "stage-step-card stage-stale";
      } else if (docStatus === "awaiting_approval") {
        factoryDocumentationStageCard.className = "stage-step-card stage-awaiting-review";
      } else if (docStatus === "applied" && docState.saved_document_path) {
        factoryDocumentationStageCard.className = "stage-step-card stage-complete";
      } else {
        factoryDocumentationStageCard.className = "stage-step-card stage-active";
      }
    }
    setStagePill(
      factoryStagePillDocumentation,
      docStatus === "blocked"
        ? "not-generated"
        : docStatus === "stale"
          ? "stale"
          : docStatus === "applied"
            ? "approved"
            : docStatus === "awaiting_approval"
              ? "draft"
              : docStatus.replace(/_/g, "-"),
      docStatus === "blocked"
        ? "Blocked"
        : docStatus === "stale"
          ? "Stale"
          : docStatus === "applied"
            ? "Complete ✓"
            : docStatus === "awaiting_approval"
              ? "Awaiting Review"
              : docStatus === "cancelled"
                ? "Cancelled"
                : docStatus === "partial_failure" || docStatus === "failed"
                  ? "Failed"
                  : "Not Started"
    );

    if (factoryDocumentationStageNote) {
      if (!docElig.eligible) {
        factoryDocumentationStageNote.textContent = docElig.reason;
      } else if (docStatus === "stale") {
        factoryDocumentationStageNote.textContent =
          "Upstream specs, code, or test/debug results changed. Regenerate documentation.";
      } else if (docStatus === "awaiting_approval" && pendingDoc) {
        factoryDocumentationStageNote.textContent =
          `Draft for '${pendingDoc.target_path}' awaiting your review before saving.`;
      } else if (docStatus === "applied" && docState.saved_document_path) {
        factoryDocumentationStageNote.textContent =
          `Saved approved documentation to '${docState.saved_document_path}'.`;
      } else if (docStatus === "cancelled") {
        factoryDocumentationStageNote.textContent =
          "Documentation save cancelled cleanly. No workspace files modified.";
      } else {
        factoryDocumentationStageNote.textContent =
          "Ready: generate grounded documentation for review and saving.";
      }
    }

    if (factoryAdvanceDocumentationBtn) {
      factoryAdvanceDocumentationBtn.disabled = isFactoryBusy || !docElig.eligible;
      if (!docElig.eligible) {
        factoryAdvanceDocumentationBtn.className = "stage-locked-btn";
        factoryAdvanceDocumentationBtn.textContent = "Documentation Locked";
      } else if (docStatus === "awaiting_approval") {
        factoryAdvanceDocumentationBtn.className = "stage-action-btn";
        factoryAdvanceDocumentationBtn.textContent = "Review Documentation Draft";
      } else if (docStatus === "applied") {
        factoryAdvanceDocumentationBtn.className = "stage-action-btn";
        factoryAdvanceDocumentationBtn.textContent = "View Saved Documentation";
      } else {
        factoryAdvanceDocumentationBtn.className = "stage-action-btn";
        factoryAdvanceDocumentationBtn.textContent = "Open Documentation Stage";
      }
    }

    // Idea view vs edit reset
    if (factoryDetailIdeaText) {
      factoryDetailIdeaText.textContent = p.idea;
      factoryDetailIdeaText.hidden = false;
    }
    if (factoryDetailIdeaEditor) factoryDetailIdeaEditor.hidden = true;
    if (factoryEditIdeaBtn) factoryEditIdeaBtn.hidden = false;

    // Requirements View & Actions
    if (factoryReqEditForm) factoryReqEditForm.hidden = true;

    if (!p.requirements) {
      if (factoryGenerateBtn) factoryGenerateBtn.textContent = "Generate Requirements Draft";
      if (factoryEditReqBtn) factoryEditReqBtn.hidden = true;
      if (factoryApproveBtn) factoryApproveBtn.hidden = true;
      if (factoryReqEmpty) factoryReqEmpty.hidden = false;
      if (factoryReqView) factoryReqView.hidden = true;
    } else {
      if (factoryGenerateBtn) factoryGenerateBtn.textContent = "Regenerate Draft";
      if (factoryEditReqBtn) factoryEditReqBtn.hidden = false;
      if (factoryApproveBtn) {
        factoryApproveBtn.hidden = false;
        if (p.requirements_approved) {
          factoryApproveBtn.textContent = "Approved ✓";
          factoryApproveBtn.disabled = true;
        } else {
          factoryApproveBtn.textContent = "Approve Requirements";
          factoryApproveBtn.disabled = isFactoryBusy;
        }
      }

      if (factoryReqEmpty) factoryReqEmpty.hidden = true;
      if (factoryReqView) factoryReqView.hidden = false;

      const req = p.requirements;
      if (reqViewProblem) reqViewProblem.textContent = req.problem_statement || "";
      populateUlList(reqViewUsers, req.intended_users, "No intended users specified.");
      populateUlList(reqViewFunctional, req.functional_requirements, "No functional requirements specified.");
      populateUlList(reqViewNonFunctional, req.non_functional_requirements, "None specified.");
      populateUlList(reqViewAssumptions, req.assumptions, "None listed.");
      populateUlList(reqViewQuestions, req.open_questions, "No open questions.");
    }

    renderDesignSection(p);
    renderCodingSection(p);
    renderTestingSection(p);
    renderDebuggingSection(p);
    renderDocumentationSection(p);
  }

  function renderDesignSection(p) {
    if (factoryDesignEditForm) factoryDesignEditForm.hidden = true;

    const designStatus = p.design_status || "not_generated";

    if (factoryDesignStatusBadge) {
      if (!p.requirements_approved && !p.design) {
        factoryDesignStatusBadge.className = "stage-status-pill status-not-generated";
        factoryDesignStatusBadge.textContent = "Locked";
      } else {
        factoryDesignStatusBadge.className = `stage-status-pill status-${designStatus.replace(/_/g, "-")}`;
        factoryDesignStatusBadge.textContent = formatFactoryStatusLabel(designStatus);
      }
    }

    if (factoryDesignMeta) {
      const metaParts = [];
      if (p.design_generated_at) {
        metaParts.push(`Generated ${formatIsoTimestamp(p.design_generated_at)}`);
      }
      if (p.design_updated_at) {
        metaParts.push(`Updated ${formatIsoTimestamp(p.design_updated_at)}`);
      }
      if (p.design_approved && p.design_approved_at) {
        metaParts.push(`Approved ${formatIsoTimestamp(p.design_approved_at)}`);
      }
      if (p.design_based_on_requirements_approved_at) {
        metaParts.push(
          `From Req Approval ${formatIsoTimestamp(p.design_based_on_requirements_approved_at)}`
        );
      }
      factoryDesignMeta.textContent = metaParts.join(" • ");
    }

    if (factoryDesignStaleBanner && factoryDesignStaleText) {
      if (p.design_stale && p.design) {
        factoryDesignStaleText.textContent =
          p.design_stale_reason ||
          "Requirements or project idea changed after this design was created. Regenerate Design or save edits after approving requirements.";
        factoryDesignStaleBanner.hidden = false;
      } else {
        factoryDesignStaleText.textContent = "";
        factoryDesignStaleBanner.hidden = true;
      }
    }

    if (factoryGenerateDesignBtn) {
      factoryGenerateDesignBtn.disabled = isFactoryBusy || !p.requirements_approved;
      factoryGenerateDesignBtn.textContent = p.design ? "Regenerate Design" : "Generate Design";
    }

    if (factoryEditDesignBtn) {
      factoryEditDesignBtn.hidden = !p.design || !p.requirements_approved;
      factoryEditDesignBtn.disabled = isFactoryBusy;
    }

    if (factoryApproveDesignBtn) {
      factoryApproveDesignBtn.hidden = !p.design;
      if (p.design_approved && !p.design_stale) {
        factoryApproveDesignBtn.textContent = "Design Approved ✓";
        factoryApproveDesignBtn.disabled = true;
      } else if (p.design_stale || !p.requirements_approved) {
        factoryApproveDesignBtn.textContent = "Approve Design (Stale)";
        factoryApproveDesignBtn.disabled = true;
      } else {
        factoryApproveDesignBtn.textContent = "Approve Design";
        factoryApproveDesignBtn.disabled = isFactoryBusy;
      }
    }

    if (!p.design) {
      if (factoryDesignLocked) factoryDesignLocked.hidden = Boolean(p.requirements_approved);
      if (factoryDesignEmpty) factoryDesignEmpty.hidden = !p.requirements_approved;
      if (factoryDesignView) factoryDesignView.hidden = true;
      return;
    }

    if (factoryDesignLocked) factoryDesignLocked.hidden = true;
    if (factoryDesignEmpty) factoryDesignEmpty.hidden = true;
    if (factoryDesignView) factoryDesignView.hidden = false;

    const d = p.design;
    if (designViewSummary) designViewSummary.textContent = d.design_summary || "";

    if (designViewComponents) {
      designViewComponents.innerHTML = "";
      const components = Array.isArray(d.components) ? d.components : [];
      if (components.length === 0) {
        const emptyP = document.createElement("p");
        emptyP.className = "req-list-empty";
        emptyP.textContent = "No components specified.";
        designViewComponents.appendChild(emptyP);
      } else {
        components.forEach((comp) => {
          const card = document.createElement("div");
          card.className = "design-component-card";

          const nameDiv = document.createElement("div");
          nameDiv.className = "design-component-name";
          nameDiv.textContent = comp.name || "";

          const respP = document.createElement("p");
          respP.className = "design-component-resp";
          respP.textContent = comp.responsibility || "";

          card.appendChild(nameDiv);
          card.appendChild(respP);
          designViewComponents.appendChild(card);
        });
      }
    }

    populateUlList(designViewDataFlow, d.data_flow, "No data flow steps specified.");

    if (designViewTasks) {
      designViewTasks.innerHTML = "";
      const tasks = Array.isArray(d.implementation_tasks) ? d.implementation_tasks : [];
      if (tasks.length === 0) {
        const li = document.createElement("li");
        li.className = "req-list-empty";
        li.textContent = "No implementation tasks specified.";
        designViewTasks.appendChild(li);
      } else {
        tasks.forEach((task) => {
          const li = document.createElement("li");
          li.className = "design-task-card";

          const header = document.createElement("div");
          header.className = "design-task-header";

          const idBadge = document.createElement("span");
          idBadge.className = "design-task-id";
          idBadge.textContent = task.id || "";

          const depsSpan = document.createElement("span");
          depsSpan.className = "design-task-deps";
          const deps = Array.isArray(task.dependencies) ? task.dependencies : [];
          depsSpan.textContent =
            deps.length > 0 ? `Depends on: ${deps.join(", ")}` : "No prerequisites";

          header.appendChild(idBadge);
          header.appendChild(depsSpan);

          const descP = document.createElement("p");
          descP.className = "design-task-desc";
          descP.textContent = task.description || "";

          const criteriaLabel = document.createElement("div");
          criteriaLabel.className = "design-task-criteria-label";
          criteriaLabel.textContent = "Acceptance Criteria";

          const criteriaList = document.createElement("ul");
          criteriaList.className = "req-list";
          populateUlList(criteriaList, task.acceptance_criteria, "None specified.");

          li.appendChild(header);
          li.appendChild(descP);
          li.appendChild(criteriaLabel);
          li.appendChild(criteriaList);
          designViewTasks.appendChild(li);
        });
      }
    }

    populateUlList(designViewRisks, d.risks, "No risks identified.");
    populateUlList(designViewAssumptions, d.assumptions, "No design assumptions listed.");
    populateUlList(
      designViewDecisions,
      d.decisions_requiring_review,
      "No pending decisions requiring review."
    );

    if (designViewMermaidBlock && designViewMermaid) {
      const mermaidSource = typeof d.mermaid_diagram === "string" ? d.mermaid_diagram.trim() : "";
      if (mermaidSource) {
        designViewMermaid.textContent = mermaidSource;
        designViewMermaidBlock.hidden = false;
      } else {
        designViewMermaid.textContent = "";
        designViewMermaidBlock.hidden = true;
      }
    }
  }

  function renderCodingApplyReport(p, selectedTaskIdVal) {
    if (!factoryCodingApplyReport || !codingReportBadge || !codingReportMessage || !codingReportLists) {
      return;
    }
    const taskStates = p.coding_task_states && typeof p.coding_task_states === "object"
      ? p.coding_task_states
      : {};
    const selectedState = selectedTaskIdVal ? taskStates[selectedTaskIdVal] : null;
    const pending = p.pending_coding_proposal;

    let reportData = null;
    if (pending && (pending.status === "partial_failure" || pending.status === "failed")) {
      reportData = {
        status: pending.status,
        title: `Task ${pending.task_id} Execution Report`,
        message:
          pending.status === "partial_failure"
            ? "Some files were written before an error occurred. The task was NOT marked complete."
            : "Applying proposed changes failed. No files were marked complete.",
        applied: pending.applied_files || [],
        failed: pending.failed_files || [],
        skipped: pending.skipped_files || [],
      };
    } else if (selectedState && (selectedState.status === "partial_failure" || selectedState.status === "failed")) {
      reportData = {
        status: selectedState.status,
        title: `Task ${selectedState.task_id} Execution Report`,
        message: selectedState.last_error || "Applying proposed changes failed.",
        applied: selectedState.applied_file_results || [],
        failed: selectedState.failed_files || [],
        skipped: selectedState.skipped_files || [],
      };
    } else if (selectedState && selectedState.status === "applied") {
      reportData = {
        status: "applied",
        title: `Task ${selectedState.task_id} Changes Applied`,
        message: `Recorded ${selectedState.files_changed ? selectedState.files_changed.length : 0} changed file(s) in workspace${selectedState.last_applied_at ? ` at ${formatIsoTimestamp(selectedState.last_applied_at)}` : ""}.`,
        applied: selectedState.applied_file_results || [],
        failed: [],
        skipped: [],
      };
    }

    if (!reportData) {
      factoryCodingApplyReport.hidden = true;
      codingReportLists.innerHTML = "";
      return;
    }

    const isError = reportData.status === "partial_failure" || reportData.status === "failed";
    factoryCodingApplyReport.className = `coding-apply-report ${isError ? "report-error" : "report-success"}`;
    if (codingReportTitle) codingReportTitle.textContent = reportData.title;
    codingReportBadge.className = `stage-status-pill status-${reportData.status.replace(/_/g, "-")}`;
    codingReportBadge.textContent = formatCodingTaskStatusLabel(reportData.status);
    codingReportMessage.textContent = reportData.message;

    codingReportLists.innerHTML = "";

    if (Array.isArray(reportData.applied) && reportData.applied.length > 0) {
      const appliedTitle = document.createElement("strong");
      appliedTitle.textContent = "Written to Workspace:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      reportData.applied.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path} (${f.operation || f.change_type}, ${formatBytes(f.bytes_written || 0)})`;
        ul.appendChild(li);
      });
      codingReportLists.appendChild(appliedTitle);
      codingReportLists.appendChild(ul);
    }

    if (Array.isArray(reportData.failed) && reportData.failed.length > 0) {
      const failedTitle = document.createElement("strong");
      failedTitle.textContent = "Failed Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      reportData.failed.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path}: ${f.error || "Write failed"}`;
        ul.appendChild(li);
      });
      codingReportLists.appendChild(failedTitle);
      codingReportLists.appendChild(ul);
    }

    if (Array.isArray(reportData.skipped) && reportData.skipped.length > 0) {
      const skippedTitle = document.createElement("strong");
      skippedTitle.textContent = "Skipped After Failure:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      reportData.skipped.forEach((path) => {
        const li = document.createElement("li");
        li.textContent = path;
        ul.appendChild(li);
      });
      codingReportLists.appendChild(skippedTitle);
      codingReportLists.appendChild(ul);
    }

    factoryCodingApplyReport.hidden = false;
  }

  function renderPendingCodingProposal(p, codingUnlocked) {
    const pending = p.pending_coding_proposal;
    if (!pending) {
      if (factoryCodingProposalPanel) factoryCodingProposalPanel.hidden = true;
      if (factoryCodingEmpty) factoryCodingEmpty.hidden = false;
      return;
    }

    if (factoryCodingEmpty) factoryCodingEmpty.hidden = true;
    if (factoryCodingProposalPanel) factoryCodingProposalPanel.hidden = false;

    if (codingProposalTaskHeading) {
      codingProposalTaskHeading.textContent = `${pending.task_id}: ${pending.task_title || pending.task_description || ""}`;
    }

    const proposalIsStale = Boolean(pending.stale) || pending.status === "stale" || !codingUnlocked;
    if (codingProposalStatusBadge) {
      const statusKey = proposalIsStale ? "stale" : (pending.status || "pending_review").replace(/_/g, "-");
      codingProposalStatusBadge.className = `stage-status-pill status-${statusKey === "pending-review" ? "proposal-ready" : statusKey}`;
      codingProposalStatusBadge.textContent = proposalIsStale
        ? "Stale — Cannot Apply"
        : pending.status === "pending_review"
          ? "Proposal Ready for Review"
          : formatCodingTaskStatusLabel(pending.status);
    }

    if (codingProposalMeta) {
      const parts = [
        `Proposal ${pending.proposal_id}`,
        `Created ${formatIsoTimestamp(pending.created_at)}`,
      ];
      if (pending.based_on_design_approved_at) {
        parts.push(`From Design Approval ${formatIsoTimestamp(pending.based_on_design_approved_at)}`);
      }
      codingProposalMeta.textContent = parts.join(" • ");
    }

    if (codingProposalApproach) {
      codingProposalApproach.textContent = pending.approach_summary || "";
    }

    if (codingProposalContextBlock && codingProposalContextFiles) {
      const ctxFiles = Array.isArray(pending.context_files_read) ? pending.context_files_read : [];
      if (ctxFiles.length > 0) {
        populateUlList(codingProposalContextFiles, ctxFiles, "");
        codingProposalContextBlock.hidden = false;
      } else {
        codingProposalContextFiles.innerHTML = "";
        codingProposalContextBlock.hidden = true;
      }
    }

    if (codingProposalFilesList) {
      codingProposalFilesList.innerHTML = "";
      const files = Array.isArray(pending.files) ? pending.files : [];
      files.forEach((item) => {
        const card = document.createElement("div");
        card.className = "coding-file-card";

        const header = document.createElement("div");
        header.className = "coding-file-card-header";

        const pathGroup = document.createElement("div");
        pathGroup.className = "coding-file-path-group";

        const pathSpan = document.createElement("span");
        pathSpan.className = "coding-file-path";
        pathSpan.textContent = item.path || "";

        const badgeSpan = document.createElement("span");
        const existsInWs = workspaceFilesCache.includes(item.path);
        const isUpdate = item.change_type === "update";
        badgeSpan.className = `coding-change-badge ${isUpdate ? "badge-update" : "badge-create"}`;
        if (!isUpdate && existsInWs) {
          badgeSpan.textContent = "New (Exists on Disk — Overwrite Prompt)";
        } else {
          badgeSpan.textContent = isUpdate ? "Update Existing File" : "New File (Create)";
        }

        pathGroup.appendChild(pathSpan);
        pathGroup.appendChild(badgeSpan);

        const sizeSpan = document.createElement("span");
        sizeSpan.className = "coding-file-size";
        const byteCount = new TextEncoder().encode(item.content || "").length;
        sizeSpan.textContent = formatBytes(byteCount);

        header.appendChild(pathGroup);
        header.appendChild(sizeSpan);

        const reasonDiv = document.createElement("div");
        reasonDiv.className = "coding-file-reason";
        reasonDiv.textContent = `Reason: ${item.reason || ""}`;

        const pre = document.createElement("pre");
        pre.className = "viewer-pre coding-proposal-code";
        const codeEl = document.createElement("code");
        codeEl.className = "viewer-code";
        codeEl.textContent = item.content || "";
        pre.appendChild(codeEl);

        card.appendChild(header);
        card.appendChild(reasonDiv);
        card.appendChild(pre);
        codingProposalFilesList.appendChild(card);
      });
    }

    if (codingProposalNotesBlock && codingProposalNotes) {
      const notes = Array.isArray(pending.notes) ? pending.notes : [];
      if (notes.length > 0) {
        populateUlList(codingProposalNotes, notes, "");
        codingProposalNotesBlock.hidden = false;
      } else {
        codingProposalNotes.innerHTML = "";
        codingProposalNotesBlock.hidden = true;
      }
    }

    if (factoryCancelProposalBtn) {
      factoryCancelProposalBtn.disabled = isFactoryBusy;
    }
    if (factoryApplyProposalBtn) {
      factoryApplyProposalBtn.disabled =
        isFactoryBusy ||
        proposalIsStale ||
        pending.status === "applied" ||
        pending.status === "cancelled";
      factoryApplyProposalBtn.textContent = proposalIsStale
        ? "Cannot Apply (Stale)"
        : "Approve & Apply Changes";
    }
  }

  function renderCodingSection(p) {
    const tasks =
      p.design && Array.isArray(p.design.implementation_tasks)
        ? p.design.implementation_tasks
        : [];
    const codingUnlocked = Boolean(
      p.requirements_approved && p.design_approved && !p.design_stale && p.design && tasks.length > 0
    );

    const taskStates =
      p.coding_task_states && typeof p.coding_task_states === "object"
        ? p.coding_task_states
        : {};
    const pending = p.pending_coding_proposal;

    if (!tasks.some((t) => t.id === selectedCodingTaskId)) {
      if (pending && tasks.some((t) => t.id === pending.task_id)) {
        selectedCodingTaskId = pending.task_id;
      } else if (p.selected_task_id && tasks.some((t) => t.id === p.selected_task_id)) {
        selectedCodingTaskId = p.selected_task_id;
      } else {
        selectedCodingTaskId = tasks.length > 0 ? tasks[0].id : null;
      }
    }

    const codingStatus = p.coding_status || "not_started";
    const hasStaleCoding =
      Boolean(pending && (pending.stale || pending.status === "stale")) ||
      codingStatus === "stale" ||
      Object.values(taskStates).some((st) => st && st.status === "stale");

    if (factoryCodingStatusBadge) {
      if (!codingUnlocked && !pending && codingStatus === "not_started") {
        factoryCodingStatusBadge.className = "stage-status-pill status-not-generated";
        factoryCodingStatusBadge.textContent = "Locked";
      } else if (hasStaleCoding) {
        factoryCodingStatusBadge.className = "stage-status-pill status-stale";
        factoryCodingStatusBadge.textContent = "Stale — Review Needed";
      } else if (pending && pending.status === "pending_review") {
        factoryCodingStatusBadge.className = "stage-status-pill status-proposal-ready";
        factoryCodingStatusBadge.textContent = `Proposal Ready (${pending.task_id})`;
      } else if (codingStatus === "applied") {
        factoryCodingStatusBadge.className = "stage-status-pill status-applied";
        factoryCodingStatusBadge.textContent = "Changes Applied";
      } else if (codingStatus === "partial_failure") {
        factoryCodingStatusBadge.className = "stage-status-pill status-partial-failure";
        factoryCodingStatusBadge.textContent = "Partial Failure";
      } else if (codingStatus === "failed") {
        factoryCodingStatusBadge.className = "stage-status-pill status-failed";
        factoryCodingStatusBadge.textContent = "Failed";
      } else {
        factoryCodingStatusBadge.className = "stage-status-pill status-planned";
        factoryCodingStatusBadge.textContent = "Ready — Select Task";
      }
    }

    if (factoryCodingMeta) {
      const appliedCount = Object.values(taskStates).filter(
        (st) => st && st.status === "applied"
      ).length;
      if (tasks.length > 0) {
        factoryCodingMeta.textContent = `Completed Tasks: ${appliedCount} / ${tasks.length} • Max ${8} files & 100 KB/file per proposal`;
      } else {
        factoryCodingMeta.textContent = "";
      }
    }

    if (factoryCodingStaleBanner && factoryCodingStaleText) {
      if (hasStaleCoding) {
        const reason =
          (pending && pending.stale_reason) ||
          Object.values(taskStates).find((st) => st && st.stale_reason)?.stale_reason ||
          "Requirements or design changed after coding work was prepared. Re-approve design and generate a fresh proposal.";
        factoryCodingStaleText.textContent = reason;
        factoryCodingStaleBanner.hidden = false;
      } else {
        factoryCodingStaleText.textContent = "";
        factoryCodingStaleBanner.hidden = true;
      }
    }

    if (factoryProposeCodingBtn) {
      factoryProposeCodingBtn.disabled = isFactoryBusy || !codingUnlocked || !selectedCodingTaskId;
      factoryProposeCodingBtn.textContent =
        pending && pending.task_id === selectedCodingTaskId
          ? "Regenerate Proposal"
          : "Prepare Proposal";
    }

    if (!codingUnlocked) {
      if (factoryCodingLocked) factoryCodingLocked.hidden = false;
      if (factoryCodingUnlocked) factoryCodingUnlocked.hidden = Boolean(!pending);
      if (factoryCodingTaskList) factoryCodingTaskList.innerHTML = "";
      if (codingSelectedTaskSummary) codingSelectedTaskSummary.textContent = "";
      if (factoryCodingApplyReport) factoryCodingApplyReport.hidden = true;
      if (pending) {
        if (factoryCodingUnlocked) factoryCodingUnlocked.hidden = false;
        renderPendingCodingProposal(p, false);
      } else {
        if (factoryCodingProposalPanel) factoryCodingProposalPanel.hidden = true;
      }
      return;
    }

    if (factoryCodingLocked) factoryCodingLocked.hidden = true;
    if (factoryCodingUnlocked) factoryCodingUnlocked.hidden = false;

    if (codingSelectedTaskSummary) {
      codingSelectedTaskSummary.textContent = selectedCodingTaskId
        ? `Selected: ${selectedCodingTaskId}`
        : "No task selected";
    }

    if (factoryCodingTaskList) {
      factoryCodingTaskList.innerHTML = "";
      tasks.forEach((task) => {
        const state = taskStates[task.id] || { task_id: task.id, status: "planned", files_changed: [] };
        const isSelected = task.id === selectedCodingTaskId;

        const option = document.createElement("div");
        option.className = `coding-task-option${isSelected ? " selected" : ""}`;
        option.setAttribute("role", "radio");
        option.setAttribute("aria-checked", String(isSelected));
        option.setAttribute("tabindex", "0");

        const top = document.createElement("div");
        top.className = "coding-task-option-top";

        const left = document.createElement("div");
        left.className = "coding-task-option-left";

        const idBadge = document.createElement("span");
        idBadge.className = "design-task-id";
        idBadge.textContent = task.id;

        const titleSpan = document.createElement("span");
        titleSpan.className = "coding-task-title";
        titleSpan.textContent = task.description || "";

        left.appendChild(idBadge);
        left.appendChild(titleSpan);

        const statusBadge = document.createElement("span");
        const stKey = (state.status || "planned").replace(/_/g, "-");
        statusBadge.className = `stage-status-pill status-${stKey}`;
        statusBadge.textContent = formatCodingTaskStatusLabel(state.status);

        top.appendChild(left);
        top.appendChild(statusBadge);
        option.appendChild(top);

        const deps = Array.isArray(task.dependencies) ? task.dependencies : [];
        const metaLine = document.createElement("div");
        metaLine.className = "coding-task-meta";
        const criteriaCount = Array.isArray(task.acceptance_criteria) ? task.acceptance_criteria.length : 0;
        metaLine.textContent = `${deps.length > 0 ? `Depends on: ${deps.join(", ")}` : "No prerequisites"} • ${criteriaCount} acceptance criteria`;
        option.appendChild(metaLine);

        if (Array.isArray(state.files_changed) && state.files_changed.length > 0) {
          const filesLine = document.createElement("div");
          filesLine.className = "coding-task-files-line";
          filesLine.textContent = `Files changed: ${state.files_changed.join(", ")}`;
          option.appendChild(filesLine);
        }

        const selectTask = () => {
          selectedCodingTaskId = task.id;
          renderCodingSection(activeFactoryProject);
        };

        option.addEventListener("click", selectTask);
        option.addEventListener("keydown", (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            selectTask();
          }
        });

        factoryCodingTaskList.appendChild(option);
      });
    }

    renderCodingApplyReport(p, selectedCodingTaskId);
    renderPendingCodingProposal(p, codingUnlocked);
  }

  function renderProposedFilesCards(containerEl, files) {
    if (!containerEl) return;
    containerEl.innerHTML = "";
    const fileItems = Array.isArray(files) ? files : [];
    fileItems.forEach((item) => {
      const card = document.createElement("div");
      card.className = "coding-file-card";

      const header = document.createElement("div");
      header.className = "coding-file-card-header";

      const pathGroup = document.createElement("div");
      pathGroup.className = "coding-file-path-group";

      const pathSpan = document.createElement("span");
      pathSpan.className = "coding-file-path";
      pathSpan.textContent = item.path || "";

      const badgeSpan = document.createElement("span");
      const existsInWs = workspaceFilesCache.includes(item.path);
      const isUpdate = item.change_type === "update";
      badgeSpan.className = `coding-change-badge ${isUpdate ? "badge-update" : "badge-create"}`;
      if (!isUpdate && existsInWs) {
        badgeSpan.textContent = "New (Exists on Disk — Overwrite Prompt)";
      } else {
        badgeSpan.textContent = isUpdate ? "Update Existing File" : "New File (Create)";
      }

      pathGroup.appendChild(pathSpan);
      pathGroup.appendChild(badgeSpan);

      const sizeSpan = document.createElement("span");
      sizeSpan.className = "coding-file-size";
      const byteCount = new TextEncoder().encode(item.content || "").length;
      sizeSpan.textContent = formatBytes(byteCount);

      header.appendChild(pathGroup);
      header.appendChild(sizeSpan);

      const reasonDiv = document.createElement("div");
      reasonDiv.className = "coding-file-reason";
      reasonDiv.textContent = `Reason: ${item.reason || ""}`;

      const pre = document.createElement("pre");
      pre.className = "viewer-pre coding-proposal-code";
      const codeEl = document.createElement("code");
      codeEl.className = "viewer-code";
      codeEl.textContent = item.content || "";
      pre.appendChild(codeEl);

      card.appendChild(header);
      card.appendChild(reasonDiv);
      card.appendChild(pre);
      containerEl.appendChild(card);
    });
  }

  function getSelectedTestingPreset() {
    if (
      !testingPresetsState ||
      !Array.isArray(testingPresetsState.presets) ||
      !testingPresetSelect
    ) {
      return null;
    }
    const chosenId = testingPresetSelect.value;
    return (
      testingPresetsState.presets.find((preset) => preset.preset_id === chosenId) ||
      testingPresetsState.presets.find((preset) => preset.available) ||
      testingPresetsState.presets[0] ||
      null
    );
  }

  function updateRunTestsButtonState() {
    if (!factoryRunTestsBtn) return;
    const p = activeFactoryProject;
    const testingUnlocked = Boolean(
      p &&
      p.requirements_approved &&
      p.design_approved &&
      !p.design_stale &&
      p.design &&
      Array.isArray(p.design.implementation_tasks) &&
      p.design.implementation_tasks.length > 0
    );
    const testingState = p ? p.testing_state : null;
    const plan = testingState ? testingState.current_plan : null;
    const planApproved = Boolean(
      plan && !plan.stale && plan.approved
    );
    const pendingFiles = testingState ? testingState.pending_test_file_proposal : null;
    const hasPendingUnresolvedFiles = Boolean(
      pendingFiles &&
      pendingFiles.status !== "applied" &&
      pendingFiles.status !== "cancelled"
    );
    const preset = getSelectedTestingPreset();
    const canExec = Boolean(
      !isFactoryBusy &&
      testingUnlocked &&
      planApproved &&
      !hasPendingUnresolvedFiles &&
      testingPresetsState &&
      testingPresetsState.execution_supported &&
      preset &&
      preset.available &&
      preset.command_display &&
      testingApproveExecCheckbox &&
      testingApproveExecCheckbox.checked
    );
    factoryRunTestsBtn.disabled = !canExec;
  }

  function updateTestingCommandPreview() {
    const preset = getSelectedTestingPreset();
    if (testingWorkdirDisplay) {
      testingWorkdirDisplay.textContent =
        (preset && preset.working_dir) || testingPresetsWorkingDir || ".";
    }
    if (testingCommandPreview) {
      testingCommandPreview.textContent =
        (preset && preset.available && preset.command_display) ||
        (preset && preset.unavailable_reason) ||
        "No supported test command available.";
    }
    if (testingExecutionWarning) {
      const baseNotice =
        (preset && preset.execution_notice) ||
        "Approving this run executes project code inside the workspace directory. Workspace restrictions are not an operating-system sandbox.";
      const discovered =
        testingPresetsState && Array.isArray(testingPresetsState.discovered_test_files)
          ? testingPresetsState.discovered_test_files
          : [];
      if (discovered.length === 0) {
        testingExecutionWarning.textContent =
          `Note: 0 automated test files were found in this directory, so running now will report 'not_run' (0 tests run). ${baseNotice}`;
      } else {
        testingExecutionWarning.textContent = baseNotice;
      }
    }
    updateRunTestsButtonState();
  }

  async function loadTestingPresets(projectId, workingDir = ".") {
    if (!projectId) return;
    const cleanDir = (workingDir || ".").trim() || ".";
    testingPresetsProjectId = projectId;
    testingPresetsWorkingDir = cleanDir;
    if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;

    try {
      const response = await fetch(
        `/factory/projects/${encodeURIComponent(projectId)}/testing/presets?working_dir=${encodeURIComponent(cleanDir)}`,
        { headers: { "Accept": "application/json" } }
      );
      if (!response.ok) {
        let detail = `Preset detection failed (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) detail = errData.detail;
        } catch { }
        testingPresetsState = {
          detected_stack: "unavailable",
          execution_supported: false,
          reason: detail,
          presets: [],
        };
      } else {
        testingPresetsState = await response.json();
      }
    } catch (err) {
      testingPresetsState = {
        detected_stack: "error",
        execution_supported: false,
        reason: err.message || "Could not check supported test presets.",
        presets: [],
      };
    }

    if (activeFactoryProject && activeFactoryProject.id === projectId) {
      renderTestingExecutionPanel(activeFactoryProject);
    }
  }

  function renderTestingFilesReport(testingState) {
    if (
      !factoryTestingFilesReport ||
      !testingFilesReportBadge ||
      !testingFilesReportMessage ||
      !testingFilesReportLists
    ) {
      return;
    }

    const pending = testingState ? testingState.pending_test_file_proposal : null;
    const applied = testingState && Array.isArray(testingState.applied_test_files)
      ? testingState.applied_test_files
      : [];
    const failed = testingState && Array.isArray(testingState.failed_test_files)
      ? testingState.failed_test_files
      : [];
    const skipped = testingState && Array.isArray(testingState.skipped_test_files)
      ? testingState.skipped_test_files
      : [];
    const lastError = testingState ? testingState.last_file_error : null;

    let reportStatus = null;
    let reportTitle = "Test File Save Report";
    let reportMessage = "";

    if (pending && (pending.status === "partial_failure" || pending.status === "failed")) {
      reportStatus = pending.status;
      reportTitle = `Test File Save Report (${pending.proposal_id})`;
      reportMessage =
        lastError ||
        (pending.status === "partial_failure"
          ? "Some test files were written before an error occurred. Resolve failures before running tests."
          : "Saving proposed test files failed.");
    } else if (failed.length > 0) {
      reportStatus = applied.length > 0 ? "partial_failure" : "failed";
      reportMessage = lastError || "Saving proposed test files encountered errors.";
    } else if (applied.length > 0) {
      reportStatus = "applied";
      reportMessage = `Saved ${applied.length} approved test file(s) to workspace. Tests were NOT run automatically.`;
    }

    if (!reportStatus) {
      factoryTestingFilesReport.hidden = true;
      testingFilesReportLists.innerHTML = "";
      return;
    }

    const isError = reportStatus === "partial_failure" || reportStatus === "failed";
    factoryTestingFilesReport.className = `coding-apply-report ${isError ? "report-error" : "report-success"}`;
    if (testingFilesReportTitle) {
      testingFilesReportTitle.textContent = reportTitle;
    }
    testingFilesReportBadge.className = `stage-status-pill status-${reportStatus.replace(/_/g, "-")}`;
    testingFilesReportBadge.textContent = formatCodingTaskStatusLabel(reportStatus);
    testingFilesReportMessage.textContent = reportMessage;

    testingFilesReportLists.innerHTML = "";

    if (applied.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Saved Test Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      applied.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path} (${f.operation || f.change_type}, ${formatBytes(f.bytes_written || 0)})`;
        ul.appendChild(li);
      });
      testingFilesReportLists.appendChild(strong);
      testingFilesReportLists.appendChild(ul);
    }

    if (failed.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Failed Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      failed.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path}: ${f.error || "Write failed"}`;
        ul.appendChild(li);
      });
      testingFilesReportLists.appendChild(strong);
      testingFilesReportLists.appendChild(ul);
    }

    if (skipped.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Skipped Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      skipped.forEach((path) => {
        const li = document.createElement("li");
        li.textContent = path;
        ul.appendChild(li);
      });
      testingFilesReportLists.appendChild(strong);
      testingFilesReportLists.appendChild(ul);
    }

    factoryTestingFilesReport.hidden = false;
  }

  function renderTestingExecutionPanel(p) {
    if (!factoryTestingExecutionPanel) return;

    const testingUnlocked = Boolean(
      p &&
      p.requirements_approved &&
      p.design_approved &&
      !p.design_stale &&
      p.design &&
      Array.isArray(p.design.implementation_tasks) &&
      p.design.implementation_tasks.length > 0
    );
    const testingState = p.testing_state || {};
    const plan = testingState.current_plan || null;

    if (!testingUnlocked || !plan) {
      factoryTestingExecutionPanel.hidden = true;
      return;
    }

    factoryTestingExecutionPanel.hidden = false;

    if (testingPresetsProjectId !== p.id || !testingPresetsState) {
      if (testingStackBadge) {
        testingStackBadge.className = "stage-status-pill status-not-generated";
        testingStackBadge.textContent = "Checking Stack...";
      }
      if (testingStackReason) {
        testingStackReason.textContent = "Inspecting supported allowlisted runners in workspace...";
      }
      if (testingExecUnavailableBox) testingExecUnavailableBox.hidden = true;
      if (testingExecControls) testingExecControls.hidden = true;
      loadTestingPresets(p.id, testingWorkdirInput ? testingWorkdirInput.value.trim() || "." : ".");
      return;
    }

    if (testingStackBadge) {
      const supported = Boolean(testingPresetsState.execution_supported);
      testingStackBadge.className = `stage-status-pill ${supported ? "status-approved" : "status-not-run"}`;
      testingStackBadge.textContent = supported
        ? `Stack: ${testingPresetsState.detected_stack}`
        : `Stack: ${testingPresetsState.detected_stack || "unsupported"} (Manual Only)`;
    }
    if (testingStackReason) {
      testingStackReason.textContent = testingPresetsState.reason || "";
    }

    const planStale = Boolean(plan.stale);
    const planApproved = Boolean(plan.approved) && !planStale;
    const pendingFiles = testingState.pending_test_file_proposal || null;
    const pendingUnresolved = Boolean(
      pendingFiles &&
      pendingFiles.status !== "applied" &&
      pendingFiles.status !== "cancelled"
    );
    const availablePresets = Array.isArray(testingPresetsState.presets)
      ? testingPresetsState.presets.filter((preset) => preset.available)
      : [];

    if (!testingPresetsState.execution_supported || availablePresets.length === 0) {
      if (testingExecControls) testingExecControls.hidden = true;
      if (testingExecUnavailableBox && testingExecUnavailableText) {
        testingExecUnavailableText.textContent =
          testingPresetsState.reason ||
          "No supported automated test runner is available for this stack. Review the manual test cases above.";
        testingExecUnavailableBox.hidden = false;
      }
      updateRunTestsButtonState();
      return;
    }

    if (!planApproved) {
      if (testingExecControls) testingExecControls.hidden = true;
      if (testingExecUnavailableBox && testingExecUnavailableText) {
        testingExecUnavailableText.textContent = planStale
          ? "The active Test Plan is stale. Regenerate the Test Plan before running automated tests."
          : "Approve the Test Plan above before configuring or running automated tests.";
        testingExecUnavailableBox.hidden = false;
      }
      updateRunTestsButtonState();
      return;
    }

    if (pendingUnresolved) {
      if (testingExecControls) testingExecControls.hidden = true;
      if (testingExecUnavailableBox && testingExecUnavailableText) {
        testingExecUnavailableText.textContent =
          pendingFiles.stale || pendingFiles.status === "stale"
            ? "Pending test files are stale. Cancel them or regenerate a fresh test plan before running tests."
            : "Pending proposed test files await review. Approve & Save Test Files or Cancel Test Files before running tests.";
        testingExecUnavailableBox.hidden = false;
      }
      updateRunTestsButtonState();
      return;
    }

    if (testingExecUnavailableBox) testingExecUnavailableBox.hidden = true;
    if (testingExecControls) testingExecControls.hidden = false;

    if (testingPresetSelect) {
      const previousVal = testingPresetSelect.value;
      testingPresetSelect.innerHTML = "";
      testingPresetsState.presets.forEach((preset) => {
        const opt = document.createElement("option");
        opt.value = preset.preset_id;
        opt.disabled = !preset.available;
        opt.textContent = preset.available
          ? `${preset.label} (${preset.command_display})`
          : `${preset.label} (Unavailable: ${preset.unavailable_reason || "Not installed"})`;
        testingPresetSelect.appendChild(opt);
      });
      if (availablePresets.some((pr) => pr.preset_id === previousVal)) {
        testingPresetSelect.value = previousVal;
      } else {
        testingPresetSelect.value = availablePresets[0].preset_id;
      }
    }

    updateTestingCommandPreview();
  }

  function formatTestRunCombinedOutput(runItem) {
    if (!runItem) return "";
    const outPart = runItem.stdout || "";
    const errPart = runItem.stderr || "";
    if (outPart && errPart) {
      return `${outPart}\n--- stderr ---\n${errPart}`;
    }
    return outPart || errPart || runItem.detail || "(No stdout/stderr captured)";
  }

  function renderTestingResultsPanel(testingState) {
    if (!factoryTestingResultsPanel) return;
    const latestRun = testingState ? testingState.last_run : null;
    const history = testingState && Array.isArray(testingState.run_history) ? testingState.run_history : [];

    if (!latestRun) {
      factoryTestingResultsPanel.hidden = true;
      return;
    }

    factoryTestingResultsPanel.hidden = false;
    if (testingRunStatusBadge) {
      const st = (latestRun.status || "not_run").replace(/_/g, "-");
      testingRunStatusBadge.className = `stage-status-pill status-${st}`;
      testingRunStatusBadge.textContent = formatTestingStatusLabel(latestRun.status);
    }

    const durationSec = ((latestRun.duration_ms || 0) / 1000).toFixed(2);
    if (testingRunMeta) {
      const parts = [
        `Plan ${latestRun.plan_id}`,
        `Preset ${latestRun.preset_id}`,
        `Dir: ${latestRun.working_dir}`,
        latestRun.exit_code !== null && latestRun.exit_code !== undefined
          ? `Exit Code: ${latestRun.exit_code}`
          : "No Exit Code",
        `${durationSec}s`,
        formatIsoTimestamp(latestRun.finished_at || latestRun.started_at),
      ];
      testingRunMeta.textContent = parts.join(" • ");
    }

    if (testingRunCommandLabel) {
      testingRunCommandLabel.textContent = latestRun.command_display || "";
    }

    if (testingRunFlagsNote) {
      const notes = [];
      if (latestRun.status === "not_run" && latestRun.detail) {
        notes.push(latestRun.detail);
      }
      if (latestRun.timed_out) {
        notes.push("Execution timed out before completion.");
      }
      if (latestRun.output_truncated) {
        notes.push("Captured output exceeded the display limit and was truncated.");
      }
      if (latestRun.stale && latestRun.stale_reason) {
        notes.push(`STALE: ${latestRun.stale_reason}`);
      }
      if (notes.length > 0) {
        testingRunFlagsNote.textContent = notes.join(" ");
        testingRunFlagsNote.hidden = false;
      } else {
        testingRunFlagsNote.textContent = "";
        testingRunFlagsNote.hidden = true;
      }
    }

    if (testingRunOutputCode) {
      testingRunOutputCode.textContent = formatTestRunCombinedOutput(latestRun);
    }

    if (testingRunHistoryBlock && testingRunHistoryList) {
      testingRunHistoryList.innerHTML = "";
      if (history.length > 1) {
        history.forEach((runItem) => {
          const itemSec = ((runItem.duration_ms || 0) / 1000).toFixed(2);
          const li = document.createElement("li");
          li.textContent = `${runItem.run_id} [${runItem.status}] ${runItem.command_display} (${itemSec}s at ${formatIsoTimestamp(runItem.finished_at || runItem.started_at)})`;
          testingRunHistoryList.appendChild(li);
        });
        testingRunHistoryBlock.hidden = false;
      } else {
        testingRunHistoryBlock.hidden = true;
      }
    }
  }

  function renderTestingSection(p) {
    const tasks =
      p.design && Array.isArray(p.design.implementation_tasks)
        ? p.design.implementation_tasks
        : [];
    const codingUnlocked = Boolean(
      p.requirements_approved && p.design_approved && !p.design_stale && p.design && tasks.length > 0
    );
    const testingUnlocked = codingUnlocked;
    const codingStates =
      p.coding_task_states && typeof p.coding_task_states === "object"
        ? p.coding_task_states
        : {};
    const testingState = p.testing_state || {};
    const currentPlan = testingState.current_plan || null;
    const pendingFiles = testingState.pending_test_file_proposal || null;
    const testingStatus = testingState.status || "plan_needed";

    if (!tasks.some((t) => t.id === selectedTestingTaskId)) {
      if (currentPlan && tasks.some((t) => t.id === currentPlan.task_id)) {
        selectedTestingTaskId = currentPlan.task_id;
      } else {
        const appliedTask = tasks.find(
          (t) => codingStates[t.id] && codingStates[t.id].status === "applied"
        );
        selectedTestingTaskId = appliedTask
          ? appliedTask.id
          : tasks.length > 0
            ? tasks[0].id
            : null;
      }
    }

    if (factoryTestingStatusBadge) {
      if (!testingUnlocked && !currentPlan && testingStatus === "plan_needed") {
        factoryTestingStatusBadge.className = "stage-status-pill status-not-generated";
        factoryTestingStatusBadge.textContent = "Locked";
      } else {
        factoryTestingStatusBadge.className = `stage-status-pill status-${testingStatus.replace(/_/g, "-")}`;
        factoryTestingStatusBadge.textContent = formatTestingStatusLabel(testingStatus);
      }
    }

    if (factoryTestingMeta) {
      const caseCount =
        currentPlan && Array.isArray(currentPlan.test_cases) ? currentPlan.test_cases.length : 0;
      factoryTestingMeta.textContent = currentPlan
        ? `Target Task: ${currentPlan.task_id} • ${caseCount} test case(s) • Explicit approvals required for plan, files, and each test run`
        : "Requires approved requirements and approved non-stale design";
    }

    const planStale = Boolean(currentPlan && currentPlan.stale);
    const filesStale = Boolean(pendingFiles && (pendingFiles.stale || pendingFiles.status === "stale"));
    const runStale = Boolean(testingState.last_run && testingState.last_run.stale);
    const staleReason =
      (currentPlan && currentPlan.stale_reason) ||
      (pendingFiles && pendingFiles.stale_reason) ||
      (testingState.last_run && testingState.last_run.stale_reason) ||
      "";

    if (factoryTestingStaleBanner && factoryTestingStaleText) {
      if (testingStatus === "stale" || planStale || filesStale || runStale) {
        factoryTestingStaleText.textContent =
          staleReason ||
          "Workspace files, design, or requirements changed after testing state was generated. Re-generate or re-approve before running tests.";
        factoryTestingStaleBanner.hidden = false;
      } else {
        factoryTestingStaleText.textContent = "";
        factoryTestingStaleBanner.hidden = true;
      }
    }

    if (factoryGenerateTestPlanBtn) {
      factoryGenerateTestPlanBtn.disabled =
        isFactoryBusy || !testingUnlocked || !selectedTestingTaskId;
      factoryGenerateTestPlanBtn.textContent =
        currentPlan && currentPlan.task_id === selectedTestingTaskId
          ? "Regenerate Test Plan"
          : "Generate Test Plan";
    }

    if (!testingUnlocked) {
      if (factoryTestingLocked) factoryTestingLocked.hidden = false;
      if (factoryTestingUnlocked) {
        factoryTestingUnlocked.hidden = !Boolean(currentPlan || pendingFiles || testingState.last_run);
      }
      if (factoryTestingTaskList) factoryTestingTaskList.innerHTML = "";
      if (testingSelectedTaskSummary) testingSelectedTaskSummary.textContent = "";
    } else {
      if (factoryTestingLocked) factoryTestingLocked.hidden = true;
      if (factoryTestingUnlocked) factoryTestingUnlocked.hidden = false;

      if (testingSelectedTaskSummary) {
        testingSelectedTaskSummary.textContent = selectedTestingTaskId
          ? `Selected: ${selectedTestingTaskId}`
          : "No task selected";
      }

      if (factoryTestingTaskList) {
        factoryTestingTaskList.innerHTML = "";
        tasks.forEach((task) => {
          const codeState = codingStates[task.id] || { task_id: task.id, status: "planned" };
          const isSelected = task.id === selectedTestingTaskId;

          const option = document.createElement("div");
          option.className = `coding-task-option${isSelected ? " selected" : ""}`;
          option.setAttribute("role", "radio");
          option.setAttribute("aria-checked", String(isSelected));
          option.setAttribute("tabindex", "0");

          const top = document.createElement("div");
          top.className = "coding-task-option-top";

          const left = document.createElement("div");
          left.className = "coding-task-option-left";

          const idBadge = document.createElement("span");
          idBadge.className = "design-task-id";
          idBadge.textContent = task.id;

          const titleSpan = document.createElement("span");
          titleSpan.className = "coding-task-title";
          titleSpan.textContent = task.description || "";

          left.appendChild(idBadge);
          left.appendChild(titleSpan);

          const statusBadge = document.createElement("span");
          const stKey = (codeState.status || "planned").replace(/_/g, "-");
          statusBadge.className = `stage-status-pill status-${stKey}`;
          statusBadge.textContent =
            codeState.status === "applied"
              ? "Implemented ✓"
              : formatCodingTaskStatusLabel(codeState.status);

          top.appendChild(left);
          top.appendChild(statusBadge);
          option.appendChild(top);

          const selectTask = () => {
            selectedTestingTaskId = task.id;
            renderTestingSection(activeFactoryProject);
          };

          option.addEventListener("click", selectTask);
          option.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              selectTask();
            }
          });

          factoryTestingTaskList.appendChild(option);
        });
      }
    }

    if (!currentPlan) {
      if (factoryTestingPlanEmpty) factoryTestingPlanEmpty.hidden = false;
      if (factoryTestingPlanPanel) factoryTestingPlanPanel.hidden = true;
    } else {
      if (factoryTestingPlanEmpty) factoryTestingPlanEmpty.hidden = true;
      if (factoryTestingPlanPanel) factoryTestingPlanPanel.hidden = false;

      if (testingPlanHeading) {
        testingPlanHeading.textContent = `Test Plan (${currentPlan.task_id}: ${currentPlan.task_title || ""})`;
      }
      if (testingPlanStatusBadge) {
        const key = planStale ? "stale" : currentPlan.approved ? "approved" : "draft";
        testingPlanStatusBadge.className = `stage-status-pill status-${key}`;
        testingPlanStatusBadge.textContent = planStale
          ? "Stale — Cannot Approve"
          : currentPlan.approved
            ? "Test Plan Approved ✓"
            : "Draft — Approval Required";
      }
      if (testingPlanMeta) {
        const metaParts = [
          `Plan ${currentPlan.plan_id}`,
          `Generated ${formatIsoTimestamp(currentPlan.created_at)}`,
        ];
        if (currentPlan.approved_at) {
          metaParts.push(`Approved ${formatIsoTimestamp(currentPlan.approved_at)}`);
        }
        testingPlanMeta.textContent = metaParts.join(" • ");
      }
      if (factoryApproveTestPlanBtn) {
        factoryApproveTestPlanBtn.disabled =
          isFactoryBusy || !testingUnlocked || planStale || Boolean(currentPlan.approved);
        factoryApproveTestPlanBtn.textContent = planStale
          ? "Cannot Approve (Stale)"
          : currentPlan.approved
            ? "Test Plan Approved ✓"
            : "Approve Test Plan";
      }
      if (testingPlanObjective) {
        testingPlanObjective.textContent = currentPlan.test_objective || "";
      }
      if (testingPlanSummary) {
        testingPlanSummary.textContent = currentPlan.summary || "";
      }

      if (testingPlanContextBlock && testingPlanContextFiles) {
        const ctxFiles = Array.isArray(currentPlan.context_files_read)
          ? currentPlan.context_files_read
          : [];
        if (ctxFiles.length > 0) {
          populateUlList(testingPlanContextFiles, ctxFiles, "");
          testingPlanContextBlock.hidden = false;
        } else {
          testingPlanContextFiles.innerHTML = "";
          testingPlanContextBlock.hidden = true;
        }
      }

      if (testingPlanCasesList) {
        testingPlanCasesList.innerHTML = "";
        const cases = Array.isArray(currentPlan.test_cases) ? currentPlan.test_cases : [];
        cases.forEach((tc) => {
          const card = document.createElement("div");
          card.className = "testing-case-card";

          const header = document.createElement("div");
          header.className = "testing-case-header";

          const titleGroup = document.createElement("div");
          titleGroup.className = "testing-case-title-group";

          const idSpan = document.createElement("span");
          idSpan.className = "testing-case-id";
          idSpan.textContent = tc.id || "";

          const titleSpan = document.createElement("span");
          titleSpan.className = "testing-case-title";
          titleSpan.textContent = tc.title || "";

          titleGroup.appendChild(idSpan);
          titleGroup.appendChild(titleSpan);

          const badges = document.createElement("div");
          badges.className = "testing-case-badges";

          const typePill = document.createElement("span");
          typePill.className = `stage-status-pill status-${tc.test_type === "automated" ? "automated" : "manual"}`;
          typePill.textContent = (tc.test_type || "manual").toUpperCase();

          const priorityPill = document.createElement("span");
          priorityPill.className = "stage-status-pill status-planned";
          priorityPill.textContent = `Priority: ${tc.priority || "medium"}`;

          const refPill = document.createElement("span");
          refPill.className = "coding-file-size";
          refPill.textContent = `Covers: ${tc.requirement_or_task_ref || currentPlan.task_id}`;

          badges.appendChild(typePill);
          badges.appendChild(priorityPill);
          badges.appendChild(refPill);

          header.appendChild(titleGroup);
          header.appendChild(badges);
          card.appendChild(header);

          const metaGrid = document.createElement("div");
          metaGrid.className = "testing-meta-grid";

          const setupField = document.createElement("div");
          setupField.className = "testing-meta-field";
          const setupStrong = document.createElement("strong");
          setupStrong.textContent = "Inputs / Setup";
          const setupVal = document.createElement("div");
          setupVal.textContent = Array.isArray(tc.setup_inputs)
            ? tc.setup_inputs.join("; ") || "None"
            : tc.setup_inputs || "None";
          setupField.appendChild(setupStrong);
          setupField.appendChild(setupVal);

          const expectedField = document.createElement("div");
          expectedField.className = "testing-meta-field";
          const expectedStrong = document.createElement("strong");
          expectedStrong.textContent = "Expected Result";
          const expectedVal = document.createElement("div");
          expectedVal.textContent = tc.expected_result || "";
          expectedField.appendChild(expectedStrong);
          expectedField.appendChild(expectedVal);

          metaGrid.appendChild(setupField);
          metaGrid.appendChild(expectedField);
          card.appendChild(metaGrid);

          const stepsLabel = document.createElement("div");
          stepsLabel.className = "design-task-criteria-label";
          stepsLabel.textContent = "Steps";
          const stepsList = document.createElement("ol");
          stepsList.className = "testing-case-steps";
          (Array.isArray(tc.steps) ? tc.steps : []).forEach((stepText) => {
            const li = document.createElement("li");
            li.textContent = stepText;
            stepsList.appendChild(li);
          });
          card.appendChild(stepsLabel);
          card.appendChild(stepsList);

          testingPlanCasesList.appendChild(card);
        });
      }

      if (testingPlanNotesBlock && testingPlanNotes) {
        const notes = Array.isArray(currentPlan.notes) ? currentPlan.notes : [];
        if (notes.length > 0) {
          populateUlList(testingPlanNotes, notes, "");
          testingPlanNotesBlock.hidden = false;
        } else {
          testingPlanNotes.innerHTML = "";
          testingPlanNotesBlock.hidden = true;
        }
      }
    }

    renderTestingFilesReport(testingState);

    if (!pendingFiles) {
      if (factoryTestingFilesPanel) factoryTestingFilesPanel.hidden = true;
    } else {
      if (factoryTestingFilesPanel) factoryTestingFilesPanel.hidden = false;
      if (testingFilesHeading) {
        testingFilesHeading.textContent = `Proposed Automated Test Files (${pendingFiles.task_id})`;
      }
      if (testingFilesStatusBadge) {
        const stKey = filesStale
          ? "stale"
          : (pendingFiles.status || "pending_review").replace(/_/g, "-");
        testingFilesStatusBadge.className = `stage-status-pill status-${stKey === "pending-review" ? "proposal-ready" : stKey}`;
        testingFilesStatusBadge.textContent = filesStale
          ? "Stale — Cannot Save"
          : pendingFiles.status === "pending_review"
            ? "Pending Review"
            : formatCodingTaskStatusLabel(pendingFiles.status);
      }
      renderProposedFilesCards(testingProposedFilesList, pendingFiles.files);
      if (factoryCancelTestFilesBtn) {
        factoryCancelTestFilesBtn.disabled =
          isFactoryBusy ||
          pendingFiles.status === "applied" ||
          pendingFiles.status === "cancelled";
      }
      if (factoryApplyTestFilesBtn) {
        factoryApplyTestFilesBtn.disabled =
          isFactoryBusy ||
          !testingUnlocked ||
          filesStale ||
          pendingFiles.status === "applied" ||
          pendingFiles.status === "cancelled";
        factoryApplyTestFilesBtn.textContent = filesStale
          ? "Cannot Save (Stale)"
          : "Approve & Save Test Files";
      }
    }

    renderTestingExecutionPanel(p);
    renderTestingResultsPanel(testingState);
  }

  function getDebuggingEligibility(p) {
    if (!p) {
      return { eligible: false, reason: "Select a project first." };
    }
    if (!p.requirements_approved || p.requirements_status !== "approved") {
      return { eligible: false, reason: "Requirements must be approved before investigating failures." };
    }
    if (!p.design_approved || p.design_status !== "approved" || p.design_stale || !p.design) {
      return { eligible: false, reason: "Design must be approved and non-stale before investigating failures." };
    }
    const ts = p.testing_state;
    if (!ts || !ts.last_run) {
      return { eligible: false, reason: "No saved test run exists yet. Run an approved Stage 4 test suite first." };
    }
    const lastRun = ts.last_run;
    if (lastRun.stale || ts.stale) {
      return {
        eligible: false,
        reason:
          lastRun.stale_reason ||
          ts.stale_reason ||
          "The latest test result is stale because source or test files changed. Run Stage 4 tests again before investigating.",
      };
    }
    if (lastRun.status === "passed") {
      return { eligible: false, reason: "Latest test run passed cleanly. Debugging is available only for failed or timed-out runs." };
    }
    if (lastRun.status === "not_run") {
      return { eligible: false, reason: "Latest run executed 0 tests ('not_run'). Save and execute automated tests before investigating failures." };
    }
    if (lastRun.status !== "failed" && lastRun.status !== "timed_out") {
      return { eligible: false, reason: `Test status '${lastRun.status}' is not eligible for debugging.` };
    }
    const plan = ts.current_plan;
    if (
      plan &&
      (plan.based_on_requirements_approved_at !== p.approved_at ||
        plan.based_on_design_approved_at !== p.design_approved_at)
    ) {
      return { eligible: false, reason: "Requirements or design changed after this test run. Re-run tests in Stage 4 first." };
    }
    return { eligible: true, reason: `Run ${lastRun.run_id} (${lastRun.status}) is ready to investigate.` };
  }

  function renderDebuggingApplyReport(ds) {
    if (
      !factoryDebuggingApplyReport ||
      !debuggingReportBadge ||
      !debuggingReportMessage ||
      !debuggingReportLists
    ) {
      return;
    }

    const applied = ds && Array.isArray(ds.applied_repair_files) ? ds.applied_repair_files : [];
    const failed = ds && Array.isArray(ds.failed_repair_files) ? ds.failed_repair_files : [];
    const skipped = ds && Array.isArray(ds.skipped_repair_files) ? ds.skipped_repair_files : [];
    const pending = ds ? ds.pending_repair_proposal : null;
    const lastError = ds ? ds.last_error : null;

    let reportStatus = null;
    let reportMessage = "";

    if (pending && (pending.status === "partial_failure" || pending.status === "failed")) {
      reportStatus = pending.status;
      reportMessage =
        lastError ||
        (pending.status === "partial_failure"
          ? "Some repair files were written before an error occurred. Previous test results were marked stale."
          : "Applying repair files failed.");
    } else if (failed.length > 0) {
      reportStatus = applied.length > 0 ? "partial_failure" : "failed";
      reportMessage = lastError || "Applying repair files encountered errors.";
    } else if (applied.length > 0 && ds && ds.status === "repair_applied") {
      reportStatus = "applied";
      reportMessage = `Applied ${applied.length} approved repair file(s) safely. Old test results are marked stale — approve a fresh Stage 4 run to verify the fix.`;
    }

    if (!reportStatus) {
      factoryDebuggingApplyReport.hidden = true;
      debuggingReportLists.innerHTML = "";
      return;
    }

    const isError = reportStatus === "partial_failure" || reportStatus === "failed";
    factoryDebuggingApplyReport.className = `coding-apply-report ${isError ? "report-error" : "report-success"}`;
    if (debuggingReportTitle) {
      debuggingReportTitle.textContent = isError
        ? "Repair Application Report (Incomplete)"
        : "Approved Repair Applied";
    }
    debuggingReportBadge.className = `stage-status-pill status-${reportStatus.replace(/_/g, "-")}`;
    debuggingReportBadge.textContent = formatCodingTaskStatusLabel(reportStatus);
    debuggingReportMessage.textContent = reportMessage;

    debuggingReportLists.innerHTML = "";
    if (applied.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Written Repair Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      applied.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path} (${f.operation || f.change_type}, ${formatBytes(f.bytes_written || 0)})`;
        ul.appendChild(li);
      });
      debuggingReportLists.appendChild(strong);
      debuggingReportLists.appendChild(ul);
    }
    if (failed.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Failed Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      failed.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path}: ${f.error || "Write failed"}`;
        ul.appendChild(li);
      });
      debuggingReportLists.appendChild(strong);
      debuggingReportLists.appendChild(ul);
    }
    if (skipped.length > 0) {
      const strong = document.createElement("strong");
      strong.textContent = "Skipped Files:";
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      skipped.forEach((path) => {
        const li = document.createElement("li");
        li.textContent = path;
        ul.appendChild(li);
      });
      debuggingReportLists.appendChild(strong);
      debuggingReportLists.appendChild(ul);
    }

    factoryDebuggingApplyReport.hidden = false;
  }

  function renderDebuggingSection(p) {
    const elig = getDebuggingEligibility(p);
    const ds = p.debugging_state || {};
    const diag = ds.current_diagnosis || null;
    const pendingRepair = ds.pending_repair_proposal || null;
    const effectiveStatus =
      ds.status && ds.status !== "unavailable"
        ? ds.status
        : elig.eligible
          ? "ready_to_investigate"
          : "unavailable";

    if (factoryDebuggingStatusBadge) {
      factoryDebuggingStatusBadge.className = `stage-status-pill status-${effectiveStatus.replace(/_/g, "-")}`;
      factoryDebuggingStatusBadge.textContent = formatDebuggingStatusLabel(effectiveStatus);
    }

    if (factoryDebuggingMeta) {
      if (effectiveStatus === "repair_applied") {
        factoryDebuggingMeta.textContent =
          "Repair written safely. Run Stage 4 tests again to verify whether the issue is resolved.";
      } else if (elig.eligible && p.testing_state && p.testing_state.last_run) {
        const lr = p.testing_state.last_run;
        factoryDebuggingMeta.textContent = `Eligible Run: ${lr.run_id} (${lr.status}, exit code ${lr.exit_code ?? "n/a"})`;
      } else {
        factoryDebuggingMeta.textContent = elig.reason;
      }
    }

    if (factoryInvestigateFailureBtn) {
      factoryInvestigateFailureBtn.hidden = !elig.eligible;
      factoryInvestigateFailureBtn.disabled = isFactoryBusy || !elig.eligible;
      factoryInvestigateFailureBtn.textContent = diag
        ? "Re-investigate Failure"
        : "Investigate Failure";
    }

    const hasStaleDebug =
      Boolean(ds.stale) ||
      Boolean(diag && diag.stale) ||
      Boolean(pendingRepair && (pendingRepair.stale || pendingRepair.status === "stale"));
    if (factoryDebuggingStaleBanner && factoryDebuggingStaleText) {
      if (effectiveStatus === "stale" || hasStaleDebug) {
        factoryDebuggingStaleText.textContent =
          ds.stale_reason ||
          (diag && diag.stale_reason) ||
          (pendingRepair && pendingRepair.stale_reason) ||
          "Requirements, design, or workspace files changed after this diagnosis. Run Stage 4 tests before investigating again.";
        factoryDebuggingStaleBanner.hidden = false;
      } else {
        factoryDebuggingStaleText.textContent = "";
        factoryDebuggingStaleBanner.hidden = true;
      }
    }

    if (factoryDebuggingRetestBanner) {
      factoryDebuggingRetestBanner.hidden = effectiveStatus !== "repair_applied";
    }

    const showBody = Boolean(
      elig.eligible ||
        diag ||
        pendingRepair ||
        effectiveStatus === "repair_applied" ||
        effectiveStatus === "partial_failure" ||
        effectiveStatus === "failed"
    );

    if (!showBody) {
      if (factoryDebuggingLocked) factoryDebuggingLocked.hidden = false;
      if (factoryDebuggingLockedText) factoryDebuggingLockedText.textContent = elig.reason;
      if (factoryDebuggingUnlocked) factoryDebuggingUnlocked.hidden = true;
      return;
    }

    if (factoryDebuggingLocked) factoryDebuggingLocked.hidden = true;
    if (factoryDebuggingUnlocked) factoryDebuggingUnlocked.hidden = false;

    const lastRun = p.testing_state ? p.testing_state.last_run : null;
    if (debuggingRunStatusBadge && lastRun) {
      const lrSt = (lastRun.stale ? "stale" : lastRun.status || "failed").replace(/_/g, "-");
      debuggingRunStatusBadge.className = `stage-status-pill status-${lrSt}`;
      debuggingRunStatusBadge.textContent = lastRun.stale
        ? `Previous Run (${lastRun.status}) — Stale`
        : formatTestingStatusLabel(lastRun.status);
    }
    if (debuggingRunEvidenceMeta && lastRun) {
      const durationSec = ((lastRun.duration_ms || 0) / 1000).toFixed(2);
      debuggingRunEvidenceMeta.textContent = `Run ${lastRun.run_id} • Dir: ${lastRun.working_dir} • Exit Code: ${lastRun.exit_code ?? "n/a"} • ${durationSec}s`;
    }
    if (debuggingRunCommandLabel) {
      debuggingRunCommandLabel.textContent = lastRun
        ? lastRun.command_display || ""
        : diag
          ? diag.test_command_display || ""
          : "";
    }
    if (debuggingTestOutputCode) {
      debuggingTestOutputCode.textContent = lastRun
        ? formatTestRunCombinedOutput(lastRun)
        : diag
          ? diag.test_output_excerpt || "(No captured output)"
          : "(No saved output)";
    }

    const plan = p.testing_state ? p.testing_state.current_plan : null;
    if (debuggingFocusCasesBlock && debuggingFocusCasesList) {
      const cases = plan && Array.isArray(plan.test_cases) ? plan.test_cases : [];
      if (elig.eligible && cases.length > 0) {
        debuggingFocusCasesList.innerHTML = "";
        cases.forEach((tc) => {
          const label = document.createElement("label");
          label.className = "debugging-focus-item";
          const checkbox = document.createElement("input");
          checkbox.type = "checkbox";
          checkbox.value = tc.id;
          checkbox.checked = selectedDebuggingFocusCases.has(tc.id);
          checkbox.addEventListener("change", () => {
            if (checkbox.checked) selectedDebuggingFocusCases.add(tc.id);
            else selectedDebuggingFocusCases.delete(tc.id);
          });
          const textSpan = document.createElement("span");
          textSpan.textContent = `${tc.id}: ${tc.title} (${tc.test_type}, ${tc.requirement_or_task_ref})`;
          label.appendChild(checkbox);
          label.appendChild(textSpan);
          debuggingFocusCasesList.appendChild(label);
        });
        debuggingFocusCasesBlock.hidden = false;
      } else {
        debuggingFocusCasesList.innerHTML = "";
        debuggingFocusCasesBlock.hidden = true;
      }
    }

    if (!diag) {
      if (factoryDebuggingDiagnosisPanel) factoryDebuggingDiagnosisPanel.hidden = true;
    } else {
      if (factoryDebuggingDiagnosisPanel) factoryDebuggingDiagnosisPanel.hidden = false;
      if (debuggingDiagnosisHeading) {
        debuggingDiagnosisHeading.textContent = `Debugging Diagnosis (${diag.run_id})`;
      }
      if (debuggingDiagnosisBadge) {
        debuggingDiagnosisBadge.className = `stage-status-pill status-${diag.stale ? "stale" : "diagnosis-ready"}`;
        debuggingDiagnosisBadge.textContent = diag.stale ? "Diagnosis Stale" : "Interpretation & Plan";
      }
      if (debuggingDiagnosisMeta) {
        debuggingDiagnosisMeta.textContent = `Diagnosis ${diag.diagnosis_id} • Investigated ${formatIsoTimestamp(diag.created_at)}`;
      }
      if (debuggingProblemSummary) debuggingProblemSummary.textContent = diag.problem_summary || "";
      populateUlList(debuggingEvidenceList, diag.observed_evidence, "No evidence items recorded.");

      if (debuggingHypothesesList) {
        debuggingHypothesesList.innerHTML = "";
        const hyps = Array.isArray(diag.likely_cause_hypotheses) ? diag.likely_cause_hypotheses : [];
        hyps.forEach((h) => {
          const card = document.createElement("div");
          card.className = "debugging-hypothesis-card";

          const hdr = document.createElement("div");
          hdr.className = "debugging-hypothesis-header";

          const titleSpan = document.createElement("span");
          titleSpan.className = "debugging-hypothesis-title";
          titleSpan.textContent = h.hypothesis || "";

          const badgesDiv = document.createElement("div");
          badgesDiv.className = "testing-case-badges";

          const proofPill = document.createElement("span");
          proofPill.className = `stage-status-pill status-${h.is_proven ? "proven" : "hypothesis"}`;
          proofPill.textContent = h.is_proven ? "Confirmed by Evidence" : "Hypothesis (Not Proven)";

          const confPill = document.createElement("span");
          confPill.className = "stage-status-pill status-planned";
          confPill.textContent = `Confidence: ${h.confidence || "medium"}`;

          badgesDiv.appendChild(proofPill);
          badgesDiv.appendChild(confPill);
          hdr.appendChild(titleSpan);
          hdr.appendChild(badgesDiv);

          const basisP = document.createElement("p");
          basisP.className = "debugging-hypothesis-basis";
          basisP.textContent = `Basis: ${h.basis || ""}`;

          card.appendChild(hdr);
          card.appendChild(basisP);
          debuggingHypothesesList.appendChild(card);
        });
      }

      populateUlList(
        debuggingAffectedFiles,
        diag.affected_files,
        "No specific affected file confirmed yet."
      );

      const traceItems = [];
      (Array.isArray(diag.linked_requirement_refs) ? diag.linked_requirement_refs : []).forEach((r) => {
        traceItems.push(`Requirement: ${r}`);
      });
      (Array.isArray(diag.linked_task_ids) ? diag.linked_task_ids : []).forEach((t) => {
        traceItems.push(`Task: ${t}`);
      });
      (Array.isArray(diag.linked_test_case_ids) ? diag.linked_test_case_ids : []).forEach((tc) => {
        traceItems.push(`Test Case: ${tc}`);
      });
      populateUlList(debuggingTraceLinks, traceItems, "No direct requirement/task links recorded.");

      if (debuggingContextBlock && debuggingContextFiles) {
        const ctxFiles = Array.isArray(diag.context_files_read) ? diag.context_files_read : [];
        if (ctxFiles.length > 0) {
          populateUlList(debuggingContextFiles, ctxFiles, "");
          debuggingContextBlock.hidden = false;
        } else {
          debuggingContextFiles.innerHTML = "";
          debuggingContextBlock.hidden = true;
        }
      }

      if (debuggingRecommendedRepair) {
        debuggingRecommendedRepair.textContent = diag.recommended_repair || "";
      }

      if (debuggingVerificationSteps) {
        debuggingVerificationSteps.innerHTML = "";
        const steps = Array.isArray(diag.verification_steps) ? diag.verification_steps : [];
        steps.forEach((step) => {
          const li = document.createElement("li");
          li.textContent = step;
          debuggingVerificationSteps.appendChild(li);
        });
      }

      if (debuggingConfidenceBlock && debuggingConfidenceNotes) {
        const notes = Array.isArray(diag.confidence_notes) ? diag.confidence_notes : [];
        if (notes.length > 0) {
          populateUlList(debuggingConfidenceNotes, notes, "");
          debuggingConfidenceBlock.hidden = false;
        } else {
          debuggingConfidenceNotes.innerHTML = "";
          debuggingConfidenceBlock.hidden = true;
        }
      }
    }

    renderDebuggingApplyReport(ds);

    if (!pendingRepair) {
      if (factoryDebuggingProposalPanel) factoryDebuggingProposalPanel.hidden = true;
    } else {
      if (factoryDebuggingProposalPanel) factoryDebuggingProposalPanel.hidden = false;
      const repStale = Boolean(ds.stale || pendingRepair.stale || pendingRepair.status === "stale");
      const repCancelled = pendingRepair.status === "cancelled";

      if (debuggingProposalHeading) {
        debuggingProposalHeading.textContent = `Proposed Repair Changes (${pendingRepair.proposal_id})`;
      }
      if (debuggingProposalStatusBadge) {
        const badgeKey = repStale
          ? "stale"
          : repCancelled
            ? "repair-cancelled"
            : (pendingRepair.status || "pending_review").replace(/_/g, "-");
        debuggingProposalStatusBadge.className = `stage-status-pill status-${badgeKey === "pending-review" ? "proposal-ready" : badgeKey}`;
        debuggingProposalStatusBadge.textContent = repStale
          ? "Stale — Cannot Apply"
          : repCancelled
            ? "Cancelled — No Files Changed"
            : pendingRepair.status === "pending_review"
              ? "Pending Review"
              : formatCodingTaskStatusLabel(pendingRepair.status);
      }
      if (debuggingProposalMeta) {
        debuggingProposalMeta.textContent = `Diagnosis ${pendingRepair.diagnosis_id} • Run ${pendingRepair.run_id} • Prepared ${formatIsoTimestamp(pendingRepair.created_at)}`;
      }
      if (debuggingProposalApproach) {
        debuggingProposalApproach.textContent = pendingRepair.approach_summary || "";
      }
      renderProposedFilesCards(debuggingProposalFilesList, pendingRepair.files);

      if (debuggingProposalNotesBlock && debuggingProposalNotes) {
        const notes = Array.isArray(pendingRepair.notes) ? pendingRepair.notes : [];
        if (notes.length > 0) {
          populateUlList(debuggingProposalNotes, notes, "");
          debuggingProposalNotesBlock.hidden = false;
        } else {
          debuggingProposalNotes.innerHTML = "";
          debuggingProposalNotesBlock.hidden = true;
        }
      }

      if (factoryCancelRepairBtn) {
        factoryCancelRepairBtn.disabled =
          isFactoryBusy || pendingRepair.status === "applied" || pendingRepair.status === "cancelled";
      }
      if (factoryApplyRepairBtn) {
        const canApplyRepair =
          !isFactoryBusy &&
          p.requirements_approved &&
          p.design_approved &&
          !p.design_stale &&
          !repStale &&
          pendingRepair.status === "pending_review";
        factoryApplyRepairBtn.disabled = !canApplyRepair;
        factoryApplyRepairBtn.textContent = repStale
          ? "Cannot Apply (Stale)"
          : repCancelled
            ? "Cancelled"
            : "Approve & Apply Repair";
      }
    }
  }

  function getDocumentationEligibility(p) {
    if (!p) {
      return { eligible: false, reason: "Select a project first." };
    }
    if (!p.requirements_approved || p.requirements_status !== "approved" || !p.requirements) {
      return { eligible: false, reason: "Requirements must be approved before generating documentation." };
    }
    if (!p.design_approved || p.design_status !== "approved" || p.design_stale || !p.design) {
      return { eligible: false, reason: "Design must be approved and non-stale before generating documentation." };
    }
    return { eligible: true, reason: "Approved project specifications are ready for Documentation." };
  }

  function renderDocumentationApplyReport(docState) {
    if (
      !factoryDocApplyReport ||
      !docReportBadge ||
      !docReportMessage ||
      !docReportLists
    ) {
      return;
    }

    const applied = docState && Array.isArray(docState.applied_files) ? docState.applied_files : [];
    const failed = docState && Array.isArray(docState.failed_files) ? docState.failed_files : [];
    const skipped = docState && Array.isArray(docState.skipped_files) ? docState.skipped_files : [];
    const pending = docState ? docState.pending_proposal : null;
    const lastError = docState ? docState.last_error : null;
    const savedPath = docState ? docState.saved_document_path : null;

    let reportStatus = null;
    let reportMessage = "";

    if (pending && (pending.status === "partial_failure" || pending.status === "failed")) {
      reportStatus = pending.status;
      reportMessage = lastError || "Saving documentation failed.";
    } else if (failed.length > 0) {
      reportStatus = applied.length > 0 ? "partial_failure" : "failed";
      reportMessage = lastError || "Saving documentation failed.";
    } else if (docState && docState.status === "applied" && savedPath) {
      reportStatus = "applied";
      reportMessage = `Approved documentation saved to '${savedPath}'${docState.saved_at ? ` at ${formatIsoTimestamp(docState.saved_at)}` : ""}.`;
    } else if (docState && docState.status === "stale" && savedPath) {
      reportStatus = "stale";
      reportMessage = docState.stale_reason || `Previously saved documentation '${savedPath}' is now stale.`;
    }

    if (!reportStatus) {
      factoryDocApplyReport.hidden = true;
      docReportLists.innerHTML = "";
      if (docOpenInWorkspaceBtn) docOpenInWorkspaceBtn.hidden = true;
      return;
    }

    const isError = reportStatus === "partial_failure" || reportStatus === "failed";
    factoryDocApplyReport.className = `coding-apply-report ${isError ? "report-error" : "report-success"}`;
    if (docReportTitle) {
      docReportTitle.textContent = isError
        ? "Documentation Save Failed"
        : reportStatus === "stale"
          ? "Saved Documentation Now Stale"
          : "Approved Documentation Saved";
    }
    docReportBadge.className = `stage-status-pill status-${reportStatus === "applied" ? "approved" : reportStatus.replace(/_/g, "-")}`;
    docReportBadge.textContent =
      reportStatus === "applied"
        ? "Saved ✓"
        : reportStatus === "stale"
          ? "Stale"
          : formatCodingTaskStatusLabel(reportStatus);
    docReportMessage.textContent = reportMessage;

    docReportLists.innerHTML = "";
    if (applied.length > 0) {
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      applied.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path} (${f.operation || f.change_type}, ${formatBytes(f.bytes_written || 0)})`;
        ul.appendChild(li);
      });
      docReportLists.appendChild(ul);
    }
    if (failed.length > 0) {
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      failed.forEach((f) => {
        const li = document.createElement("li");
        li.textContent = `${f.path}: ${f.error || "Write failed"}`;
        ul.appendChild(li);
      });
      docReportLists.appendChild(ul);
    }
    if (skipped.length > 0) {
      const ul = document.createElement("ul");
      ul.className = "req-list coding-mono-list";
      skipped.forEach((path) => {
        const li = document.createElement("li");
        li.textContent = `Skipped: ${path}`;
        ul.appendChild(li);
      });
      docReportLists.appendChild(ul);
    }

    if (docOpenInWorkspaceBtn) {
      docOpenInWorkspaceBtn.hidden = !savedPath;
    }
    factoryDocApplyReport.hidden = false;
  }

  function renderDocumentationSection(p) {
    if (factoryDocEditForm) factoryDocEditForm.hidden = true;
    if (docProposalViewBody) docProposalViewBody.hidden = false;

    const elig = getDocumentationEligibility(p);
    const docState = p && p.documentation_state ? p.documentation_state : {};
    const pendingDoc = docState.pending_proposal || null;
    const docStale = Boolean(
      docState.stale || (pendingDoc && (pendingDoc.stale || pendingDoc.status === "stale"))
    );
    const effectiveStatus = !elig.eligible
      ? "blocked"
      : docStale
        ? "stale"
        : pendingDoc && pendingDoc.status === "pending_review"
          ? "awaiting_approval"
          : docState.status || "not_started";

    if (docTargetPathInput && p && docTargetPathSyncedProjectId !== p.id) {
      docTargetPathInput.value =
        (pendingDoc && pendingDoc.target_path) ||
        docState.saved_document_path ||
        "README.md";
      docTargetPathSyncedProjectId = p.id;
    }

    if (factoryDocStatusBadge) {
      const badgeKey =
        effectiveStatus === "blocked"
          ? "not-generated"
          : effectiveStatus === "applied"
            ? "approved"
            : effectiveStatus.replace(/_/g, "-");
      factoryDocStatusBadge.className = `stage-status-pill status-${badgeKey}`;
      factoryDocStatusBadge.textContent = formatDocumentationStatusLabel(effectiveStatus);
    }

    if (factoryDocMeta) {
      if (!elig.eligible) {
        factoryDocMeta.textContent = elig.reason;
      } else if (docState.saved_document_path && effectiveStatus === "applied") {
        factoryDocMeta.textContent = `Saved File: ${docState.saved_document_path}`;
      } else if (pendingDoc) {
        factoryDocMeta.textContent = `Draft ${pendingDoc.proposal_id} targeting '${pendingDoc.target_path}'`;
      } else {
        factoryDocMeta.textContent = elig.reason;
      }
    }

    if (factoryGenerateDocBtn) {
      factoryGenerateDocBtn.disabled = isFactoryBusy || !elig.eligible;
      factoryGenerateDocBtn.textContent =
        pendingDoc || docState.saved_document_path
          ? "Regenerate Documentation"
          : "Generate Documentation";
    }
    if (docTargetPathInput) {
      docTargetPathInput.disabled = isFactoryBusy || !elig.eligible;
    }

    if (factoryDocStaleBanner && factoryDocStaleText) {
      if (effectiveStatus === "stale" || docStale) {
        factoryDocStaleText.textContent =
          docState.stale_reason ||
          (pendingDoc && pendingDoc.stale_reason) ||
          "Upstream requirements, design, workspace files, test runs, or debugging outcomes changed. Regenerate documentation before saving.";
        factoryDocStaleBanner.hidden = false;
      } else {
        factoryDocStaleText.textContent = "";
        factoryDocStaleBanner.hidden = true;
      }
    }

    if (!elig.eligible && !pendingDoc && !docState.saved_document_path) {
      if (factoryDocLocked) factoryDocLocked.hidden = false;
      if (factoryDocLockedText) factoryDocLockedText.textContent = elig.reason;
      if (factoryDocUnlocked) factoryDocUnlocked.hidden = true;
      return;
    }

    if (factoryDocLocked) factoryDocLocked.hidden = true;
    if (factoryDocUnlocked) factoryDocUnlocked.hidden = false;

    renderDocumentationApplyReport(docState);

    if (!pendingDoc) {
      if (factoryDocProposalPanel) factoryDocProposalPanel.hidden = true;
      if (factoryDocEmpty) {
        factoryDocEmpty.hidden = Boolean(docState.status === "applied" && docState.saved_document_path);
      }
      return;
    }

    if (factoryDocEmpty) factoryDocEmpty.hidden = true;
    if (factoryDocProposalPanel) factoryDocProposalPanel.hidden = false;

    const repStale = Boolean(docStale || pendingDoc.stale || pendingDoc.status === "stale");
    if (docProposalHeading) {
      docProposalHeading.textContent = pendingDoc.title || `Documentation Draft (${pendingDoc.proposal_id})`;
    }
    if (docProposalStatusBadge) {
      const pKey = repStale
        ? "stale"
        : pendingDoc.status === "pending_review"
          ? "proposal-ready"
          : (pendingDoc.status || "pending_review").replace(/_/g, "-");
      docProposalStatusBadge.className = `stage-status-pill status-${pKey}`;
      docProposalStatusBadge.textContent = repStale
        ? "Stale — Regenerate Before Saving"
        : pendingDoc.status === "pending_review"
          ? "Pending Review"
          : formatCodingTaskStatusLabel(pendingDoc.status);
    }
    if (docProposalMeta) {
      docProposalMeta.textContent = `Draft ${pendingDoc.proposal_id} • Updated ${formatIsoTimestamp(pendingDoc.updated_at)}`;
    }
    if (docProposalTargetPath) {
      docProposalTargetPath.textContent = pendingDoc.target_path || "README.md";
    }
    if (docProposalOpBadge) {
      const isUpd = pendingDoc.change_type === "update";
      docProposalOpBadge.className = `stage-status-pill status-${isUpd ? "draft" : "planned"}`;
      docProposalOpBadge.textContent = isUpd ? "Overwrite Existing File" : "Create New File";
    }

    if (docContextBlock && docContextFiles) {
      const ctx = Array.isArray(pendingDoc.context_files_read) ? pendingDoc.context_files_read : [];
      if (ctx.length > 0) {
        populateUlList(docContextFiles, ctx, "");
        docContextBlock.hidden = false;
      } else {
        docContextFiles.innerHTML = "";
        docContextBlock.hidden = true;
      }
    }

    if (docVerifiedSetupBlock && docVerifiedSetupFiles) {
      const vFiles = Array.isArray(pendingDoc.setup_verified_from_files)
        ? pendingDoc.setup_verified_from_files
        : [];
      if (vFiles.length > 0) {
        populateUlList(docVerifiedSetupFiles, vFiles, "");
        docVerifiedSetupBlock.hidden = false;
      } else {
        docVerifiedSetupFiles.innerHTML = "";
        docVerifiedSetupBlock.hidden = true;
      }
    }

    if (docUnconfirmedNotesBlock && docUnconfirmedNotes) {
      const uNotes = Array.isArray(pendingDoc.unconfirmed_commands_notes)
        ? pendingDoc.unconfirmed_commands_notes
        : [];
      if (uNotes.length > 0) {
        populateUlList(docUnconfirmedNotes, uNotes, "");
        docUnconfirmedNotesBlock.hidden = false;
      } else {
        docUnconfirmedNotes.innerHTML = "";
        docUnconfirmedNotesBlock.hidden = true;
      }
    }

    if (docTraceBlock && docTraceLinks) {
      const traces = [];
      (Array.isArray(pendingDoc.referenced_requirements) ? pendingDoc.referenced_requirements : []).forEach((r) => {
        traces.push(`Requirement: ${r}`);
      });
      (Array.isArray(pendingDoc.referenced_task_ids) ? pendingDoc.referenced_task_ids : []).forEach((t) => {
        traces.push(`Task: ${t}`);
      });
      if (pendingDoc.referenced_test_run_id) {
        traces.push(`Test Run: ${pendingDoc.referenced_test_run_id}`);
      }
      if (pendingDoc.referenced_debugging_diagnosis_id) {
        traces.push(`Debugging Diagnosis: ${pendingDoc.referenced_debugging_diagnosis_id}`);
      }
      if (traces.length > 0) {
        populateUlList(docTraceLinks, traces, "");
        docTraceBlock.hidden = false;
      } else {
        docTraceLinks.innerHTML = "";
        docTraceBlock.hidden = true;
      }
    }

    if (docProposalSummary) docProposalSummary.textContent = pendingDoc.summary || "";
    if (docProposalContentPreview) docProposalContentPreview.textContent = pendingDoc.markdown_content || "";

    if (factoryEditDocBtn) {
      factoryEditDocBtn.disabled =
        isFactoryBusy || !elig.eligible || repStale || pendingDoc.status !== "pending_review";
    }
    if (factoryCancelDocBtn) {
      factoryCancelDocBtn.disabled =
        isFactoryBusy || pendingDoc.status === "applied" || pendingDoc.status === "cancelled";
    }
    if (factoryApplyDocBtn) {
      factoryApplyDocBtn.disabled =
        isFactoryBusy || !elig.eligible || repStale || pendingDoc.status !== "pending_review";
      factoryApplyDocBtn.textContent = repStale
        ? "Cannot Save (Stale)"
        : "Approve & Save Documentation";
    }
  }

  async function loadFactoryProjects(silent = false) {
    if (!silent) {
      hideFactoryError();
      showFactoryLoading("Loading saved Factory projects...");
    }

    try {
      const response = await fetch("/factory/projects", {
        headers: { "Accept": "application/json" },
      });

      if (!response.ok) {
        let detail = `Failed to load projects (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) detail = errData.detail;
        } catch { }
        throw new Error(detail);
      }

      const data = await response.json();
      factoryProjects = Array.isArray(data.projects) ? data.projects : [];

      if (!activeFactoryProjectId) {
        try {
          const savedProjId = localStorage.getItem(STORAGE_KEYS.ACTIVE_FACTORY_PROJECT);
          if (savedProjId && factoryProjects.some((p) => p.id === savedProjId)) {
            activeFactoryProjectId = savedProjId;
          }
        } catch { }
      } else if (!factoryProjects.some((p) => p.id === activeFactoryProjectId)) {
        activeFactoryProjectId = null;
        activeFactoryProject = null;
      }

      renderFactoryProjectsList();

      if (!silent) {
        if (activeFactoryProjectId) {
          await openFactoryProject(activeFactoryProjectId, false);
        } else {
          if (factoryCreatePanel && factoryCreatePanel.hidden) {
            if (factoryEmptySelection) factoryEmptySelection.hidden = false;
            if (factoryProjectDetail) factoryProjectDetail.hidden = true;
          }
        }
      }
    } catch (err) {
      console.error("Factory projects list error:", err);
      if (!silent) {
        showFactoryError(err.message || "Could not load Factory projects.");
      }
    } finally {
      if (!silent) hideFactoryLoading();
    }
  }

  async function openFactoryProject(projectId, clearAlerts = true) {
    if (!projectId || isFactoryBusy) return;
    if (clearAlerts) {
      hideFactoryError();
      hideFactorySuccess();
    }
    showFactoryLoading("Opening project...");

    try {
      const response = await fetch(`/factory/projects/${encodeURIComponent(projectId)}`, {
        headers: { "Accept": "application/json" },
      });

      if (!response.ok) {
        let detail = `Could not open project (${response.status})`;
        try {
          const errData = await response.json();
          if (errData && errData.detail) detail = errData.detail;
        } catch { }
        throw new Error(detail);
      }

      activeFactoryProject = await response.json();
      activeFactoryProjectId = activeFactoryProject.id;
      selectedDebuggingFocusCases.clear();
      docTargetPathSyncedProjectId = null;
      testingPresetsProjectId = null;
      testingPresetsState = null;
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      try {
        localStorage.setItem(STORAGE_KEYS.ACTIVE_FACTORY_PROJECT, activeFactoryProjectId);
      } catch { }

      renderFactoryProjectsList();
      renderActiveFactoryProject();
    } catch (err) {
      console.error("Open Factory project error:", err);
      showFactoryError(err.message || "Failed to load project details.");
    } finally {
      hideFactoryLoading();
    }
  }

  function showCreateFactoryProjectForm() {
    hideFactoryError();
    hideFactorySuccess();
    if (factoryEmptySelection) factoryEmptySelection.hidden = true;
    if (factoryProjectDetail) factoryProjectDetail.hidden = true;
    if (factoryCreatePanel) factoryCreatePanel.hidden = false;
    if (factoryNameInput) {
      factoryNameInput.value = "";
      factoryNameInput.focus();
    }
    if (factoryIdeaInput) factoryIdeaInput.value = "";
  }

  if (factoryNewProjectBtn) factoryNewProjectBtn.addEventListener("click", showCreateFactoryProjectForm);
  if (factoryStartProjectBtn) factoryStartProjectBtn.addEventListener("click", showCreateFactoryProjectForm);
  if (factoryRefreshBtn) factoryRefreshBtn.addEventListener("click", () => loadFactoryProjects(false));

  if (factoryCreateCancelBtn) {
    factoryCreateCancelBtn.addEventListener("click", () => {
      if (factoryCreatePanel) factoryCreatePanel.hidden = true;
      renderActiveFactoryProject();
    });
  }

  if (factoryCreateForm) {
    factoryCreateForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (isFactoryBusy) return;

      const name = factoryNameInput ? factoryNameInput.value.trim() : "";
      const idea = factoryIdeaInput ? factoryIdeaInput.value.trim() : "";

      if (!name || !idea) {
        showFactoryError("Please provide both a project name and a software idea.");
        return;
      }

      setFactoryControlsBusy(true);
      showFactoryLoading("Creating project...");
      hideFactoryError();
      hideFactorySuccess();

      try {
        const response = await fetch("/factory/projects", {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
          },
          body: JSON.stringify({ name, idea }),
        });

        if (!response.ok) {
          let detail = `Failed to create project (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        const created = await response.json();
        activeFactoryProject = created;
        activeFactoryProjectId = created.id;
        try {
          localStorage.setItem(STORAGE_KEYS.ACTIVE_FACTORY_PROJECT, activeFactoryProjectId);
        } catch { }

        if (factoryCreatePanel) factoryCreatePanel.hidden = true;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(`Project '${created.name}' created. Click 'Generate Requirements Draft' to begin.`);
      } catch (err) {
        console.error("Create Factory project error:", err);
        showFactoryError(err.message || "Failed to create project.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Idea Inline Editing
  if (factoryEditIdeaBtn) {
    factoryEditIdeaBtn.addEventListener("click", () => {
      if (!activeFactoryProject) return;
      if (factoryDetailIdeaText) factoryDetailIdeaText.hidden = true;
      if (factoryEditIdeaBtn) factoryEditIdeaBtn.hidden = true;
      if (factoryDetailIdeaInput) {
        factoryDetailIdeaInput.value = activeFactoryProject.idea || "";
        factoryDetailIdeaInput.focus();
      }
      if (factoryDetailIdeaEditor) factoryDetailIdeaEditor.hidden = false;
    });
  }

  if (factoryCancelIdeaBtn) {
    factoryCancelIdeaBtn.addEventListener("click", () => {
      if (factoryDetailIdeaEditor) factoryDetailIdeaEditor.hidden = true;
      if (factoryDetailIdeaText) factoryDetailIdeaText.hidden = false;
      if (factoryEditIdeaBtn) factoryEditIdeaBtn.hidden = false;
    });
  }

  if (factorySaveIdeaBtn) {
    factorySaveIdeaBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;
      const newIdea = factoryDetailIdeaInput ? factoryDetailIdeaInput.value.trim() : "";
      if (!newIdea) {
        showFactoryError("Software idea cannot be empty.");
        return;
      }

      setFactoryControlsBusy(true);
      showFactoryLoading("Saving updated idea...");

      try {
        const response = await fetch(`/factory/projects/${encodeURIComponent(activeFactoryProject.id)}`, {
          method: "PUT",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
          },
          body: JSON.stringify({ idea: newIdea }),
        });

        if (!response.ok) {
          let detail = `Failed to update idea (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Project idea saved.");
      } catch (err) {
        showFactoryError(err.message || "Could not save project idea.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Generate Requirements Draft
  if (factoryGenerateBtn) {
    factoryGenerateBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Requirements Analyst is analyzing your software idea...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/requirements/generate`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ idea: activeFactoryProject.idea }),
          }
        );

        if (!response.ok) {
          let detail = `Requirements generation failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Requirements draft generated. Review, edit if needed, and approve when ready.");
      } catch (err) {
        console.error("Requirements generation error:", err);
        showFactoryError(err.message || "Failed to generate requirements draft.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Edit Requirements Draft
  if (factoryEditReqBtn) {
    factoryEditReqBtn.addEventListener("click", () => {
      if (!activeFactoryProject || !activeFactoryProject.requirements) return;
      hideFactoryError();
      hideFactorySuccess();

      const req = activeFactoryProject.requirements;
      if (reqEditProblem) reqEditProblem.value = req.problem_statement || "";
      if (reqEditUsers) reqEditUsers.value = (req.intended_users || []).join("\n");
      if (reqEditFunctional) reqEditFunctional.value = (req.functional_requirements || []).join("\n");
      if (reqEditNonFunctional) reqEditNonFunctional.value = (req.non_functional_requirements || []).join("\n");
      if (reqEditAssumptions) reqEditAssumptions.value = (req.assumptions || []).join("\n");
      if (reqEditQuestions) reqEditQuestions.value = (req.open_questions || []).join("\n");

      if (factoryReqView) factoryReqView.hidden = true;
      if (factoryEditReqBtn) factoryEditReqBtn.hidden = true;
      if (factoryApproveBtn) factoryApproveBtn.hidden = true;
      if (factoryReqEditForm) factoryReqEditForm.hidden = false;
      if (reqEditProblem) reqEditProblem.focus();
    });
  }

  if (factoryCancelEditBtn) {
    factoryCancelEditBtn.addEventListener("click", () => {
      if (factoryReqEditForm) factoryReqEditForm.hidden = true;
      renderActiveFactoryProject();
    });
  }

  function parseTextareaLines(el) {
    if (!el) return [];
    return el.value
      .split(/\r?\n/)
      .map((line) => line.trim())
      .filter((line) => line.length > 0);
  }

  if (factoryReqEditForm) {
    factoryReqEditForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!activeFactoryProject || isFactoryBusy) return;

      const problemStatement = reqEditProblem ? reqEditProblem.value.trim() : "";
      const intendedUsers = parseTextareaLines(reqEditUsers);
      const functionalReqs = parseTextareaLines(reqEditFunctional);
      const nonFunctionalReqs = parseTextareaLines(reqEditNonFunctional);
      const assumptions = parseTextareaLines(reqEditAssumptions);
      const openQuestions = parseTextareaLines(reqEditQuestions);

      if (!problemStatement) {
        showFactoryError("Problem statement cannot be empty.");
        return;
      }
      if (intendedUsers.length === 0) {
        showFactoryError("Please include at least one intended user.");
        return;
      }
      if (functionalReqs.length === 0) {
        showFactoryError("Please include at least one functional requirement.");
        return;
      }

      setFactoryControlsBusy(true);
      showFactoryLoading("Saving requirement edits...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/requirements`,
          {
            method: "PUT",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({
              problem_statement: problemStatement,
              intended_users: intendedUsers,
              functional_requirements: functionalReqs,
              non_functional_requirements: nonFunctionalReqs,
              assumptions: assumptions,
              open_questions: openQuestions,
            }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to save edits (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Requirements updated and saved as draft. Click 'Approve Requirements' to confirm.");
      } catch (err) {
        console.error("Save edited requirements error:", err);
        showFactoryError(err.message || "Failed to save edited requirements.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Explicitly Approve Requirements
  if (factoryApproveBtn) {
    factoryApproveBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || !activeFactoryProject.requirements || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Recording explicit approval...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/requirements/approve`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ approved: true }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to approve requirements (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Requirements for '${activeFactoryProject.name}' have been approved and saved. Design Stage is now unlocked.`
        );
      } catch (err) {
        console.error("Approve requirements error:", err);
        showFactoryError(err.message || "Failed to approve requirements.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Scroll to Requirements card from Stage 1 pipeline button
  if (factoryAdvanceRequirementsBtn) {
    factoryAdvanceRequirementsBtn.addEventListener("click", () => {
      if (!activeFactoryProject) return;
      if (factoryRequirementsCard && typeof factoryRequirementsCard.scrollIntoView === "function") {
        factoryRequirementsCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
    });
  }

  // Scroll cleanly to Design Proposal card from Stage 2 roadmap button
  if (factoryAdvanceDesignBtn) {
    factoryAdvanceDesignBtn.addEventListener("click", () => {
      if (!activeFactoryProject || !activeFactoryProject.requirements_approved) return;
      if (factoryDesignCard && typeof factoryDesignCard.scrollIntoView === "function") {
        factoryDesignCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (factoryGenerateDesignBtn && !factoryGenerateDesignBtn.disabled) {
        factoryGenerateDesignBtn.focus();
      }
    });
  }

  // Generate Design Proposal & Implementation Task Plan
  if (factoryGenerateDesignBtn) {
    factoryGenerateDesignBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || !activeFactoryProject.requirements_approved || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Design Agent is creating a design proposal and task plan from approved requirements...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/design/generate`,
          {
            method: "POST",
            headers: {
              "Accept": "application/json",
            },
          }
        );

        if (!response.ok) {
          let detail = `Design generation failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          "Design proposal and task plan generated. Review, edit if needed, and approve when ready."
        );
      } catch (err) {
        console.error("Design generation error:", err);
        showFactoryError(err.message || "Failed to generate design proposal.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  function addComponentEditorRow(name = "", responsibility = "") {
    if (!designEditComponentsList) return;
    const row = document.createElement("div");
    row.className = "design-edit-row";

    const top = document.createElement("div");
    top.className = "design-edit-row-top";

    const nameInput = document.createElement("input");
    nameInput.type = "text";
    nameInput.className = "factory-input design-comp-name-input";
    nameInput.placeholder = "Component name (e.g. API Server)";
    nameInput.maxLength = 200;
    nameInput.required = true;
    nameInput.value = name;

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "viewer-nav-btn";
    removeBtn.textContent = "Remove";
    removeBtn.addEventListener("click", () => {
      row.remove();
    });

    top.appendChild(nameInput);
    top.appendChild(removeBtn);

    const respInput = document.createElement("textarea");
    respInput.className = "factory-textarea design-comp-resp-input";
    respInput.rows = 2;
    respInput.placeholder = "Component responsibility";
    respInput.maxLength = 2000;
    respInput.required = true;
    respInput.value = responsibility;

    row.appendChild(top);
    row.appendChild(respInput);
    designEditComponentsList.appendChild(row);
  }

  function suggestNextTaskId() {
    if (!designEditTasksList) return "T1";
    const count = designEditTasksList.querySelectorAll(".design-edit-row").length;
    return `T${count + 1}`;
  }

  function addTaskEditorRow(task = {}) {
    if (!designEditTasksList) return;
    const row = document.createElement("div");
    row.className = "design-edit-row";

    const top = document.createElement("div");
    top.className = "design-edit-row-top";

    const idInput = document.createElement("input");
    idInput.type = "text";
    idInput.className = "factory-input design-task-id-input";
    idInput.placeholder = "Task ID (e.g. T1)";
    idInput.maxLength = 40;
    idInput.required = true;
    idInput.value = task.id || suggestNextTaskId();

    const depsInput = document.createElement("input");
    depsInput.type = "text";
    depsInput.className = "factory-input design-task-deps-input";
    depsInput.placeholder = "Dependencies (comma-separated task IDs, optional)";
    depsInput.value = Array.isArray(task.dependencies) ? task.dependencies.join(", ") : "";

    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "viewer-nav-btn";
    removeBtn.textContent = "Remove";
    removeBtn.addEventListener("click", () => {
      row.remove();
    });

    top.appendChild(idInput);
    top.appendChild(depsInput);
    top.appendChild(removeBtn);

    const descInput = document.createElement("input");
    descInput.type = "text";
    descInput.className = "factory-input design-task-desc-input";
    descInput.placeholder = "Task description";
    descInput.maxLength = 1500;
    descInput.required = true;
    descInput.value = task.description || "";

    const criteriaInput = document.createElement("textarea");
    criteriaInput.className = "factory-textarea design-task-criteria-input";
    criteriaInput.rows = 2;
    criteriaInput.placeholder = "Acceptance criteria (one per line)";
    criteriaInput.required = true;
    criteriaInput.value = Array.isArray(task.acceptance_criteria)
      ? task.acceptance_criteria.join("\n")
      : "";

    row.appendChild(top);
    row.appendChild(descInput);
    row.appendChild(criteriaInput);
    designEditTasksList.appendChild(row);
  }

  function parseDesignFormPayload() {
    const designSummary = designEditSummary ? designEditSummary.value.trim() : "";
    if (!designSummary) {
      throw new Error("Design summary cannot be empty.");
    }

    const components = [];
    if (designEditComponentsList) {
      const compRows = designEditComponentsList.querySelectorAll(".design-edit-row");
      compRows.forEach((row) => {
        const nameEl = row.querySelector(".design-comp-name-input");
        const respEl = row.querySelector(".design-comp-resp-input");
        const name = nameEl ? nameEl.value.trim() : "";
        const responsibility = respEl ? respEl.value.trim() : "";
        if (!name || !responsibility) {
          throw new Error("Each component must include both a name and a responsibility.");
        }
        components.push({ name, responsibility });
      });
    }
    if (components.length === 0) {
      throw new Error("Please include at least one proposed component.");
    }

    const dataFlow = parseTextareaLines(designEditDataFlow);
    if (dataFlow.length === 0) {
      throw new Error("Please include at least one data flow step.");
    }

    const tasks = [];
    if (designEditTasksList) {
      const taskRows = designEditTasksList.querySelectorAll(".design-edit-row");
      taskRows.forEach((row) => {
        const idEl = row.querySelector(".design-task-id-input");
        const depsEl = row.querySelector(".design-task-deps-input");
        const descEl = row.querySelector(".design-task-desc-input");
        const criteriaEl = row.querySelector(".design-task-criteria-input");

        const id = idEl ? idEl.value.trim() : "";
        const description = descEl ? descEl.value.trim() : "";
        const acceptanceCriteria = parseTextareaLines(criteriaEl);
        const rawDeps = depsEl ? depsEl.value : "";
        const dependencies = rawDeps
          .split(",")
          .map((item) => item.trim())
          .filter((item) => item.length > 0);

        if (!id || !description) {
          throw new Error("Each implementation task must have a non-empty ID and description.");
        }
        if (acceptanceCriteria.length === 0) {
          throw new Error(`Task '${id}' must include at least one acceptance criterion.`);
        }
        tasks.push({
          id,
          description,
          acceptance_criteria: acceptanceCriteria,
          dependencies,
        });
      });
    }
    if (tasks.length === 0) {
      throw new Error("Please include at least one implementation task.");
    }

    const mermaidRaw = designEditMermaid ? designEditMermaid.value.trim() : "";

    return {
      design_summary: designSummary,
      components,
      data_flow: dataFlow,
      implementation_tasks: tasks,
      risks: parseTextareaLines(designEditRisks),
      assumptions: parseTextareaLines(designEditAssumptions),
      decisions_requiring_review: parseTextareaLines(designEditDecisions),
      mermaid_diagram: mermaidRaw || null,
    };
  }

  if (designAddComponentBtn) {
    designAddComponentBtn.addEventListener("click", () => {
      addComponentEditorRow("", "");
    });
  }

  if (designAddTaskBtn) {
    designAddTaskBtn.addEventListener("click", () => {
      addTaskEditorRow({});
    });
  }

  if (factoryEditDesignBtn) {
    factoryEditDesignBtn.addEventListener("click", () => {
      if (!activeFactoryProject || !activeFactoryProject.design) return;
      hideFactoryError();
      hideFactorySuccess();

      const d = activeFactoryProject.design;
      if (designEditSummary) designEditSummary.value = d.design_summary || "";

      if (designEditComponentsList) {
        designEditComponentsList.innerHTML = "";
        const comps = Array.isArray(d.components) ? d.components : [];
        if (comps.length === 0) {
          addComponentEditorRow("", "");
        } else {
          comps.forEach((comp) => addComponentEditorRow(comp.name || "", comp.responsibility || ""));
        }
      }

      if (designEditDataFlow) designEditDataFlow.value = (d.data_flow || []).join("\n");

      if (designEditTasksList) {
        designEditTasksList.innerHTML = "";
        const tasks = Array.isArray(d.implementation_tasks) ? d.implementation_tasks : [];
        if (tasks.length === 0) {
          addTaskEditorRow({ id: "T1" });
        } else {
          tasks.forEach((task) => addTaskEditorRow(task));
        }
      }

      if (designEditRisks) designEditRisks.value = (d.risks || []).join("\n");
      if (designEditAssumptions) designEditAssumptions.value = (d.assumptions || []).join("\n");
      if (designEditDecisions) {
        designEditDecisions.value = (d.decisions_requiring_review || []).join("\n");
      }
      if (designEditMermaid) designEditMermaid.value = d.mermaid_diagram || "";

      if (factoryDesignView) factoryDesignView.hidden = true;
      if (factoryEditDesignBtn) factoryEditDesignBtn.hidden = true;
      if (factoryApproveDesignBtn) factoryApproveDesignBtn.hidden = true;
      if (factoryDesignEditForm) factoryDesignEditForm.hidden = false;
      if (designEditSummary) designEditSummary.focus();
    });
  }

  if (factoryCancelDesignEditBtn) {
    factoryCancelDesignEditBtn.addEventListener("click", () => {
      if (factoryDesignEditForm) factoryDesignEditForm.hidden = true;
      renderActiveFactoryProject();
    });
  }

  if (factoryDesignEditForm) {
    factoryDesignEditForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!activeFactoryProject || isFactoryBusy) return;

      let payload;
      try {
        payload = parseDesignFormPayload();
      } catch (validationErr) {
        showFactoryError(validationErr.message || "Please complete all required design fields.");
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Saving design edits...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/design`,
          {
            method: "PUT",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify(payload),
          }
        );

        if (!response.ok) {
          let detail = `Failed to save design edits (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          "Design updated and saved as draft. Click 'Approve Design' when ready to approve."
        );
      } catch (err) {
        console.error("Save edited design error:", err);
        showFactoryError(err.message || "Failed to save edited design.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Explicitly Approve Design
  if (factoryApproveDesignBtn) {
    factoryApproveDesignBtn.addEventListener("click", async () => {
      if (
        !activeFactoryProject ||
        !activeFactoryProject.design ||
        !activeFactoryProject.requirements_approved ||
        activeFactoryProject.design_stale ||
        isFactoryBusy
      ) {
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Recording explicit design approval...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/design/approve`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ approved: true }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to approve design (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Design for '${activeFactoryProject.name}' has been approved and saved. Coding Stage is now unlocked.`
        );
      } catch (err) {
        console.error("Approve design error:", err);
        showFactoryError(err.message || "Failed to approve design.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Scroll cleanly to Coding card from Stage 3 roadmap button
  if (factoryAdvanceCodingBtn) {
    factoryAdvanceCodingBtn.addEventListener("click", () => {
      if (
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design_approved ||
        activeFactoryProject.design_stale
      ) {
        return;
      }
      if (factoryCodingCard && typeof factoryCodingCard.scrollIntoView === "function") {
        factoryCodingCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (factoryProposeCodingBtn && !factoryProposeCodingBtn.disabled) {
        factoryProposeCodingBtn.focus();
      }
    });
  }

  // Prepare Coding Proposal for ONE selected task
  if (factoryProposeCodingBtn) {
    factoryProposeCodingBtn.addEventListener("click", async () => {
      if (
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design_approved ||
        activeFactoryProject.design_stale ||
        !selectedCodingTaskId ||
        isFactoryBusy
      ) {
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading(
        `Coding Agent is reading relevant workspace files and preparing a proposal for ${selectedCodingTaskId}...`
      );

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/coding/propose`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ task_id: selectedCodingTaskId }),
          }
        );

        if (!response.ok) {
          let detail = `Coding proposal failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Proposal prepared for ${selectedCodingTaskId}. Inspect every file below before clicking Approve & Apply Changes.`
        );
      } catch (err) {
        console.error("Coding proposal error:", err);
        showFactoryError(err.message || "Failed to generate coding proposal.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Cancel pending Coding Proposal without touching workspace files
  if (factoryCancelProposalBtn) {
    factoryCancelProposalBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || !activeFactoryProject.pending_coding_proposal || isFactoryBusy) {
        return;
      }
      const pending = activeFactoryProject.pending_coding_proposal;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading(`Cancelling proposal for ${pending.task_id}...`);

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/coding/cancel`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ proposal_id: pending.proposal_id }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to cancel proposal (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(`Cancelled proposal for ${pending.task_id}. No workspace files were modified.`);
      } catch (err) {
        console.error("Cancel coding proposal error:", err);
        showFactoryError(err.message || "Failed to cancel coding proposal.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  async function executeApplyCodingProposal(proposalId, confirmedOverwritePaths = []) {
    if (!activeFactoryProject || isFactoryBusy) return;

    setFactoryControlsBusy(true);
    hideFactoryError();
    hideFactorySuccess();
    showFactoryLoading("Applying approved coding proposal to workspace...");

    let needsOverwriteConfirm = null;

    try {
      const response = await fetch(
        `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/coding/apply`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
          },
          body: JSON.stringify({
            proposal_id: proposalId,
            approved: true,
            confirmed_overwrite_paths: confirmedOverwritePaths,
          }),
        }
      );

      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }

      if (
        response.status === 409 &&
        data &&
        data.conflict_type === "overwrite_confirmation_required" &&
        Array.isArray(data.existing_files) &&
        data.existing_files.length > 0
      ) {
        needsOverwriteConfirm = data.existing_files;
        return;
      }

      if (!response.ok) {
        if (data && data.project) {
          activeFactoryProject = data.project;
          await loadFactoryProjects(true);
          renderFactoryProjectsList();
          renderActiveFactoryProject();
        }
        if (data && Array.isArray(data.applied_files) && data.applied_files.length > 0) {
          await loadWorkspaceFiles();
        }
        throw new Error((data && data.detail) || `Failed to apply proposal (${response.status})`);
      }

      if (data && data.project) {
        activeFactoryProject = data.project;
      }
      testingPresetsProjectId = null;
      await loadFactoryProjects(true);
      await loadWorkspaceFiles();

      const appliedList = data && Array.isArray(data.applied_files)
        ? data.applied_files.map((item) => item.path)
        : [];
      if (
        currentSelectedFile &&
        appliedList.includes(currentSelectedFile) &&
        workspaceViewer &&
        !workspaceViewer.hidden
      ) {
        await viewWorkspaceFile(currentSelectedFile);
      }

      renderFactoryProjectsList();
      renderActiveFactoryProject();
      showFactorySuccess(
        (data && data.detail) || "Approved changes applied safely to workspace."
      );
    } catch (err) {
      console.error("Apply coding proposal error:", err);
      showFactoryError(err.message || "Failed to apply coding proposal.");
    } finally {
      hideFactoryLoading();
      setFactoryControlsBusy(false);

      if (needsOverwriteConfirm) {
        const fileListItems = needsOverwriteConfirm
          .map((filePath) => `<li><code>${escapeHtml(filePath)}</code></li>`)
          .join("");
        showModal({
          title: "Confirm Overwrite",
          bodyHtml: `
            <div style="display: flex; flex-direction: column; gap: 8px;">
              <p>The following workspace file(s) already exist and will be overwritten by this proposal:</p>
              <ul style="padding-left: 20px; margin: 4px 0;">${fileListItems}</ul>
              <p style="font-size: 0.85rem; color: var(--text-muted);">Choose <strong>Overwrite &amp; Apply</strong> to replace those file(s), or <strong>Cancel</strong> to leave existing files untouched.</p>
            </div>
          `,
          confirmText: "Overwrite & Apply",
          cancelText: "Cancel",
          confirmVariant: "danger",
          onConfirm: async () => {
            await executeApplyCodingProposal(proposalId, needsOverwriteConfirm);
          },
        });
      }
    }
  }

  if (factoryApplyProposalBtn) {
    factoryApplyProposalBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || !activeFactoryProject.pending_coding_proposal) return;
      const pending = activeFactoryProject.pending_coding_proposal;
      if (pending.stale || pending.status === "stale") return;
      await executeApplyCodingProposal(pending.proposal_id, []);
    });
  }

  // Stage 4: Testing Stage Navigation & Controls
  if (factoryAdvanceTestingBtn) {
    factoryAdvanceTestingBtn.addEventListener("click", () => {
      if (
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design_approved ||
        activeFactoryProject.design_stale
      ) {
        return;
      }
      if (factoryTestingCard && typeof factoryTestingCard.scrollIntoView === "function") {
        factoryTestingCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (testingPresetsProjectId !== activeFactoryProject.id) {
        loadTestingPresets(
          activeFactoryProject.id,
          testingWorkdirInput ? testingWorkdirInput.value.trim() || "." : "."
        );
      }
      if (factoryGenerateTestPlanBtn && !factoryGenerateTestPlanBtn.disabled) {
        factoryGenerateTestPlanBtn.focus();
      }
    });
  }

  // Generate Traceable Test Plan & Optional Pending Test Files
  if (factoryGenerateTestPlanBtn) {
    factoryGenerateTestPlanBtn.addEventListener("click", async () => {
      if (
        !activeFactoryProject ||
        !activeFactoryProject.requirements_approved ||
        !activeFactoryProject.design_approved ||
        activeFactoryProject.design_stale ||
        !selectedTestingTaskId ||
        isFactoryBusy
      ) {
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      showFactoryLoading(
        `Testing Agent is reading workspace files and preparing a test plan for ${selectedTestingTaskId}...`
      );

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/testing/plan/generate`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ task_id: selectedTestingTaskId }),
          }
        );

        if (!response.ok) {
          let detail = `Test plan generation failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Test plan generated for ${selectedTestingTaskId}. Review the plan and any proposed test files before approving.`
        );
      } catch (err) {
        console.error("Generate test plan error:", err);
        showFactoryError(err.message || "Failed to generate test plan.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Explicitly Approve Active Test Plan
  if (factoryApproveTestPlanBtn) {
    factoryApproveTestPlanBtn.addEventListener("click", async () => {
      const testingState = activeFactoryProject ? activeFactoryProject.testing_state : null;
      const plan = testingState ? testingState.current_plan : null;
      if (
        !activeFactoryProject ||
        !plan ||
        plan.stale ||
        plan.approved ||
        isFactoryBusy
      ) {
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      showFactoryLoading(`Approving test plan ${plan.plan_id}...`);

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/testing/plan/approve`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ plan_id: plan.plan_id, approved: true }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to approve test plan (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Test plan ${plan.plan_id} approved. Next, review any pending test files or inspect the supported test command.`
        );
      } catch (err) {
        console.error("Approve test plan error:", err);
        showFactoryError(err.message || "Failed to approve test plan.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Cancel Pending Automated Test Files without touching workspace
  if (factoryCancelTestFilesBtn) {
    factoryCancelTestFilesBtn.addEventListener("click", async () => {
      const testingState = activeFactoryProject ? activeFactoryProject.testing_state : null;
      const pendingFiles = testingState ? testingState.pending_test_file_proposal : null;
      if (!activeFactoryProject || !pendingFiles || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      showFactoryLoading("Cancelling pending test files...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/testing/files/cancel`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ proposal_id: pendingFiles.proposal_id }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to cancel test files (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Cancelled proposed test files. No test files were written to the workspace.");
      } catch (err) {
        console.error("Cancel test files error:", err);
        showFactoryError(err.message || "Failed to cancel proposed test files.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  async function executeApplyTestFilesProposal(proposalId, confirmedOverwritePaths = []) {
    if (!activeFactoryProject || isFactoryBusy) return;

    setFactoryControlsBusy(true);
    hideFactoryError();
    hideFactorySuccess();
    if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
    showFactoryLoading("Saving approved test files to workspace...");

    let needsOverwriteConfirm = null;

    try {
      const response = await fetch(
        `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/testing/files/apply`,
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "Accept": "application/json",
          },
          body: JSON.stringify({
            proposal_id: proposalId,
            approved: true,
            confirmed_overwrite_paths: confirmedOverwritePaths,
          }),
        }
      );

      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }

      if (
        response.status === 409 &&
        data &&
        data.conflict_type === "overwrite_confirmation_required" &&
        Array.isArray(data.existing_files) &&
        data.existing_files.length > 0
      ) {
        needsOverwriteConfirm = data.existing_files;
        return;
      }

      if (!response.ok) {
        if (data && data.project) {
          activeFactoryProject = data.project;
          await loadFactoryProjects(true);
          renderFactoryProjectsList();
          renderActiveFactoryProject();
        }
        if (data && Array.isArray(data.applied_files) && data.applied_files.length > 0) {
          await loadWorkspaceFiles();
        }
        throw new Error((data && data.detail) || `Failed to save test files (${response.status})`);
      }

      if (data && data.project) {
        activeFactoryProject = data.project;
      }
      testingPresetsProjectId = null;
      await loadFactoryProjects(true);
      await loadWorkspaceFiles();

      const appliedList = data && Array.isArray(data.applied_files)
        ? data.applied_files.map((item) => item.path)
        : [];
      if (
        currentSelectedFile &&
        appliedList.includes(currentSelectedFile) &&
        workspaceViewer &&
        !workspaceViewer.hidden
      ) {
        await viewWorkspaceFile(currentSelectedFile);
      }

      renderFactoryProjectsList();
      renderActiveFactoryProject();
      showFactorySuccess(
        (data && data.detail) || "Approved test files saved cleanly to workspace. Tests were NOT run automatically."
      );
    } catch (err) {
      console.error("Apply test files error:", err);
      showFactoryError(err.message || "Failed to save proposed test files.");
    } finally {
      hideFactoryLoading();
      setFactoryControlsBusy(false);

      if (needsOverwriteConfirm) {
        const fileListItems = needsOverwriteConfirm
          .map((filePath) => `<li><code>${escapeHtml(filePath)}</code></li>`)
          .join("");
        showModal({
          title: "Confirm Overwrite",
          bodyHtml: `
            <div style="display: flex; flex-direction: column; gap: 8px;">
              <p>The following test file(s) already exist and will be overwritten:</p>
              <ul style="padding-left: 20px; margin: 4px 0;">${fileListItems}</ul>
              <p style="font-size: 0.85rem; color: var(--text-muted);">Choose <strong>Overwrite &amp; Save</strong> to replace those file(s), or <strong>Cancel</strong> to leave existing files untouched.</p>
            </div>
          `,
          confirmText: "Overwrite & Save",
          cancelText: "Cancel",
          confirmVariant: "danger",
          onConfirm: async () => {
            await executeApplyTestFilesProposal(proposalId, needsOverwriteConfirm);
          },
        });
      }
    }
  }

  if (factoryApplyTestFilesBtn) {
    factoryApplyTestFilesBtn.addEventListener("click", async () => {
      const testingState = activeFactoryProject ? activeFactoryProject.testing_state : null;
      const pendingFiles = testingState ? testingState.pending_test_file_proposal : null;
      if (!activeFactoryProject || !pendingFiles) return;
      if (pendingFiles.stale || pendingFiles.status === "stale") return;
      await executeApplyTestFilesProposal(pendingFiles.proposal_id, []);
    });
  }

  if (testingRefreshPresetsBtn) {
    testingRefreshPresetsBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;
      const dirVal = testingWorkdirInput ? testingWorkdirInput.value.trim() || "." : ".";
      await loadTestingPresets(activeFactoryProject.id, dirVal);
    });
  }

  if (testingApplyWorkdirBtn) {
    testingApplyWorkdirBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;
      const dirVal = testingWorkdirInput ? testingWorkdirInput.value.trim() || "." : ".";
      await loadTestingPresets(activeFactoryProject.id, dirVal);
    });
  }

  if (testingWorkdirInput) {
    testingWorkdirInput.addEventListener("keydown", async (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        if (!activeFactoryProject || isFactoryBusy) return;
        const dirVal = testingWorkdirInput.value.trim() || ".";
        await loadTestingPresets(activeFactoryProject.id, dirVal);
      }
    });
    testingWorkdirInput.addEventListener("input", () => {
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      updateRunTestsButtonState();
    });
  }

  if (testingPresetSelect) {
    testingPresetSelect.addEventListener("change", () => {
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      updateTestingCommandPreview();
    });
  }

  if (testingApproveExecCheckbox) {
    testingApproveExecCheckbox.addEventListener("change", () => {
      updateRunTestsButtonState();
    });
  }

  // Explicitly Approve & Execute One Allowlisted Test Run
  if (factoryRunTestsBtn) {
    factoryRunTestsBtn.addEventListener("click", async () => {
      const testingState = activeFactoryProject ? activeFactoryProject.testing_state : null;
      const plan = testingState ? testingState.current_plan : null;
      const preset = getSelectedTestingPreset();
      if (
        !activeFactoryProject ||
        !plan ||
        plan.stale ||
        !plan.approved ||
        !preset ||
        !preset.available ||
        !testingApproveExecCheckbox ||
        !testingApproveExecCheckbox.checked ||
        isFactoryBusy
      ) {
        return;
      }

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading(`Running approved test preset (${preset.command_display})...`);

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/testing/run`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({
              plan_id: plan.plan_id,
              preset_id: preset.preset_id,
              working_dir: preset.working_dir || ".",
              expected_command: preset.command_display,
              approved_execution: true,
            }),
          }
        );

        if (!response.ok) {
          let detail = `Test execution failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        testingPresetsProjectId = null;
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();

        const runResult = activeFactoryProject.testing_state
          ? activeFactoryProject.testing_state.last_run
          : null;
        const durationSec = runResult ? ((runResult.duration_ms || 0) / 1000).toFixed(2) : "0.00";
        if (runResult && runResult.status === "passed") {
          showFactorySuccess(
            `Approved test suite passed (exit code ${runResult.exit_code}, ${durationSec}s).`
          );
        } else if (runResult && runResult.status === "timed_out") {
          showFactoryError("Approved test run timed out before finishing.");
        } else if (runResult && runResult.status === "not_run") {
          showFactoryError(
            "Test runner completed without executing any tests (0 tests run)."
          );
        } else {
          showFactoryError(
            `Approved test suite failed (exit code ${runResult ? runResult.exit_code : "unknown"}). Check actual output below.`
          );
        }
      } catch (err) {
        console.error("Run tests error:", err);
        showFactoryError(err.message || "Failed to execute tests.");
      } finally {
        if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  // Stage 5: Debugging Stage Navigation & Investigation
  if (factoryAdvanceDebuggingBtn) {
    factoryAdvanceDebuggingBtn.addEventListener("click", () => {
      if (!activeFactoryProject) return;
      const elig = getDebuggingEligibility(activeFactoryProject);
      const ds = activeFactoryProject.debugging_state;
      if (!elig.eligible && (!ds || ds.status === "unavailable")) return;
      if (factoryDebuggingCard && typeof factoryDebuggingCard.scrollIntoView === "function") {
        factoryDebuggingCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (factoryInvestigateFailureBtn && !factoryInvestigateFailureBtn.disabled) {
        factoryInvestigateFailureBtn.focus();
      }
    });
  }

  if (factoryDebuggingRetestBtn) {
    factoryDebuggingRetestBtn.addEventListener("click", () => {
      if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      const targetPanel = factoryTestingExecutionPanel && !factoryTestingExecutionPanel.hidden
        ? factoryTestingExecutionPanel
        : factoryTestingCard;
      if (targetPanel && typeof targetPanel.scrollIntoView === "function") {
        targetPanel.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (activeFactoryProject) {
        loadTestingPresets(
          activeFactoryProject.id,
          testingWorkdirInput ? testingWorkdirInput.value.trim() || "." : "."
        );
      }
    });
  }

  if (factoryInvestigateFailureBtn) {
    factoryInvestigateFailureBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;
      const elig = getDebuggingEligibility(activeFactoryProject);
      if (!elig.eligible) return;

      const lastRun = activeFactoryProject.testing_state
        ? activeFactoryProject.testing_state.last_run
        : null;
      const focusCases = Array.from(selectedDebuggingFocusCases);

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading(
        `Debugging Agent is inspecting saved failure output (${lastRun ? lastRun.run_id : "latest run"}) and reading relevant workspace files...`
      );

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/debugging/investigate`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({
              run_id: lastRun ? lastRun.run_id : null,
              focus_test_case_ids: focusCases,
            }),
          }
        );

        if (!response.ok) {
          let detail = `Debugging investigation failed (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        const pendingRep =
          activeFactoryProject.debugging_state &&
          activeFactoryProject.debugging_state.pending_repair_proposal;
        showFactorySuccess(
          pendingRep
            ? "Debugging diagnosis complete and repair proposal prepared for inspection. Review every file below before approving."
            : "Debugging diagnosis complete and saved. No workspace files were modified."
        );
      } catch (err) {
        console.error("Investigate failure error:", err);
        showFactoryError(err.message || "Failed to investigate failure.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  if (factoryCancelRepairBtn) {
    factoryCancelRepairBtn.addEventListener("click", async () => {
      const ds = activeFactoryProject ? activeFactoryProject.debugging_state : null;
      const pending = ds ? ds.pending_repair_proposal : null;
      if (!activeFactoryProject || !pending || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Cancelling repair proposal...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/debugging/repair/cancel`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ proposal_id: pending.proposal_id }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to cancel repair proposal (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Cancelled repair proposal. Workspace files were left untouched.");
      } catch (err) {
        console.error("Cancel repair proposal error:", err);
        showFactoryError(err.message || "Failed to cancel repair proposal.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  async function executeWorkspaceApplyWithModal({
    endpointUrl,
    requestBody,
    loadingMessage,
    defaultErrorText,
    defaultSuccessText,
    logLabel,
    modalTitle,
    modalPromptLead,
    confirmText,
    modalHint,
    resetTestingPresetsOnSuccess = false,
    onConfirmOverwrite,
  }) {
    if (!activeFactoryProject || isFactoryBusy) return;

    setFactoryControlsBusy(true);
    hideFactoryError();
    hideFactorySuccess();
    showFactoryLoading(loadingMessage);

    let needsOverwriteConfirm = null;

    try {
      const response = await fetch(endpointUrl, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "Accept": "application/json",
        },
        body: JSON.stringify(requestBody),
      });

      let data = null;
      try {
        data = await response.json();
      } catch {
        data = null;
      }

      if (
        response.status === 409 &&
        data &&
        data.conflict_type === "overwrite_confirmation_required" &&
        Array.isArray(data.existing_files) &&
        data.existing_files.length > 0
      ) {
        needsOverwriteConfirm = data.existing_files;
        return;
      }

      if (!response.ok) {
        if (data && data.project) {
          activeFactoryProject = data.project;
          await loadFactoryProjects(true);
          renderFactoryProjectsList();
          renderActiveFactoryProject();
        }
        if (data && Array.isArray(data.applied_files) && data.applied_files.length > 0) {
          testingPresetsProjectId = null;
          await loadWorkspaceFiles();
        }
        throw new Error((data && data.detail) || `${defaultErrorText} (${response.status})`);
      }

      if (data && data.project) {
        activeFactoryProject = data.project;
      }
      if (resetTestingPresetsOnSuccess) {
        testingPresetsProjectId = null;
        if (testingApproveExecCheckbox) testingApproveExecCheckbox.checked = false;
      }
      await loadFactoryProjects(true);
      await loadWorkspaceFiles();

      const appliedList = data && Array.isArray(data.applied_files)
        ? data.applied_files.map((item) => item.path)
        : [];
      if (
        currentSelectedFile &&
        appliedList.includes(currentSelectedFile) &&
        workspaceViewer &&
        !workspaceViewer.hidden
      ) {
        await viewWorkspaceFile(currentSelectedFile);
      }

      renderFactoryProjectsList();
      renderActiveFactoryProject();
      showFactorySuccess((data && data.detail) || defaultSuccessText);
    } catch (err) {
      console.error(`${logLabel} error:`, err);
      showFactoryError(err.message || defaultErrorText);
    } finally {
      hideFactoryLoading();
      setFactoryControlsBusy(false);

      if (needsOverwriteConfirm) {
        const fileListItems = needsOverwriteConfirm
          .map((filePath) => `<li><code>${escapeHtml(filePath)}</code></li>`)
          .join("");
        showModal({
          title: modalTitle,
          bodyHtml: `
            <div style="display: flex; flex-direction: column; gap: 8px;">
              <p>${escapeHtml(modalPromptLead)}</p>
              <ul style="padding-left: 20px; margin: 4px 0;">${fileListItems}</ul>
              <p style="font-size: 0.85rem; color: var(--text-muted);">${escapeHtml(modalHint)}</p>
            </div>
          `,
          confirmText,
          cancelText: "Cancel",
          confirmVariant: "danger",
          onConfirm: async () => {
            await onConfirmOverwrite(needsOverwriteConfirm);
          },
        });
      }
    }
  }

  async function executeApplyRepairProposal(proposalId, confirmedOverwritePaths = []) {
    if (!activeFactoryProject) return;
    await executeWorkspaceApplyWithModal({
      endpointUrl: `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/debugging/repair/apply`,
      requestBody: {
        proposal_id: proposalId,
        approved: true,
        confirmed_overwrite_paths: confirmedOverwritePaths,
      },
      loadingMessage: "Applying approved debugging repair to workspace...",
      defaultErrorText: "Failed to apply repair proposal",
      defaultSuccessText:
        "Approved repair applied. Previous test results are now stale — review and approve a fresh Stage 4 test run to verify.",
      logLabel: "Apply repair proposal",
      modalTitle: "Confirm Overwrite",
      modalPromptLead: "The following workspace file(s) already exist and will be overwritten by this repair:",
      confirmText: "Overwrite & Apply Repair",
      modalHint: "Choose Overwrite & Apply Repair to write those file(s), or Cancel to leave workspace untouched.",
      resetTestingPresetsOnSuccess: true,
      onConfirmOverwrite: (paths) => executeApplyRepairProposal(proposalId, paths),
    });
  }

  if (factoryApplyRepairBtn) {
    factoryApplyRepairBtn.addEventListener("click", async () => {
      const ds = activeFactoryProject ? activeFactoryProject.debugging_state : null;
      const pending = ds ? ds.pending_repair_proposal : null;
      if (!activeFactoryProject || !pending) return;
      if (ds.stale || pending.stale || pending.status !== "pending_review") return;
      await executeApplyRepairProposal(pending.proposal_id, []);
    });
  }

  // Stage 6: Documentation Navigation, Generation, Editing, Cancellation & Safe Save
  if (factoryAdvanceDocumentationBtn) {
    factoryAdvanceDocumentationBtn.addEventListener("click", () => {
      if (!activeFactoryProject) return;
      const elig = getDocumentationEligibility(activeFactoryProject);
      if (!elig.eligible) return;
      if (factoryDocumentationCard && typeof factoryDocumentationCard.scrollIntoView === "function") {
        factoryDocumentationCard.scrollIntoView({ behavior: "smooth", block: "start" });
      }
      if (factoryGenerateDocBtn && !factoryGenerateDocBtn.disabled) {
        factoryGenerateDocBtn.focus();
      }
    });
  }

  if (factoryGenerateDocBtn) {
    factoryGenerateDocBtn.addEventListener("click", async () => {
      if (!activeFactoryProject || isFactoryBusy) return;
      const elig = getDocumentationEligibility(activeFactoryProject);
      if (!elig.eligible) return;

      const targetPath = docTargetPathInput ? (docTargetPathInput.value.trim() || "README.md") : "README.md";
      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading(`Documentation Agent is preparing '${targetPath}' from approved project artifacts and workspace files...`);

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/documentation/generate`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ target_path: targetPath }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to generate documentation (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Documentation draft prepared for '${targetPath}'. Review or edit the content below before saving to workspace.`
        );
      } catch (err) {
        console.error("Generate documentation error:", err);
        showFactoryError(err.message || "Failed to generate documentation draft.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  if (factoryEditDocBtn) {
    factoryEditDocBtn.addEventListener("click", () => {
      const dsDoc = activeFactoryProject ? activeFactoryProject.documentation_state : null;
      const pendingDoc = dsDoc ? dsDoc.pending_proposal : null;
      if (!pendingDoc || pendingDoc.stale || pendingDoc.status !== "pending_review") return;
      if (docEditTargetPath) docEditTargetPath.value = pendingDoc.target_path || "README.md";
      if (docEditTitle) docEditTitle.value = pendingDoc.title || "";
      if (docEditSummary) docEditSummary.value = pendingDoc.summary || "";
      if (docEditMarkdown) docEditMarkdown.value = pendingDoc.markdown_content || "";
      if (docProposalViewBody) docProposalViewBody.hidden = true;
      if (factoryDocEditForm) factoryDocEditForm.hidden = false;
    });
  }

  if (factoryCancelDocEditBtn) {
    factoryCancelDocEditBtn.addEventListener("click", () => {
      if (factoryDocEditForm) factoryDocEditForm.hidden = true;
      if (docProposalViewBody) docProposalViewBody.hidden = false;
    });
  }

  if (factoryDocEditForm) {
    factoryDocEditForm.addEventListener("submit", async (e) => {
      e.preventDefault();
      const dsDoc = activeFactoryProject ? activeFactoryProject.documentation_state : null;
      const pendingDoc = dsDoc ? dsDoc.pending_proposal : null;
      if (!activeFactoryProject || !pendingDoc || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Saving updated documentation draft (workspace files unchanged)...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/documentation/draft`,
          {
            method: "PUT",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({
              proposal_id: pendingDoc.proposal_id,
              target_path: docEditTargetPath ? docEditTargetPath.value.trim() : pendingDoc.target_path,
              title: docEditTitle ? docEditTitle.value.trim() : pendingDoc.title,
              summary: docEditSummary ? docEditSummary.value.trim() : pendingDoc.summary,
              markdown_content: docEditMarkdown ? docEditMarkdown.value : pendingDoc.markdown_content,
            }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to save documentation draft (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        if (docTargetPathInput && activeFactoryProject.documentation_state && activeFactoryProject.documentation_state.pending_proposal) {
          docTargetPathInput.value = activeFactoryProject.documentation_state.pending_proposal.target_path;
        }
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Documentation draft edits saved for review. Workspace files were not modified yet.");
      } catch (err) {
        console.error("Update documentation draft error:", err);
        showFactoryError(err.message || "Failed to update documentation draft.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  if (factoryCancelDocBtn) {
    factoryCancelDocBtn.addEventListener("click", async () => {
      const dsDoc = activeFactoryProject ? activeFactoryProject.documentation_state : null;
      const pendingDoc = dsDoc ? dsDoc.pending_proposal : null;
      if (!activeFactoryProject || !pendingDoc || isFactoryBusy) return;

      setFactoryControlsBusy(true);
      hideFactoryError();
      hideFactorySuccess();
      showFactoryLoading("Cancelling documentation proposal...");

      try {
        const response = await fetch(
          `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/documentation/cancel`,
          {
            method: "POST",
            headers: {
              "Content-Type": "application/json",
              "Accept": "application/json",
            },
            body: JSON.stringify({ proposal_id: pendingDoc.proposal_id }),
          }
        );

        if (!response.ok) {
          let detail = `Failed to cancel documentation proposal (${response.status})`;
          try {
            const errData = await response.json();
            if (errData && errData.detail) detail = errData.detail;
          } catch { }
          throw new Error(detail);
        }

        activeFactoryProject = await response.json();
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess("Documentation save cancelled cleanly. No workspace files were modified.");
      } catch (err) {
        console.error("Cancel documentation error:", err);
        showFactoryError(err.message || "Failed to cancel documentation proposal.");
      } finally {
        hideFactoryLoading();
        setFactoryControlsBusy(false);
      }
    });
  }

  async function executeApplyDocumentationProposal(
    proposalId,
    confirmedOverwritePaths = [],
    expectedProposalHash = null
  ) {
    if (!activeFactoryProject) return;
    await executeWorkspaceApplyWithModal({
      endpointUrl: `/factory/projects/${encodeURIComponent(activeFactoryProject.id)}/documentation/apply`,
      requestBody: {
        proposal_id: proposalId,
        approved: true,
        expected_proposal_hash: expectedProposalHash,
        confirmed_overwrite_paths: confirmedOverwritePaths,
      },
      loadingMessage: "Saving approved documentation to workspace...",
      defaultErrorText: "Failed to save documentation",
      defaultSuccessText: "Approved documentation saved safely to workspace.",
      logLabel: "Apply documentation",
      modalTitle: "Confirm Documentation Overwrite",
      modalPromptLead: "The target documentation file already exists in your workspace:",
      confirmText: "Overwrite & Save Documentation",
      modalHint: "Choose Overwrite & Save Documentation to replace it, or Cancel to leave workspace untouched.",
      resetTestingPresetsOnSuccess: false,
      onConfirmOverwrite: (paths) =>
        executeApplyDocumentationProposal(proposalId, paths, expectedProposalHash),
    });
  }

  if (factoryApplyDocBtn) {
    factoryApplyDocBtn.addEventListener("click", async () => {
      const dsDoc = activeFactoryProject ? activeFactoryProject.documentation_state : null;
      const pendingDoc = dsDoc ? dsDoc.pending_proposal : null;
      if (!activeFactoryProject || !pendingDoc) return;
      if (dsDoc.stale || pendingDoc.stale || pendingDoc.status !== "pending_review") return;
      await executeApplyDocumentationProposal(
        pendingDoc.proposal_id,
        [],
        pendingDoc.proposal_hash || null
      );
    });
  }

  if (docOpenInWorkspaceBtn) {
    docOpenInWorkspaceBtn.addEventListener("click", async () => {
      const dsDoc = activeFactoryProject ? activeFactoryProject.documentation_state : null;
      const savedPath = dsDoc ? dsDoc.saved_document_path : null;
      if (!savedPath) return;
      showWorkspaceView();
      await loadWorkspaceFiles();
      await viewWorkspaceFile(savedPath);
    });
  }

  // -------------------------------------------------------------------------
  // Helpers
  // -------------------------------------------------------------------------

  function showNotification(msg) {
    if (!msg || typeof msg !== "string" || !msg.trim()) {
      hideErrorBanner();
      return;
    }
    if (errorBannerText) errorBannerText.textContent = msg.trim();
    if (errorBanner) errorBanner.hidden = false;
  }

  function hideErrorBanner() {
    if (errorBanner) errorBanner.hidden = true;
    if (errorBannerText) errorBannerText.textContent = "";
  }

  if (dismissErrorBtn) {
    dismissErrorBtn.addEventListener("click", hideErrorBanner);
  }

  function formatBytes(bytes) {
    if (bytes === 0) return "0 B";
    const k = 1024;
    const sizes = ["B", "KB", "MB", "GB"];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + " " + sizes[i];
  }

  function escapeHtml(str) {
    if (!str) return "";
    return str
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  // -------------------------------------------------------------------------
  // Global Test Hooks
  // -------------------------------------------------------------------------
  window.pycraft = {
    loadSavedChatsFromStorage,
    createNewChat,
    switchChat,
    renameChatPrompt,
    deleteChatPrompt,
    applyTheme,
    toggleTheme,
    openSidebar,
    closeSidebar,
    showWorkspaceView,
    showFactoryView,
    showChatView,
    loadWorkspaceFiles,
    loadFactoryProjects,
    openFactoryProject,
    renderDesignSection,
    renderCodingSection,
    renderTestingSection,
    renderDebuggingSection,
    renderDocumentationSection,
    executeApplyCodingProposal,
    executeApplyTestFilesProposal,
    executeApplyRepairProposal,
    executeApplyDocumentationProposal,
    loadTestingPresets,
    parseDesignFormPayload,
    viewWorkspaceFile,
    backToFileListView,
    getCurrentSelectedFile: () => currentSelectedFile,
    confirmDeleteFile,
    executeDeleteWorkspaceFile,
    openMenu,
    closeAllDropdowns,
    toggleMenu,
    getActiveMenuIndex: () => activeMenuIndex,
    showNotification,
    hideErrorBanner,
    getSavedChats: () => savedChats,
    getActiveChatId: () => activeChatId,
    getActiveFactoryProject: () => activeFactoryProject,
  };

  // -------------------------------------------------------------------------
  // Application Startup
  // -------------------------------------------------------------------------
  hideErrorBanner();
  initTheme();
  loadSavedChatsFromStorage();
  loadWorkspaceFiles(); // Initial silent load to populate badge
  loadFactoryProjects(true); // Initial silent load to populate Factory badge
  messageInput.focus();
});
