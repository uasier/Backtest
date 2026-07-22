import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    component: () => import('#/views/settings/trading-fees/index.vue'),
    meta: {
      icon: 'lucide:receipt-text',
      order: 5,
      permissionCode: 'account:trading-fee:view',
      title: '交易费用设置',
    },
    name: 'TradingFeeSettings',
    path: '/settings/trading-fees',
  },
];

export default routes;
