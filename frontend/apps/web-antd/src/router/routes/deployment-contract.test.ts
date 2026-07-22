import { existsSync, readFileSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

const currentDir = dirname(fileURLToPath(import.meta.url));

function projectPath(relativePath: string) {
  return resolve(currentDir, relativePath);
}

function readProjectFile(relativePath: string) {
  return readFileSync(projectPath(relativePath), 'utf8');
}

describe('docker 部署契约', () => {
  it('compose 使用固定项目名、生产配置和可扩展服务名', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');

    expect(compose).toContain('name: grid-backtest');
    expect(compose).toContain('APP_ENV: prod');
    expect(compose).toContain(`WEB_CONCURRENCY: \${WEB_CONCURRENCY:-1}`);
    expect(compose).toContain(
      `SQLITE_TIMEOUT_SECONDS: \${SQLITE_TIMEOUT_SECONDS:-20}`,
    );
    expect(compose).not.toContain('container_name:');
  });

  it('前端镜像只使用主 Dockerfile 和带 API 反代的 Nginx 配置', () => {
    const packageJson = readProjectFile('../../../../../package.json');
    const dockerfile = readProjectFile('../../../../../Dockerfile');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(packageJson).toContain(
      '"build:docker": "docker build -f Dockerfile -t grid-backtest-frontend:local ."',
    );
    expect(nginx).toContain('proxy_pass http://backend:40001/api/;');
    expect(nginx).toContain('proxy_read_timeout 125s;');
    expect(dockerfile).toContain(
      'COPY nginx.docker.conf /etc/nginx/templates/default.conf.template',
    );
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/Dockerfile')),
    ).toBe(false);
    expect(
      existsSync(projectPath('../../../../../scripts/deploy/nginx.conf')),
    ).toBe(false);
  });

  it('umami 使用固定镜像、PostgreSQL 健康依赖和独立持久卷', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');

    expect(compose).toContain('image: ghcr.io/umami-software/umami:3.1.0');
    expect(compose).toContain('image: postgres:15.18-alpine');
    expect(compose).toContain('DATABASE_URL: postgresql://umami:');
    expect(compose).toContain('APP_SECRET: ${UMAMI_APP_SECRET');
    expect(compose).toContain('umami_postgres_data:/var/lib/postgresql/data');
    expect(compose).toContain(`pg_isready -U $\${POSTGRES_USER}`);
    expect(compose).toContain('http://127.0.0.1:3000/api/heartbeat');
    expect(compose).toContain(`127.0.0.1:\${ANALYTICS_PORT:-40002}:3000`);
    expect(compose).not.toContain('goatcounter');
  });

  it('umami 初始化器幂等改密并按固定 UUID 创建网站', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');
    const initializer = readProjectFile(
      '../../../../../../scripts/init-umami.mjs',
    );

    expect(compose).toContain('profiles: ["bootstrap"]');
    expect(compose).toContain('image: node:22.22.0-alpine');
    expect(initializer).toContain("const DEFAULT_ADMIN_PASSWORD = 'umami';");
    expect(initializer).toContain("await request('/api/me/password'");
    expect(initializer).toContain("await request('/api/websites'");
    expect(initializer).toMatch(
      /await request\(`\/api\/websites\/\$\{websiteId\}`/,
    );
    expect(initializer).toContain('id: websiteId');
    expect(initializer).not.toContain('console.log(adminPassword');
  });

  it('公开入口只同源代理 Umami 全站采集端点', () => {
    const compose = readProjectFile('../../../../../../docker-compose.yml');
    const nginx = readProjectFile('../../../../../nginx.docker.conf');

    expect(compose).toContain('NGINX_ENVSUBST_FILTER: ^UMAMI_WEBSITE_ID$');
    expect(nginx).toContain('resolver 127.0.0.11');
    expect(nginx).toContain('location = /analytics/site-config.json');
    expect(nginx).toContain('location = /analytics/script.js');
    expect(nginx).toContain('location = /analytics/api/send');
    expect(nginx).toContain('proxy_pass $analytics_upstream/api/send;');
    expect(nginx).toContain('proxy_set_header User-Agent $http_user_agent;');
    expect(nginx).not.toContain('/analytics/share-config.json');
    expect(nginx).not.toContain('location /analytics/');
  });

  it('后端镜像使用依赖锁和真实就绪检查', () => {
    const dockerfile = readProjectFile('../../../../../../backend/Dockerfile');

    expect(dockerfile).toContain(
      'COPY backend/pyproject.toml backend/uv.lock ./',
    );
    expect(dockerfile).toContain(
      'uv sync --frozen --no-dev --no-install-project',
    );
    expect(dockerfile).toContain('http://127.0.0.1:40001/ready');
    expect(dockerfile).not.toContain('pip install .');
  });
});
