// Thin client for the OutreachOS FastAPI backend.
import { clearToken, getToken, redirectToLogin } from "./auth";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function detailMessage(body, status) {
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail.length) {
    return detail
      .map((d) => `${(d.loc || []).filter((p) => p !== "body").join(".")}: ${d.msg}`)
      .join("; ");
  }
  return `Request failed (${status})`;
}

export async function request(path, { method = "GET", body, raw = false } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(`Cannot reach the API at ${API_URL}. Is the backend running?`, 0);
  }
  if (res.status === 401 && !path.startsWith("/api/auth/")) {
    clearToken();
    redirectToLogin();
    throw new ApiError("Please sign in", 401);
  }
  if (!res.ok) {
    let payload = null;
    try {
      payload = await res.json();
    } catch {
      /* non-JSON error */
    }
    throw new ApiError(detailMessage(payload, res.status), res.status);
  }
  if (raw) return res;
  if (res.status === 204) return null;
  return res.json();
}

const qs = (params) => {
  const s = new URLSearchParams(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")
  ).toString();
  return s ? `?${s}` : "";
};

// Downloads the CSV export through fetch so the login token is sent along.
async function downloadExport() {
  const res = await request("/api/accounts/export", { raw: true });
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = `outreachos-accounts-${new Date().toISOString().slice(0, 10)}.csv`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export const api = {
  authStatus: () => request("/api/auth/status"),
  login: (password, email) => request("/api/auth/login", { method: "POST", body: { password, email: email || null } }),
  me: () => request("/api/auth/me"),
  downloadExport,
  status: () => request("/api/system/status"),
  meta: () => request("/api/system/meta"),
  seed: () => request("/api/system/seed", { method: "POST" }),
  saveWeights: (weights) => request("/api/system/weights", { method: "PUT", body: { weights } }),
  resetWeights: () => request("/api/system/weights", { method: "DELETE" }),
  runDaily: () => request("/api/system/run-daily", { method: "POST" }),
  dashboard: (params = {}) => request(`/api/dashboard${qs(params)}`),

  accounts: (params = {}) => request(`/api/accounts${qs(params)}`),
  account: (id) => request(`/api/accounts/${id}`),
  createAccount: (data) => request("/api/accounts", { method: "POST", body: data }),
  updateAccount: (id, data) => request(`/api/accounts/${id}`, { method: "PATCH", body: data }),
  deleteAccount: (id) => request(`/api/accounts/${id}`, { method: "DELETE" }),
  analyze: (id) => request(`/api/accounts/${id}/analyze`, { method: "POST" }),
  analyzeAll: (body = {}) => request("/api/accounts/analyze-all", { method: "POST", body }),
  analyses: (id) => request(`/api/accounts/${id}/analyses`),
  importCsv: (csv) => request("/api/accounts/import", { method: "POST", body: { csv } }),
  refreshAllSignals: (params = {}) => request(`/api/accounts/refresh-signals${qs(params)}`, { method: "POST" }),
  refreshSignals: (id) => request(`/api/accounts/${id}/signals/refresh`, { method: "POST" }),
  enrichPreview: (website) => request("/api/accounts/enrich-preview", { method: "POST", body: { website } }),
  enrich: (id, overwrite = false) => request(`/api/accounts/${id}/enrich`, { method: "POST", body: { overwrite } }),

  addContact: (id, data) => request(`/api/accounts/${id}/contacts`, { method: "POST", body: data }),
  deleteContact: (id, cid) => request(`/api/accounts/${id}/contacts/${cid}`, { method: "DELETE" }),
  addSignal: (id, data) => request(`/api/accounts/${id}/signals`, { method: "POST", body: data }),
  deleteSignal: (id, sid) => request(`/api/accounts/${id}/signals/${sid}`, { method: "DELETE" }),
  knowledge: (id) => request(`/api/accounts/${id}/knowledge`),
  addKnowledge: (id, data) => request(`/api/accounts/${id}/knowledge`, { method: "POST", body: data }),
  deleteKnowledge: (id, did) => request(`/api/accounts/${id}/knowledge/${did}`, { method: "DELETE" }),

  emails: (params = {}) => request(`/api/outreach/emails${qs(params)}`),
  generateEmail: (data) => request("/api/outreach/generate", { method: "POST", body: data }),
  updateEmail: (id, data) => request(`/api/outreach/emails/${id}`, { method: "PATCH", body: data }),
  deleteEmail: (id) => request(`/api/outreach/emails/${id}`, { method: "DELETE" }),
  followUp: (id, tone) => request(`/api/outreach/emails/${id}/follow-up`, { method: "POST", body: { tone } }),
  sendEmail: (id) => request(`/api/outreach/emails/${id}/send`, { method: "POST" }),
  checkReplies: () => request("/api/outreach/check-replies", { method: "POST" }),

  users: () => request("/api/users"),
  createUser: (data) => request("/api/users", { method: "POST", body: data }),
  updateUser: (id, data) => request(`/api/users/${id}`, { method: "PATCH", body: data }),
  deleteUser: (id) => request(`/api/users/${id}`, { method: "DELETE" }),

  intentWorkflow: (data) => request("/api/intent/workflow", { method: "POST", body: data }),
  quickOutreach: (data) => request("/api/outreach", { method: "POST", body: data }),
};
