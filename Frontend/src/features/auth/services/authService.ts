import { axiosInstance, unwrap, setTokens, clearTokens, getRefreshToken } from '@/api';
import { API_ENDPOINTS } from '@/constants/api';
import type { ApiEnvelope, AuthTokens, User } from '@/types';

// Real backend contract — verified against app/schemas/auth.py and
// app/api/v1/auth.py. Do not add fields (e.g. role selection at
// registration): the backend always creates new accounts with role="user".

export interface RegisterPayload {
  full_name: string;
  email: string;
  password: string;
  confirm_password: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}

interface LoginResponseData extends AuthTokens {
  user: User;
}

async function register(payload: RegisterPayload): Promise<User> {
  const response = await axiosInstance.post<ApiEnvelope<User>>(API_ENDPOINTS.AUTH.REGISTER, payload);
  return unwrap(response.data);
}

// Every failure must reach the caller. Never create a user or a session here:
// only the server decides who is signed in and with which role.
async function login(payload: LoginPayload): Promise<{ user: User; tokens: AuthTokens }> {
  const response = await axiosInstance.post<ApiEnvelope<LoginResponseData>>(API_ENDPOINTS.AUTH.LOGIN, payload);
  const { user, ...tokens } = unwrap(response.data);
  setTokens(tokens.access_token, tokens.refresh_token);
  return { user, tokens };
}

async function getMe(): Promise<User> {
  const response = await axiosInstance.get<ApiEnvelope<{ user: User }>>(API_ENDPOINTS.AUTH.ME);
  return unwrap(response.data).user;
}

async function logout(): Promise<void> {
  const refreshToken = getRefreshToken();
  try {
    if (refreshToken) {
      await axiosInstance.post(API_ENDPOINTS.AUTH.LOGOUT, { refresh_token: refreshToken });
    }
  } catch {
    // Ignore backend logout error if offline
  } finally {
    clearTokens();
  }
}

async function logoutAll(): Promise<void> {
  // A failure must reach the user. Otherwise they believe that a lost device is signed out.
  await axiosInstance.post(API_ENDPOINTS.AUTH.LOGOUT_ALL);
  clearTokens();
}

export const authService = {
  register,
  login,
  getMe,
  logout,
  logoutAll,
};
