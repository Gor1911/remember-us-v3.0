import { API_BASE } from './config';
import type {
  AnimationSource,
  ApiError,
  ApiResponse,
  Tokens,
  User,
  RegisterPayload,
  MemorialPageListItem,
  MemorialPageDetail,
  CreatePagePayload,
  UpdatePagePayload,
  MediaFile,
  QrCode,
  PageAccess,
  Plan,
  PackageType,
  PaymentSessionStatus,
  PortraitStatus,
  Report,
  ReportPayload,
  ReportStatus,
} from './types';

const BASE = API_BASE;

/** Window event fired when the session can no longer be refreshed. */
export const AUTH_EXPIRED_EVENT = 'auth:expired';

// ─── Token storage (client-side only) ─────────────────────────────────────────

const storage = {
  get access()  { return typeof window !== 'undefined' ? localStorage.getItem('access')  : null; },
  get refresh() { return typeof window !== 'undefined' ? localStorage.getItem('refresh') : null; },
  set(tokens: Tokens) {
    localStorage.setItem('access',  tokens.access);
    localStorage.setItem('refresh', tokens.refresh);
  },
  clear() {
    localStorage.removeItem('access');
    localStorage.removeItem('refresh');
  },
};

// ─── Response parsing ─────────────────────────────────────────────────────────

const fail = (error: string, code: string): ApiError => ({ success: false, error, code });

function isEnvelope(value: unknown): value is { success: boolean } {
  return typeof value === 'object' && value !== null && 'success' in value;
}

async function parse<T>(res: Response): Promise<ApiResponse<T>> {
  if (res.status === 204) return { success: true, data: null as T };

  let body: unknown = null;
  try {
    const text = await res.text();
    body = text ? JSON.parse(text) : null;
  } catch {
    return fail('Unexpected server response', 'SERVER_ERROR');
  }

  if (isEnvelope(body)) return body as ApiResponse<T>;
  if (res.ok) return { success: true, data: body as T };

  const detail = (body as { detail?: unknown } | null)?.detail;
  const code = res.status === 429 ? 'RATE_LIMITED' : res.status >= 500 ? 'SERVER_ERROR' : 'REQUEST_FAILED';
  return fail(typeof detail === 'string' ? detail : 'Request failed', code);
}

async function safeFetch(url: string, init: RequestInit): Promise<Response | null> {
  try {
    return await fetch(url, init);
  } catch {
    return null;
  }
}

const NETWORK_ERROR = fail('Network error — check your connection', 'NETWORK_ERROR');

// ─── Token refresh (single-flight, handles rotating refresh tokens) ───────────
//
// Refresh tokens are single-use: the server blacklists one as soon as it is rotated. Open tabs
// share the tokens in localStorage, so a refresh is serialised across tabs with the Web Locks
// API, and a tab that finds the token already rotated by another tab simply uses the new one.

const REFRESH_LOCK = 'eol-token-refresh';

let refreshing: Promise<boolean> | null = null;

async function rotate(current: string): Promise<boolean> {
  // Another tab rotated it while this one waited for the lock: nothing to do.
  const latest = storage.refresh;
  if (latest && latest !== current) return true;

  const res = await safeFetch(`${BASE}/auth/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: current }),
  });
  if (res?.ok) {
    try {
      const data = await res.json() as { access?: string; refresh?: string };
      if (data.access) {
        // ROTATE_REFRESH_TOKENS: store the new refresh, fall back to the old one
        storage.set({ access: data.access, refresh: data.refresh ?? current });
        return true;
      }
    } catch { /* fall through */ }
  }
  // Only a definitive auth rejection should end the session, not a network blip
  if (res && res.status !== 401 && res.status !== 400 && res.status !== 403) return false;
  if (res) {
    // Lost a race with a tab that has no Web Locks support: keep its fresh tokens.
    const now = storage.refresh;
    if (now && now !== current) return true;
    storage.clear();
    if (typeof window !== 'undefined') window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));
  }
  return false;
}

function refreshTokens(): Promise<boolean> {
  if (refreshing) return refreshing;
  const current = storage.refresh;
  if (!current) return Promise.resolve(false);

  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  // The lock is held until rotate() settles (the callback returns its promise).
  const run = locks
    ? new Promise<boolean>((resolve, reject) => {
        locks.request(REFRESH_LOCK, () => rotate(current).then(resolve, reject)).catch(reject);
      })
    : rotate(current);
  const pending = run.finally(() => { refreshing = null; });
  refreshing = pending;
  return pending;
}

// ─── Core fetch with auto token-refresh ───────────────────────────────────────

async function request<T>(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<ApiResponse<T>> {
  const headers = new Headers(init.headers);
  if (init.body !== undefined) headers.set('Content-Type', 'application/json');
  if (storage.access) headers.set('Authorization', `Bearer ${storage.access}`);

  const res = await safeFetch(`${BASE}${path}`, { ...init, headers });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && storage.refresh) {
    if (await refreshTokens()) return request<T>(path, init, false);
  }

  return parse<T>(res);
}

// ─── Multipart upload (no Content-Type — browser sets boundary) ───────────────

async function upload<T>(path: string, form: FormData, retry = true): Promise<ApiResponse<T>> {
  const headers = new Headers();
  if (storage.access) headers.set('Authorization', `Bearer ${storage.access}`);

  const res = await safeFetch(`${BASE}${path}`, { method: 'POST', headers, body: form });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && storage.refresh) {
    if (await refreshTokens()) return upload<T>(path, form, false);
  }
  return parse<T>(res);
}

// ─── Auth ──────────────────────────────────────────────────────────────────────

export const auth = {
  register: (payload: RegisterPayload) =>
    request<User>('/auth/register/', { method: 'POST', body: JSON.stringify(payload) }),

  login: async (email: string, password: string): Promise<ApiResponse<Tokens>> => {
    // simplejwt returns raw { access, refresh } — no envelope
    const res = await safeFetch(`${BASE}/auth/token/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    });
    if (!res) return NETWORK_ERROR;

    let data: { access?: string; refresh?: string; detail?: string } = {};
    try { data = await res.json(); } catch { /* non-JSON body */ }

    if (res.ok && data.access && data.refresh) {
      const tokens: Tokens = { access: data.access, refresh: data.refresh };
      storage.set(tokens);
      return { success: true, data: tokens };
    }
    if (res.status === 401) {
      return fail(data.detail ?? 'Invalid email or password', 'AUTH_FAILED');
    }
    if (res.status === 429) return fail('Too many attempts, try again later', 'RATE_LIMITED');
    return fail('Something went wrong, please try again', 'SERVER_ERROR');
  },

  me: () => request<User>('/auth/me/'),

  deleteAccount: (password: string) =>
    request<null>('/auth/me/delete/', { method: 'POST', body: JSON.stringify({ password }) }),

  requestPasswordReset: (email: string) =>
    request<null>('/auth/password-reset/', { method: 'POST', body: JSON.stringify({ email }) }),

  confirmPasswordReset: (uid: string, token: string, password: string) =>
    request<null>('/auth/password-reset/confirm/', {
      method: 'POST',
      body: JSON.stringify({ uid, token, password }),
    }),

  /** Ends this session on the server too (the refresh token is blacklisted), then forgets it here. */
  logout: () => {
    const refresh = storage.refresh;
    storage.clear();
    if (!refresh) return;
    // Fire and forget: signing out must never wait for, or fail on, the network.
    void safeFetch(`${BASE}/auth/logout/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
      keepalive: true,
    });
  },
};

// ─── Binary download (owner/admin archive) ────────────────────────────────────

async function download(path: string, retry = true): Promise<ApiResponse<Blob>> {
  const headers = new Headers();
  if (storage.access) headers.set('Authorization', `Bearer ${storage.access}`);

  const res = await safeFetch(`${BASE}${path}`, { headers });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && storage.refresh) {
    if (await refreshTokens()) return download(path, false);
  }
  if (res.ok && !(res.headers.get('Content-Type') ?? '').includes('json')) {
    return { success: true, data: await res.blob() };
  }
  return parse<Blob>(res);
}

// ─── Memorial pages ────────────────────────────────────────────────────────────

export const pages = {
  list: () =>
    request<MemorialPageListItem[]>('/pages/'),

  moderationList: () =>
    request<MemorialPageListItem[]>('/pages/moderation/'),

  get: (slug: string) =>
    request<MemorialPageDetail>(`/pages/${slug}/`),

  create: (payload: CreatePagePayload) =>
    request<MemorialPageDetail>('/pages/', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  update: (slug: string, payload: UpdatePagePayload) =>
    request<MemorialPageDetail>(`/pages/${slug}/`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  delete: (slug: string) =>
    request<null>(`/pages/${slug}/`, { method: 'DELETE' }),

  exportArchive: (slug: string) =>
    download(`/pages/${slug}/export/`),

  submit: (slug: string) =>
    request<{ state: string }>(`/pages/${slug}/submit/`, { method: 'POST' }),

  approve: (slug: string) =>
    request<{ state: string }>(`/pages/${slug}/approve/`, { method: 'POST' }),

  reject: (slug: string, note?: string) =>
    request<{ state: string; moderation_note: string }>(`/pages/${slug}/reject/`, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),
};

// ─── Media ─────────────────────────────────────────────────────────────────────

export const media = {
  list: (pageSlug: string) =>
    request<MediaFile[]>(`/pages/${pageSlug}/media/`),

  upload: (pageSlug: string, form: FormData) =>
    upload<MediaFile>(`/pages/${pageSlug}/media/`, form),

  setCaption: (pageSlug: string, id: string, caption: string) =>
    request<MediaFile>(`/pages/${pageSlug}/media/${id}/`, {
      method: 'PATCH',
      body: JSON.stringify({ caption }),
    }),

  delete: (pageSlug: string, id: string) =>
    request<null>(`/pages/${pageSlug}/media/${id}/`, { method: 'DELETE' }),
};

// ─── QR ────────────────────────────────────────────────────────────────────────

export const qr = {
  generate: (pageSlug: string) =>
    request<QrCode>(`/pages/${pageSlug}/qr/generate/`, { method: 'POST' }),
};

// ─── Access: shareable link + QR (two keys) ────────────────────────────────────

export const access = {
  get: (slug: string) => request<PageAccess>(`/pages/${slug}/access/`),
  /** Issues a new web link; the old one stops working. The engraved QR keeps working. */
  rotateLink: (slug: string) => request<PageAccess>(`/pages/${slug}/rotate-link/`, { method: 'POST' }),
  generateQr: (slug: string) => request<PageAccess>(`/pages/${slug}/qr/generate/`, { method: 'POST' }),
  disableQr: (slug: string) => request<PageAccess>(`/pages/${slug}/qr/disable/`, { method: 'POST' }),
  enableQr: (slug: string) => request<PageAccess>(`/pages/${slug}/qr/enable/`, { method: 'POST' }),
  /** New QR token — printed/engraved codes stop working. */
  rotateQr: (slug: string) => request<PageAccess>(`/pages/${slug}/qr/rotate/`, { method: 'POST' }),
  downloadQr: (slug: string, format: 'png' | 'svg') => download(`/pages/${slug}/qr/download/?format=${format}`),
  /** Public: resolve an engraved QR token to the current page slug. */
  resolveQr: (token: string) => request<{ slug: string }>(`/qr/${encodeURIComponent(token)}/`),
};

// ─── Payments ──────────────────────────────────────────────────────────────────

export const payments = {
  plans: () => request<Plan[]>('/payments/plans/'),
  checkout: (slug: string, pkg: PackageType, consentAi = false) =>
    request<{ checkout_url: string }>(`/pages/${slug}/checkout/`, {
      method: 'POST',
      body: JSON.stringify({ package: pkg, consent_ai: consentAi }),
    }),
  session: (sessionId: string) =>
    request<PaymentSessionStatus>(`/payments/session/${encodeURIComponent(sessionId)}/`),
};

// ─── Living Portrait source photo (owner or admin) ─────────────────────────────

type AnimationSourceResult = { animation_source: AnimationSource | null };

export const animationSource = {
  /** Use a photo already on the memorial (main or gallery). */
  choose: (slug: string, mediaId: string) =>
    request<AnimationSourceResult>(`/pages/${slug}/animation-source/`, {
      method: 'POST',
      body: JSON.stringify({ media_id: mediaId }),
    }),
  /** Upload a photo just for the portrait (kept out of the gallery). */
  upload: (slug: string, file: File) => {
    const form = new FormData();
    form.append('file', file);
    return upload<AnimationSourceResult>(`/pages/${slug}/animation-source/`, form);
  },
  /** Back to the main photo. */
  reset: (slug: string) =>
    request<AnimationSourceResult>(`/pages/${slug}/animation-source/`, { method: 'DELETE' }),
};

// ─── Living Portrait (manual, admin) ──────────────────────────────────────────

export const livingPortrait = {
  upload: (slug: string, form: FormData) => upload<MemorialPageDetail>(`/pages/${slug}/living-portrait/`, form),
  remove: (slug: string) => request<MemorialPageDetail>(`/pages/${slug}/living-portrait/`, { method: 'DELETE' }),
  setStatus: (slug: string, status: Exclude<PortraitStatus, 'none' | 'done'>) =>
    request<MemorialPageDetail>(`/pages/${slug}/living-portrait/status/`, {
      method: 'POST',
      body: JSON.stringify({ status }),
    }),
};

// ─── Reports (complaints) & takedown ──────────────────────────────────────────

export const reports = {
  /** Public: report a memorial. */
  create: (slug: string, payload: ReportPayload) =>
    request<{ id: string }>(`/pages/${slug}/reports/`, { method: 'POST', body: JSON.stringify(payload) }),
  list: (status: ReportStatus | 'all' = 'open') => request<Report[]>(`/reports/?status=${status}`),
  resolve: (id: string, action: 'dismiss' | 'resolve' | 'hide_page', note = '') =>
    request<Report>(`/reports/${id}/resolve/`, { method: 'POST', body: JSON.stringify({ action, note }) }),
  hidePage: (slug: string, reason: string) =>
    request<{ hidden: boolean }>(`/pages/${slug}/hide/`, { method: 'POST', body: JSON.stringify({ reason }) }),
  unhidePage: (slug: string) => request<{ hidden: boolean }>(`/pages/${slug}/unhide/`, { method: 'POST' }),
};
