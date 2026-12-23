/**
 * Reusable tenant-safe Server-Sent Events (SSE) client for task event streams.
 * Supports Last-Event-ID replay, deduplication, reconnects, and clean abort.
 */
import useAuthStore from '@/store/authStore';

export function subscribeTaskEvents(
  taskId,
  { onEvent, onError, onStatus, follow = true, maxReconnects = 3 } = {}
) {
  const controller = new AbortController();
  const seenIds = new Set();
  let lastEventId = null;
  let stopped = false;
  let attempts = 0;

  const baseUrl = import.meta.env.VITE_API_URL || '/api';

  const connect = async () => {
    if (stopped) return;
    const token = useAuthStore.getState().accessToken;
    const headers = { Accept: 'text/event-stream' };
    if (token) headers.Authorization = `Bearer ${token}`;
    if (lastEventId) headers['Last-Event-ID'] = lastEventId;

    onStatus?.('connecting');
    try {
      const url = `${baseUrl}/platform/tasks/${encodeURIComponent(taskId)}/events/stream?follow=${follow ? 'true' : 'false'}`;
      const resp = await fetch(url, { headers, signal: controller.signal });
      if (!resp.ok || !resp.body) {
        throw new Error(`SSE stream failed with HTTP ${resp.status}`);
      }
      attempts = 0;
      onStatus?.('connected');

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';
      let streamDone = false;

      while (!stopped) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const blocks = buffer.split('\n\n');
        buffer = blocks.pop() || '';

        for (const block of blocks) {
          const lines = block.split('\n');
          if (lines.some((l) => l.startsWith(': done'))) {
            streamDone = true;
            continue;
          }
          let id = null;
          let dataLine = null;
          for (const line of lines) {
            if (line.startsWith('id:')) id = line.slice(3).trim();
            else if (line.startsWith('data:')) dataLine = line.slice(5).trim();
          }
          if (!dataLine) continue;
          if (id && seenIds.has(id)) continue;
          if (id) {
            seenIds.add(id);
            lastEventId = id;
          }
          try {
            onEvent?.(JSON.parse(dataLine));
          } catch {
            // ignore malformed frame
          }
        }
      }

      if (streamDone) {
        onStatus?.('completed');
        return;
      }
    } catch (err) {
      if (stopped || err?.name === 'AbortError') return;
      onError?.(err?.message || 'Event stream disconnected.');
    }

    if (!stopped && follow && attempts < maxReconnects) {
      attempts += 1;
      onStatus?.('reconnecting');
      window.setTimeout(connect, 1000 * attempts);
    } else if (!stopped) {
      onStatus?.('disconnected');
    }
  };

  connect();

  return () => {
    stopped = true;
    controller.abort();
  };
}
