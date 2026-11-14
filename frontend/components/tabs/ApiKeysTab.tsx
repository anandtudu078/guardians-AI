import React, { useState } from 'react';
import { Plus, Copy, Trash2, Check, CheckCircle2 } from 'lucide-react';

interface ApiKeysTabProps {
  isDark: boolean;
}

export default function ApiKeysTab({ isDark }: ApiKeysTabProps) {
  const [apiKeys, setApiKeys] = useState<any[]>([
    { id: '1', name: 'Default Production Agent Key', key_prefix: 'gkey_live_9f83...12a', created_at: '2026-01-01T00:00:00.000Z', last_used: 'Just now' }
  ]);
  const [newKeyNameInput, setNewKeyNameInput] = useState('');
  const [showCreateKeyModal, setShowCreateKeyModal] = useState(false);
  const [newlyGeneratedKey, setNewlyGeneratedKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);

  const handleCreateApiKey = (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyNameInput.trim()) return;

    const randomStr = Math.random().toString(36).substring(2, 15) + Math.random().toString(36).substring(2, 15);
    const fullKey = `gkey_live_${randomStr}`;
    const prefix = `${fullKey.substring(0, 12)}...${fullKey.substring(fullKey.length - 4)}`;

    const newKeyRecord = {
      id: Date.now().toString(),
      name: newKeyNameInput,
      key_prefix: prefix,
      created_at: new Date().toISOString(),
      last_used: 'Never'
    };

    setApiKeys([newKeyRecord, ...apiKeys]);
    setNewlyGeneratedKey(fullKey);
    setNewKeyNameInput('');
  };

  const handleDeleteApiKey = (id: string) => {
    setApiKeys(apiKeys.filter(k => k.id !== id));
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-5xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-xl font-bold mb-1">API Key Management</h2>
            <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Manage programmatic access tokens (<code className="text-indigo-400">x-api-key</code>) for your autonomous agents.</p>
          </div>
          <button
            onClick={() => setShowCreateKeyModal(true)}
            className="flex items-center space-x-2 bg-white text-black hover:bg-neutral-200 font-medium px-4 py-2 rounded-xl text-sm transition-all shadow-sm"
          >
            <Plus className="w-4 h-4" />
            <span>Generate API Key</span>
          </button>
        </div>

        {newlyGeneratedKey && (
          <div className="mb-6 p-5 bg-emerald-950/40 border border-emerald-800/80 rounded-xl">
            <div className="flex items-center space-x-2 text-emerald-400 font-semibold text-sm mb-1">
              <CheckCircle2 className="w-4 h-4" />
              <span>New API Key Generated Successfully</span>
            </div>
            <p className="text-xs text-neutral-300 mb-3">Copy this key now. For security reasons, it will never be displayed again!</p>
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
          <div className="mb-6 p-5 border rounded-xl bg-neutral-900 border-neutral-800">
            <h3 className="font-semibold text-sm mb-2">Create New Agent API Key</h3>
            <form onSubmit={handleCreateApiKey} className="flex items-center space-x-3">
              <input
                type="text"
                required
                value={newKeyNameInput}
                onChange={(e) => setNewKeyNameInput(e.target.value)}
                placeholder="e.g., Shopify Automation Agent"
                className="flex-1 bg-black border border-neutral-800 rounded-xl px-4 py-2 text-sm text-white placeholder-neutral-600 focus:outline-none focus:border-neutral-600"
              />
              <button
                type="submit"
                className="bg-white text-black hover:bg-neutral-200 font-medium px-4 py-2 rounded-xl text-sm transition-all"
              >
                Create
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
              <tr className={`border-b text-xs font-semibold uppercase ${
                isDark ? 'border-neutral-900 bg-neutral-950 text-neutral-400' : 'border-slate-200 bg-slate-50 text-slate-500'
              }`}>
                <th className="p-4">Key Name</th>
                <th className="p-4">Token Prefix</th>
                <th className="p-4">Created Date</th>
                <th className="p-4">Last Used</th>
                <th className="p-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className={`divide-y text-sm ${isDark ? 'divide-neutral-900 text-slate-300' : 'divide-slate-100 text-slate-700'}`}>
              {apiKeys.length === 0 ? (
                <tr>
                  <td colSpan={5} className="p-8 text-center opacity-60 text-xs">
                    No API keys generated yet. Click &quot;Generate API Key&quot; to create your first token.
                  </td>
                </tr>
              ) : (
                apiKeys.map((key) => (
                  <tr key={key.id} className={isDark ? 'hover:bg-neutral-900/50' : 'hover:bg-slate-50'}>
                    <td className="p-4 font-medium">{key.name}</td>
                    <td className="p-4 font-mono text-xs text-indigo-400">{key.key_prefix}</td>
                    <td className="p-4 opacity-70 text-xs">{new Date(key.created_at).toLocaleDateString()}</td>
                    <td className="p-4 opacity-70 text-xs">{key.last_used}</td>
                    <td className="p-4 text-right">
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