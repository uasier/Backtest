import type { PageQuery, Paginated } from './types';

import { requestClient } from '#/api/request';

const BASE = '/permissions';

export interface PermissionRole {
  code: string;
  created_at?: string;
  description: string;
  enabled: boolean;
  id: number;
  is_builtin: boolean;
  name: string;
  permission_codes: string[];
  sort_order: number;
  updated_at?: string;
}

export interface PermissionItem {
  action: string;
  api_method: string;
  api_path: string;
  code: string;
  component_key: string;
  description: string;
  enabled: boolean;
  id: number;
  is_builtin: boolean;
  module: string;
  name: string;
  parent_code: string;
  page_path: string;
  permission_type: 'api' | 'button' | 'data' | 'menu';
  resource: string;
  route_name: string;
  sort_order: number;
  subject_assignments: PermissionSubjectAssignment[];
  ui_action_key: string;
}

export interface PermissionTreeNode {
  children?: PermissionTreeNode[];
  code?: string;
  key: string;
  permission_type?: string;
  title: string;
}

export interface PermissionItemListResult {
  count: number;
  results: PermissionItem[];
  tree: PermissionTreeNode[];
}

export interface PermissionMatrixResult {
  count: number;
  permissions: PermissionItem[];
  roles: PermissionRole[];
  tree: PermissionTreeNode[];
}

export type PermissionSubjectType = 'user';

export interface PermissionSubjectAssignment {
  created_at?: string;
  enabled: boolean;
  id: number;
  permission_code: string;
  subject_key: string;
  subject_name: string;
  subject_type: PermissionSubjectType;
  updated_at?: string;
}

export interface PermissionSubjectOption {
  description: string;
  subject_key: string;
  subject_name: string;
  subject_type: PermissionSubjectType;
}

export interface PermissionUserRoleItem {
  email: string;
  role_codes: string[];
  status: string;
  user_key: string;
  username: string;
}

export interface PermissionUserPermissionResult {
  count: number;
  permission_codes: string[];
  permissions: PermissionItem[];
  role_codes: string[];
  user: PermissionUserRoleItem;
}

export interface PermissionRoleQuery {
  q?: string;
}

export interface PermissionUserRoleQuery extends PageQuery {
  q?: string;
  role?: string;
}

export interface PermissionSubjectOptionQuery extends PageQuery {
  q?: string;
  type?: PermissionSubjectType;
}

export function listPermissionRoles(params?: PermissionRoleQuery) {
  return requestClient.get<{ count: number; results: PermissionRole[] }>(
    `${BASE}/roles/`,
    { params },
  );
}

export function createPermissionRole(payload: Partial<PermissionRole>) {
  return requestClient.post<PermissionRole>(`${BASE}/roles/`, payload);
}

export function updatePermissionRole(
  roleId: number | string,
  payload: Partial<PermissionRole>,
) {
  return requestClient.put<PermissionRole>(`${BASE}/roles/${roleId}/`, payload);
}

export function deletePermissionRole(roleId: number | string) {
  return requestClient.delete(`${BASE}/roles/${roleId}/`);
}

export function updateRolePermissions(
  roleId: number | string,
  permissionCodes: string[],
) {
  return requestClient.put<PermissionRole>(
    `${BASE}/roles/${roleId}/permissions/`,
    { permission_codes: permissionCodes },
  );
}

export function getPermissionMatrix() {
  return requestClient.get<PermissionMatrixResult>(`${BASE}/matrix/`);
}

export function updatePermissionItemRoles(
  permissionCode: string,
  roleCodes: string[],
) {
  return requestClient.put<PermissionMatrixResult>(
    `${BASE}/items/${encodeURIComponent(permissionCode)}/roles/`,
    { role_codes: roleCodes },
  );
}

export function updatePermissionItemSubjects(
  permissionCode: string,
  payload: { user_keys: string[] },
) {
  return requestClient.put<PermissionMatrixResult>(
    `${BASE}/items/${encodeURIComponent(permissionCode)}/subjects/`,
    payload,
  );
}

export function listPermissionSubjectOptions(
  params?: PermissionSubjectOptionQuery,
) {
  return requestClient.get<Paginated<PermissionSubjectOption>>(
    `${BASE}/subjects/`,
    { params },
  );
}

export function listPermissionItems(params?: { module?: string; q?: string }) {
  return requestClient.get<PermissionItemListResult>(`${BASE}/items/`, {
    params,
  });
}

export function syncBuiltinPermissions() {
  return requestClient.post<{ permissions: number; roles: number }>(
    `${BASE}/items/sync/`,
  );
}

export function listPermissionUserRoles(params?: PermissionUserRoleQuery) {
  return requestClient.get<Paginated<PermissionUserRoleItem>>(
    `${BASE}/user-roles/`,
    { params },
  );
}

export function updatePermissionUserRoles(
  userKey: string,
  roleCodes: string[],
) {
  return requestClient.put<PermissionUserRoleItem>(
    `${BASE}/user-roles/${encodeURIComponent(userKey)}/`,
    { role_codes: roleCodes },
  );
}

export function getPermissionUserPermissions(userKey: string) {
  return requestClient.get<PermissionUserPermissionResult>(
    `${BASE}/user-roles/${encodeURIComponent(userKey)}/permissions/`,
  );
}
