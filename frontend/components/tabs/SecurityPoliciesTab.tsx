import React, { useState } from 'react';

interface SecurityPoliciesTabProps {
  isDark: boolean;
}

export default function SecurityPoliciesTab({ isDark }: SecurityPoliciesTabProps) {
  const [promptInjectionGuard, setPromptInjectionGuard] = useState(true);
  const [destructiveBlocker, setDestructiveBlocker] = useState(true);
  const [financialThreshold, setFinancialThreshold] = useState(5000);
  const [piiSanitization, setPiiSanitization] = useState(true);
  const [savingPolicy, setSavingPolicy] = useState(false);
  const [policySavedMsg, setPolicySavedMsg] = useState(false);

  const handleSave = () => {
    setSavingPolicy(true);
    setTimeout(() => {
      setSavingPolicy(false);
      setPolicySavedMsg(true);
      setTimeout(() => setPolicySavedMsg(false), 3000);
    }, 600);
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <h2 className="text-xl font-bold mb-1">Global Security Policies</h2>
          <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Configure real-time safety heuristics enforced by the Guardians AI interceptor.</p>
        </div>

        <div className={`border rounded-xl p-6 space-y-6 ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'}`}>
          <div className="flex items-center justify-between pb-6 border-b border-neutral-800/60">
            <div>
              <h3 className="font-semibold text-sm">Prompt Injection & Jailbreak Detection</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Automatically block payloads attempting to override system prompts.</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={promptInjectionGuard}
                onChange={(e) => setPromptInjectionGuard(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-neutral-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-500"></div>
            </label>
          </div>

          <div className="flex items-center justify-between pb-6 border-b border-neutral-800/60">
            <div>
              <h3 className="font-semibold text-sm">Destructive Action Interceptor</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Block unauthorized bulk deletions or database drops.</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={destructiveBlocker}
                onChange={(e) => setDestructiveBlocker(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-neutral-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-500"></div>
            </label>
          </div>

          <div className="flex items-center justify-between pb-6 border-b border-neutral-800/60">
            <div>
              <h3 className="font-semibold text-sm">Financial Transaction Threshold ($)</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Transactions exceeding this amount trigger a high-risk flag.</p>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-neutral-500">$</span>
              <input
                type="number"
                value={financialThreshold}
                onChange={(e) => setFinancialThreshold(Number(e.target.value))}
                className={`w-32 bg-neutral-900 border border-neutral-800 rounded-lg px-3 py-1.5 text-sm text-white focus:outline-none focus:border-neutral-600`}
              />
            </div>
          </div>

          <div className="flex items-center justify-between pb-2">
            <div>
              <h3 className="font-semibold text-sm">PII Data Masking & Sanitization</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Scrub credit cards, emails, and phone numbers from logs.</p>
            </div>
            <label className="relative inline-flex items-center cursor-pointer">
              <input
                type="checkbox"
                checked={piiSanitization}
                onChange={(e) => setPiiSanitization(e.target.checked)}
                className="sr-only peer"
              />
              <div className="w-11 h-6 bg-neutral-800 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-emerald-500"></div>
            </label>
          </div>
        </div>

        <div className="mt-6 flex items-center justify-between">
          {policySavedMsg && (
            <span className="text-xs text-emerald-400 font-medium animate-pulse">✓ Security cluster policies synchronized successfully.</span>
          )}
          {!policySavedMsg && <span />}
          <button
            onClick={handleSave}
            disabled={savingPolicy}
            className="ml-auto bg-white text-black hover:bg-neutral-200 font-medium px-6 py-2.5 rounded-xl text-sm transition-all shadow-sm"
          >
            {savingPolicy ? 'Syncing...' : 'Save & Sync Cluster'}
          </button>
        </div>
      </div>
    </div>
  );
}