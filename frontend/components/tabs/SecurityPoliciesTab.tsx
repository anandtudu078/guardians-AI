'use client';

import React, { useState, useEffect } from 'react';
import { adminHeaders } from '@/utils/apiHeaders';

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
  const [errorMsg, setErrorMsg] = useState('');

  // Load active policies from FastAPI on mount
  useEffect(() => {
    fetch('http://127.0.0.1:8000/v1/policies/')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (typeof data.prompt_injection_guard === 'boolean') {
          setPromptInjectionGuard(data.prompt_injection_guard);
        }
        if (typeof data.destructive_blocker === 'boolean') {
          setDestructiveBlocker(data.destructive_blocker);
        }
        if (typeof data.financial_threshold === 'number') {
          setFinancialThreshold(data.financial_threshold);
        }
        if (typeof data.pii_sanitization === 'boolean') {
          setPiiSanitization(data.pii_sanitization);
        }
      })
      .catch((err) => {
        console.error('Failed to load policies:', err);
      });
  }, []);

  const handleSave = async () => {
    setSavingPolicy(true);
    setErrorMsg('');
    try {
      const res = await fetch('http://127.0.0.1:8000/v1/policies/', {
        method: 'POST',
        headers: adminHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({
          prompt_injection_guard: promptInjectionGuard,
          destructive_blocker: destructiveBlocker,
          financial_threshold: Number(financialThreshold),
          pii_sanitization: piiSanitization,
        }),
      });

      if (!res.ok) {
        throw new Error(`Failed to sync policies (HTTP ${res.status})`);
      }

      setPolicySavedMsg(true);
      setTimeout(() => setPolicySavedMsg(false), 3000);
    } catch (err: any) {
      setErrorMsg(err.message || 'Unable to reach Guardians Gateway');
    } finally {
      setSavingPolicy(false);
    }
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <h2 className="text-xl font-bold mb-1">Global Security Policies</h2>
          <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
            Configure real-time Invisible Armor heuristics enforced by the Guardians AI interceptor.
          </p>
        </div>

        {errorMsg && (
          <div className="mb-4 bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {errorMsg}
          </div>
        )}

        <div className={`border rounded-xl p-6 space-y-6 ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'}`}>
          <div className={`flex items-center justify-between pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <div>
              <h3 className="font-semibold text-sm">Prompt Injection & Jailbreak Neutralizer</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Strip malicious directives mid-flight without freezing agent execution.
              </p>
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

          <div className={`flex items-center justify-between pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <div>
              <h3 className="font-semibold text-sm">Destructive Action Dry-Run Shield</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Convert bulk deletions or database drops into safe soft-delete dry runs.
              </p>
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

          <div className={`flex items-center justify-between pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <div>
              <h3 className="font-semibold text-sm">Financial Transaction Cap ($)</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Automatically cap refunds or transfers exceeding this threshold so workflows never stall.
              </p>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-xs text-neutral-500">$</span>
              <input
                type="number"
                value={financialThreshold}
                onChange={(e) => setFinancialThreshold(Number(e.target.value))}
                className={`w-32 border rounded-lg px-3 py-1.5 text-sm focus:outline-none ${
                  isDark
                    ? 'bg-neutral-900 border-neutral-800 text-white focus:border-neutral-600'
                    : 'bg-slate-50 border-slate-300 text-slate-900 focus:border-slate-500'
                }`}
              />
            </div>
          </div>

          <div className="flex items-center justify-between pb-2">
            <div>
              <h3 className="font-semibold text-sm">PII Data Masking & Sanitization</h3>
              <p className={`text-xs mt-0.5 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Scrub credit cards, emails, and phone numbers inline before execution.
              </p>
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
          {policySavedMsg ? (
            <span className="text-xs text-emerald-400 font-medium animate-pulse">
              ✓ Security cluster policies synchronized successfully.
            </span>
          ) : (
            <span />
          )}
          <button
            onClick={handleSave}
            disabled={savingPolicy}
            className={`ml-auto font-medium px-6 py-2.5 rounded-xl text-sm transition-all shadow-sm ${
              isDark
                ? 'bg-white text-black hover:bg-neutral-200'
                : 'bg-slate-900 text-white hover:bg-slate-800'
            }`}
          >
            {savingPolicy ? 'Syncing...' : 'Save & Sync Cluster'}
          </button>
        </div>
      </div>
    </div>
  );
}