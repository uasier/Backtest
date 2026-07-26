// 拼写检查术语白名单：cspell:ignore umami
const DEFAULT_ADMIN_PASSWORD = 'umami';
const UUID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

function requireEnvironment(name) {
  const value = process.env[name]?.trim();
  if (!value) throw new Error(`缺少环境变量 ${name}`);
  return value;
}

const baseUrl = requireEnvironment('UMAMI_INTERNAL_URL').replace(/\/$/, '');
const adminUsername = requireEnvironment('UMAMI_ADMIN_USERNAME');
const adminPassword = requireEnvironment('UMAMI_ADMIN_PASSWORD');
const websiteId = requireEnvironment('UMAMI_WEBSITE_ID');
const websiteName = requireEnvironment('UMAMI_WEBSITE_NAME');
const websiteDomain = requireEnvironment('UMAMI_WEBSITE_DOMAIN');

if (adminPassword.length < 12 || adminPassword.includes('change-me')) {
  throw new Error('UMAMI_ADMIN_PASSWORD 必须是至少 12 位的非示例密码');
}
if (!UUID_PATTERN.test(websiteId)) {
  throw new Error('UMAMI_WEBSITE_ID 必须是有效 UUID');
}

async function request(path, { body, method = 'GET', token } = {}) {
  const response = await fetch(`${baseUrl}${path}`, {
    method,
    headers: {
      Accept: 'application/json',
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  const text = await response.text();
  const payload = text ? JSON.parse(text) : undefined;
  if (!response.ok) {
    throw new Error(`${method} ${path} 返回 ${response.status}`);
  }
  return payload;
}

async function login(password) {
  const response = await fetch(`${baseUrl}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username: adminUsername, password }),
  });
  if (response.status === 401) return undefined;
  if (!response.ok) {
    throw new Error(`Umami 登录接口返回 ${response.status}`);
  }
  return response.json();
}

let session = await login(adminPassword);
if (!session) {
  const defaultSession = await login(DEFAULT_ADMIN_PASSWORD);
  if (!defaultSession?.token) {
    throw new Error('当前管理员密码与配置不一致，且默认密码已失效');
  }
  await request('/api/me/password', {
    method: 'POST',
    token: defaultSession.token,
    body: {
      currentPassword: DEFAULT_ADMIN_PASSWORD,
      newPassword: adminPassword,
    },
  });
  session = await login(adminPassword);
}

if (!session?.token) throw new Error('无法取得 Umami 管理令牌');

const websites = await request('/api/websites?pageSize=100', {
  token: session.token,
});
const websiteList = Array.isArray(websites) ? websites : websites?.data;
if (!Array.isArray(websiteList)) throw new Error('Umami 网站列表响应格式无效');

const existingWebsite = websiteList.find((website) => website.id === websiteId);
if (!existingWebsite) {
  await request('/api/websites', {
    method: 'POST',
    token: session.token,
    body: {
      id: websiteId,
      name: websiteName,
      domain: websiteDomain,
    },
  });
} else if (
  existingWebsite.name !== websiteName ||
  existingWebsite.domain !== websiteDomain
) {
  await request(`/api/websites/${websiteId}`, {
    method: 'POST',
    token: session.token,
    body: {
      name: websiteName,
      domain: websiteDomain,
    },
  });
}

console.log(`Umami 初始化完成：${websiteName}（${websiteId}）`);
