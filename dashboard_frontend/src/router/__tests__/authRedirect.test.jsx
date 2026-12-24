import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';

import { DEFAULT_POST_LOGIN_PATH, resolvePostLoginPath } from '@/utils/authRedirect';
import ProtectedRoute from '@/router/ProtectedRoute';
import AdminRoute from '@/router/AdminRoute';
import LoginPage from '@/pages/Login';
import useAuthStore from '@/store/authStore';
import api from '@/services/api';

vi.mock('@/services/api', () => ({
  default: {
    post: vi.fn(),
    get: vi.fn(),
    defaults: { headers: {} },
  },
}));

const LocationDisplay = ({ label }) => {
  const location = useLocation();
  return (
    <div data-testid="location">
      {label}:{location.pathname}
      {location.search}
      {location.hash}
    </div>
  );
};

describe('resolvePostLoginPath', () => {
  it('defaults to /overview when no deep link is present', () => {
    expect(DEFAULT_POST_LOGIN_PATH).toBe('/overview');
    expect(resolvePostLoginPath(null)).toBe('/overview');
    expect(resolvePostLoginPath({})).toBe('/overview');
  });

  it('preserves valid protected deep links with search and hash', () => {
    expect(
      resolvePostLoginPath({ from: { pathname: '/tasks', search: '?status=running', hash: '#list' } })
    ).toBe('/tasks?status=running#list');
    expect(resolvePostLoginPath({ from: { pathname: '/agent-management' } })).toBe('/agent-management');
    expect(resolvePostLoginPath({ from: { pathname: '/dashboard' } })).toBe('/dashboard');
  });

  it('rejects auth pages and external/protocol-relative paths to prevent loops and open redirects', () => {
    expect(resolvePostLoginPath({ from: { pathname: '/login' } })).toBe('/overview');
    expect(resolvePostLoginPath({ from: { pathname: '/register' } })).toBe('/overview');
    expect(resolvePostLoginPath({ from: { pathname: '/mfa-challenge' } })).toBe('/overview');
    expect(resolvePostLoginPath({ from: { pathname: '//evil.example/phish' } })).toBe('/overview');
    expect(resolvePostLoginPath({ from: 'https://evil.example' })).toBe('/overview');
  });
});

describe('Auth routing and post-login redirects', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({
      user: null,
      role: null,
      accessToken: null,
      refreshToken: null,
      permissions: [],
      demoMode: false,
      loading: false,
    });
  });

  it('redirects fresh admin login to /overview instead of /admin/dashboard or /dashboard', async () => {
    api.post.mockResolvedValueOnce({
      access_token: 'test-token',
      refresh_token: 'test-refresh',
      user: { id: 1, email: 'admin@example.com', role: 'admin', permissions: [] },
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/overview" element={<LocationDisplay label="overview" />} />
          <Route path="/dashboard" element={<LocationDisplay label="legacy-soc" />} />
          <Route path="/admin/dashboard" element={<LocationDisplay label="legacy-admin" />} />
        </Routes>
      </MemoryRouter>
    );

    fireEvent.change(screen.getByLabelText(/email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'StrongPass123!' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByTestId('location')).toHaveTextContent('overview:/overview');
    });
  });

  it('returns to the originally requested protected deep link after login', async () => {
    api.post.mockResolvedValueOnce({
      access_token: 'test-token',
      refresh_token: 'test-refresh',
      user: { id: 2, email: 'op@example.com', role: 'analyst', permissions: [] },
    });

    render(
      <MemoryRouter initialEntries={['/agent-management']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/overview" element={<LocationDisplay label="overview" />} />
          <Route
            path="/agent-management"
            element={
              <ProtectedRoute>
                <LocationDisplay label="agents" />
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    // Unauthenticated access redirects to /login first
    expect(screen.getByRole('button', { name: /sign in/i })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/email/i), { target: { value: 'op@example.com' } });
    fireEvent.change(screen.getByLabelText(/^password$/i), { target: { value: 'StrongPass123!' } });
    fireEvent.click(screen.getByRole('button', { name: /sign in/i }));

    await waitFor(() => {
      expect(screen.getByTestId('location')).toHaveTextContent('agents:/agent-management');
    });
  });

  it('preserves the current route on refresh when session is hydrated and keeps /dashboard accessible', () => {
    useAuthStore.setState({
      user: { id: 3, email: 'admin@example.com', role: 'admin' },
      role: 'admin',
      accessToken: 'valid-token',
      loading: false,
    });

    render(
      <MemoryRouter initialEntries={['/dashboard']}>
        <Routes>
          <Route path="/login" element={<LocationDisplay label="login" />} />
          <Route
            path="/dashboard"
            element={
              <ProtectedRoute>
                <LocationDisplay label="legacy-soc" />
              </ProtectedRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByTestId('location')).toHaveTextContent('legacy-soc:/dashboard');
  });

  it('redirects non-admin users away from AdminRoute to /overview', () => {
    useAuthStore.setState({
      user: { id: 4, email: 'viewer@example.com', role: 'viewer' },
      role: 'viewer',
      accessToken: 'valid-token',
      loading: false,
    });

    render(
      <MemoryRouter initialEntries={['/admin/dashboard']}>
        <Routes>
          <Route path="/overview" element={<LocationDisplay label="overview" />} />
          <Route
            path="/admin/dashboard"
            element={
              <AdminRoute>
                <LocationDisplay label="admin" />
              </AdminRoute>
            }
          />
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByTestId('location')).toHaveTextContent('overview:/overview');
  });

  it('clears auth state cleanly on logout without looping when already on /login', () => {
    window.history.replaceState({}, '', '/login');
    useAuthStore.setState({
      user: { id: 5, email: 'op@example.com', role: 'analyst' },
      role: 'analyst',
      accessToken: 'expired-token',
      loading: false,
    });

    useAuthStore.getState().logout();

    const state = useAuthStore.getState();
    expect(state.accessToken).toBeNull();
    expect(state.user).toBeNull();
    expect(state.demoMode).toBe(false);
    expect(window.location.pathname).toBe('/login');
  });
});
