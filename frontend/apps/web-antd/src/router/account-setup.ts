import { LOGIN_PATH } from '@vben/constants';

const SETUP_ADMIN_PATH = '/auth/setup';
const REGISTER_PATH = '/auth/register';

interface AccountSetupStatus {
  registration_enabled: boolean;
  requires_admin_setup: boolean;
}

function resolveAccountSetupRedirect(
  path: string,
  setupStatus: AccountSetupStatus,
): null | string {
  if (setupStatus.requires_admin_setup) {
    return path === SETUP_ADMIN_PATH ? null : SETUP_ADMIN_PATH;
  }
  if (path === SETUP_ADMIN_PATH) return LOGIN_PATH;
  if (!setupStatus.registration_enabled && path === REGISTER_PATH) {
    return LOGIN_PATH;
  }
  return null;
}

export { resolveAccountSetupRedirect };
export type { AccountSetupStatus };
