import type { PageQuery, Paginated } from './types';

import { requestClient } from './request';

const BASE = '/system/users';

export interface ManagedSystemUser {
  approval_status: 'approved' | 'pending' | 'rejected';
  date_joined: string;
  display_name: string;
  email: string;
  first_name: string;
  has_usable_password: boolean;
  id: number;
  is_active: boolean;
  is_staff: boolean;
  is_superuser: boolean;
  last_login?: null | string;
  last_name: string;
  permission_subject_key: string;
  role: string;
  roles: string[];
  reviewed_at?: null | string;
  reviewed_by_username?: null | string;
  username: string;
}

export interface ManagedSystemUserQuery extends PageQuery {
  approval_status?: string;
  is_active?: string;
  is_staff?: string;
  pageSize?: number;
  role?: string;
  search?: string;
}

export interface ManagedSystemUserPayload {
  email?: string;
  first_name?: string;
  is_active?: boolean;
  is_staff?: boolean;
  last_name?: string;
  password?: string;
  role_codes?: string[];
  username?: string;
}

export function listManagedSystemUsers(params?: ManagedSystemUserQuery) {
  return requestClient.get<Paginated<ManagedSystemUser>>(`${BASE}/`, {
    params,
  });
}

export function createManagedSystemUser(payload: ManagedSystemUserPayload) {
  return requestClient.post<ManagedSystemUser>(`${BASE}/`, payload);
}

export function updateManagedSystemUser(
  userId: number | string,
  payload: ManagedSystemUserPayload,
) {
  return requestClient.put<ManagedSystemUser>(`${BASE}/${userId}/`, payload);
}

export function resetManagedSystemUserPassword(
  userId: number | string,
  newPassword: string,
) {
  return requestClient.post<ManagedSystemUser>(
    `${BASE}/${userId}/reset-password/`,
    { new_password: newPassword },
  );
}

export function reviewManagedSystemUserRegistration(
  userId: number | string,
  approvalStatus: 'approved' | 'rejected',
) {
  return requestClient.put<ManagedSystemUser>(`${BASE}/${userId}/approval/`, {
    approval_status: approvalStatus,
  });
}
