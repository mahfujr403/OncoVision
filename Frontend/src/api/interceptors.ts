import type { AxiosInstance, InternalAxiosRequestConfig, AxiosResponse, AxiosError } from 'axios';
import axios from 'axios';
import type { ApiEnvelope, ApiError } from '@/types';
import { API_BASE_URL, API_ENDPOINTS } from '@/constants/api';

const ACCESS_TOKEN_KEY = 'oncovision_access_token';
const REFRESH_TOKEN_KEY = 'oncovision_refresh_token';

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  return localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setTokens(access: string, refresh: string): void {
  localStorage.setItem(ACCESS_TOKEN_KEY, access);
  localStorage.setItem(REFRESH_TOKEN_KEY, refresh);
}

export function clearTokens(): void {
  localStorage.removeItem(ACCESS_TOKEN_KEY);
  localStorage.removeItem(REFRESH_TOKEN_KEY);
}

// A bare axios client (no interceptors) used only for the refresh call
// itself, so refreshing never recurses through the 401 handler below.
const refreshClient = axios.create({ baseURL: API_BASE_URL, timeout: 30_000 });

async function performRefresh(): Promise<string | null> {
  const refreshToken = getRefreshToken();
  if (!refreshToken) return null;

  try {
    const response = await refreshClient.post<ApiEnvelope<{ access_token: string; refresh_token: string }>>(
      API_ENDPOINTS.AUTH.REFRESH,
      { refresh_token: refreshToken },
    );
    const data = response.data.data;
    if (!data) return null;
    // Someone who signed out in the meantime must stay signed out.
    if (getRefreshToken() !== refreshToken) return getAccessToken();
    setTokens(data.access_token, data.refresh_token);
    return data.access_token;
  } catch {
    // Another tab may have renewed the session first.
    return getRefreshToken() !== refreshToken ? getAccessToken() : null;
  }
}

let renewal: Promise<string | null> | null = null;

/**
 * Returns a token to use after the server refused `refusedToken`, or null when
 * the session has ended. Requests share one renewal, because each renewal ends
 * the session before it.
 */
export function renewSession(refusedToken: string | null): Promise<string | null> {
  const current = getAccessToken();
  if (current && current !== refusedToken) return Promise.resolve(current);
  renewal ??= performRefresh().finally(() => {
    renewal = null;
  });
  return renewal;
}

function redirectToLogin(): void {
  clearTokens();
  if (window.location.pathname !== '/login') {
    window.location.href = '/login';
  }
}

export function setupInterceptors(instance: AxiosInstance): void {
  instance.interceptors.request.use(
    (config: InternalAxiosRequestConfig) => {
      const token = getAccessToken();
      if (token) {
        config.headers.Authorization = `Bearer ${token}`;
      }
      return config;
    },
    (error: AxiosError) => Promise.reject(error),
  );

  instance.interceptors.response.use(
    (response: AxiosResponse) => response,
    async (error: AxiosError<ApiEnvelope<unknown>>) => {
      const originalRequest = error.config as
        | (InternalAxiosRequestConfig & { _retry?: boolean })
        | undefined;

      const isAuthEndpoint =
        originalRequest?.url?.includes(API_ENDPOINTS.AUTH.LOGIN) ||
        originalRequest?.url?.includes(API_ENDPOINTS.AUTH.REFRESH) ||
        originalRequest?.url?.includes(API_ENDPOINTS.AUTH.REGISTER);

      if (error.response?.status === 401 && originalRequest && !originalRequest._retry && !isAuthEndpoint) {
        originalRequest._retry = true;

        const refusedToken = String(originalRequest.headers.Authorization ?? '').replace('Bearer ', '');
        const newToken = await renewSession(refusedToken);

        if (!newToken) {
          redirectToLogin();
          return Promise.reject(buildApiError(error));
        }

        originalRequest.headers.Authorization = `Bearer ${newToken}`;
        return instance(originalRequest);
      }

      if (error.response?.status === 401 && isAuthEndpoint) {
        // A 401 on login/refresh/register itself means the session truly
        // failed — clean up rather than looping.
        clearTokens();
      }

      return Promise.reject(buildApiError(error));
    },
  );
}

function buildApiError(error: AxiosError<ApiEnvelope<unknown>>): ApiError {
  const envelope = error.response?.data;
  return {
    message: envelope?.message ?? error.message ?? 'An unexpected error occurred.',
    statusCode: error.response?.status,
    requestId: envelope?.request_id,
    errors: envelope?.errors ?? null,
  };
}
