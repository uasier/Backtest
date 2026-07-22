<script setup lang="ts">
import type { AuthApi } from '#/api/core/auth';

import { computed, onMounted, reactive, ref } from 'vue';
import { useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';
import { IconifyIcon } from '@vben/icons';

import {
  Avatar,
  Badge,
  Button,
  Card,
  Form,
  FormItem,
  Input,
  InputPassword,
  message,
  Modal,
  Spin,
  TabPane,
  Tabs,
  Tag,
  Tooltip,
} from 'ant-design-vue';
import dayjs from 'dayjs';

import { changePasswordApi, updateProfileApi } from '#/api/core/auth';
import {
  getCurrentBackendUser,
  primeCurrentUser,
} from '#/services/current-user';

defineOptions({ name: 'AccountProfile' });

const router = useRouter();
const user = ref<AuthApi.BackendUser | null>(null);
const loading = ref(false);
const activeTab = ref('overview');

// Edit Profile Modal
const editModalOpen = ref(false);
const editSaving = ref(false);
const editFormRef = ref();
const editForm = reactive({
  email: '',
  first_name: '',
  last_name: '',
});

// Change Password Modal
const passwordModalOpen = ref(false);
const passwordSaving = ref(false);
const passwordFormRef = ref();
const passwordForm = reactive({
  confirm_password: '',
  new_password: '',
});

const displayName = computed(
  () => user.value?.display_name || user.value?.username || '用户',
);

const roleList = computed(() => {
  if (!user.value) return [];
  if (user.value.roles && user.value.roles.length > 0) {
    return user.value.roles;
  }
  return [user.value.role || 'member'];
});

const initialLetter = computed(() => {
  const name = displayName.value.trim();
  return name ? name.slice(0, 1).toUpperCase() : 'U';
});

async function loadData(force = false) {
  loading.value = true;
  try {
    user.value = await getCurrentBackendUser(force);
  } catch {
    message.error('加载个人资料失败');
  } finally {
    loading.value = false;
  }
}

function formatDate(value?: null | string, format = 'YYYY-MM-DD HH:mm:ss') {
  return value ? dayjs(value).format(format) : '—';
}

function openEditModal() {
  if (!user.value) return;
  editForm.first_name = user.value.first_name || '';
  editForm.last_name = user.value.last_name || '';
  editForm.email = user.value.email || '';
  editModalOpen.value = true;
}

async function handleSaveProfile() {
  try {
    await editFormRef.value?.validate();
  } catch {
    return;
  }
  editSaving.value = true;
  try {
    const updated = await updateProfileApi({
      email: editForm.email,
      first_name: editForm.first_name,
      last_name: editForm.last_name,
    });
    user.value = updated;
    primeCurrentUser(updated);
    message.success('个人资料已更新');
    editModalOpen.value = false;
  } catch {
    message.error('保存个人资料失败');
  } finally {
    editSaving.value = false;
  }
}

function openPasswordModal() {
  passwordForm.new_password = '';
  passwordForm.confirm_password = '';
  passwordModalOpen.value = true;
}

async function handleSavePassword() {
  try {
    await passwordFormRef.value?.validate();
  } catch {
    return;
  }
  if (passwordForm.new_password !== passwordForm.confirm_password) {
    message.error('两次输入的密码不一致');
    return;
  }
  passwordSaving.value = true;
  try {
    await changePasswordApi({ new_password: passwordForm.new_password });
    message.success('密码修改成功，请牢记新密码');
    passwordModalOpen.value = false;
  } catch {
    message.error('修改密码失败');
  } finally {
    passwordSaving.value = false;
  }
}

function goSecurityPage() {
  void router.push({ name: 'AccountSecurity' });
}

onMounted(() => loadData(true));
</script>

<template>
  <Page auto-content-height>
    <Spin :spinning="loading">
      <div class="flex flex-col gap-5 p-4 sm:p-6">
        <!-- 现代化 Hero Banner 卡片 -->
        <div
          class="relative overflow-hidden rounded-2xl bg-gradient-to-r from-slate-900 via-indigo-950 to-slate-900 p-6 text-white shadow-xl sm:p-8"
        >
          <!-- 装饰背景图案 -->
          <div
            class="pointer-events-none absolute -right-12 -top-12 h-64 w-64 rounded-full bg-indigo-500/10 blur-3xl"
          ></div>
          <div
            class="pointer-events-none absolute -bottom-16 left-1/3 h-64 w-64 rounded-full bg-blue-500/10 blur-3xl"
          ></div>

          <div
            class="relative z-10 flex flex-col gap-6 sm:flex-row sm:items-center sm:justify-between"
          >
            <!-- 左侧头像与身份 -->
            <div class="flex items-center gap-5">
              <div class="relative">
                <Avatar
                  :size="76"
                  class="flex items-center justify-center border-2 border-white/20 bg-gradient-to-br from-indigo-500 to-purple-600 text-2xl font-bold text-white shadow-2xl"
                >
                  {{ initialLetter }}
                </Avatar>
                <span
                  class="absolute bottom-0 right-0 h-4 w-4 rounded-full border-2 border-slate-900 bg-emerald-500"
                  title="账号正常"
                ></span>
              </div>

              <div class="flex flex-col gap-1.5">
                <div class="flex flex-wrap items-center gap-3">
                  <h1
                    class="text-2xl font-bold tracking-tight text-white sm:text-3xl"
                  >
                    {{ displayName }}
                  </h1>
                  <Tag
                    v-if="user?.is_staff"
                    class="border-amber-400/30 bg-amber-400/15 text-amber-300 backdrop-blur-md"
                  >
                    <span class="flex items-center gap-1">
                      <IconifyIcon
                        icon="lucide:shield-check"
                        class="size-3.5"
                      />
                      后台管理员
                    </span>
                  </Tag>
                </div>

                <div
                  class="flex flex-wrap items-center gap-4 text-xs text-slate-300 sm:text-sm"
                >
                  <span class="flex items-center gap-1 text-indigo-200/90">
                    <IconifyIcon icon="lucide:user" class="size-3.5" />
                    @{{ user?.username }}
                  </span>
                  <span
                    v-if="user?.email"
                    class="flex items-center gap-1 text-slate-300"
                  >
                    <IconifyIcon icon="lucide:mail" class="size-3.5" />
                    {{ user.email }}
                  </span>
                  <span class="flex items-center gap-1 text-slate-400">
                    <IconifyIcon icon="lucide:calendar" class="size-3.5" />
                    注册于 {{ formatDate(user?.date_joined, 'YYYY-MM-DD') }}
                  </span>
                </div>
              </div>
            </div>

            <!-- 右侧快捷按钮 -->
            <div class="flex flex-wrap items-center gap-2.5">
              <Button
                type="primary"
                class="flex items-center gap-1.5 border-none bg-indigo-500 font-medium hover:bg-indigo-400"
                @click="openEditModal"
              >
                <IconifyIcon icon="lucide:user-round-pen" class="size-4" />
                编辑资料
              </Button>

              <Button
                class="flex items-center gap-1.5 border-white/20 bg-white/10 text-white backdrop-blur-md hover:bg-white/20 hover:text-white"
                @click="openPasswordModal"
              >
                <IconifyIcon icon="lucide:key-round" class="size-4" />
                修改密码
              </Button>

              <Tooltip title="刷新数据">
                <Button
                  class="flex items-center justify-center border-white/20 bg-white/10 text-white backdrop-blur-md hover:bg-white/20 hover:text-white"
                  @click="loadData(true)"
                >
                  <IconifyIcon icon="lucide:refresh-cw" class="size-4" />
                </Button>
              </Tooltip>
            </div>
          </div>
        </div>

        <!-- 顶部核心指标统计卡片 Grid -->
        <div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <!-- 账号状态 -->
          <Card
            size="small"
            class="rounded-xl transition-all duration-200 hover:shadow-md"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-medium text-muted-foreground">
                账号状态
              </span>
              <div
                class="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
              >
                <IconifyIcon icon="lucide:shield-check" class="size-4" />
              </div>
            </div>
            <div class="mt-2 flex items-baseline gap-2">
              <span class="text-xl font-bold text-foreground">
                {{ user?.is_active === false ? '已停用' : '正常运行' }}
              </span>
              <Badge
                :status="user?.is_active === false ? 'error' : 'success'"
              />
            </div>
            <p class="mt-1 text-xs text-muted-foreground">
              {{ user?.is_staff ? '具备系统后台操作权限' : '普通系统成员账号' }}
            </p>
          </Card>

          <!-- 角色身份 -->
          <Card
            size="small"
            class="rounded-xl transition-all duration-200 hover:shadow-md"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-medium text-muted-foreground">
                系统角色
              </span>
              <div
                class="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-500/10 text-indigo-600 dark:text-indigo-400"
              >
                <IconifyIcon icon="lucide:badge-check" class="size-4" />
              </div>
            </div>
            <div class="mt-2 flex flex-wrap gap-1">
              <Tag
                v-for="r in roleList"
                :key="r"
                color="blue"
                class="m-0 rounded-md px-2 py-0.5"
              >
                {{ r }}
              </Tag>
            </div>
            <p class="mt-1 text-xs text-muted-foreground">
              已授予 {{ roleList.length }} 个角色权限
            </p>
          </Card>

          <!-- 加入时间 -->
          <Card
            size="small"
            class="rounded-xl transition-all duration-200 hover:shadow-md"
          >
            <div class="flex items-center justify-between">
              <span class="text-xs font-medium text-muted-foreground">
                注册时间
              </span>
              <div
                class="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-500/10 text-purple-600 dark:text-purple-400"
              >
                <IconifyIcon icon="lucide:calendar" class="size-4" />
              </div>
            </div>
            <div class="mt-2 text-lg font-bold text-foreground">
              {{ formatDate(user?.date_joined, 'YYYY-MM-DD') }}
            </div>
            <p class="mt-1 text-xs text-muted-foreground">
              系统用户 ID: #{{ user?.id }}
            </p>
          </Card>
        </div>

        <!-- 详细内容分类 Tabs 卡片 -->
        <Card class="rounded-2xl shadow-sm">
          <Tabs v-model:active-key="activeTab" class="w-full">
            <!-- Tab 1: 个人资料概览 -->
            <TabPane key="overview" tab="基本资料">
              <div class="py-2">
                <div class="mb-4 flex items-center justify-between">
                  <div>
                    <h3 class="text-base font-semibold text-foreground">
                      个人基本属性
                    </h3>
                    <p class="text-xs text-muted-foreground">
                      展示账号的基本描述、通信属性与相关设置
                    </p>
                  </div>
                  <Button
                    type="link"
                    class="flex items-center gap-1 p-0 text-sm"
                    @click="openEditModal"
                  >
                    <IconifyIcon icon="lucide:user-round-pen" class="size-4" />
                    修改资料
                  </Button>
                </div>

                <div
                  class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3"
                >
                  <!-- 用户名 -->
                  <div
                    class="flex flex-col gap-1 rounded-xl border border-border bg-muted/20 p-4"
                  >
                    <span
                      class="flex items-center gap-1.5 text-xs text-muted-foreground"
                    >
                      <IconifyIcon
                        icon="lucide:user"
                        class="size-3.5 text-indigo-500"
                      />
                      系统用户名
                    </span>
                    <span
                      class="font-mono text-sm font-semibold text-foreground"
                    >
                      {{ user?.username }}
                    </span>
                  </div>

                  <!-- 显示名称 -->
                  <div
                    class="flex flex-col gap-1 rounded-xl border border-border bg-muted/20 p-4"
                  >
                    <span
                      class="flex items-center gap-1.5 text-xs text-muted-foreground"
                    >
                      <IconifyIcon
                        icon="lucide:user-check"
                        class="size-3.5 text-indigo-500"
                      />
                      全称 / 显示名称
                    </span>
                    <span class="text-sm font-semibold text-foreground">
                      {{ displayName }}
                    </span>
                  </div>

                  <!-- 电子邮箱 -->
                  <div
                    class="flex flex-col gap-1 rounded-xl border border-border bg-muted/20 p-4"
                  >
                    <span
                      class="flex items-center gap-1.5 text-xs text-muted-foreground"
                    >
                      <IconifyIcon
                        icon="lucide:mail"
                        class="size-3.5 text-indigo-500"
                      />
                      电子邮箱
                    </span>
                    <span class="text-sm font-semibold text-foreground">
                      {{ user?.email || '未绑定邮箱' }}
                    </span>
                  </div>

                  <!-- 后台权限 -->
                  <div
                    class="flex flex-col gap-1 rounded-xl border border-border bg-muted/20 p-4"
                  >
                    <span
                      class="flex items-center gap-1.5 text-xs text-muted-foreground"
                    >
                      <IconifyIcon
                        icon="lucide:shield-alert"
                        class="size-3.5 text-indigo-500"
                      />
                      后台管理权限
                    </span>
                    <div class="mt-0.5">
                      <Tag :color="user?.is_staff ? 'blue' : 'default'">
                        {{ user?.is_staff ? '已开启权限' : '普通访问权限' }}
                      </Tag>
                    </div>
                  </div>

                  <!-- 创建时间 -->
                  <div
                    class="flex flex-col gap-1 rounded-xl border border-border bg-muted/20 p-4"
                  >
                    <span
                      class="flex items-center gap-1.5 text-xs text-muted-foreground"
                    >
                      <IconifyIcon
                        icon="lucide:clock"
                        class="size-3.5 text-indigo-500"
                      />
                      账号注册完整时间
                    </span>
                    <span class="text-sm font-medium text-foreground">
                      {{ formatDate(user?.date_joined) }}
                    </span>
                  </div>
                </div>
              </div>
            </TabPane>

            <!-- Tab 2: 账号安全与凭证 -->
            <TabPane key="security" tab="安全与凭证">
              <div class="flex flex-col gap-6 py-2">
                <!-- 登录模式 -->
                <div
                  class="flex flex-col gap-3 rounded-xl border border-border bg-muted/20 p-5 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div class="flex items-start gap-4">
                    <div
                      class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400"
                    >
                      <IconifyIcon icon="lucide:lock" class="size-5" />
                    </div>
                    <div>
                      <h4 class="text-base font-semibold text-foreground">
                        账号密码鉴权
                      </h4>
                      <p class="mt-0.5 text-xs text-muted-foreground">
                        当前账号使用本地用户名和强密码进行身份验证。建议定期重置并保护账号安全。
                      </p>
                    </div>
                  </div>
                  <Button
                    type="primary"
                    class="shrink-0"
                    @click="openPasswordModal"
                  >
                    修改密码
                  </Button>
                </div>

                <!-- 安全建议列表 -->
                <div class="rounded-xl border border-border p-5">
                  <h4
                    class="mb-3 flex items-center gap-2 text-sm font-semibold text-foreground"
                  >
                    <IconifyIcon
                      icon="lucide:sparkles"
                      class="size-4 text-amber-500"
                    />
                    安全防护建议
                  </h4>
                  <ul
                    class="flex flex-col gap-2.5 text-xs text-muted-foreground"
                  >
                    <li class="flex items-center gap-2">
                      <IconifyIcon
                        icon="lucide:check-circle-2"
                        class="size-4 text-emerald-500"
                      />
                      建议使用至少 8
                      位以上，包含大小写字母与数字组合的高强度密码。
                    </li>
                    <li class="flex items-center gap-2">
                      <IconifyIcon
                        icon="lucide:check-circle-2"
                        class="size-4 text-emerald-500"
                      />
                      请勿共享本地管理员账号给未经授权的个人。
                    </li>
                    <li class="flex items-center gap-2">
                      <IconifyIcon
                        icon="lucide:check-circle-2"
                        class="size-4 text-emerald-500"
                      />
                      更多系统安全与登录日志可在完整安全控制台查看。
                    </li>
                  </ul>
                  <div class="mt-4 border-t border-border pt-3">
                    <Button
                      type="link"
                      class="p-0 text-xs text-indigo-600 dark:text-indigo-400"
                      @click="goSecurityPage"
                    >
                      跳转至安全中心设置 &rarr;
                    </Button>
                  </div>
                </div>
              </div>
            </TabPane>
          </Tabs>
        </Card>
      </div>
    </Spin>

    <!-- 编辑个人资料 Modal -->
    <Modal
      v-model:open="editModalOpen"
      title="编辑个人资料"
      :confirm-loading="editSaving"
      destroy-on-close
      @ok="handleSaveProfile"
    >
      <Form ref="editFormRef" :model="editForm" layout="vertical" class="pt-2">
        <div class="grid grid-cols-2 gap-4">
          <FormItem label="名" name="first_name">
            <Input v-model:value="editForm.first_name" placeholder="请输入名" />
          </FormItem>
          <FormItem label="姓" name="last_name">
            <Input v-model:value="editForm.last_name" placeholder="请输入姓" />
          </FormItem>
        </div>
        <FormItem
          label="电子邮箱"
          name="email"
          :rules="[{ type: 'email', message: '请输入有效的邮箱地址' }]"
        >
          <Input
            v-model:value="editForm.email"
            placeholder="example@domain.com"
          />
        </FormItem>
      </Form>
    </Modal>

    <!-- 修改密码 Modal -->
    <Modal
      v-model:open="passwordModalOpen"
      title="修改账号密码"
      :confirm-loading="passwordSaving"
      destroy-on-close
      @ok="handleSavePassword"
    >
      <Form
        ref="passwordFormRef"
        :model="passwordForm"
        layout="vertical"
        class="pt-2"
      >
        <FormItem
          label="新密码"
          name="new_password"
          :rules="[
            { required: true, message: '请输入新密码' },
            { min: 8, message: '密码长度至少需要 8 个字符' },
          ]"
        >
          <InputPassword
            v-model:value="passwordForm.new_password"
            placeholder="请输入至少 8 位新密码"
            autocomplete="new-password"
          />
        </FormItem>
        <FormItem
          label="确认新密码"
          name="confirm_password"
          :rules="[{ required: true, message: '请再次输入新密码' }]"
        >
          <InputPassword
            v-model:value="passwordForm.confirm_password"
            placeholder="请再次输入新密码"
            autocomplete="new-password"
          />
        </FormItem>
      </Form>
    </Modal>
  </Page>
</template>
