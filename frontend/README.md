# 网格回测前端

Vue 3 + TypeScript + Vben Admin + Ant Design Vue。登录入口只接受本地用户名和密码。

## 主要目录

```text
apps/web-antd/src/
├── api/core/auth.ts       本地登录、刷新、登出、改密、当前用户
├── api/system-users.ts    本地用户管理
├── api/permissions.ts     RBAC 管理
├── store/auth.ts          登录态与权限码
├── views/account/         个人资料与修改密码
└── views/system/          用户管理与权限管理
```

## 本地开发与验证

```bash
corepack enable
pnpm install
pnpm dev:antd
pnpm --filter @vben/web-antd typecheck
pnpm exec vitest run --dom apps/web-antd/src
pnpm --filter @vben/web-antd build
```

页面样式使用项目主题令牌，亮色与暗色模式共用同一套语义颜色。
