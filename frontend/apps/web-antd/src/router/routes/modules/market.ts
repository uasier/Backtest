import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    component: () => import('#/views/market/kline/index.vue'),
    meta: {
      icon: 'lucide:trending-up',
      order: 1,
      permissionCode: 'market:kline:view',
      title: 'K线行情',
    },
    name: 'KlineMarket',
    path: '/market/kline',
  },
];

export default routes;
