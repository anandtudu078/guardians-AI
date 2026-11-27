// @vitest-environment jsdom

import React from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor } from '@testing-library/react';

/**
 * Smoke coverage for the six control-room panels.
 *
 * These are not interaction tests: they render each panel against a mocked
 * control plane and assert the first paint plus the data it loads, so a broken
 * import, hook, or render path fails CI instead of only showing up in a browser.
 */

const { responses } = vi.hoisted(() => ({
  responses: {
    '/v1/policies': {
      prompt_injection_guard: true,
      destructive_blocker: false,
      financial_threshold: 9000,
      pii_sanitization: true,
    },
    '/v1/integrations': [
      {
        id: 'shopify',
        name: 'Shopify Storefront',
        type: 'E-commerce Agent',
        active: true,
        endpoint: 'http://127.0.0.1:8000/v1/intercept/',
      },
    ],
    '/v1/integrations/': [
      {
        id: 'shopify',
        name: 'Shopify Storefront',
        type: 'E-commerce Agent',
        active: true,
        endpoint: 'http://127.0.0.1:8000/v1/intercept/',
      },
    ],
    '/v1/intercept/audit-logs/summary': {
      total: 1,
      sanitized: 1,
      blocked: 0,
      continuity_rate: 100,
      avg_latency_ms: 0.03,
    },
    '/v1/intercept/audit-logs': [
      {
        id: 1,
        workflow_id: 'wf-smoke',
        proposed_action: 'issue_refund',
        status: 'sanitized_and_continued',
        risk_level: 'critical',
        reason: 'Amount capped',
        latency_ms: 0.03,
        created_at: '2026-01-01T12:00:00Z',
      },
    ],
    '/v1/keys': [
      {
        id: 'key_1',
        name: 'CI Agent',
        key_prefix: 'gkey_live_abc...1234',
        created_at: '2026-01-01T12:00:00Z',
        last_used: '2026-01-02 10:00 UTC',
      },
    ],
    '/v1/settings': {
      org_name: 'Acme Ops',
      cluster_region: 'ap-south-1 (Mumbai)',
      webhook_url: '',
      retention_days: '30',
    },
  } as Record<string, unknown>,
}));

vi.mock('@/utils/guardiansApi', () => ({
  guardiansFetch: vi.fn(async (path: string) => ({
    ok: true,
    status: 200,
    json: async () => responses[path.split('?')[0]] ?? {},
  })),
  guardiansSend: vi.fn(async () => ({
    ok: true,
    status: 200,
    json: async () => ({}),
  })),
}));

vi.mock('@xyflow/react', () => ({
  ReactFlow: ({ children }: { children?: React.ReactNode }) => (
    <div data-testid="react-flow">{children}</div>
  ),
  MiniMap: () => null,
  Controls: () => null,
  Background: () => null,
}));

import WorkflowCanvasTab from '@/components/tabs/WorkflowCanvasTab';
import AuditLogsTab from '@/components/tabs/AuditLogsTab';
import SecurityPoliciesTab from '@/components/tabs/SecurityPoliciesTab';
import IntegrationsTab from '@/components/tabs/IntegrationsTab';
import ApiKeysTab from '@/components/tabs/ApiKeysTab';
import SettingsTab from '@/components/tabs/SettingsTab';

afterEach(() => cleanup());

describe('control room tab smoke tests', () => {
  it('renders the workflow canvas', () => {
    render(
      <WorkflowCanvasTab
        nodes={[]}
        edges={[]}
        onNodesChange={vi.fn()}
        onEdgesChange={vi.fn()}
        onConnect={vi.fn()}
        isDark
      />,
    );

    expect(screen.getByTestId('react-flow')).toBeTruthy();
  });

  it('renders audit logs and the fetched workflow', async () => {
    render(<AuditLogsTab isDark />);

    expect(screen.getByText('Live Execution Audit Stream')).toBeTruthy();
    await waitFor(() => expect(screen.getByText('wf-smoke')).toBeTruthy());
  });

  it('renders policies and the loaded threshold', async () => {
    render(<SecurityPoliciesTab isDark />);

    expect(screen.getByText('Global Security Policies')).toBeTruthy();
    await waitFor(() => {
      const threshold = screen.getByRole('spinbutton') as HTMLInputElement;
      expect(threshold.value).toBe('9000');
    });
  });

  it('renders integrations and the fetched connector', async () => {
    render(<IntegrationsTab isDark />);

    expect(screen.getByText('Agent Integrations & Connectors')).toBeTruthy();
    await waitFor(() => expect(screen.getByText('Shopify Storefront')).toBeTruthy());
  });

  it('renders API keys and the fetched key', async () => {
    render(<ApiKeysTab isDark />);

    expect(screen.getByText('API Key Management')).toBeTruthy();
    await waitFor(() => expect(screen.getByText('CI Agent')).toBeTruthy());
  });

  it('renders settings and fills the loaded organization name', async () => {
    render(<SettingsTab isDark />);

    expect(screen.getByText('Cluster & Organization Settings')).toBeTruthy();
    await waitFor(() => expect(screen.getByDisplayValue('Acme Ops')).toBeTruthy());
  });
});
