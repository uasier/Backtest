# 网格回测 Web Antd 部署说明

## 构建产物

在 `frontend/` 根目录执行：

```bash
pnpm install
pnpm build:antd
```

构建成功后生成：

- `apps/web-antd/dist/`：静态部署目录。
- `apps/web-antd/dist.zip`：当 `VITE_ARCHIVER=true` 时生成的交付包。

## 环境变量

生产构建读取 `apps/web-antd/.env.production`：

```env
VITE_BASE=/
VITE_GLOB_API_URL=/api
VITE_COMPRESS=gzip
VITE_ROUTER_HISTORY=history
VITE_ARCHIVER=true
```

如需子路径部署，修改 `VITE_BASE`，并同步调整 Nginx 的静态资源和 `/api/` 代理路径。

## Nginx

参考 `apps/web-antd/nginx.conf.example`。关键要求：

1. `/api/*` 反向代理到 Django 后端。
2. 非 `/api` 路径 fallback 到 `index.html`。
3. 对带 hash 的静态资源启用长期缓存。

## Docker

前端根目录有 Dockerfile：

```bash
pnpm build:docker
```

该命令只使用前端根目录的 `Dockerfile` 与 `nginx.docker.conf`。镜像内会执行
`pnpm --filter @vben/web-antd exec vite build --mode production`，并把 `apps/web-antd/dist`
复制到 Nginx 静态目录；`/api/` 固定反代到 Compose 服务名 `backend:40001`。

完整前后端部署统一使用仓库根目录的 `docker-compose.yml`，步骤见根目录
[`DEPLOYMENT.md`](../../../DEPLOYMENT.md)。

## 部署验证

```bash
# index.html 可达
curl -I https://your-domain/

# 后端代理到位，应返回 401/403 或实际业务响应，不应是前端 404
curl -I https://your-domain/api/auth/me/

# 权限菜单接口可达
curl -I https://your-domain/api/menu/all
```

浏览器侧验证登录、个人资料、修改密码和 `/system/permissions` 权限管理页面。
