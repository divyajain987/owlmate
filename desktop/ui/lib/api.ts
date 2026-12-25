// Talks to the Python app. In the built app and in `npm run dev` it is the same origin ("/api/...").

export class ApiError extends Error {
  status: number;
  fields: Record<string, string>;
  code?: string;
  email?: string;

  constructor(status: number, message: string, fields: Record<string, string> = {}, code?: string, email?: string) {
    super(message);
    this.status = status;
    this.fields = fields;
    this.code = code;
    this.email = email;
  }
}

export const UNAUTHORIZED_EVENT = "owlmate:unauthorized";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

async function request<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
    credentials: "same-origin",
  });
  if (res.status === 204) return undefined as T;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const message =
      typeof detail === "string" ? detail
      : detail?.message ? detail.message
      : Array.isArray(detail) ? "Please check what you typed."
      : `Something went wrong (${res.status}).`;
    // 401 means "not logged in", or a session that ended (a parent's locks after 20 idle minutes).
    if (res.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT, { detail: { path } }));
    }
    throw new ApiError(res.status, message, detail?.fields ?? {}, detail?.code, detail?.email);
  }
  return data as T;
}

async function upload<T>(path: string, form: FormData): Promise<T> {
  // No Content-Type header: the browser adds it, with the boundary the file upload needs.
  const res = await fetch(`/api${path}`, { method: "POST", body: form, credentials: "same-origin" });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data?.detail;
    const message = typeof detail === "string" ? detail : detail?.message ?? `Something went wrong (${res.status}).`;
    if (res.status === 401 && typeof window !== "undefined") {
      window.dispatchEvent(new CustomEvent(UNAUTHORIZED_EVENT, { detail: { path } }));
    }
    throw new ApiError(res.status, message, detail?.fields ?? {}, detail?.code, detail?.email);
  }
  return data as T;
}

export const api = {
  upload,
  get: <T,>(path: string) => request<T>("GET", path),
  post: <T,>(path: string, body: unknown = {}) => request<T>("POST", path, body),
  put: <T,>(path: string, body: unknown = {}) => request<T>("PUT", path, body),
  patch: <T,>(path: string, body: unknown) => request<T>("PATCH", path, body),
  delete: <T,>(path: string) => request<T>("DELETE", path),
};
