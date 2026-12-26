import { createSSEParser } from './sse.js';

const base = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

function makeHeaders(token, json = false) {
  return {
    ...(json ? { 'Content-Type': 'application/json' } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };
}

async function errorFrom(response) {
  let detail;
  try { detail = (await response.json()).detail; } catch { /* non-JSON error */ }
  if (Array.isArray(detail)) detail = detail.map(e => e.msg).join('; ');
  return new ApiError(typeof detail === 'string' ? detail : `Request failed (${response.status})`, response.status);
}

let refreshPromise = null;

function readStoredToken() {
    return sessionStorage.getItem("twiggy.access_token") || "";
}

function tokenClaims(token) {
    try {
        const payload = token.split(".")[1]
            .replace(/-/g, "+")
            .replace(/_/g, "/");

        return JSON.parse(atob(payload));
    } catch {
        return {};
    }
}

function sameSession(first, second) {
    const a = tokenClaims(first);
    const b = tokenClaims(second);

    return Boolean(
        a.session_id &&
        a.session_id === b.session_id &&
        a.sub === b.sub
    );
}

function latestToken(original) {
    const stored = readStoredToken();

    return sameSession(original, stored)
        ? stored
        : original;
}

function tokenExpiresSoon(token) {
    const claims = tokenClaims(token);

    return !claims.exp ||
        claims.exp * 1000 - Date.now() < 180000;
}

async function refreshAccessToken(oldToken) {
    if (!sameSession(oldToken, readStoredToken())) {
        throw new ApiError("Session expired", 401);
    }

    if (!refreshPromise) {
        refreshPromise = (async () => {
            const response = await fetch(
                base + "/api/auth/refresh",
                {
                    method: "POST",
                    credentials: "include"
                }
            );

            if (!response.ok) {
                throw await errorFrom(response);
            }

            const data = await response.json();

            if (!data.token) {
                throw new ApiError("Session expired", 401);
            }

            return data.token;
        })().finally(() => {
            refreshPromise = null;
        });
    }

    const freshToken = await refreshPromise;

    if (
        !sameSession(oldToken, freshToken) ||
        !sameSession(oldToken, readStoredToken())
    ) {
        throw new ApiError("Session changed", 401);
    }

    sessionStorage.setItem(
        "twiggy.access_token",
        freshToken
    );

    return freshToken;
}

async function authFetch(path, options, token) {
    if (!token) {
        return fetch(base + path, {
            ...options,
            credentials: "include"
        });
    }

    let accessToken = latestToken(token);

    if (tokenExpiresSoon(accessToken)) {
        accessToken = await refreshAccessToken(accessToken);
    }

    const send = (currentToken) => {
        const headers = new Headers(options.headers);

        headers.set(
            "Authorization",
            `Bearer ${currentToken}`
        );

        return fetch(base + path, {
            ...options,
            headers,
            credentials: "include"
        });
    };

    let response = await send(accessToken);

    if (response.status === 401) {
        const newer = latestToken(token);

        accessToken = newer !== accessToken
            ? newer
            : await refreshAccessToken(accessToken);

        response = await send(accessToken);
    }

    return response;
}

export async function request(
    path,
    { method = "GET", token, body, signal } = {}
) {
    const response = await authFetch(path, {
        method,
        headers: makeHeaders(token, body !== undefined),
        body: body === undefined
            ? undefined
            : JSON.stringify(body),
        signal
    }, token);

    if (!response.ok) {
        throw await errorFrom(response);
    }

    return response.status === 204
        ? null
        : response.json();
}

export async function streamChat(token, message, conversationId, onEvent, signal) {
 const response = await authFetch("/api/chat/stream", {
    method: "POST",
    headers: {
        ...makeHeaders(token, true),
        Accept: "text/event-stream"
    },
    body: JSON.stringify({
        message,
        conversation_id: conversationId || null
    }),
    signal
}, token);
  if (!response.ok) throw await errorFrom(response);
  if (!response.body || !response.headers.get('content-type')?.includes('text/event-stream')) {
    throw new Error('The backend did not return an event stream.');
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  const parser = createSSEParser(onEvent);
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      parser.push(decoder.decode(value, { stream: true }));
    }
    parser.push(decoder.decode());
    parser.finish();
  } catch (error) {
    try { await reader.cancel(); } catch { /* connection already closed */ }
    throw error;
  } finally {
    reader.releaseLock();
  }
}

export const api = {
  signup: body => request('/api/auth/signup', { method: 'POST', body }),
  login: body => request('/api/auth/login', { method: 'POST', body }),
  verifyEmail: body => request('/api/auth/verify-email', { method: 'POST', body }),
  resendEmail: body => request('/api/auth/resend-email', { method: 'POST', body }),
  logout: async () => {
    if (refreshPromise) {
        await refreshPromise.catch(() => {});
    }

    return request("/api/auth/logout", {
        method: "POST"
    });
},
  updateProfile: (token, body) =>
    request("/api/auth/profile", {
        token,
        method: "PATCH",
        body
    }),

history: token =>
    request("/api/chat/history", { token }),

conversation: (token, id) =>
    request(`/api/chat/history/${encodeURIComponent(id)}`, {
        token
    }),
  profile: token => request('/api/auth/profile', { token }),
  orders: token => request('/api/orders', { token }),
  cart: token => request('/api/cart', { token }),
  update: (token, dishId, quantity) => request('/api/cart/items/' + encodeURIComponent(dishId), { token, method: 'PATCH', body: { quantity } }),
  remove: (token, dishId) => request('/api/cart/items/' + encodeURIComponent(dishId), { token, method: 'DELETE' }),
  clear: token => request('/api/cart', { token, method: 'DELETE' }),
  track: (token, id, signal) => request('/api/orders/' + encodeURIComponent(id), { token, signal }),
};
