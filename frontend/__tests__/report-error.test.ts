import { afterEach, describe, expect, it, vi } from 'vitest';
import { buildErrorReport, reportError } from '@/utils/reportError';

afterEach(() => {
  vi.unstubAllEnvs();
  vi.restoreAllMocks();
});

describe('error reporting', () => {
  it('builds a report with the context and message', () => {
    const report = buildErrorReport(new Error('boom'), 'unit-test');

    expect(report.context).toBe('unit-test');
    expect(report.message).toBe('boom');
    expect(report.stack).toContain('boom');
    expect(Number.isNaN(Date.parse(report.timestamp))).toBe(false);
  });

  it('never throws when no collector is configured', () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);

    expect(() => reportError(new Error('boom'), 'unit-test')).not.toThrow();
  });

  it('posts to the configured collector when one is present', () => {
    vi.stubEnv('NEXT_PUBLIC_ERROR_REPORT_URL', 'https://errors.example.com/ingest');
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const sendBeacon = vi.fn();
    vi.stubGlobal('navigator', { sendBeacon });

    reportError(new Error('boom'), 'unit-test');

    expect(sendBeacon).toHaveBeenCalledWith(
      'https://errors.example.com/ingest',
      expect.any(Blob),
    );
  });
});
