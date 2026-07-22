/**
 * 全局权限指令
 * 用于细粒度控制组件可见性
 * @example v-access:role="[ROLE_NAME]" 或 v-access:role="ROLE_NAME"
 * @example v-access:code="[ROLE_CODE]" 或 v-access:code="ROLE_CODE"
 */
import type { App, Directive, DirectiveBinding, WatchStopHandle } from 'vue';

import { watchEffect } from 'vue';

import { useAccess } from './use-access';

interface AccessDirectiveElement extends Element {
  __accessAnchor__?: Comment;
  __accessBinding__?: AccessDirectiveBinding;
  __accessHidden__?: boolean;
  __accessStop__?: WatchStopHandle;
}

type AccessDirectiveBinding = DirectiveBinding<string | string[]>;

function resolveAccessible(
  binding: DirectiveBinding<string | string[]>,
): boolean {
  const { accessMode, hasAccessByCodes, hasAccessByRoles } = useAccess();

  const value = binding.value;

  if (!value) return true;
  const authMethod =
    accessMode.value === 'frontend' && binding.arg === 'role'
      ? hasAccessByRoles
      : hasAccessByCodes;

  const values = Array.isArray(value) ? value : [value];

  return authMethod(values);
}

function ensureAnchor(el: AccessDirectiveElement): Comment {
  if (!el.__accessAnchor__) {
    el.__accessAnchor__ = document.createComment('v-access');
  }
  return el.__accessAnchor__;
}

function hideElement(el: AccessDirectiveElement) {
  if (el.__accessHidden__) return;
  const parent = el.parentNode;
  if (!parent) return;
  parent.insertBefore(ensureAnchor(el), el);
  el.remove();
  el.__accessHidden__ = true;
}

function showElement(el: AccessDirectiveElement) {
  if (!el.__accessHidden__) return;
  const anchor = el.__accessAnchor__;
  const parent = anchor?.parentNode;
  if (!anchor || !parent) return;
  anchor.before(el);
  anchor.remove();
  el.__accessHidden__ = false;
}

function syncAccessible(
  el: AccessDirectiveElement,
  binding: AccessDirectiveBinding,
) {
  if (resolveAccessible(binding)) showElement(el);
  else hideElement(el);
}

const mounted = (
  el: AccessDirectiveElement,
  binding: AccessDirectiveBinding,
) => {
  el.__accessBinding__ = binding;
  el.__accessStop__ = watchEffect(() => {
    if (el.__accessBinding__) syncAccessible(el, el.__accessBinding__);
  });
};

const updated = (
  el: AccessDirectiveElement,
  binding: AccessDirectiveBinding,
) => {
  el.__accessBinding__ = binding;
  syncAccessible(el, binding);
};

const unmounted = (el: AccessDirectiveElement) => {
  el.__accessStop__?.();
  el.__accessAnchor__?.remove();
  delete el.__accessAnchor__;
  delete el.__accessBinding__;
  delete el.__accessHidden__;
  delete el.__accessStop__;
};

const authDirective: Directive = {
  mounted,
  unmounted,
  updated,
};

export function registerAccessDirective(app: App) {
  app.directive('access', authDirective);
}
