<script setup lang="ts">
import { reactive, ref } from 'vue';
import { useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';

import {
  Alert,
  Button,
  Card,
  Form,
  FormItem,
  InputPassword,
  message,
} from 'ant-design-vue';

import { changePasswordApi } from '#/api/core/auth';
import { useAuthStore } from '#/store';
import { getErrorMessage } from '#/utils/error';

defineOptions({ name: 'AccountSecurity' });

const router = useRouter();
const authStore = useAuthStore();

const submitting = ref(false);
const formState = reactive({
  confirm_password: '',
  new_password: '',
});

const formRef = ref();

/**
 * 自定义校验：确保新密码与确认密码一致
 */
async function validateConfirm(_rule: unknown, value: string) {
  if (!value) throw new Error('请再次输入新密码');
  if (value !== formState.new_password) {
    throw new Error('两次输入的新密码不一致');
  }
}

const rules = {
  confirm_password: [{ required: true, validator: validateConfirm }],
  new_password: [
    { required: true, message: '请输入新密码' },
    { min: 8, message: '新密码长度至少 8 位' },
  ],
};

async function onSubmit() {
  try {
    await formRef.value?.validate();
  } catch {
    return;
  }
  submitting.value = true;
  try {
    await changePasswordApi({
      new_password: formState.new_password,
    });
    message.success('密码修改成功，请重新登录');
    setTimeout(() => authStore.logout(false), 600);
  } catch (error) {
    message.error(getErrorMessage(error, '密码修改失败'));
  } finally {
    submitting.value = false;
  }
}

function onCancel() {
  router.push({ name: 'AccountProfile' });
}
</script>

<template>
  <Page auto-content-height>
    <div class="flex flex-col gap-4 p-4">
      <Alert
        type="info"
        show-icon
        message="为账号安全考虑，密码修改成功后会强制登出，请用新密码重新登录。"
      />
      <Card size="small" title="修改密码">
        <Form
          ref="formRef"
          :model="formState"
          :rules="rules"
          :label-col="{ span: 4 }"
          :wrapper-col="{ span: 12 }"
        >
          <FormItem label="新密码" name="new_password">
            <InputPassword
              v-model:value="formState.new_password"
              placeholder="至少 8 位，拒绝常见或纯数字密码"
              autocomplete="new-password"
            />
          </FormItem>
          <FormItem label="确认新密码" name="confirm_password">
            <InputPassword
              v-model:value="formState.confirm_password"
              placeholder="再次输入新密码"
              autocomplete="new-password"
            />
          </FormItem>
          <FormItem :wrapper-col="{ offset: 4, span: 12 }">
            <Button
              type="primary"
              :loading="submitting"
              class="mr-2"
              @click="onSubmit"
            >
              提交
            </Button>
            <Button @click="onCancel">取消</Button>
          </FormItem>
        </Form>
      </Card>
    </div>
  </Page>
</template>
