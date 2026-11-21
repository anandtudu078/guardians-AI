'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { Plus, Copy, Check, Webhook, Power } from 'lucide-react';
import { guardiansFetch, guardiansSend } from '@/utils/guardiansApi';

export interface Integration {
  id: string;
  name: string;
  type: string;
  active: boolean;
  endpoint: string;
  /** Destination the gateway POSTs sanitized payloads to when forward mode is on. */
  forward_url?: string | null;
}

interface IntegrationsTabProps {
  isDark: boolean;
  /** Lets the dashboard canvas visualize the listeners this tab loads and toggles. */
  onIntegrationsChange?: (integrations: Integration[]) => void;
}

const API_BASE_URL = (
  process.env.NEXT_PUBLIC_API_URL || 'http://127.0.0.1:8000'
).replace(/\/+$/, '');

const DEFAULT_INTERCEPT_ENDPOINT = `${API_BASE_URL}/v1/intercept/`;

function resolveEndpoint(endpoint?: string): string {
  if (!endpoint) return DEFAULT_INTERCEPT_ENDPOINT;
  return endpoint.replace(/^https?:\/\/(127\.0\.0\.1|localhost)(:\d+)?/i, API_BASE_URL);
}

export default function IntegrationsTab({ isDark, onIntegrationsChange }: IntegrationsTabProps) {
  const [integrationsList, setIntegrationsList] = useState<Integration[]>([]);
  const [copiedIntegrationId, setCopiedIntegrationId] = useState<string | null>(null);
  const [showAddIntegrationModal, setShowAddIntegrationModal] = useState(false);
  const [newIntegrationName, setNewIntegrationName] = useState('');
  const [newIntegrationType, setNewIntegrationType] = useState('Custom Tool Agent');
  const [newIntegrationEndpoint, setNewIntegrationEndpoint] = useState(DEFAULT_INTERCEPT_ENDPOINT);
  const [newIntegrationForwardUrl, setNewIntegrationForwardUrl] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const fetchIntegrations = useCallback(async () => {
    try {
      const res = await guardiansFetch('/v1/integrations');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setIntegrationsList(Array.isArray(data) ? data : []);
    } catch (err: unknown) {
      console.error('Failed to load integrations:', err);
    }
  }, []);

  useEffect(() => {
    fetchIntegrations();
  }, [fetchIntegrations]);

  useEffect(() => {
    onIntegrationsChange?.(integrationsList);
  }, [integrationsList, onIntegrationsChange]);

  const toggleIntegration = async (id: string) => {
    setErrorMsg('');
    try {
      const res = await guardiansSend(`/v1/integrations/${id}/toggle`, 'PATCH');
      if (!res.ok) throw new Error(`Failed to toggle listener (HTTP ${res.status})`);
      const updated = await res.json();
      setIntegrationsList((prev) => prev.map((item) => (item.id === id ? updated : item)));
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to update listener state');
    }
  };

  const handleAddIntegration = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newIntegrationName.trim()) return;

    setErrorMsg('');
    const newRecord = {
      id: `${newIntegrationName.toLowerCase().replace(/[^a-z0-9]+/g, '-')}-${Date.now().toString().slice(-4)}`,
      name: newIntegrationName.trim(),
      type: newIntegrationType.trim() || 'Custom Tool Agent',
      active: true,
      endpoint: newIntegrationEndpoint.trim() || DEFAULT_INTERCEPT_ENDPOINT,
      // Omitted entirely when blank so the gateway keeps any existing value.
      ...(newIntegrationForwardUrl.trim()
        ? { forward_url: newIntegrationForwardUrl.trim() }
        : {}),
    };

    try {
      const res = await guardiansSend('/v1/integrations', 'POST', newRecord);
      if (!res.ok) throw new Error(`Failed to save integration (HTTP ${res.status})`);
      const saved = await res.json();

      setIntegrationsList((prev) => [saved, ...prev]);
      setNewIntegrationName('');
      setNewIntegrationType('Custom Tool Agent');
      setNewIntegrationEndpoint(DEFAULT_INTERCEPT_ENDPOINT);
      setNewIntegrationForwardUrl('');
      setShowAddIntegrationModal(false);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to save integration');
    }
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-5xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-xl font-bold mb-1">Agent Integrations & Connectors</h2>
            <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
              Manage platform endpoints connected to your Guardians AI Invisible Armor middleware.
            </p>
          </div>
          <button
            onClick={() => setShowAddIntegrationModal(true)}
            className={`flex items-center space-x-2 font-medium px-4 py-2 rounded-xl text-sm transition-all shadow-sm ${
              isDark ? 'bg-white text-black hover:bg-neutral-200' : 'bg-slate-900 text-white hover:bg-slate-800'
            }`}
          >
            <Plus className="w-4 h-4" />
            <span>Add Integration</span>
          </button>
        </div>

        {errorMsg && (
          <div className="mb-4 bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {errorMsg}
          </div>
        )}

        {showAddIntegrationModal && (
          <div className={`mb-6 p-6 border rounded-xl ${isDark ? 'bg-neutral-900 border-neutral-800' : 'bg-slate-50 border-slate-200'}`}>
            <h3 className="font-semibold text-sm mb-3">Add Custom Tool / Integration</h3>
            <form onSubmit={handleAddIntegration} className="space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold uppercase text-neutral-400 mb-1">Tool / Platform Name</label>
                  <input
                    type="text"
                    required
                    value={newIntegrationName}
                    onChange={(e) => setNewIntegrationName(e.target.value)}
                    placeholder="e.g., Salesforce CRM Agent"
                    className={`w-full border rounded-xl px-4 py-2 text-sm focus:outline-none ${
                      isDark
                        ? 'bg-black border-neutral-800 text-white placeholder-neutral-600 focus:border-neutral-600'
                        : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400 focus:border-slate-500'
                    }`}
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold uppercase text-neutral-400 mb-1">Agent Category / Type</label>
                  <input
                    type="text"
                    required
                    value={newIntegrationType}
                    onChange={(e) => setNewIntegrationType(e.target.value)}
                    placeholder="e.g., CRM Automation Agent"
                    className={`w-full border rounded-xl px-4 py-2 text-sm focus:outline-none ${
                      isDark
                        ? 'bg-black border-neutral-800 text-white placeholder-neutral-600 focus:border-neutral-600'
                        : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400 focus:border-slate-500'
                    }`}
                  />
                </div>
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-neutral-400 mb-1">Interceptor Endpoint URL</label>
                <input
                  type="text"
                  required
                  value={newIntegrationEndpoint}
                  onChange={(e) => setNewIntegrationEndpoint(e.target.value)}
                  placeholder={DEFAULT_INTERCEPT_ENDPOINT}
                  className={`w-full border rounded-xl px-4 py-2 text-sm font-mono focus:outline-none ${
                    isDark
                      ? 'bg-black border-neutral-800 text-indigo-400 focus:border-neutral-600'
                      : 'bg-white border-slate-300 text-indigo-600 focus:border-slate-500'
                  }`}
                />
              </div>
              <div>
                <label className="block text-xs font-semibold uppercase text-neutral-400 mb-1">
                  Forward URL <span className="normal-case font-normal text-neutral-500">(optional, requires forward mode)</span>
                </label>
                <input
                  type="text"
                  value={newIntegrationForwardUrl}
                  onChange={(e) => setNewIntegrationForwardUrl(e.target.value)}
                  placeholder="https://your-connector.example.com/execute"
                  className={`w-full border rounded-xl px-4 py-2 text-sm font-mono focus:outline-none ${
                    isDark
                      ? 'bg-black border-neutral-800 text-white placeholder-neutral-600 focus:border-neutral-600'
                      : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400 focus:border-slate-500'
                  }`}
                />
              </div>
              <div className="flex justify-end space-x-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowAddIntegrationModal(false)}
                  className="bg-neutral-800 text-neutral-300 hover:bg-neutral-700 px-4 py-2 rounded-xl text-sm transition-all"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  className={`font-medium px-4 py-2 rounded-xl text-sm transition-all ${
                    isDark ? 'bg-white text-black hover:bg-neutral-200' : 'bg-slate-900 text-white hover:bg-slate-800'
                  }`}
                >
                  Save & Connect
                </button>
              </div>
            </form>
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
          {integrationsList.map((item) => {
            const displayEndpoint = resolveEndpoint(item.endpoint);
            return (
              <div
                key={item.id}
                className={`border rounded-xl p-6 flex flex-col justify-between ${
                  isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <div className="flex items-center space-x-3">
                      <div
                        className={`p-2 rounded-lg border ${
                          isDark ? 'bg-neutral-900 border-neutral-800 text-emerald-400' : 'bg-slate-100 border-slate-200 text-emerald-600'
                        }`}
                      >
                        <Webhook className="w-5 h-5" />
                      </div>
                      <div>
                        <h3 className="font-semibold text-sm">{item.name}</h3>
                        <p className={`text-xs ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>{item.type}</p>
                      </div>
                    </div>
                    <span
                      className={`text-[10px] px-2 py-0.5 rounded-full border font-medium ${
                        item.active ? 'bg-emerald-950 text-emerald-400 border-emerald-800' : 'bg-neutral-900 text-neutral-400 border-neutral-800'
                      }`}
                    >
                      {item.active ? 'Active' : 'Inactive'}
                    </span>
                  </div>

                  <div className="space-y-1 mb-4">
                    <label className="text-[10px] uppercase font-semibold text-neutral-500">Interceptor Endpoint</label>
                    <div className="flex items-center space-x-2">
                      <input
                        type="text"
                        readOnly
                        value={displayEndpoint}
                        className={`w-full text-xs font-mono px-3 py-2 rounded-lg border ${
                          isDark ? 'bg-neutral-950 border-neutral-900 text-indigo-400' : 'bg-slate-50 border-slate-200 text-indigo-600'
                        }`}
                      />
                      <button
                        onClick={() => {
                          navigator.clipboard.writeText(displayEndpoint);
                          setCopiedIntegrationId(item.id);
                          setTimeout(() => setCopiedIntegrationId(null), 2000);
                        }}
                        className={`p-2 rounded-lg border transition-colors ${
                          isDark
                            ? 'bg-neutral-900 border-neutral-800 hover:bg-neutral-800 text-slate-300'
                            : 'bg-white border-slate-200 hover:bg-slate-100 text-slate-700'
                        }`}
                        title="Copy Endpoint"
                      >
                        {copiedIntegrationId === item.id ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>

                  {item.forward_url && (
                    <div className="space-y-1 mb-4">
                      <label className="text-[10px] uppercase font-semibold text-neutral-500">Forward Destination</label>
                      <p className={`text-xs font-mono truncate ${isDark ? 'text-emerald-400' : 'text-emerald-600'}`}>
                        {item.forward_url}
                      </p>
                    </div>
                  )}
                </div>

                <div className={`pt-4 border-t flex items-center justify-between ${isDark ? 'border-neutral-900' : 'border-slate-100'}`}>
                  <span className="text-xs text-neutral-400">Listener Status</span>
                  <button
                    onClick={() => toggleIntegration(item.id)}
                    className={`flex items-center space-x-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all ${
                      item.active
                        ? 'bg-red-500/10 text-red-400 border border-red-500/30 hover:bg-red-500/20'
                        : 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 hover:bg-emerald-500/20'
                    }`}
                  >
                    <Power className="w-3.5 h-3.5" />
                    <span>{item.active ? 'Disable Listener' : 'Enable Listener'}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}