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
  const factoryNextStageCard = document.getElementById("factory-next-stage-card");
  const factoryNextStageNote = document.getElementById("factory-next-stage-note");
  const factoryAdvanceDesignBtn = document.getElementById("factory-advance-design-btn");
  const factoryCodingStageCard = document.getElementById("factory-coding-stage-card");
  const factoryCodingStageNote = document.getElementById("factory-coding-stage-note");
  const factoryAdvanceCodingBtn = document.getElementById("factory-advance-coding-btn");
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

  function applyTheme(theme) {
    currentTheme = theme;
    document.documentElement.setAttribute("data-theme", theme);
    if (themeIcon) {
      themeIcon.textContent = theme === "dark" ? "☀️" : "🌙";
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
      renameBtn.textContent = "✏️";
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
      deleteBtn.textContent = "🗑️";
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
    bubble.textContent = text; // Safe text rendering

    // Check if the assistant message is prompting to delete a file
    if (role === "assistant" && !isError) {
      const deleteMatch = text.match(/delete\s+[`"']?([a-zA-Z0-9_\-\.\/]+)[`"']?\s*\?\s*this cannot be undone/i);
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
              <li><strong>Saved Chats:</strong> Conversations are automatically saved locally and can be reopened, renamed, or deleted from the sidebar (☰).</li>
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
          iconSpan.textContent = "📄";

          const nameSpan = document.createElement("span");
          nameSpan.className = "file-item-name";
          nameSpan.textContent = filePath; // Safe relative path rendering

          const actionSpan = document.createElement("span");
          actionSpan.className = "file-item-action";
          actionSpan.textContent = "Click to view &rarr;";

          const deleteBtn = document.createElement("button");
          deleteBtn.type = "button";
          deleteBtn.className = "file-item-delete-btn";
          deleteBtn.setAttribute("aria-label", `Delete ${filePath}`);
          deleteBtn.setAttribute("title", `Delete ${filePath}`);
          deleteBtn.textContent = "🗑️";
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
    return "New";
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
      const hasDesignState = proj.design_status && proj.design_status !== "not_generated";
      const badgeStatus = hasDesignState ? proj.design_status : proj.requirements_status || "not_generated";
      statusSpan.className = `stage-status-pill status-${badgeStatus.replace(/_/g, "-")}`;
      statusSpan.textContent = hasDesignState
        ? `Design: ${formatShortStatusLabel(proj.design_status)}`
        : formatShortStatusLabel(proj.requirements_status);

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
        : "stage-step-card stage-active";
    }

    if (factoryCurrentStageDesc) {
      factoryCurrentStageDesc.textContent = p.requirements_approved
        ? `Role: ${p.analyst_role || "Requirements Analyst"} • Requirements Approved`
        : `Role: ${p.analyst_role || "Requirements Analyst"} • Active Stage`;
    }

    if (factoryNextStageCard) {
      if (!p.requirements_approved) {
        factoryNextStageCard.className = "stage-step-card stage-locked";
      } else if (p.design_approved && !p.design_stale) {
        factoryNextStageCard.className = "stage-step-card stage-complete";
      } else {
        factoryNextStageCard.className = "stage-step-card stage-active";
      }
    }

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

    if (factoryCodingStageCard) {
      factoryCodingStageCard.className = "stage-step-card stage-locked";
    }

    if (factoryCodingStageNote) {
      factoryCodingStageNote.textContent =
        p.design_approved && !p.design_stale
          ? "Design approved! Coding is the next planned stage and is not implemented in Phase 2."
          : "Approve design first before advancing. Coding is the next planned stage and is not implemented in Phase 2.";
    }

    if (factoryAdvanceCodingBtn) {
      factoryAdvanceCodingBtn.disabled = true;
      factoryAdvanceCodingBtn.textContent =
        p.design_approved && !p.design_stale
          ? "Coding Stage (Not implemented in Phase 2)"
          : "Coding Stage Unavailable";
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
        await loadFactoryProjects(true);
        renderFactoryProjectsList();
        renderActiveFactoryProject();
        showFactorySuccess(
          `Design for '${activeFactoryProject.name}' has been approved and saved. Coding is the next planned stage (not implemented in Phase 2).`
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
