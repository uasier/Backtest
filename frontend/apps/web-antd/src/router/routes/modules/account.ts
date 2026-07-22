import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    meta: {
      hideInMenu: true,
      icon: 'lucide:user',
      order: 90,
      title: '个人中心',
    },
    name: 'Account',
    path: '/account',
    redirect: '/account/profile',
    children: [
      {
        component: () => import('#/views/account/profile.vue'),
        meta: { title: '个人资料' },
        name: 'AccountProfile',
        path: 'profile',
      },
      {
        component: () => import('#/views/account/security.vue'),
        meta: { title: '修改密码' },
        name: 'AccountSecurity',
        path: 'security',
      },
    ],
  },
];

export default routes;
