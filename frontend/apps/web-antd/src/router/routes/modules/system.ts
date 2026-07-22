import type { RouteRecordRaw } from 'vue-router';

const routes: RouteRecordRaw[] = [
  {
    meta: {
      icon: 'lucide:settings',
      order: 6,
      permissionCode: [
        'system:admin',
        'system:user:list',
        'system:user-role:list',
        'system:permission:manage',
        'system:permission-matrix:read',
        'system:role:list',
      ],
      title: '系统管理',
    },
    name: 'System',
    path: '/system',
    redirect: '/system/users',
    children: [
      {
        component: () => import('#/views/system/users/index.vue'),
        meta: {
          icon: 'lucide:users',
          permissionCode: 'system:user:list',
          title: '用户管理',
        },
        name: 'UserManage',
        path: 'users',
      },
      {
        component: () => import('#/views/system/permissions/index.vue'),
        meta: {
          icon: 'lucide:key-round',
          permissionCode: [
            'system:permission:manage',
            'system:permission-matrix:read',
            'system:user-role:list',
            'system:role:list',
          ],
          title: '权限管理',
        },
        name: 'PermissionManage',
        path: 'permissions',
      },
    ],
  },
];

export default routes;
