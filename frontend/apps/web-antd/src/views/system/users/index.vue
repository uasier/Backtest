<script setup lang="ts">
import type {
  ManagedSystemUser,
  ManagedSystemUserPayload,
  PermissionRole,
} from '#/api';

import { computed, onMounted, reactive, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';

import {
  Avatar,
  Button,
  Card,
  Checkbox,
  Form,
  FormItem,
  Input,
  InputPassword,
  message,
  Modal,
  Select,
  Space,
  Table,
  Tag,
} from 'ant-design-vue';

import {
  createManagedSystemUser,
  listManagedSystemUsers,
  listPermissionRoles,
  resetManagedSystemUserPassword,
  reviewManagedSystemUserRegistration,
  updateManagedSystemUser,
} from '#/api';
import { getErrorMessage } from '#/utils/error';
import { resolveServerPaginationChange } from '#/utils/server-pagination';

import { roleTagColor } from '../permissions/permission-display';

defineOptions({ name: 'UserManage' });

const { hasAccessByCodes } = useAccess();
const loading = ref(false);
const saving = ref(false);
const rows = ref<ManagedSystemUser[]>([]);
const roles = ref<PermissionRole[]>([]);
const formOpen = ref(false);
const formRef = ref();
const editingUser = ref<ManagedSystemUser | null>(null);
const resetOpen = ref(false);
const resetFormRef = ref();
const resetting = ref(false);
const resetUser = ref<ManagedSystemUser | null>(null);
const reviewingUserId = ref<null | number>(null);

const canCreate = computed(() => hasAccessByCodes(['system:user:create']));
const canUpdate = computed(() => hasAccessByCodes(['system:user:update']));
const canToggle = computed(() => hasAccessByCodes(['system:user:status']));
const canReset = computed(() =>
  hasAccessByCodes(['system:user:password:reset']),
);
const canApprove = computed(() => hasAccessByCodes(['system:user:approval']));
const canWriteRoles = computed(() =>
  hasAccessByCodes(['system:user-role:write']),
);

const pagination = reactive({
  current: 1,
  onChange: handlePaginationChange,
  pageSize: 20,
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  total: 0,
});
const filters = reactive({
  approval_status: '',
  is_active: '',
  q: '',
  role: '',
});
const userForm = reactive({
  email: '',
  first_name: '',
  is_active: true,
  is_staff: false,
  last_name: '',
  password: '',
  role_codes: [] as string[],
  username: '',
});
const resetPasswordForm = reactive({ new_password: '' });

const roleOptions = computed(() =>
  roles.value
    .filter((role) => role.enabled)
    .map((role) => ({
      label: `${role.name}（${role.code}）`,
      value: role.code,
    })),
);
const rules = computed(() => ({
  password: editingUser.value
    ? [{ min: 8, message: '填写密码时至少需要 8 位' }]
    : [{ min: 8, required: true, message: '请输入至少 8 位密码' }],
  username: [{ required: true, message: '请输入用户名' }],
}));
const columns = [
  { key: 'user', title: '用户', width: 260 },
  { key: 'roles', title: '角色', width: 220 },
  { key: 'status', title: '状态', width: 190 },
  { key: 'login', title: '登录信息', width: 220 },
  { fixed: 'right' as const, key: 'action', title: '操作', width: 320 },
];

function formatDateTime(value?: null | string) {
  return value ? new Date(value).toLocaleString('zh-CN') : '—';
}

function roleLabel(code: string) {
  return roles.value.find((item) => item.code === code)?.name || code;
}

function approvalDisplay(status: ManagedSystemUser['approval_status']) {
  if (status === 'approved') return { color: 'green', label: '已批准' };
  if (status === 'rejected') return { color: 'error', label: '已拒绝' };
  return { color: 'gold', label: '待审批' };
}

function resetForm() {
  Object.assign(userForm, {
    email: '',
    first_name: '',
    is_active: true,
    is_staff: false,
    last_name: '',
    password: '',
    role_codes: [],
    username: '',
  });
}

function openCreate() {
  editingUser.value = null;
  resetForm();
  formOpen.value = true;
}

function openEdit(record: Record<string, any>) {
  const user = record as ManagedSystemUser;
  editingUser.value = user;
  Object.assign(userForm, {
    email: user.email || '',
    first_name: user.first_name || '',
    is_active: user.is_active,
    is_staff: user.is_staff,
    last_name: user.last_name || '',
    password: '',
    role_codes: [...(user.roles || [])],
    username: user.username,
  });
  formOpen.value = true;
}

function payload(): ManagedSystemUserPayload {
  const result: ManagedSystemUserPayload = {
    email: userForm.email,
    first_name: userForm.first_name,
    is_active: userForm.is_active,
    is_staff: userForm.is_staff,
    last_name: userForm.last_name,
    username: userForm.username,
  };
  if (userForm.password) result.password = userForm.password;
  if (canWriteRoles.value) result.role_codes = [...userForm.role_codes];
  return result;
}

async function loadUsers() {
  loading.value = true;
  try {
    const response = await listManagedSystemUsers({
      approval_status: filters.approval_status,
      is_active: filters.is_active,
      page: pagination.current,
      pageSize: pagination.pageSize,
      q: filters.q.trim(),
      role: filters.role,
    });
    rows.value = response.results || [];
    pagination.total = response.count || 0;
  } catch (error) {
    message.error(getErrorMessage(error, '用户列表加载失败'));
  } finally {
    loading.value = false;
  }
}

function confirmReview(
  record: Record<string, any>,
  approvalStatus: 'approved' | 'rejected',
) {
  const user = record as ManagedSystemUser;
  const approving = approvalStatus === 'approved';
  Modal.confirm({
    content: `确认${approving ? '批准' : '拒绝'}账号 ${user.username} 的注册申请？`,
    title: approving ? '批准注册' : '拒绝注册',
    onOk: async () => {
      reviewingUserId.value = user.id;
      try {
        await reviewManagedSystemUserRegistration(user.id, approvalStatus);
        message.success(approving ? '注册申请已批准' : '注册申请已拒绝');
        await loadUsers();
      } catch (error) {
        message.error(getErrorMessage(error, '注册审批失败'));
        throw error;
      } finally {
        reviewingUserId.value = null;
      }
    },
  });
}

async function loadRoles() {
  try {
    const response = await listPermissionRoles();
    roles.value = response.results || [];
  } catch {
    roles.value = [];
  }
}

async function submitUser() {
  try {
    await formRef.value?.validate();
  } catch {
    return;
  }
  saving.value = true;
  try {
    if (editingUser.value) {
      await updateManagedSystemUser(editingUser.value.id, payload());
      message.success('用户已更新');
    } else {
      await createManagedSystemUser(payload());
      message.success('用户已创建');
    }
    formOpen.value = false;
    await loadUsers();
  } catch (error) {
    message.error(getErrorMessage(error, '用户保存失败'));
  } finally {
    saving.value = false;
  }
}

function confirmToggle(record: Record<string, any>) {
  const user = record as ManagedSystemUser;
  const next = !user.is_active;
  Modal.confirm({
    content: `确认${next ? '启用' : '停用'}账号 ${user.username}？`,
    title: next ? '启用账号' : '停用账号',
    onOk: async () => {
      await updateManagedSystemUser(user.id, { is_active: next });
      message.success(next ? '账号已启用' : '账号已停用');
      await loadUsers();
    },
  });
}

function openReset(record: Record<string, any>) {
  const user = record as ManagedSystemUser;
  resetUser.value = user;
  resetPasswordForm.new_password = '';
  resetOpen.value = true;
}

async function submitReset() {
  if (!resetUser.value) return;
  try {
    await resetFormRef.value?.validate();
  } catch {
    return;
  }
  resetting.value = true;
  try {
    await resetManagedSystemUserPassword(
      resetUser.value.id,
      resetPasswordForm.new_password,
    );
    message.success('密码已重置');
    resetOpen.value = false;
    await loadUsers();
  } catch (error) {
    message.error(getErrorMessage(error, '密码重置失败'));
  } finally {
    resetting.value = false;
  }
}

function handlePaginationChange(current: number, pageSize: number) {
  Object.assign(
    pagination,
    resolveServerPaginationChange(pagination, current, pageSize),
  );
  void loadUsers();
}

function queryUsers() {
  pagination.current = 1;
  void loadUsers();
}

onMounted(() => Promise.all([loadUsers(), loadRoles()]));
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 p-4">
      <Card size="small" title="本地用户管理">
        <template #extra>
          <Space>
            <Button :loading="loading" @click="loadUsers">刷新</Button>
            <Button v-if="canCreate" type="primary" @click="openCreate">
              新增用户
            </Button>
          </Space>
        </template>

        <div class="mb-4 flex flex-wrap items-end gap-3">
          <div class="min-w-64 flex-1">
            <div class="text-muted-foreground mb-1 text-xs">关键词</div>
            <Input
              v-model:value="filters.q"
              allow-clear
              placeholder="搜索用户名、姓名或邮箱"
              @press-enter="queryUsers"
            />
          </div>
          <div class="w-40">
            <div class="text-muted-foreground mb-1 text-xs">账号状态</div>
            <Select
              v-model:value="filters.is_active"
              allow-clear
              class="w-full"
              :options="[
                { label: '启用', value: 'true' },
                { label: '停用', value: 'false' },
              ]"
              placeholder="全部"
            />
          </div>
          <div class="w-40">
            <div class="text-muted-foreground mb-1 text-xs">注册审批</div>
            <Select
              v-model:value="filters.approval_status"
              allow-clear
              class="w-full"
              :options="[
                { label: '待审批', value: 'pending' },
                { label: '已批准', value: 'approved' },
                { label: '已拒绝', value: 'rejected' },
              ]"
              placeholder="全部"
            />
          </div>
          <div class="w-48">
            <div class="text-muted-foreground mb-1 text-xs">角色</div>
            <Select
              v-model:value="filters.role"
              allow-clear
              class="w-full"
              :options="roleOptions"
              placeholder="全部"
            />
          </div>
          <Button type="primary" @click="queryUsers"> 查询 </Button>
        </div>

        <Table
          row-key="id"
          :columns="columns"
          :data-source="rows"
          :loading="loading"
          :pagination="pagination"
          :scroll="{ x: 1000 }"
        >
          <template #bodyCell="{ column, record }">
            <template v-if="column.key === 'user'">
              <div class="flex items-center gap-3">
                <Avatar>
                  {{ (record.display_name || record.username).slice(0, 1) }}
                </Avatar>
                <div class="min-w-0">
                  <div class="truncate font-medium">
                    {{ record.display_name }}
                  </div>
                  <div class="text-muted-foreground truncate text-xs">
                    {{ record.username
                    }}<span v-if="record.email"> · {{ record.email }}</span>
                  </div>
                </div>
              </div>
            </template>
            <template v-else-if="column.key === 'roles'">
              <div class="flex flex-wrap gap-1">
                <Tag
                  v-for="role in record.roles || []"
                  :key="role"
                  :color="roleTagColor(role)"
                >
                  {{ roleLabel(role) }}
                </Tag>
              </div>
            </template>
            <template v-else-if="column.key === 'status'">
              <div class="flex flex-col gap-1">
                <Tag :color="approvalDisplay(record.approval_status).color">
                  {{ approvalDisplay(record.approval_status).label }}
                </Tag>
                <Tag :color="record.is_active ? 'green' : 'error'">
                  {{ record.is_active ? '启用' : '停用' }}
                </Tag>
                <span class="text-muted-foreground text-xs">
                  {{ record.has_usable_password ? '密码可用' : '密码不可用' }}
                </span>
              </div>
            </template>
            <template v-else-if="column.key === 'login'">
              <div class="text-sm">
                最近：{{ formatDateTime(record.last_login) }}
              </div>
              <div class="text-muted-foreground text-xs">
                创建：{{ formatDateTime(record.date_joined) }}
              </div>
              <div
                v-if="record.reviewed_at"
                class="text-muted-foreground text-xs"
              >
                审批：{{ formatDateTime(record.reviewed_at) }} ·
                {{ record.reviewed_by_username || '系统' }}
              </div>
            </template>
            <template v-else-if="column.key === 'action'">
              <Space wrap>
                <Button
                  v-if="canApprove && record.approval_status !== 'approved'"
                  :loading="reviewingUserId === record.id"
                  type="link"
                  @click="confirmReview(record, 'approved')"
                >
                  批准
                </Button>
                <Button
                  v-if="canApprove && record.approval_status === 'pending'"
                  :loading="reviewingUserId === record.id"
                  danger
                  type="link"
                  @click="confirmReview(record, 'rejected')"
                >
                  拒绝
                </Button>
                <Button v-if="canUpdate" type="link" @click="openEdit(record)">
                  编辑
                </Button>
                <Button v-if="canReset" type="link" @click="openReset(record)">
                  重置密码
                </Button>
                <Button
                  v-if="canToggle"
                  type="link"
                  @click="confirmToggle(record)"
                >
                  {{ record.is_active ? '停用' : '启用' }}
                </Button>
              </Space>
            </template>
          </template>
        </Table>
      </Card>
    </div>

    <Modal
      v-model:open="formOpen"
      :confirm-loading="saving"
      :title="editingUser ? '编辑本地用户' : '新增本地用户'"
      @ok="submitUser"
    >
      <Form ref="formRef" :model="userForm" :rules="rules" layout="vertical">
        <FormItem label="用户名" name="username">
          <Input
            v-model:value="userForm.username"
            :disabled="Boolean(editingUser)"
          />
        </FormItem>
        <div class="grid grid-cols-2 gap-3">
          <FormItem label="名" name="first_name">
            <Input v-model:value="userForm.first_name" />
          </FormItem>
          <FormItem label="姓" name="last_name">
            <Input v-model:value="userForm.last_name" />
          </FormItem>
        </div>
        <FormItem label="邮箱" name="email">
          <Input v-model:value="userForm.email" />
        </FormItem>
        <FormItem
          :label="editingUser ? '新密码（留空不修改）' : '初始密码'"
          name="password"
        >
          <InputPassword
            v-model:value="userForm.password"
            autocomplete="new-password"
          />
        </FormItem>
        <FormItem v-if="canWriteRoles" label="角色" name="role_codes">
          <Select
            v-model:value="userForm.role_codes"
            mode="multiple"
            :options="roleOptions"
          />
        </FormItem>
        <Space>
          <Checkbox v-model:checked="userForm.is_active">启用账号</Checkbox>
          <Checkbox v-model:checked="userForm.is_staff">后台权限</Checkbox>
        </Space>
      </Form>
    </Modal>

    <Modal
      v-model:open="resetOpen"
      :confirm-loading="resetting"
      title="重置密码"
      @ok="submitReset"
    >
      <Form ref="resetFormRef" :model="resetPasswordForm" layout="vertical">
        <FormItem
          label="新密码"
          name="new_password"
          :rules="[{ min: 8, required: true, message: '请输入至少 8 位密码' }]"
        >
          <InputPassword
            v-model:value="resetPasswordForm.new_password"
            autocomplete="new-password"
          />
        </FormItem>
      </Form>
    </Modal>
  </Page>
</template>
