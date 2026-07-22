/** 本地账号密码鉴权 API。 */
import { baseRequestClient, requestClient } from '#/api/request';

export namespace AuthApi {
  export interface LoginParams {
    password: string;
    username: string;
  }

  export interface AccountCredentials {
    password: string;
    username: string;
  }

  export interface SetupStatus {
    registration_enabled: boolean;
    requires_admin_setup: boolean;
  }

  export interface RegistrationResult {
    approval_status: 'pending';
    detail: string;
    ok: boolean;
  }

  export interface BackendUser {
    date_joined?: string;
    display_name?: string;
    email?: string;
    first_name?: string;
    id: number;
    is_active?: boolean;
    is_staff?: boolean;
    last_name?: string;
    role?: string;
    roles?: string[];
    username: string;
  }

  export interface LoginResult {
    access: string;
    accessCodes?: string[];
    access_codes?: string[];
    name?: string;
    refresh: string;
    token?: string;
    user: BackendUser;
    username?: string;
  }

  export interface RefreshResult {
    access: string;
  }
}

export async function loginApi(data: AuthApi.LoginParams) {
  return requestClient.post<AuthApi.LoginResult>('/auth/login/', data);
}

export function getAccountSetupStatusApi() {
  return baseRequestClient.get<AuthApi.SetupStatus>('/auth/setup-status/');
}

export function bootstrapAdminApi(data: AuthApi.AccountCredentials) {
  return baseRequestClient.post('/auth/bootstrap-admin/', data);
}

export function registerApi(data: AuthApi.AccountCredentials) {
  return baseRequestClient.post<AuthApi.RegistrationResult>(
    '/auth/register/',
    data,
  );
}

export async function refreshTokenApi(refreshToken: string): Promise<string> {
  const response = await baseRequestClient.post<AuthApi.RefreshResult>(
    '/auth/refresh/',
    { refresh: refreshToken },
  );
  return response?.access ?? '';
}

export async function logoutApi(refreshToken?: string) {
  return baseRequestClient.post(
    '/auth/logout/',
    refreshToken ? { refresh: refreshToken } : {},
  );
}

export async function changePasswordApi(data: { new_password: string }) {
  return requestClient.post('/auth/change-password/', data);
}

export async function getMeApi() {
  return requestClient.get<AuthApi.BackendUser>('/auth/me/');
}

export async function updateProfileApi(
  data: Partial<
    Pick<AuthApi.BackendUser, 'email' | 'first_name' | 'last_name'>
  >,
) {
  return requestClient.request<AuthApi.BackendUser>('/auth/me/', {
    data,
    method: 'PATCH',
  });
}

export function getAccessCodesApi() {
  return requestClient.get<string[]>('/auth/access-codes/');
}
