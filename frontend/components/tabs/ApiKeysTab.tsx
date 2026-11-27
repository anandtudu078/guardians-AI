'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { Plus, Copy, Trash2, Check, CheckCircle2, Power } from 'lucide-react';
import { guardiansFetch, guardiansSend } from '@/utils/guardiansApi';

interface ApiKeysTabProps {
  isDark: boolean;
}

interface ApiKeyRecord {
  id: string;
  name: string;
  key_prefix: string;
  created_at: string;
  last_used?: string;
  secret_key?: string;
  scopes?: string[];
  expires_at?: string | null;
  enabled?: boolean;
  status?: string;
}

export default function ApiKeysTab({ isDark }: ApiKeysTabProps) {
  const [apiKeys, setApiKeys] = useState<ApiKeyRecord[]>([]);
  const [newKeyNameInput, setNewKeyNameInput] = useState('');
  const [newKeyExpiryDays, setNewKeyExpiryDays] = useState('');
  const [showCreateKeyModal, setShowCreateKeyModal] = useState(false);
  const [newlyGeneratedKey, setNewlyGeneratedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const fetchApiKeys = useCallback(async () => {
    try {
      const res = await guardiansFetch('/v1/keys');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setApiKeys(Array.isArray(data) ? data : []);
    } catch (err: unknown) {
      console.error('Failed to load API keys:', err);
    }
  }, []);

  useEffect(() => {
    fetchApiKeys();
  }, [fetchApiKeys]);

  const handleCreateApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyNameInput.trim()) return;

    setLoading(true);
    setErrorMsg('');
    try {
      const res = await guardiansSend('/v1/keys', 'POST', {
        name: newKeyNameInput.trim(),
        scopes: ['intercept'],
        ...(newKeyExpiryDays.trim()
          ? { expires_in_days: Number(newKeyExpiryDays) }
          : {}),
      });

      if (!res.ok) throw new Error(`Failed to generate key (HTTP ${res.status})`);
      const created = await res.json();

      setApiKeys((prev) => [created, ...prev]);
      setNewlyGeneratedKey(created.secret_key);
      setNewKeyNameInput('');
      setShowCreateKeyModal(false);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to reach Guardians Gateway');
    } finally {
      setLoading(false);
    }
  };

  const handleToggleApiKey = async (key: ApiKeyRecord) => {
    try {
      const res = await guardiansSend(`/v1/keys/${key.id}`, 'PATCH', {
        enabled: !(key.enabled ?? true),
      });
      if (!res.ok) throw new Error(`Failed to update key (HTTP ${res.status})`);
      const updated = await res.json();
      setApiKeys((prev) => prev.map((item) => (item.id === key.id ? updated : item)));
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to update key');
    }
  };

  const handleDeleteApiKey = async (id: string) => {
    try {
      const res = await guardiansSend(`/v1/keys/${id}`, 'DELETE');
      if (!res.ok) throw new Error(`Failed to revoke key (HTTP ${res.status})`);
      setApiKeys((prev) =>
        prev.map((k) => (k.id === id ? { ...k, status: 'revoked', enabled: false } : k)),
      );
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Failed to revoke key');
    }
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-5xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-xl font-bold mb-1">API Key Management</h2>
            <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
              Manage programmatic access tokens (<code className="text-indigo-400">x-api-key</code>) for your autonomous agents.
            </p>
          </div>
          <button
            onClick={() => setShowCreateKeyModal(true)}
            className={`flex items-center space-x-2 font-medium px-4 py-2 rounded-xl text-sm transition-all shadow-sm ${
              isDark ? 'bg-white text-black hover:bg-neutral-200' : 'bg-slate-900 text-white hover:bg-slate-800'
            }`}
          >
            <Plus className="w-4 h-4" />
            <span>Generate API Key</span>
          </button>
        </div>

        {errorMsg && (
          <div className="mb-4 bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {errorMsg}
          </div>
        )}

        {newlyGeneratedKey && (
          <div className="mb-6 p-5 bg-emerald-950/40 border border-emerald-800/80 rounded-xl">
            <div className="flex items-center space-x-2 text-emerald-400 font-semibold text-sm mb-1">
              <CheckCircle2 className="w-4 h-4" />
              <span>New API Key Generated Successfully</span>
            </div>
            <p className="text-xs text-neutral-300 mb-3">
              Copy this key now. For security reasons, it will never be displayed again!
            </p>
            <div className="flex items-center space-x-2">
              <input
                type="text"
                readOnly
                value={newlyGeneratedKey}
                className="flex-1 bg-black border border-emerald-800/50 rounded-lg px-3 py-2 text-xs font-mono text-emerald-300 select-all"
              />
              <button
                onClick={() => {
                  navigator.clipboard.writeText(newlyGeneratedKey);
                  setCopiedKey(true);
                  setTimeout(() => setCopiedKey(false), 2500);
                }}
                className="bg-emerald-600 hover:bg-emerald-500 text-white px-4 py-2 rounded-lg text-xs font-medium flex items-center space-x-1.5 transition-colors"
              >
                {copiedKey ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedKey ? 'Copied!' : 'Copy Key'}</span>
              </button>
            </div>
            <div className="mt-3 text-right">
              <button
                onClick={() => setNewlyGeneratedKey(null)}
                className="text-xs text-neutral-400 hover:text-white underline"
              >
                Dismiss
              </button>
            </div>
          </div>
        )}

        {showCreateKeyModal && (
          <div className={`mb-6 p-5 border rounded-xl ${isDark ? 'bg-neutral-900 border-neutral-800' : 'bg-slate-50 border-slate-200'}`}>
            <h3 className="font-semibold text-sm mb-2">Create New Agent API Key</h3>
            <form onSubmit={handleCreateApiKey} className="flex items-center space-x-3">
              <input
                type="text"
                required
                value={newKeyNameInput}
                onChange={(e) => setNewKeyNameInput(e.target.value)}
                placeholder="e.g., Shopify Automation Agent"
                className={`flex-1 border rounded-xl px-4 py-2 text-sm focus:outline-none ${
                  isDark
                    ? 'bg-black border-neutral-800 text-white placeholder-neutral-600 focus:border-neutral-600'
                    : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400 focus:border-slate-500'
                }`}
              />
              <input
                type="number"
                min={1}
                value={newKeyExpiryDays}
                onChange={(e) => setNewKeyExpiryDays(e.target.value)}
                placeholder="Expires in days (optional)"
                aria-label="Expiry in days"
                className={`w-48 border rounded-xl px-4 py-2 text-sm focus:outline-none ${
                  isDark
                    ? 'bg-black border-neutral-800 text-white placeholder-neutral-600 focus:border-neutral-600'
                    : 'bg-white border-slate-300 text-slate-900 placeholder-slate-400 focus:border-slate-500'
                }`}
              />
              <button
                type="submit"
                disabled={loading}
                className={`font-medium px-4 py-2 rounded-xl text-sm transition-all ${
                  isDark ? 'bg-white text-black hover:bg-neutral-200' : 'bg-slate-900 text-white hover:bg-slate-800'
                }`}
              >
                {loading ? 'Creating...' : 'Create'}
              </button>
              <button
                type="button"
                onClick={() => setShowCreateKeyModal(false)}
                className="bg-neutral-800 text-neutral-300 hover:bg-neutral-700 px-4 py-2 rounded-xl text-sm transition-all"
              >
                Cancel
              </button>
            </form>
          </div>
        )}

        <div className={`border rounded-xl overflow-hidden shadow-sm ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white'}`}>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr
                className={`border-b text-xs font-semibold uppercase ${
                  isDark ? 'border-neutral-900 bg-neutral-950 text-neutral-400' : 'border-slate-200 bg-slate-50 text-slate-500'
                }`}
              >
                <th className="p-4">Key Name</th>
                <th className="p-4">Token Prefix</th>
                <th className="p-4">Scopes</th>
                <th className="p-4">Status</th>
                <th className="p-4">Expires</th>
                <th className="p-4">Last Used</th>
                <th className="p-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className={`divide-y text-sm ${isDark ? 'divide-neutral-900 text-slate-300' : 'divide-slate-100 text-slate-700'}`}>
              {apiKeys.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center opacity-60 text-xs">
                    No API keys generated yet. Click &quot;Generate API Key&quot; to create your first token.
                  </td>
                </tr>
              ) : (
                apiKeys.map((key) => (
                  <tr key={key.id} className={isDark ? 'hover:bg-neutral-900/50' : 'hover:bg-slate-50'}>
                    <td className="p-4 font-medium">{key.name}</td>
                    <td className="p-4 font-mono text-xs text-indigo-400">{key.key_prefix}</td>
                    <td className="p-4 opacity-70 text-xs">{(key.scopes || ['intercept']).join(', ')}</td>
                    <td className="p-4">
                      <span
                        className={`text-xs px-2 py-0.5 rounded border uppercase ${
                          key.status === 'active' || key.status === undefined
                            ? 'bg-emerald-500/10 text-emerald-500 border-emerald-500/30'
                            : key.status === 'disabled'
                            ? 'bg-amber-500/10 text-amber-500 border-amber-500/30'
                            : 'bg-red-500/10 text-red-500 border-red-500/30'
                        }`}
                      >
                        {key.status || 'active'}
                      </span>
                    </td>
                    <td className="p-4 opacity-70 text-xs">
                      {key.expires_at ? new Date(key.expires_at).toLocaleDateString() : 'Never'}
                    </td>
                    <td className="p-4 opacity-70 text-xs">{key.last_used}</td>
                    <td className="p-4 text-right">
                      <button
                        onClick={() => handleToggleApiKey(key)}
                        disabled={key.status === 'revoked'}
                        className="p-1.5 rounded-lg text-amber-400 hover:bg-amber-950/50 disabled:opacity-30 transition-colors"
                        title={key.enabled === false ? 'Enable Key' : 'Disable Key'}
                      >
                        <Power className="w-4 h-4" />
                      </button>
                      <button
                        onClick={() => handleDeleteApiKey(key.id)}
                        className="p-1.5 rounded-lg text-red-400 hover:bg-red-950/50 transition-colors"
                        title="Revoke Key"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}