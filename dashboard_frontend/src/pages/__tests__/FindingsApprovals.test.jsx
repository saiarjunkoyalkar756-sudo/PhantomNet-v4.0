import React from 'react';
import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

import FindingsPage from '@/pages/FindingsPage';
import ApprovalsPage from '@/pages/ApprovalsPage';
import useAuthStore from '@/store/authStore';

describe('FindingsPage & ApprovalsPage honest deferred states (Phase 5)', () => {
  beforeEach(() => {
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'admin', role: 'admin' } });
  });

  it('hides demo fixtures on FindingsPage in authenticated mode', () => {
    render(
      <MemoryRouter>
        <FindingsPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Generic Findings Table Deferred/i)).toBeInTheDocument();
    expect(screen.queryByText(/Mark Resolved/i)).not.toBeInTheDocument();
  });

  it('hides demo fixtures on ApprovalsPage in authenticated mode', () => {
    render(
      <MemoryRouter>
        <ApprovalsPage />
      </MemoryRouter>
    );
    expect(screen.getByText(/Cross-Task Approvals Queue Deferred/i)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Approve/i })).not.toBeInTheDocument();
  });
});
