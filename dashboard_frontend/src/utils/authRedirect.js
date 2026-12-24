const AUTH_PATHS = new Set(['/login', '/register', '/mfa-challenge', '/forgot-password']);

export const DEFAULT_POST_LOGIN_PATH = '/overview';

/**
 * Resolve the safe internal destination after authentication.
 * Preserves deep-link routes saved by ProtectedRoute (`state.from`) while
 * rejecting external/protocol-relative paths and auth pages to prevent loops.
 */
export function resolvePostLoginPath(locationState) {
  const from = locationState?.from;
  if (!from) {
    return DEFAULT_POST_LOGIN_PATH;
  }

  const rawPathname = typeof from === 'string' ? from : from.pathname;
  if (
    typeof rawPathname !== 'string' ||
    !rawPathname.startsWith('/') ||
    rawPathname.startsWith('//')
  ) {
    return DEFAULT_POST_LOGIN_PATH;
  }

  if (AUTH_PATHS.has(rawPathname)) {
    return DEFAULT_POST_LOGIN_PATH;
  }

  const search = typeof from === 'object' && typeof from.search === 'string' ? from.search : '';
  const hash = typeof from === 'object' && typeof from.hash === 'string' ? from.hash : '';
  return `${rawPathname}${search}${hash}`;
}
