/**
 * Модуль работы с API бэкенда «Чат-бот поддержки».
 * Все функции асинхронные, используют fetch и автоматически подставляют
 * заголовок Authorization: Bearer <token>, если токен сохранён в localStorage.
 */

const TOKEN_KEY = "support_bot_token";

export class ApiError extends Error {
    constructor(status, message) {
        super(message);
        this.name = "ApiError";
        this.status = status;
    }
}

export function getToken() {
    return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
    localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken() {
    localStorage.removeItem(TOKEN_KEY);
}

function extractErrorMessage(data, status) {
    if (data && typeof data.detail === "string") {
        return data.detail;
    }
    if (data && Array.isArray(data.detail)) {
        return data.detail
            .map((item) => String(item.msg || "Некорректные данные").replace(/^Value error, /, ""))
            .join("\n");
    }
    if (status >= 500) {
        return "Ошибка сервера. Попробуйте позже.";
    }
    return `Ошибка запроса (код ${status})`;
}

async function request(path, { method = "GET", body, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    if (body !== undefined) {
        headers["Content-Type"] = "application/json";
    }
    if (auth) {
        const token = getToken();
        if (token) {
            headers.Authorization = `Bearer ${token}`;
        }
    }

    let response;
    try {
        response = await fetch(path, {
            method,
            headers,
            body: body !== undefined ? JSON.stringify(body) : undefined,
        });
    } catch (networkError) {
        throw new ApiError(0, "Сервер недоступен. Проверьте подключение и попробуйте снова.");
    }

    const text = await response.text();
    let data = null;
    if (text) {
        try {
            data = JSON.parse(text);
        } catch (parseError) {
            data = null;
        }
    }

    if (!response.ok) {
        throw new ApiError(response.status, extractErrorMessage(data, response.status));
    }
    return data;
}

/** POST /auth/register — регистрация пользователя. */
export async function register(username, password) {
    return request("/auth/register", { method: "POST", body: { username, password }, auth: false });
}

/** POST /auth/login — вход; сохраняет полученный JWT-токен в localStorage. */
export async function login(username, password) {
    const data = await request("/auth/login", { method: "POST", body: { username, password }, auth: false });
    setToken(data.access_token);
    return data;
}

/** POST /chat/session — создание новой сессии (ответ содержит приветствие бота). */
export async function createSession() {
    return request("/chat/session", { method: "POST" });
}

/** POST /chat/message — отправка сообщения; возвращает { user_message, bot_message }. */
export async function sendMessage(sessionId, text) {
    return request("/chat/message", { method: "POST", body: { session_id: sessionId, text } });
}

/** GET /chat/history/{session_id} — история переписки сессии. */
export async function getHistory(sessionId) {
    return request(`/chat/history/${encodeURIComponent(sessionId)}`);
}
