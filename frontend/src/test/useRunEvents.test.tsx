/**
 * Tests for useRunEvents hook using a mock EventSource.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { renderHook, act } from '@testing-library/react';
import { useRunEvents } from '../hooks/useRunEvents';
import type { SSEEvent } from '../types';

// ── Mock EventSource ──────────────────────────────────────────────────────────

class MockEventSource {
  static instance: MockEventSource | null = null;
  url: string;
  listeners: Record<string, ((e: MessageEvent) => void)[]> = {};
  onerror: ((e: Event) => void) | null = null;
  readyState = 1;

  constructor(url: string) {
    this.url = url;
    MockEventSource.instance = this;
  }

  addEventListener(type: string, handler: (e: MessageEvent) => void) {
    this.listeners[type] = this.listeners[type] ?? [];
    this.listeners[type].push(handler);
  }

  close() {
    this.readyState = 2;
  }

  // Test helper: emit a mock event
  emit(type: string, data: Record<string, unknown>, id = '1') {
    const handlers = this.listeners[type] ?? [];
    const mockEvent = { data: JSON.stringify(data), lastEventId: id } as MessageEvent;
    handlers.forEach((h) => h(mockEvent));
  }

  triggerError() {
    this.onerror?.(new Event('error'));
  }
}

describe('useRunEvents', () => {
  beforeEach(() => {
    vi.stubGlobal('EventSource', MockEventSource);
    MockEventSource.instance = null;
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('creates an EventSource for the given runId', () => {
    const onEvent = vi.fn();
    renderHook(() => useRunEvents('run-123', onEvent, true));
    expect(MockEventSource.instance).not.toBeNull();
    expect(MockEventSource.instance?.url).toContain('run-123');
  });

  it('calls onEvent when a step_started event arrives', () => {
    const onEvent = vi.fn();
    renderHook(() => useRunEvents('run-123', onEvent, true));

    act(() => {
      MockEventSource.instance?.emit('step_started', { step_id: 'step_1', description: 'Fetch job' });
    });

    expect(onEvent).toHaveBeenCalledOnce();
    const call = onEvent.mock.calls[0][0] as SSEEvent;
    expect(call.event_type).toBe('step_started');
    expect(call.data.step_id).toBe('step_1');
  });

  it('does not create EventSource when active=false', () => {
    const onEvent = vi.fn();
    renderHook(() => useRunEvents('run-123', onEvent, false));
    expect(MockEventSource.instance).toBeNull();
  });

  it('does not create EventSource when runId is null', () => {
    const onEvent = vi.fn();
    renderHook(() => useRunEvents(null, onEvent, true));
    expect(MockEventSource.instance).toBeNull();
  });

  it('closes EventSource on unmount', () => {
    const onEvent = vi.fn();
    const { unmount } = renderHook(() => useRunEvents('run-123', onEvent, true));
    const es = MockEventSource.instance!;
    unmount();
    expect(es.readyState).toBe(2);
  });

  it('tracks last event id from events', () => {
    const onEvent = vi.fn();
    renderHook(() => useRunEvents('run-123', onEvent, true));

    act(() => {
      MockEventSource.instance?.emit('step_completed', { step_id: 'step_1' }, '42');
    });

    const call = onEvent.mock.calls[0][0] as SSEEvent;
    expect(call.event_id).toBe(42);
  });
});
