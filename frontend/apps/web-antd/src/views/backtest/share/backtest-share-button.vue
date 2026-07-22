<script setup lang="ts">
import type { BacktestShareCreated } from '#/api';

import { ref } from 'vue';
import { useRouter } from 'vue-router';

import { Button, Input, message, Modal } from 'ant-design-vue';

import { getErrorMessage } from '#/utils/error';

defineOptions({ name: 'BacktestShareButton' });

const props = withDefaults(
  defineProps<{
    createShare: () => Promise<BacktestShareCreated>;
    disabled?: boolean;
  }>(),
  {
    disabled: false,
  },
);

const router = useRouter();
const creating = ref(false);
const modalOpen = ref(false);
const shareUrl = ref('');

async function copyShareUrl() {
  if (!navigator.clipboard?.writeText) {
    message.warning('当前浏览器不能自动复制，请在弹窗中手动复制链接');
    return;
  }
  try {
    await navigator.clipboard.writeText(shareUrl.value);
    message.success('公开回测快照链接已复制');
  } catch {
    message.warning('自动复制失败，请在弹窗中手动复制链接');
  }
}

async function openShareDialog() {
  creating.value = true;
  try {
    const created = await props.createShare();
    const resolved = router.resolve({
      name: 'PublicBacktestShare',
      params: { token: created.token },
    });
    shareUrl.value = new URL(resolved.href, window.location.href).toString();
    modalOpen.value = true;
    await copyShareUrl();
  } catch (error) {
    message.error(getErrorMessage(error, '创建公开回测快照失败'));
  } finally {
    creating.value = false;
  }
}

function selectShareUrl(event: FocusEvent) {
  (event.target as HTMLInputElement).select();
}
</script>

<template>
  <Button
    :disabled="props.disabled"
    :loading="creating"
    @click="openShareDialog"
  >
    分享回测
  </Button>
  <Modal v-model:open="modalOpen" :footer="null" title="分享公开回测快照">
    <div class="flex flex-col gap-4">
      <p class="m-0 text-sm text-muted-foreground">
        该链接无需登录即可访问，包含方案参数、收益指标、权益曲线和成交明细，不包含账户信息。
      </p>
      <Input
        :value="shareUrl"
        readonly
        aria-label="公开回测快照链接"
        @focus="selectShareUrl"
      />
      <Button block type="primary" @click="copyShareUrl">复制链接</Button>
    </div>
  </Modal>
</template>
