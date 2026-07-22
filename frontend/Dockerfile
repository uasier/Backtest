# syntax=docker/dockerfile:1.7
FROM docker.m.daocloud.io/node:22.22.0-bookworm-slim AS builder

ENV PNPM_HOME=/pnpm
ENV PATH=/pnpm:$PATH
ENV NODE_OPTIONS=--max-old-space-size=8192
ENV COREPACK_NPM_REGISTRY=https://registry.npmmirror.com
ENV NPM_CONFIG_REGISTRY=https://registry.npmmirror.com
ENV TZ=Asia/Shanghai
ENV CI=true

WORKDIR /app

RUN npm config set registry https://registry.npmmirror.com \
    && corepack enable \
    && corepack prepare pnpm@10.33.0 --activate \
    && pnpm config set registry https://registry.npmmirror.com \
    && pnpm config set store-dir /pnpm/store

COPY . .
RUN --mount=type=cache,id=grid-backtest-frontend-pnpm-store,target=/pnpm/store,sharing=locked \
    pnpm install --frozen-lockfile --prefer-offline \
    && test -f packages/preferences/package.json \
    && pnpm --filter @vben/web-antd list @vben/preferences
RUN pnpm --filter @vben/web-antd exec vite build --mode production

FROM docker.m.daocloud.io/nginx:1.27.5-alpine

ENV TZ=Asia/Shanghai

RUN sed -i 's|dl-cdn.alpinelinux.org|mirrors.aliyun.com|g' /etc/apk/repositories \
    && apk add --no-cache tzdata \
    && ln -sf /usr/share/zoneinfo/$TZ /etc/localtime \
    && echo $TZ > /etc/timezone \
    && rm -f /etc/nginx/conf.d/default.conf

COPY --from=builder /app/apps/web-antd/dist /usr/share/nginx/html
COPY nginx.docker.conf /etc/nginx/templates/default.conf.template

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=3s --retries=3 \
  CMD wget -q --spider http://127.0.0.1/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
