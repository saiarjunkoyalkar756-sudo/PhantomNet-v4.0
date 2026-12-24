import React from 'react';
import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import KnowledgeMemoryPage from '@/pages/KnowledgeMemoryPage';
import useAuthStore from '@/store/authStore';
import usePlatformStore from '@/store/platformStore';
import * as platformService from '@/services/platform.service';

vi.mock('@/services/platform.service', () => ({
  deduplicateMemoryApi: vi.fn(),
  compactMemoryApi: vi.fn(),
  cleanupMemoryApi: vi.fn(),
}));

describe('KnowledgeMemoryPage lifecycle compaction (Phase R / Q-2)', () => {
  const syncMock = vi.fn().mockResolvedValue(undefined);

  beforeEach(() => {
    vi.clearAllMocks();
    useAuthStore.setState({ demoMode: false, accessToken: 'tok', user: { username: 'admin', role: 'admin' } });
    usePlatformStore.setState({
      syncFromApi: syncMock,
      memoryRecords: [
        { id: 'm1', title: 'Fact 1', content: 'Content 1', type: 'semantic', tags: ['ops'], source: 'session', confidence: 0.9, updatedAt: '2026-12-24' },
        { id: 'm2', title: 'Fact 2', content: 'Content 2', type: 'semantic', tags: ['ops'], source: 'session', confidence: 0.85, updatedAt: '2026-12-24' },
      ],
    });
  });

  it('requires confirmation before calling compactMemoryApi with delete_sources=false and refreshes list', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
    platformService.compactMemoryApi.mockResolvedValue({
      data: { data: { compacted_id: 'cmp-123', source_ids: ['m1', 'm2'] } },
    });

    render(<KnowledgeMemoryPage />);
    const btn = screen.getByRole('button', { name: /Compact Visible \(2\)/i });

    // Cancel confirmation -> no API call and no refresh
    fireEvent.click(btn);
    expect(platformService.compactMemoryApi).not.toHaveBeenCalled();
    expect(syncMock).not.toHaveBeenCalled();

    // Confirm -> calls API preserving originals and refreshes store
    fireEvent.click(btn);
    await waitFor(() => {
      expect(platformService.compactMemoryApi).toHaveBeenCalledWith({
        title: 'Compacted Summary (2 records)',
        memory_ids: ['m1', 'm2'],
        delete_sources: false,
      });
    });
    expect(await screen.findByText(/Compacted 2 record\(s\) into summary cmp-123/i)).toBeTruthy();
    expect(syncMock).toHaveBeenCalledTimes(1);
    confirmSpy.mockRestore();
  });

  it('shows honest error message when compaction API fails without refreshing', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    platformService.compactMemoryApi.mockRejectedValue({ response: { data: { detail: 'Compaction unavailable' } } });

    render(<KnowledgeMemoryPage />);
    fireEvent.click(screen.getByRole('button', { name: /Compact Visible \(2\)/i }));
    expect(await screen.findByText(/Compaction unavailable/i)).toBeTruthy();
    expect(syncMock).not.toHaveBeenCalled();
    confirmSpy.mockRestore();
  });
});
