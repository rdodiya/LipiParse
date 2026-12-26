// Core API client. Bearer token only, no cookies (PRD 8.4). Error body shape: {code, message, retryable} (PRD 8.2).
export class ApiError extends Error {
  code: string;
  retryable: boolean;
  status: number;
  constructor(code: string, message: string, retryable: boolean, status: number) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.retryable = retryable;
    this.status = status;
  }
}

export interface Api {
  get<T>(path: string, query?: Record<string, string>): Promise<T>;
  post<T>(path: string, body?: unknown | FormData): Promise<T>;
  patch<T>(path: string, body: unknown): Promise<T>;
  put<T>(path: string, body: unknown): Promise<T>;
  del(path: string): Promise<void>;
  blob(path: string): Promise<Blob>;
}

export function createApi(cfg: { apiBase: string }, getToken: () => string | null, onUnauthorized: () => void): Api {
  async function call(method: string, path: string, body?: unknown, query?: Record<string, string>): Promise<Response> {
    const qs = query && Object.keys(query).length ? `?${new URLSearchParams(query)}` : '';
    const headers: Record<string, string> = {};
    const token = getToken();
    if (token) headers.Authorization = `Bearer ${token}`;
    let payload: BodyInit | undefined;
    if (body instanceof FormData) payload = body; // the browser sets the multipart boundary
    else if (body !== undefined) {
      headers['Content-Type'] = 'application/json';
      payload = JSON.stringify(body);
    }
    let res: Response;
    try {
      res = await fetch(`${cfg.apiBase}${path}${qs}`, { method, headers, body: payload });
    } catch {
      throw new ApiError('service_unreachable', 'The service could not be reached.', true, 0);
    }
    if (res.ok) return res;
    const e = (await res.json().catch(() => ({}))) as { code?: string; message?: string; retryable?: boolean };
    const err = new ApiError(
      e.code ?? 'http_error',
      e.message ?? `Request failed (${res.status}).`,
      e.retryable ?? res.status >= 500,
      res.status,
    );
    if (res.status === 401 && getToken() === token) onUnauthorized(); // a late 401 for an old token must not end a newer session
    throw err;
  }

  const json = async <T>(p: Promise<Response>) => (await p).json() as Promise<T>;
  return {
    get: (path, query) => json(call('GET', path, undefined, query)),
    post: (path, body) => json(call('POST', path, body)),
    patch: (path, body) => json(call('PATCH', path, body)),
    put: (path, body) => json(call('PUT', path, body)),
    del: async (path) => void (await call('DELETE', path)),
    blob: async (path) => (await call('GET', path)).blob(),
  };
}
