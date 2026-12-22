import { ApiError, clearToken, createSession, getHistory, getToken, login, register, sendMessage } from "./api.js";

const SESSION_KEY = "support_bot_session_id";
const USERNAME_KEY = "support_bot_username";
const TYPING_DELAY_MIN_MS = 800;
const TYPING_DELAY_MAX_MS = 1200;
const MESSAGE_MAX_LENGTH = 2000;
const USERNAME_MIN_LENGTH = 3;
const USERNAME_MAX_LENGTH = 50;
const PASSWORD_MIN_LENGTH = 6;
const PASSWORD_MAX_LENGTH = 128;
const USERNAME_PATTERN = /^[A-Za-zА-Яа-яЁё0-9_.\-]+$/;

const state = {
    mode: "login",
    sessionId: null,
    busy: false,
};

const el = {
    authView: document.getElementById("auth-view"),
    chatView: document.getElementById("chat-view"),
    tabs: document.querySelectorAll(".tab"),
    authForm: document.getElementById("auth-form"),
    username: document.getElementById("username"),
    password: document.getElementById("password"),
    usernameError: document.getElementById("username-error"),
    passwordError: document.getElementById("password-error"),
    authError: document.getElementById("auth-error"),
    authSubmit: document.getElementById("auth-submit"),
    currentUser: document.getElementById("current-user"),
    sessionInfo: document.getElementById("session-info"),
    messages: document.getElementById("messages"),
    typing: document.getElementById("typing-indicator"),
    chatError: document.getElementById("chat-error"),
    chatNotice: document.getElementById("chat-notice"),
    messageForm: document.getElementById("message-form"),
    messageInput: document.getElementById("message-input"),
    sendBtn: document.getElementById("send-btn"),
    charCounter: document.getElementById("char-counter"),
    newSessionBtn: document.getElementById("new-session-btn"),
    clearChatBtn: document.getElementById("clear-chat-btn"),
    logoutBtn: document.getElementById("logout-btn"),
};

/* =========================================================
   Утилиты
   ========================================================= */

function delay(ms) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

function randomTypingDelay() {
    return TYPING_DELAY_MIN_MS + Math.floor(Math.random() * (TYPING_DELAY_MAX_MS - TYPING_DELAY_MIN_MS + 1));
}

function parseServerDate(isoString) {
    if (!isoString) {
        return null;
    }
    const hasTimezone = /([zZ]|[+-]\d\d:\d\d)$/.test(isoString);
    const date = new Date(hasTimezone ? isoString : `${isoString}Z`);
    return Number.isNaN(date.getTime()) ? null : date;
}

function formatTime(isoString) {
    const date = parseServerDate(isoString);
    return date ? date.toLocaleTimeString("ru-RU", { hour: "2-digit", minute: "2-digit" }) : "";
}

function formatDateTime(isoString) {
    const date = parseServerDate(isoString);
    return date
        ? date.toLocaleString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" })
        : "";
}

/* =========================================================
   localStorage: токен, сессия, имя пользователя
   ========================================================= */

function saveSessionId(sessionId) {
    state.sessionId = sessionId;
    localStorage.setItem(SESSION_KEY, String(sessionId));
}

function loadSessionId() {
    const parsed = Number.parseInt(localStorage.getItem(SESSION_KEY) ?? "", 10);
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
}

function forgetSession() {
    state.sessionId = null;
    localStorage.removeItem(SESSION_KEY);
}

function clearStoredState() {
    clearToken();
    forgetSession();
    localStorage.removeItem(USERNAME_KEY);
}

/* =========================================================
   Вывод ошибок и уведомлений
   ========================================================= */

function showAlert(element, message) {
    element.textContent = message ?? "";
    element.hidden = !message;
}

let noticeTimer = null;

function showNotice(message) {
    showAlert(el.chatNotice, message);
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => showAlert(el.chatNotice, ""), 2500);
}

function setFieldError(input, errorElement, message) {
    errorElement.textContent = message;
    input.setAttribute("aria-invalid", message ? "true" : "false");
}

/* =========================================================
   Состояние интерфейса
   ========================================================= */

function setBusy(busy) {
    state.busy = busy;
    el.messageInput.disabled = busy;
    el.sendBtn.disabled = busy;
    el.newSessionBtn.disabled = busy;
    el.clearChatBtn.disabled = busy;
}

function setTyping(visible) {
    el.typing.hidden = !visible;
    if (visible) {
        scrollToBottom();
    }
}

function scrollToBottom() {
    el.messages.scrollTop = el.messages.scrollHeight;
}

function updateCharCounter() {
    const length = el.messageInput.value.length;
    el.charCounter.textContent = `${length} / ${MESSAGE_MAX_LENGTH}`;
    el.charCounter.classList.toggle("limit", length >= MESSAGE_MAX_LENGTH);
}

function autoResize() {
    const input = el.messageInput;
    input.style.height = "auto";
    input.style.height = `${Math.min(input.scrollHeight, 140)}px`;
}

function focusInput() {
    if (!el.messageInput.disabled) {
        el.messageInput.focus();
    }
}

/* =========================================================
   Отрисовка сообщений
   ========================================================= */

function renderMessage(message) {
    const sender = message.sender === "user" ? "user" : "bot";

    const article = document.createElement("article");
    article.className = `message ${sender}`;

    const bubble = document.createElement("p");
    bubble.className = "bubble";
    bubble.textContent = message.text;

    const meta = document.createElement("time");
    meta.className = "message-meta";
    if (message.created_at) {
        const date = parseServerDate(message.created_at);
        if (date) {
            meta.dateTime = date.toISOString();
        }
        meta.textContent = formatTime(message.created_at);
    }

    article.append(bubble, meta);
    el.messages.append(article);
    scrollToBottom();
    return article;
}

function renderHistory(messages) {
    el.messages.replaceChildren();
    messages.forEach(renderMessage);
}

function renderSessionInfo(sessionId, createdAt) {
    const created = createdAt ? ` · начата ${formatDateTime(createdAt)}` : "";
    el.sessionInfo.textContent = `Сессия №${sessionId}${created}`;
}

async function clearMessagesAnimated() {
    if (!el.messages.children.length) {
        return;
    }
    el.messages.classList.add("clearing");
    await delay(250);
    el.messages.classList.remove("clearing");
    el.messages.replaceChildren();
}

/* =========================================================
   Экраны
   ========================================================= */

function showAuthView() {
    el.chatView.hidden = true;
    el.authView.hidden = false;
    el.password.value = "";
    showAlert(el.authError, "");
    el.username.focus();
}

function showChatView() {
    el.authView.hidden = true;
    el.chatView.hidden = false;
    el.currentUser.textContent = localStorage.getItem(USERNAME_KEY) ?? "";
    showAlert(el.chatError, "");
    updateCharCounter();
    focusInput();
}

function setMode(mode) {
    state.mode = mode;
    el.tabs.forEach((tab) => {
        const active = tab.dataset.mode === mode;
        tab.classList.toggle("active", active);
        tab.setAttribute("aria-selected", String(active));
    });
    el.authSubmit.textContent = mode === "login" ? "Войти" : "Зарегистрироваться";
    el.password.autocomplete = mode === "login" ? "current-password" : "new-password";
    showAlert(el.authError, "");
    setFieldError(el.username, el.usernameError, "");
    setFieldError(el.password, el.passwordError, "");
}

/* =========================================================
   Обработка ошибок API
   ========================================================= */

function handleChatError(error) {
    if (error instanceof ApiError && error.status === 401) {
        clearStoredState();
        el.messages.replaceChildren();
        showAuthView();
        showAlert(el.authError, "Сессия авторизации истекла. Войдите снова.");
        return;
    }
    showAlert(el.chatError, error.message || "Произошла ошибка. Попробуйте ещё раз.");
}

/* =========================================================
   Сессии чата
   ========================================================= */

async function startNewSession({ notice = "" } = {}) {
    setBusy(true);
    showAlert(el.chatError, "");
    try {
        await clearMessagesAnimated();
        setTyping(true);
        const [session] = await Promise.all([createSession(), delay(TYPING_DELAY_MIN_MS / 2)]);
        saveSessionId(session.id);
        renderSessionInfo(session.id, session.created_at);
        setTyping(false);
        renderMessage(session.greeting);
        if (notice) {
            showNotice(notice);
        }
    } catch (error) {
        setTyping(false);
        handleChatError(error);
    } finally {
        setBusy(false);
        focusInput();
    }
}

async function restoreOrCreateSession() {
    const storedSessionId = loadSessionId();
    if (storedSessionId === null) {
        await startNewSession();
        return;
    }

    setBusy(true);
    try {
        const history = await getHistory(storedSessionId);
        state.sessionId = history.session_id;
        renderSessionInfo(history.session_id, history.created_at);
        renderHistory(history.messages);
        setBusy(false);
    } catch (error) {
        setBusy(false);
        if (error instanceof ApiError && (error.status === 403 || error.status === 404)) {
            forgetSession();
            await startNewSession();
            return;
        }
        handleChatError(error);
    }
    focusInput();
}

/* =========================================================
   Валидация на клиенте
   ========================================================= */

function validateAuthForm() {
    const username = el.username.value.trim();
    const password = el.password.value;
    let usernameError = "";
    let passwordError = "";

    if (!username) {
        usernameError = "Введите имя пользователя";
    } else if (username.length < USERNAME_MIN_LENGTH) {
        usernameError = `Минимум ${USERNAME_MIN_LENGTH} символа`;
    } else if (username.length > USERNAME_MAX_LENGTH) {
        usernameError = `Максимум ${USERNAME_MAX_LENGTH} символов`;
    } else if (state.mode === "register" && !USERNAME_PATTERN.test(username)) {
        usernameError = "Допустимы только буквы, цифры и символы _ . -";
    }

    if (!password.trim()) {
        passwordError = "Введите пароль (пароль не может состоять из пробелов)";
    } else if (password.length < PASSWORD_MIN_LENGTH) {
        passwordError = `Минимум ${PASSWORD_MIN_LENGTH} символов`;
    } else if (password.length > PASSWORD_MAX_LENGTH) {
        passwordError = `Максимум ${PASSWORD_MAX_LENGTH} символов`;
    }

    setFieldError(el.username, el.usernameError, usernameError);
    setFieldError(el.password, el.passwordError, passwordError);

    if (usernameError) {
        el.username.focus();
    } else if (passwordError) {
        el.password.focus();
    }
    return { valid: !usernameError && !passwordError, username, password };
}

function validateMessage(rawText) {
    const text = rawText.trim();
    if (!text) {
        return { valid: false, text, error: "Сообщение не может быть пустым или состоять только из пробелов" };
    }
    if (text.length > MESSAGE_MAX_LENGTH) {
        return { valid: false, text, error: `Сообщение слишком длинное (максимум ${MESSAGE_MAX_LENGTH} символов)` };
    }
    return { valid: true, text, error: "" };
}

/* =========================================================
   Обработчики событий
   ========================================================= */

async function handleAuthSubmit(event) {
    event.preventDefault();
    showAlert(el.authError, "");
    const { valid, username, password } = validateAuthForm();
    if (!valid) {
        return;
    }

    el.authSubmit.disabled = true;
    try {
        if (state.mode === "register") {
            await register(username, password);
        }
        await login(username, password);
        localStorage.setItem(USERNAME_KEY, username);
        forgetSession();
        el.messages.replaceChildren();
        showChatView();
        await restoreOrCreateSession();
    } catch (error) {
        showAlert(el.authError, error.message || "Не удалось выполнить вход");
    } finally {
        el.authSubmit.disabled = false;
    }
}

async function handleMessageSubmit(event) {
    event.preventDefault();
    if (state.busy) {
        return;
    }

    const { valid, text, error } = validateMessage(el.messageInput.value);
    if (!valid) {
        el.messageInput.setAttribute("aria-invalid", "true");
        showAlert(el.chatError, error);
        focusInput();
        return;
    }
    el.messageInput.setAttribute("aria-invalid", "false");
    showAlert(el.chatError, "");

    if (state.sessionId === null) {
        await startNewSession();
        if (state.sessionId === null) {
            return;
        }
    }

    setBusy(true);
    const pendingUserMessage = renderMessage({ sender: "user", text, created_at: new Date().toISOString() });
    el.messageInput.value = "";
    updateCharCounter();
    autoResize();
    setTyping(true);

    try {
        const [result] = await Promise.all([sendMessage(state.sessionId, text), delay(randomTypingDelay())]);
        setTyping(false);
        renderMessage(result.bot_message);
    } catch (requestError) {
        setTyping(false);
        pendingUserMessage.remove();
        el.messageInput.value = text;
        updateCharCounter();
        autoResize();
        if (requestError instanceof ApiError && (requestError.status === 403 || requestError.status === 404)) {
            forgetSession();
        }
        handleChatError(requestError);
    } finally {
        setBusy(false);
        focusInput();
    }
}

function handleMessageKeydown(event) {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        el.messageForm.requestSubmit();
    }
}

function handleMessageInput() {
    updateCharCounter();
    autoResize();
    if (el.messageInput.value.trim()) {
        el.messageInput.setAttribute("aria-invalid", "false");
        showAlert(el.chatError, "");
    }
}

async function handleClearChat() {
    if (state.busy) {
        return;
    }
    el.messageInput.value = "";
    updateCharCounter();
    autoResize();
    await startNewSession({ notice: "Чат очищен — начата новая сессия" });
}

async function handleNewSession() {
    if (state.busy) {
        return;
    }
    await startNewSession({ notice: "Начата новая сессия" });
}

function handleLogout() {
    clearStoredState();
    el.messages.replaceChildren();
    el.sessionInfo.textContent = "";
    el.messageInput.value = "";
    showAlert(el.chatNotice, "");
    setMode("login");
    showAuthView();
}

/* =========================================================
   Инициализация
   ========================================================= */

function init() {
    el.tabs.forEach((tab) => tab.addEventListener("click", () => setMode(tab.dataset.mode)));
    el.authForm.addEventListener("submit", handleAuthSubmit);
    el.username.addEventListener("input", () => setFieldError(el.username, el.usernameError, ""));
    el.password.addEventListener("input", () => setFieldError(el.password, el.passwordError, ""));
    el.messageForm.addEventListener("submit", handleMessageSubmit);
    el.messageInput.addEventListener("keydown", handleMessageKeydown);
    el.messageInput.addEventListener("input", handleMessageInput);
    el.newSessionBtn.addEventListener("click", handleNewSession);
    el.clearChatBtn.addEventListener("click", handleClearChat);
    el.logoutBtn.addEventListener("click", handleLogout);

    setMode("login");
    if (getToken()) {
        showChatView();
        restoreOrCreateSession();
    } else {
        showAuthView();
    }
}

init();
