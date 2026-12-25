import { create } from 'zustand';
import Cookies from 'js-cookie';
import api from '../services/api';

const DEMO_STORAGE_KEY = 'phantomnet-demo-mode';

const readDemoFlag = () => {
  try {
    return typeof window !== 'undefined' && window.sessionStorage.getItem(DEMO_STORAGE_KEY) === 'true';
  } catch {
    return false;
  }
};

const DEMO_USER = {
  id: 'demo-operator',
  email: 'demo@phantomnet.local',
  role: 'analyst',
  tenant_id: 'demo-workspace',
  permissions: [],
  isDemo: true,
};

const useAuthStore = create((set, get) => ({
  user: null,
  role: null,
  accessToken: Cookies.get('accessToken') || null,
  refreshToken: Cookies.get('refreshToken') || null,
  permissions: [],
  demoMode: false,
  loading: true,

  enterDemoMode: () => {
    try {
      window.sessionStorage.setItem(DEMO_STORAGE_KEY, 'true');
    } catch {
      // ignore storage errors
    }
    set({
      user: DEMO_USER,
      role: DEMO_USER.role,
      accessToken: null,
      refreshToken: null,
      permissions: [],
      demoMode: true,
      loading: false,
    });
  },

  login: (data) => {
    const { user, access_token, refresh_token } = data;
    try {
      window.sessionStorage.removeItem(DEMO_STORAGE_KEY);
    } catch {
      // ignore
    }
    Cookies.set('accessToken', access_token, { secure: true, sameSite: 'strict', expires: 7 });
    Cookies.set('refreshToken', refresh_token, { secure: true, sameSite: 'strict', expires: 30 });
    api.defaults.headers.Authorization = `Bearer ${access_token}`;
    set({
      user,
      role: user.role,
      accessToken: access_token,
      refreshToken: refresh_token,
      permissions: user.permissions,
      demoMode: false,
      loading: false,
    });
  },

  logout: () => {
    try {
      window.sessionStorage.removeItem(DEMO_STORAGE_KEY);
    } catch {
      // ignore
    }
    Cookies.remove('accessToken');
    Cookies.remove('refreshToken');
    delete api.defaults.headers.Authorization;
    set({
      user: null,
      role: null,
      accessToken: null,
      refreshToken: null,
      permissions: [],
      demoMode: false,
      loading: false,
    });
    // Redirect to login page (guard against redirect loops on /login)
    if (typeof window !== 'undefined' && window.location.pathname !== '/login') {
      window.location.href = '/login';
    }
  },

  hydrate: async () => {
    const accessToken = Cookies.get('accessToken');
    if (!accessToken) {
      if (readDemoFlag()) {
        set({
          user: DEMO_USER,
          role: DEMO_USER.role,
          demoMode: true,
          loading: false,
        });
        return;
      }
      set({ loading: false });
      return;
    }
    try {
        // The API client already unwraps the standard success envelope.
        const user = await api.get('/auth/users/me');
        set({
            user,
            role: user.role,
            permissions: user.permissions || [],
            loading: false,
        });
    } catch (error) {
        const status = error?.status ?? error?.response?.status ?? null;
        if (status === 401 || status === 403) {
            console.warn("Authentication refresh failed; clearing the local session.", error);
            get().logout();
            return;
        }
        console.warn("Transient error while validating session; preserving local session.", error);
        set({ loading: false });
    }
  },

  setTokens: (tokens) => {
    const { access_token, refresh_token } = tokens;
    Cookies.set('accessToken', access_token, { secure: true, sameSite: 'strict', expires: 7 });
    if (refresh_token) {
        Cookies.set('refreshToken', refresh_token, { secure: true, sameSite: 'strict', expires: 30 });
    }
    api.defaults.headers.Authorization = `Bearer ${access_token}`;
    set({
      accessToken: access_token,
      refreshToken: refresh_token || get().refreshToken,
    });
  },
}));

// Initialize the store and hydrate the state
useAuthStore.getState().hydrate();

export default useAuthStore;