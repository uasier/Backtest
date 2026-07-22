<script setup lang="ts">
import type {
  PermissionItem,
  PermissionRole,
  PermissionSubjectOption,
  PermissionUserRoleItem,
} from '#/api';

import { computed, onMounted, reactive, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';

import {
  Alert,
  Avatar,
  Button,
  Card,
  Checkbox,
  Form,
  FormItem,
  Input,
  InputNumber,
  message,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tabs,
  Tag,
} from 'ant-design-vue';

import {
  createPermissionRole,
  deletePermissionRole,
  getPermissionMatrix,
  getPermissionUserPermissions,
  listPermissionRoles,
  listPermissionSubjectOptions,
  listPermissionUserRoles,
  syncBuiltinPermissions,
  updatePermissionItemRoles,
  updatePermissionItemSubjects,
  updatePermissionRole,
  updatePermissionUserRoles,
  updateRolePermissions,
} from '#/api';
import { getErrorMessage } from '#/utils/error';
import { resolveServerPaginationChange } from '#/utils/server-pagination';

import { roleTagColor } from './permission-display';

defineOptions({ name: 'PermissionManage' });

const { hasAccessByCodes } = useAccess();
const activeTab = ref('roles');
const roles = ref<PermissionRole[]>([]);
const permissions = ref<PermissionItem[]>([]);
const users = ref<PermissionUserRoleItem[]>([]);
const roleLoading = ref(false);
const matrixLoading = ref(false);
const userLoading = ref(false);
const savingKey = ref('');
const subjectSearching = ref(false);
const subjectOptions = ref<PermissionSubjectOption[]>([]);
const userQuery = reactive({ q: '', role: '' });
const userPagination = reactive({
  current: 1,
  onChange: handleUserPaginationChange,
  pageSize: 50,
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  total: 0,
});

const roleModalOpen = ref(false);
const roleFormRef = ref();
const editingRole = ref<null | PermissionRole>(null);
const roleForm = reactive({
  code: '',
  description: '',
  enabled: true,
  name: '',
  sort_order: 1000,
});
const roleSaving = ref(false);

const permissionModalOpen = ref(false);
const permissionRole = ref<null | PermissionRole>(null);
const selectedPermissionCodes = ref<string[]>([]);
const permissionSaving = ref(false);

const userPermissionOpen = ref(false);
const viewingUser = ref<null | PermissionUserRoleItem>(null);
const userPermissionItems = ref<PermissionItem[]>([]);
const userPermissionLoading = ref(false);

const matrixRoleDrafts = reactive<Record<string, string[]>>({});
const matrixUserDrafts = reactive<Record<string, string[]>>({});

const canCreateRole = computed(() => hasAccessByCodes(['system:role:create']));
const canUpdateRole = computed(() => hasAccessByCodes(['system:role:update']));
const canDeleteRole = computed(() => hasAccessByCodes(['system:role:delete']));
const canWritePermissions = computed(() =>
  hasAccessByCodes([
    'system:permission:manage',
    'system:permission-matrix:write',
    'system:role:permission:write',
  ]),
);
const canWriteUserRoles = computed(() =>
  hasAccessByCodes(['system:user-role:write']),
);
const canSync = computed(() => hasAccessByCodes(['system:permission:sync']));

const roleOptions = computed(() =>
  roles.value
    .filter((role) => role.enabled)
    .map((role) => ({
      label: `${role.name}（${role.code}）`,
      value: role.code,
    })),
);
const permissionOptions = computed(() =>
  permissions.value.map((item) => ({
    label: `${item.name}（${item.code}）`,
    value: item.code,
  })),
);

const roleColumns = [
  { key: 'role', title: '角色', width: 260 },
  { dataIndex: 'description', key: 'description', title: '说明' },
  { key: 'permission_count', title: '权限数', width: 110 },
  { key: 'status', title: '状态', width: 100 },
  { fixed: 'right' as const, key: 'action', title: '操作', width: 230 },
];
const matrixColumns = [
  { key: 'permission', title: '权限点', width: 330 },
  { key: 'roles', title: '角色授权', width: 360 },
  { key: 'users', title: '用户直授', width: 360 },
];
const userColumns = [
  { key: 'user', title: '本地用户', width: 280 },
  { dataIndex: 'user_key', key: 'username', title: '用户名', width: 180 },
  { key: 'roles', title: '角色', width: 360 },
  { fixed: 'right' as const, key: 'action', title: '操作', width: 120 },
];

async function loadRoles() {
  roleLoading.value = true;
  try {
    const response = await listPermissionRoles();
    roles.value = response.results || [];
  } catch (error) {
    message.error(getErrorMessage(error, '角色加载失败'));
  } finally {
    roleLoading.value = false;
  }
}

function hydrateMatrixDrafts(
  items: PermissionItem[],
  nextRoles: PermissionRole[],
) {
  for (const item of items) {
    matrixRoleDrafts[item.code] = nextRoles
      .filter((role) => role.permission_codes.includes(item.code))
      .map((role) => role.code);
    matrixUserDrafts[item.code] = item.subject_assignments
      .filter((assignment) => assignment.subject_type === 'user')
      .map((assignment) => assignment.subject_key);
  }
}

async function loadMatrix() {
  matrixLoading.value = true;
  try {
    const result = await getPermissionMatrix();
    roles.value = result.roles || [];
    permissions.value = result.permissions || [];
    hydrateMatrixDrafts(permissions.value, roles.value);
  } catch (error) {
    message.error(getErrorMessage(error, '权限矩阵加载失败'));
  } finally {
    matrixLoading.value = false;
  }
}

async function loadUsers() {
  userLoading.value = true;
  try {
    const result = await listPermissionUserRoles({
      page: userPagination.current,
      page_size: userPagination.pageSize,
      q: userQuery.q.trim(),
      role: userQuery.role,
    });
    users.value = result.results || [];
    userPagination.total = result.count || 0;
  } catch (error) {
    message.error(getErrorMessage(error, '用户授权加载失败'));
  } finally {
    userLoading.value = false;
  }
}

function handleUserPaginationChange(current: number, pageSize: number) {
  Object.assign(
    userPagination,
    resolveServerPaginationChange(userPagination, current, pageSize),
  );
  void loadUsers();
}

function queryUsers() {
  userPagination.current = 1;
  void loadUsers();
}

function resetRoleForm() {
  Object.assign(roleForm, {
    code: '',
    description: '',
    enabled: true,
    name: '',
    sort_order: 1000,
  });
}

function openCreateRole() {
  editingRole.value = null;
  resetRoleForm();
  roleModalOpen.value = true;
}

function openEditRole(record: Record<string, any>) {
  const role = record as PermissionRole;
  editingRole.value = role;
  Object.assign(roleForm, {
    code: role.code,
    description: role.description || '',
    enabled: role.enabled,
    name: role.name,
    sort_order: role.sort_order,
  });
  roleModalOpen.value = true;
}

async function saveRole() {
  try {
    await roleFormRef.value?.validate();
  } catch {
    return;
  }
  roleSaving.value = true;
  try {
    const payload = { ...roleForm };
    if (editingRole.value) {
      await updatePermissionRole(editingRole.value.id, payload);
      message.success('角色已更新');
    } else {
      await createPermissionRole(payload);
      message.success('角色已创建');
    }
    roleModalOpen.value = false;
    await Promise.all([loadRoles(), loadMatrix()]);
  } catch (error) {
    message.error(getErrorMessage(error, '角色保存失败'));
  } finally {
    roleSaving.value = false;
  }
}

async function removeRole(record: Record<string, any>) {
  const role = record as PermissionRole;
  try {
    await deletePermissionRole(role.id);
    message.success('角色已删除');
    await Promise.all([loadRoles(), loadMatrix()]);
  } catch (error) {
    message.error(getErrorMessage(error, '角色删除失败'));
  }
}

async function openPermissionEditor(record: Record<string, any>) {
  const role = record as PermissionRole;
  if (permissions.value.length === 0) await loadMatrix();
  permissionRole.value = role;
  selectedPermissionCodes.value = [...role.permission_codes];
  permissionModalOpen.value = true;
}

async function saveRolePermissions() {
  if (!permissionRole.value) return;
  permissionSaving.value = true;
  try {
    await updateRolePermissions(
      permissionRole.value.id,
      selectedPermissionCodes.value,
    );
    message.success('角色权限已保存');
    permissionModalOpen.value = false;
    await Promise.all([loadRoles(), loadMatrix()]);
  } catch (error) {
    message.error(getErrorMessage(error, '角色权限保存失败'));
  } finally {
    permissionSaving.value = false;
  }
}

async function saveMatrixRoles(record: Record<string, any>) {
  const item = record as PermissionItem;
  savingKey.value = `role:${item.code}`;
  try {
    await updatePermissionItemRoles(
      item.code,
      matrixRoleDrafts[item.code] || [],
    );
    message.success('角色授权已更新');
    await loadMatrix();
  } catch (error) {
    message.error(getErrorMessage(error, '角色授权更新失败'));
  } finally {
    savingKey.value = '';
  }
}

function subjectSelectOptions(record: Record<string, any>) {
  const item = record as PermissionItem;
  const map = new Map(
    subjectOptions.value.map((option) => [
      option.subject_key,
      {
        label: `${option.subject_name} · ${option.subject_key}`,
        value: option.subject_key,
      },
    ]),
  );
  item.subject_assignments.forEach((assignment) => {
    if (!map.has(assignment.subject_key)) {
      map.set(assignment.subject_key, {
        label: `${assignment.subject_name} · ${assignment.subject_key}`,
        value: assignment.subject_key,
      });
    }
  });
  return [...map.values()];
}

async function searchSubjects(query: string) {
  const normalized = query.trim();
  if (!normalized) return;
  subjectSearching.value = true;
  try {
    const response = await listPermissionSubjectOptions({
      q: normalized,
      type: 'user',
    });
    subjectOptions.value = response.results || [];
  } catch (error) {
    message.error(getErrorMessage(error, '本地用户搜索失败'));
  } finally {
    subjectSearching.value = false;
  }
}

async function saveMatrixUsers(record: Record<string, any>) {
  const item = record as PermissionItem;
  savingKey.value = `user:${item.code}`;
  try {
    await updatePermissionItemSubjects(item.code, {
      user_keys: matrixUserDrafts[item.code] || [],
    });
    message.success('用户直授已更新');
    await loadMatrix();
  } catch (error) {
    message.error(getErrorMessage(error, '用户直授更新失败'));
  } finally {
    savingKey.value = '';
  }
}

async function saveUserRoles(record: Record<string, any>, roleCodes: string[]) {
  const user = record as PermissionUserRoleItem;
  savingKey.value = `user-role:${user.user_key}`;
  try {
    const updated = await updatePermissionUserRoles(user.user_key, roleCodes);
    user.role_codes = [...updated.role_codes];
    message.success('用户角色已更新');
  } catch (error) {
    message.error(getErrorMessage(error, '用户角色更新失败'));
  } finally {
    savingKey.value = '';
  }
}

async function openUserPermissions(record: Record<string, any>) {
  const user = record as PermissionUserRoleItem;
  viewingUser.value = user;
  userPermissionItems.value = [];
  userPermissionOpen.value = true;
  userPermissionLoading.value = true;
  try {
    const response = await getPermissionUserPermissions(user.user_key);
    userPermissionItems.value = response.permissions;
  } catch (error) {
    message.error(getErrorMessage(error, '用户权限加载失败'));
  } finally {
    userPermissionLoading.value = false;
  }
}

async function syncPermissions() {
  try {
    await syncBuiltinPermissions();
    message.success('内置权限已同步');
    await Promise.all([loadRoles(), loadMatrix()]);
  } catch (error) {
    message.error(getErrorMessage(error, '权限同步失败'));
  }
}

async function refreshAll() {
  await Promise.all([loadRoles(), loadMatrix(), loadUsers()]);
}

onMounted(() => Promise.all([loadRoles(), loadMatrix(), loadUsers()]));
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 p-4">
      <Alert
        message="权限体系仅关联本地账号；角色授权与用户直授会共同生效。"
        show-icon
        type="info"
      />
      <Card size="small">
        <template #title>权限管理</template>
        <template #extra>
          <Space>
            <Button v-if="canSync" @click="syncPermissions">
              同步内置权限
            </Button>
            <Button @click="refreshAll"> 刷新 </Button>
          </Space>
        </template>

        <Tabs v-model:active-key="activeTab">
          <Tabs.TabPane key="roles" tab="角色管理">
            <div class="mb-3 flex justify-end">
              <Button
                v-if="canCreateRole"
                type="primary"
                @click="openCreateRole"
              >
                新建角色
              </Button>
            </div>
            <Table
              row-key="id"
              :columns="roleColumns"
              :data-source="roles"
              :loading="roleLoading"
              :pagination="false"
              :scroll="{ x: 900 }"
            >
              <template #bodyCell="{ column, record }">
                <template v-if="column.key === 'role'">
                  <div class="font-medium">{{ record.name }}</div>
                  <div class="text-muted-foreground text-xs">
                    {{ record.code }}
                  </div>
                </template>
                <template v-else-if="column.key === 'permission_count'">
                  {{ record.permission_codes.length }}
                </template>
                <template v-else-if="column.key === 'status'">
                  <Tag :color="record.enabled ? 'green' : 'default'">
                    {{ record.enabled ? '启用' : '停用' }}
                  </Tag>
                </template>
                <template v-else-if="column.key === 'action'">
                  <Space>
                    <Button
                      v-if="canUpdateRole"
                      type="link"
                      @click="openEditRole(record)"
                    >
                      编辑
                    </Button>
                    <Button
                      v-if="canWritePermissions"
                      type="link"
                      @click="openPermissionEditor(record)"
                    >
                      配置权限
                    </Button>
                    <Popconfirm
                      v-if="canDeleteRole && !record.is_builtin"
                      title="确认删除该角色？"
                      @confirm="removeRole(record)"
                    >
                      <Button danger type="link">删除</Button>
                    </Popconfirm>
                  </Space>
                </template>
              </template>
            </Table>
          </Tabs.TabPane>

          <Tabs.TabPane key="matrix" tab="权限矩阵">
            <Table
              row-key="code"
              :columns="matrixColumns"
              :data-source="permissions"
              :loading="matrixLoading"
              :pagination="{ pageSize: 30 }"
              :scroll="{ x: 1050 }"
            >
              <template #bodyCell="{ column, record }">
                <template v-if="column.key === 'permission'">
                  <div class="font-medium">{{ record.name }}</div>
                  <div class="text-muted-foreground text-xs">
                    {{ record.code }}
                  </div>
                </template>
                <template v-else-if="column.key === 'roles'">
                  <div class="flex gap-2">
                    <Select
                      v-model:value="matrixRoleDrafts[record.code]"
                      class="min-w-0 flex-1"
                      mode="multiple"
                      :disabled="!canWritePermissions"
                      :options="roleOptions"
                      :max-tag-count="2"
                    />
                    <Button
                      :disabled="!canWritePermissions"
                      :loading="savingKey === `role:${record.code}`"
                      @click="saveMatrixRoles(record)"
                    >
                      保存
                    </Button>
                  </div>
                </template>
                <template v-else-if="column.key === 'users'">
                  <div class="flex gap-2">
                    <Select
                      v-model:value="matrixUserDrafts[record.code]"
                      class="min-w-0 flex-1"
                      mode="multiple"
                      show-search
                      :filter-option="false"
                      :disabled="!canWritePermissions"
                      :loading="subjectSearching"
                      :options="subjectSelectOptions(record)"
                      :max-tag-count="2"
                      placeholder="搜索本地用户名或姓名"
                      @search="searchSubjects"
                    />
                    <Button
                      :disabled="!canWritePermissions"
                      :loading="savingKey === `user:${record.code}`"
                      @click="saveMatrixUsers(record)"
                    >
                      保存
                    </Button>
                  </div>
                </template>
              </template>
            </Table>
          </Tabs.TabPane>

          <Tabs.TabPane key="users" tab="用户授权">
            <div class="mb-4 flex flex-wrap gap-3">
              <Input
                v-model:value="userQuery.q"
                allow-clear
                class="max-w-80"
                placeholder="搜索用户名、姓名或邮箱"
                @press-enter="queryUsers"
              />
              <Select
                v-model:value="userQuery.role"
                allow-clear
                class="w-56"
                :options="roleOptions"
                placeholder="全部角色"
              />
              <Button type="primary" @click="queryUsers">查询</Button>
            </div>
            <Table
              row-key="user_key"
              :columns="userColumns"
              :data-source="users"
              :loading="userLoading"
              :pagination="userPagination"
              :scroll="{ x: 900 }"
            >
              <template #bodyCell="{ column, record }">
                <template v-if="column.key === 'user'">
                  <div class="flex items-center gap-3">
                    <Avatar>
                      {{ (record.username || record.user_key).slice(0, 1) }}
                    </Avatar>
                    <div>
                      <div class="font-medium">{{ record.username }}</div>
                      <div class="text-muted-foreground text-xs">
                        {{ record.email || '—' }}
                      </div>
                    </div>
                  </div>
                </template>
                <template v-else-if="column.key === 'roles'">
                  <Select
                    :value="record.role_codes"
                    class="w-full"
                    mode="multiple"
                    :disabled="!canWriteUserRoles"
                    :loading="savingKey === `user-role:${record.user_key}`"
                    :options="roleOptions"
                    @change="
                      (value) => saveUserRoles(record, value as string[])
                    "
                  />
                </template>
                <template v-else-if="column.key === 'action'">
                  <Button type="link" @click="openUserPermissions(record)">
                    查看权限
                  </Button>
                </template>
              </template>
            </Table>
          </Tabs.TabPane>
        </Tabs>
      </Card>
    </div>

    <Modal
      v-model:open="roleModalOpen"
      :confirm-loading="roleSaving"
      :title="editingRole ? '编辑角色' : '新建角色'"
      @ok="saveRole"
    >
      <Form ref="roleFormRef" :model="roleForm" layout="vertical">
        <FormItem
          label="角色编码"
          name="code"
          :rules="[{ required: true, message: '请输入角色编码' }]"
        >
          <Input
            v-model:value="roleForm.code"
            :disabled="Boolean(editingRole?.is_builtin)"
          />
        </FormItem>
        <FormItem
          label="角色名称"
          name="name"
          :rules="[{ required: true, message: '请输入角色名称' }]"
        >
          <Input v-model:value="roleForm.name" />
        </FormItem>
        <FormItem label="说明" name="description">
          <Input v-model:value="roleForm.description" />
        </FormItem>
        <FormItem label="排序" name="sort_order">
          <InputNumber v-model:value="roleForm.sort_order" class="w-full" />
        </FormItem>
        <Checkbox v-model:checked="roleForm.enabled">启用角色</Checkbox>
      </Form>
    </Modal>

    <Modal
      v-model:open="permissionModalOpen"
      :confirm-loading="permissionSaving"
      :title="`配置角色权限：${permissionRole?.name || ''}`"
      width="720px"
      @ok="saveRolePermissions"
    >
      <Select
        v-model:value="selectedPermissionCodes"
        class="w-full"
        mode="multiple"
        :options="permissionOptions"
        placeholder="选择权限点"
        show-search
      />
    </Modal>

    <Modal
      v-model:open="userPermissionOpen"
      :footer="null"
      :title="`用户权限：${viewingUser?.username || ''}`"
      width="760px"
    >
      <div
        v-if="userPermissionLoading"
        class="text-muted-foreground py-8 text-center"
      >
        加载中…
      </div>
      <div v-else class="flex flex-wrap gap-2">
        <Tag
          v-for="item in userPermissionItems"
          :key="item.code"
          :color="roleTagColor(item.module)"
        >
          {{ item.name }}（{{ item.code }}）
        </Tag>
        <span
          v-if="userPermissionItems.length === 0"
          class="text-muted-foreground"
        >
          暂无权限
        </span>
      </div>
    </Modal>
  </Page>
</template>
