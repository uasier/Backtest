<script setup lang="ts">
import type { TradingFeeConfig, TradingFeeConfigUpdate } from '#/api';

import { computed, onMounted, reactive, ref } from 'vue';

import { useAccess } from '@vben/access';
import { Page } from '@vben/common-ui';
import { usePreferences } from '@vben/preferences';

import {
  Button,
  Card,
  Col,
  Form,
  FormItem,
  InputNumber,
  message,
  Row,
  Skeleton,
  Tag,
} from 'ant-design-vue';

import { getMyTradingFeesApi, updateMyTradingFeesApi } from '#/api';
import { getErrorMessage } from '#/utils/error';

defineOptions({ name: 'TradingFeeSettings' });

interface TradingFeeForm {
  commissionPercent: number;
  minCommission: number;
  slippagePercent: number;
  stampDutyPercent: number;
}

const { hasAccessByCodes } = useAccess();
const { isDark } = usePreferences();
const canUpdate = computed(() =>
  hasAccessByCodes(['account:trading-fee:update']),
);
const loading = ref(true);
const saving = ref(false);
const config = ref<null | TradingFeeConfig>(null);
const form = reactive<TradingFeeForm>({
  commissionPercent: 0.03,
  minCommission: 5,
  slippagePercent: 0,
  stampDutyPercent: 0.05,
});

function applyConfig(data: TradingFeeConfig) {
  config.value = data;
  form.commissionPercent = data.commission_rate * 100;
  form.minCommission = data.min_commission;
  form.stampDutyPercent = data.stamp_duty_rate * 100;
  form.slippagePercent = data.slippage_rate * 100;
}

async function loadConfig(showSuccess = false) {
  loading.value = true;
  try {
    applyConfig(await getMyTradingFeesApi());
    if (showSuccess) message.success('已重新加载交易费用');
  } catch (error) {
    message.error(getErrorMessage(error, '交易费用加载失败'));
  } finally {
    loading.value = false;
  }
}

function validateForm() {
  if (
    !Number.isFinite(form.commissionPercent) ||
    !(form.commissionPercent >= 0 && form.commissionPercent <= 2)
  )
    return '佣金率必须在 0% 至 2% 之间';
  if (!Number.isFinite(form.minCommission) || !(form.minCommission >= 0))
    return '最低佣金必须是大于等于 0 的有效数字';
  if (
    !Number.isFinite(form.stampDutyPercent) ||
    !(form.stampDutyPercent >= 0 && form.stampDutyPercent <= 2)
  )
    return '卖出印花税率必须在 0% 至 2% 之间';
  if (
    !Number.isFinite(form.slippagePercent) ||
    !(form.slippagePercent >= 0 && form.slippagePercent <= 10)
  )
    return '单边滑点必须在 0% 至 10% 之间';
  return '';
}

function payload(): TradingFeeConfigUpdate {
  return {
    commission_rate: form.commissionPercent / 100,
    min_commission: form.minCommission,
    slippage_rate: form.slippagePercent / 100,
    stamp_duty_rate: form.stampDutyPercent / 100,
  };
}

async function saveConfig() {
  const error = validateForm();
  if (error) {
    message.warning(error);
    return;
  }
  saving.value = true;
  try {
    applyConfig(await updateMyTradingFeesApi(payload()));
    message.success('交易费用已保存，后续加载回测数据时会自动带入');
  } catch (error) {
    message.error(getErrorMessage(error, '交易费用保存失败'));
  } finally {
    saving.value = false;
  }
}

function formatUpdatedAt(value: null | string) {
  if (!value) return '尚未保存自定义配置';
  // 与全站其余时间展示统一钉在上海时区，避免非东八区用户看到不一致的时间。
  return new Intl.DateTimeFormat('zh-CN', {
    dateStyle: 'medium',
    timeStyle: 'medium',
    timeZone: 'Asia/Shanghai',
  }).format(new Date(value));
}

onMounted(() => loadConfig());
</script>

<template>
  <Page auto-content-height>
    <div
      class="flex flex-col gap-4 pb-4"
      :class="{ 'fee-settings-dark': isDark }"
    >
      <Card class="fee-panel overflow-hidden" :bordered="false">
        <div
          class="flex flex-col gap-4 md:flex-row md:items-center md:justify-between"
        >
          <div>
            <div class="mb-2 flex items-center gap-3">
              <div class="fintech-header-icon">费</div>
              <h1 class="m-0 text-2xl font-bold text-foreground">
                交易费用设置
              </h1>
            </div>
            <p class="m-0 max-w-3xl text-sm leading-6 text-muted-foreground">
              保存自己的佣金、最低佣金、卖出印花税和模拟滑点。四个回测策略在加载证券数据时都会自动带入这些值。
            </p>
          </div>
          <Tag :color="config?.is_customized ? 'blue' : 'default'">
            {{ config?.is_customized ? '我的配置' : '系统默认' }}
          </Tag>
        </div>
      </Card>

      <Card class="fee-panel" :bordered="false" title="我的交易费用">
        <Skeleton v-if="loading" active :paragraph="{ rows: 5 }" />
        <Form v-else layout="vertical">
          <Row :gutter="16">
            <Col :xs="24" :md="12">
              <FormItem label="佣金率（%）">
                <InputNumber
                  v-model:value="form.commissionPercent"
                  class="w-full"
                  :max="2"
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
                <div class="field-help">
                  买入和卖出均计算，单笔佣金仍受最低佣金约束。
                </div>
              </FormItem>
            </Col>
            <Col :xs="24" :md="12">
              <FormItem label="最低佣金（元/笔）">
                <InputNumber
                  v-model:value="form.minCommission"
                  class="w-full"
                  :min="0"
                  :precision="2"
                  :step="0.5"
                />
                <div class="field-help">
                  每笔佣金取“成交额 × 佣金率”和此值中的较大者。
                </div>
              </FormItem>
            </Col>
            <Col :xs="24" :md="12">
              <FormItem label="卖出印花税率（%）">
                <InputNumber
                  v-model:value="form.stampDutyPercent"
                  class="w-full"
                  :max="2"
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
                <div class="field-help">仅在回测卖出成交时计算。</div>
              </FormItem>
            </Col>
            <Col :xs="24" :md="12">
              <FormItem label="单边滑点（%）">
                <InputNumber
                  v-model:value="form.slippagePercent"
                  class="w-full"
                  :max="10"
                  :min="0"
                  :precision="4"
                  :step="0.01"
                />
                <div class="field-help">
                  模拟买入价格上浮、卖出价格下浮，不属于券商收费。
                </div>
              </FormItem>
            </Col>
          </Row>

          <div
            class="flex flex-col gap-3 border-t border-border pt-4 sm:flex-row sm:items-center sm:justify-between"
          >
            <span class="text-xs text-muted-foreground">
              {{ formatUpdatedAt(config?.updated_at || null) }}
            </span>
            <div class="flex gap-2">
              <Button :disabled="saving" @click="loadConfig(true)">
                重新载入
              </Button>
              <Button
                v-if="canUpdate"
                type="primary"
                :loading="saving"
                @click="saveConfig"
              >
                保存并用于后续回测
              </Button>
            </div>
          </div>
        </Form>
      </Card>
    </div>
  </Page>
</template>

<style scoped>
.fee-panel {
  color: hsl(var(--foreground));
  background: hsl(var(--card));
  border: 1px solid hsl(var(--border));
  box-shadow: 0 8px 30px hsl(var(--foreground) / 4%);
}

.fee-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 42px;
  height: 42px;
  font-weight: 700;
  color: #fff;
  background: linear-gradient(145deg, #0891b2, #2563eb);
  border-radius: 12px;
  box-shadow: 0 8px 22px rgb(8 145 178 / 24%);
}

.field-help {
  margin-top: 6px;
  font-size: 12px;
  line-height: 1.6;
  color: hsl(var(--muted-foreground));
}

.fee-settings-dark .fee-panel {
  box-shadow: 0 12px 36px rgb(0 0 0 / 24%);
}
</style>
