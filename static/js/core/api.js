// Cliente de /api/v1/: JSON, cabecera CSRF y errores de dominio (422 {code, message, field}).
const BASE = "/api/v1";

export class ApiError extends Error {
  constructor(status, body) {
    super(messageFrom(status, body));
    this.status = status;
    this.body = body;
    this.field = body?.field ?? null;
  }
}

function messageFrom(status, body) {
  if (body?.message) return body.message;
  // Errores de forma de Ninja: {detail: [{loc, msg}]}
  if (Array.isArray(body?.detail)) return body.detail.map((d) => d.msg).join(" ");
  if (typeof body?.detail === "string") return body.detail;
  return `Error ${status}`;
}

function csrfToken() {
  const meta = document.querySelector('meta[name="csrf-token"]');
  if (meta) return meta.content;
  const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
  return match ? decodeURIComponent(match[1]) : "";
}

export async function request(method, path, body) {
  const init = { method, headers: { Accept: "application/json" }, credentials: "same-origin" };
  if (method !== "GET") init.headers["X-CSRFToken"] = csrfToken();
  if (body !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }
  const response = await fetch(BASE + path, init);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(response.status, data);
  return data;
}

export const api = {
  get: (path) => request("GET", path),
  post: (path, body) => request("POST", path, body),
  put: (path, body) => request("PUT", path, body),
  patch: (path, body) => request("PATCH", path, body),
  del: (path) => request("DELETE", path),
};
