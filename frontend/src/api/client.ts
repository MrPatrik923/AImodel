import type {
  Camera,
  CameraRuntimeStatus,
  CrossingEvent,
  DirectionStats,
  ModelVersion,
  PageResponse,
  User,
  VirtualLine,
} from './types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? '/api/v1').replace(/\/$/, '');
const TOKEN_KEY = 'linecrossing.access_token';

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly detail?: unknown,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export const tokenStore = {
  get(): string | null {
    return window.localStorage.getItem(TOKEN_KEY);
  },
  set(token: string): void {
    window.localStorage.setItem(TOKEN_KEY, token);
  },
  clear(): void {
    window.localStorage.removeItem(TOKEN_KEY);
  },
};

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const token = tokenStore.get();
  if (token) headers.set('Authorization', `Bearer ${token}`);

  const response = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get('content-type') ?? '';
  const body: unknown = contentType.includes('application/json')
    ? await response.json()
    : await response.text();

  if (!response.ok) {
    const detail = typeof body === 'object' && body !== null && 'detail' in body
      ? (body as { detail: unknown }).detail
      : body;
    throw new ApiError(
      typeof detail === 'string' ? detail : `Request failed (${response.status})`,
      response.status,
      detail,
    );
  }
  return body as T;
}

const json = (method: string, value?: unknown): RequestInit => ({
  method,
  ...(value === undefined ? {} : { body: JSON.stringify(value) }),
});

export const api = {
  async login(username: string, password: string): Promise<{ access_token: string }> {
    return request('/auth/token', json('POST', { username, password }));
  },
  me(): Promise<User> {
    return request('/auth/me');
  },
  cameras(params = ''): Promise<PageResponse<Camera>> {
    return request(`/cameras${params}`);
  },
  camera(cameraId: string): Promise<Camera> {
    return request(`/cameras/${encodeURIComponent(cameraId)}`);
  },
  cameraStatus(cameraId: string): Promise<CameraRuntimeStatus> {
    return request(`/cameras/${encodeURIComponent(cameraId)}/status`);
  },
  startCamera(cameraId: string): Promise<CameraRuntimeStatus> {
    return request(`/cameras/${encodeURIComponent(cameraId)}/start`, json('POST'));
  },
  stopCamera(cameraId: string): Promise<CameraRuntimeStatus> {
    return request(`/cameras/${encodeURIComponent(cameraId)}/stop`, json('POST'));
  },
  createCamera(payload: { name: string; source_uri: string }): Promise<Camera> {
    return request('/cameras', json('POST', payload));
  },
  lines(cameraId: string): Promise<PageResponse<VirtualLine>> {
    return request(`/cameras/${encodeURIComponent(cameraId)}/lines`);
  },
  createLine(
    cameraId: string,
    payload: Omit<VirtualLine, 'id' | 'camera_id' | 'created_at' | 'updated_at' | 'is_active'>,
  ): Promise<VirtualLine> {
    return request(`/cameras/${encodeURIComponent(cameraId)}/lines`, json('POST', payload));
  },
  updateLine(cameraId: string, lineId: string, payload: Partial<VirtualLine>): Promise<VirtualLine> {
    return request(
      `/cameras/${encodeURIComponent(cameraId)}/lines/${encodeURIComponent(lineId)}`,
      json('PATCH', payload),
    );
  },
  events(params: URLSearchParams): Promise<PageResponse<CrossingEvent>> {
    const query = params.toString();
    return request(`/events${query ? `?${query}` : ''}`);
  },
  stats(params: URLSearchParams): Promise<DirectionStats> {
    const query = params.toString();
    return request(`/stats/crossings${query ? `?${query}` : ''}`);
  },
  models(): Promise<PageResponse<ModelVersion>> {
    return request('/models');
  },
  activateModel(versionId: string): Promise<ModelVersion> {
    return request(`/models/${encodeURIComponent(versionId)}/activate`, json('POST'));
  },
  rollbackModel(): Promise<ModelVersion> {
    return request('/models/rollback', json('POST'));
  },
  async snapshot(cameraId: string): Promise<Blob> {
    const headers = new Headers();
    const token = tokenStore.get();
    if (token) headers.set('Authorization', `Bearer ${token}`);
    const response = await fetch(
      `${API_BASE}/cameras/${encodeURIComponent(cameraId)}/snapshot`,
      { headers, cache: 'no-store' },
    );
    if (!response.ok) {
      const detail = await response.text();
      throw new ApiError(detail || `Preview request failed (${response.status})`, response.status);
    }
    return response.blob();
  },
};
