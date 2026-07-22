import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import process from 'node:process';
import { fileURLToPath } from 'node:url';

import { defineConfig } from '@vben/vite-config';

const REPO_ROOT = fileURLToPath(new URL('../../../', import.meta.url));

function loadProjectEnv() {
  const envPath = fileURLToPath(new URL('../../../.env', import.meta.url));
  const env: Record<string, string> = {};

  if (!existsSync(envPath)) {
    return env;
  }

  for (const rawLine of readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#') || !line.includes('=')) {
      continue;
    }

    const [rawKey = '', ...rawValue] = line.split('=');
    const key = rawKey.trim().replace(/^export\s+/, '');
    let value = rawValue.join('=').trim();
    if (
      value.length >= 2 &&
      ((value.startsWith('"') && value.endsWith('"')) ||
        (value.startsWith("'") && value.endsWith("'")))
    ) {
      value = value.slice(1, -1);
    }
    if (key) {
      env[key] = value;
    }
  }

  return env;
}

function parsePort(value: string | undefined) {
  const port = Number(value);
  return Number.isInteger(port) && port > 0 ? port : undefined;
}

function readGitLog() {
  try {
    return execFileSync(
      'git',
      [
        '-C',
        REPO_ROOT,
        'log',
        '--date=short',
        '--pretty=format:%h %ad %an %s',
        '-n',
        '10',
      ],
      {
        encoding: 'utf8',
        stdio: ['ignore', 'pipe', 'ignore'],
      },
    ).trim();
  } catch {
    return '';
  }
}

function resolveAppEnv(projectEnv: Record<string, string>) {
  return (
    process.env.VITE_APP_ENV ??
    process.env.APP_ENV ??
    projectEnv.VITE_APP_ENV ??
    projectEnv.APP_ENV ??
    ''
  );
}

export default defineConfig(async () => {
  const projectEnv = loadProjectEnv();
  const frontendPort = parsePort(
    process.env.FRONTEND_PORT ?? projectEnv.FRONTEND_PORT,
  );
  const backendPort =
    parsePort(process.env.BACKEND_PORT ?? projectEnv.BACKEND_PORT) ?? 40_001;

  return {
    application: {},
    vite: {
      define: {
        __APP_ENV__: JSON.stringify(resolveAppEnv(projectEnv)),
        __APP_GIT_LOG__: JSON.stringify(readGitLog()),
      },
      server: {
        ...(frontendPort ? { port: frontendPort } : {}),
        proxy: {
          // 开发环境将 /api 转发到本地 Django backend，保留 /api 前缀
          // 后端 URL 形如：/api/auth/login/、/api/permissions/roles/ 等
          '/api': {
            changeOrigin: true,
            target: `http://localhost:${backendPort}`,
            ws: true,
          },
        },
      },
    },
  };
});
