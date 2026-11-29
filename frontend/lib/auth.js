// Stores the API login token (only used when the backend sets APP_PASSWORD).
const KEY = "outreachos_token";

export function getToken() {
  try {
    const raw = localStorage.getItem(KEY);
    if (!raw) return null;
    const { token, expiresAt } = JSON.parse(raw);
    if (!token || (expiresAt && expiresAt * 1000 < Date.now())) {
      localStorage.removeItem(KEY);
      return null;
    }
    return token;
  } catch {
    return null;
  }
}

export function setToken(token, expiresAt) {
  try {
    localStorage.setItem(KEY, JSON.stringify({ token, expiresAt }));
  } catch {
    /* private mode – token lives for this page only */
  }
}

export function clearToken() {
  try {
    localStorage.removeItem(KEY);
  } catch {
    /* ignore */
  }
}

// Only allow same-site relative paths as a post-login destination.
export function safeNext(next) {
  return typeof next === "string" && next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function redirectToLogin() {
  if (typeof window === "undefined" || window.location.pathname === "/login") return;
  const next = encodeURIComponent(window.location.pathname + window.location.search);
  window.location.assign(`/login?next=${next}`);
}
