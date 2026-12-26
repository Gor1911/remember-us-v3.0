import { API_BASE } from './config';
import type {
  AnimationSource,
  ApiError,
  ApiResponse,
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

// ─── Session (client-side only) ───────────────────────────────────────────────
//
// The access token lives in memory only. The refresh token is an HttpOnly cookie that scripts
// cannot read, so localStorage keeps just a mark that this browser is signed in: without it a guest
// page would ask the server for a session on every visit.

const SESSION_MARK = 'eol:signed-in';
/** Where tokens were stored before the cookie. Handed over once, then deleted. */
const OLD_KEYS = ['access', 'refresh'];

let accessToken: string | null = null;

const oldRefreshToken = () => localStorage.getItem('refresh');

/** True when this browser has a session (it may still turn out to have ended). */
export const hasSession = (): boolean =>
  typeof window !== 'undefined' && (localStorage.getItem(SESSION_MARK) !== null || oldRefreshToken() !== null);

function startSession(access: string) {
  accessToken = access;
  for (const key of OLD_KEYS) localStorage.removeItem(key);
  localStorage.setItem(SESSION_MARK, '1');
}

function endSession() {
  accessToken = null;
  for (const key of [SESSION_MARK, ...OLD_KEYS]) localStorage.removeItem(key);
}

const announceEnd = () => window.dispatchEvent(new Event(AUTH_EXPIRED_EVENT));

// Signing out in one tab signs out the others.
if (typeof window !== 'undefined') {
  window.addEventListener('storage', (e) => {
    if (e.key === SESSION_MARK && e.newValue === null) {
      accessToken = null;
      announceEnd();
    }
  });
}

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

// ─── Token refresh (single-flight) ────────────────────────────────────────────
//
// The server replaces the refresh cookie about once a day and then refuses the old one. A refresh
// is serialised across tabs with the Web Locks API, so each tab sends the current cookie.

const REFRESH_LOCK = 'eol-token-refresh';

let refreshing: Promise<boolean> | null = null;

async function renewAccess(): Promise<boolean> {
  const old = oldRefreshToken();
  const res = await safeFetch(`${BASE}/auth/token/refresh/`, {
    method: 'POST',
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(old ? { refresh: old } : {}),
  });
  if (res?.ok) {
    try {
      const data = await res.json() as { access?: string };
      if (data.access) {
        startSession(data.access);
        return true;
      }
    } catch { /* fall through */ }
    return false;
  }
  // Only a definitive auth rejection should end the session, not a network blip
  if (res && [400, 401, 403].includes(res.status)) {
    endSession();
    announceEnd();
  }
  return false;
}

function refreshTokens(): Promise<boolean> {
  if (refreshing) return refreshing;
  if (!hasSession()) return Promise.resolve(false);

  const locks = typeof navigator !== 'undefined' ? navigator.locks : undefined;
  // The lock is held until renewAccess() settles (the callback returns its promise).
  const run = locks
    ? new Promise<boolean>((resolve, reject) => {
        locks.request(REFRESH_LOCK, () => renewAccess().then(resolve, reject)).catch(reject);
      })
    : renewAccess();
  const pending = run.finally(() => { refreshing = null; });
  refreshing = pending;
  return pending;
}

/** Adds the access token, asking for one first when the page has just been loaded. */
async function authorize(headers: Headers): Promise<Headers> {
  if (!accessToken) await refreshTokens();
  if (accessToken) headers.set('Authorization', `Bearer ${accessToken}`);
  return headers;
}

// ─── Core fetch with auto token-refresh ───────────────────────────────────────

async function request<T>(
  path: string,
  init: RequestInit = {},
  retry = true,
): Promise<ApiResponse<T>> {
  const headers = await authorize(new Headers(init.headers));
  if (init.body !== undefined) headers.set('Content-Type', 'application/json');

  const res = await safeFetch(`${BASE}${path}`, { ...init, headers });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && hasSession()) {
    if (await refreshTokens()) return request<T>(path, init, false);
  }

  return parse<T>(res);
}

// ─── Multipart upload (no Content-Type — browser sets boundary) ───────────────

async function upload<T>(path: string, form: FormData, retry = true): Promise<ApiResponse<T>> {
  const headers = await authorize(new Headers());

  const res = await safeFetch(`${BASE}${path}`, { method: 'POST', headers, body: form });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && hasSession()) {
    if (await refreshTokens()) return upload<T>(path, form, false);
  }
  return parse<T>(res);
}

// ─── Auth ──────────────────────────────────────────────────────────────────────

export const auth = {
  register: (payload: RegisterPayload) =>
    request<User>('/auth/register/', { method: 'POST', body: JSON.stringify(payload) }),

  /** `otp`: code from an authenticator app, asked for with `OTP_REQUIRED` (administrators only). */
  login: async (email: string, password: string, otp = ''): Promise<ApiResponse<null>> => {
    // Success is a raw { access }, no envelope; the refresh token arrives as a cookie
    const res = await safeFetch(`${BASE}/auth/token/`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password, ...(otp && { otp }) }),
    });
    if (!res) return NETWORK_ERROR;

    let data: { access?: string; error?: string; code?: string } = {};
    try { data = await res.json(); } catch { /* non-JSON body */ }

    if (res.ok && data.access) {
      startSession(data.access);
      return { success: true, data: null };
    }
    if (data.code?.startsWith('OTP_')) return fail(data.error ?? 'Enter your code', data.code);
    if (res.status === 401) return fail('Invalid email or password', 'AUTH_FAILED');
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
    if (!hasSession()) return;
    const old = oldRefreshToken();
    endSession();
    // Fire and forget: signing out must never wait for, or fail on, the network.
    void safeFetch(`${BASE}/auth/logout/`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(old ? { refresh: old } : {}),
      keepalive: true,
    });
  },
};

// ─── Binary download (owner/admin archive) ────────────────────────────────────

async function download(path: string, retry = true): Promise<ApiResponse<Blob>> {
  const headers = await authorize(new Headers());

  const res = await safeFetch(`${BASE}${path}`, { headers });
  if (!res) return NETWORK_ERROR;

  if (res.status === 401 && retry && hasSession()) {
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

  /** `version`: the content version that was reviewed; CONTENT_CHANGED when there is a newer one. */
  approve: (slug: string, version: number) =>
    request<{ state: string }>(`/pages/${slug}/approve/`, {
      method: 'POST',
      body: JSON.stringify({ version }),
    }),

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
