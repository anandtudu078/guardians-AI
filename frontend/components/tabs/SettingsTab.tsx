'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { guardiansFetch, guardiansSend } from '@/utils/guardiansApi';

interface SettingsTabProps {
  isDark: boolean;
}

interface ActivityEntry {
  id: number;
  action: string;
  target?: string;
  actor?: string;
  detail?: Record<string, unknown>;
  created_at?: string;
}

export default function SettingsTab({ isDark }: SettingsTabProps) {
  const [orgName, setOrgName] = useState('Guardians AI Production');
  const [clusterRegion, setClusterRegion] = useState('ap-south-1 (Mumbai)');
  const [webhookUrl, setWebhookUrl] = useState('');
  const [retentionDays, setRetentionDays] = useState('90');
  const [saving, setSaving] = useState(false);
  const [settingsSaved, setSettingsSaved] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [activity, setActivity] = useState<ActivityEntry[]>([]);

  const fetchActivity = useCallback(() => {
    guardiansFetch('/v1/audit/control-plane?limit=10')
      .then((res) => (res.ok ? res.json() : []))
      .then((data) => setActivity(Array.isArray(data) ? data : []))
      .catch((err) => console.error('Failed to load operator activity:', err));
  }, []);

  useEffect(() => {
    guardiansFetch('/v1/settings')
      .then((res) => {
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return res.json();
      })
      .then((data) => {
        if (data.org_name) setOrgName(data.org_name);
        if (data.cluster_region) setClusterRegion(data.cluster_region);
        if (data.webhook_url !== undefined) setWebhookUrl(data.webhook_url);
        if (data.retention_days) setRetentionDays(String(data.retention_days));
      })
      .catch((err) => {
        console.error('Failed to load settings:', err);
      });
    fetchActivity();
  }, [fetchActivity]);

  const handleSave = async () => {
    setSaving(true);
    setErrorMsg('');
    try {
      const res = await guardiansSend('/v1/settings', 'POST', {
        org_name: orgName,
        cluster_region: clusterRegion,
        webhook_url: webhookUrl,
        retention_days: retentionDays,
      });

      if (!res.ok) throw new Error(`Failed to save settings (HTTP ${res.status})`);

      setSettingsSaved(true);
      fetchActivity();
      setTimeout(() => setSettingsSaved(false), 3000);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : 'Unable to reach Guardians Gateway');
    } finally {
      setSaving(false);
    }
  };

  const inputClass = `w-full border rounded-xl px-4 py-2.5 text-sm focus:outline-none ${
    isDark
      ? 'bg-neutral-900 border-neutral-800 text-white focus:border-neutral-600'
      : 'bg-slate-50 border-slate-300 text-slate-900 focus:border-slate-500'
  }`;

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <h2 className="text-xl font-bold mb-1">Cluster & Organization Settings</h2>
          <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
            Manage organization profile, webhook alerts, and data retention policies.
          </p>
        </div>

        {errorMsg && (
          <div className="mb-4 bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {errorMsg}
          </div>
        )}

        <div className={`border rounded-xl p-6 space-y-6 ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'}`}>
          <div className={`space-y-2 pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <label className="block text-sm font-semibold">Organization / Project Name</label>
            <input
              type="text"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              className={inputClass}
            />
          </div>

          <div className={`space-y-2 pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <label className="block text-sm font-semibold">Primary Cluster Region</label>
            <select
              value={clusterRegion}
              onChange={(e) => setClusterRegion(e.target.value)}
              className={inputClass}
            >
              <option value="us-east-1 (Primary)">us-east-1 (Primary - Virginia)</option>
              <option value="eu-central-1 (Frankfurt)">eu-central-1 (Frankfurt)</option>
              <option value="ap-south-1 (Mumbai)">ap-south-1 (Mumbai)</option>
            </select>
          </div>

          <div className={`space-y-2 pb-6 border-b ${isDark ? 'border-neutral-800/60' : 'border-slate-200'}`}>
            <label className="block text-sm font-semibold">Incident Webhook Alert URL (Slack / Discord)</label>
            <input
              type="text"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              placeholder="https://hooks.slack.com/services/..."
              className={`w-full border rounded-xl px-4 py-2.5 text-sm font-mono focus:outline-none ${
                isDark
                  ? 'bg-neutral-900 border-neutral-800 text-emerald-400 focus:border-neutral-600'
                  : 'bg-slate-50 border-slate-300 text-emerald-700 focus:border-slate-500'
              }`}
            />
          </div>

          <div className="space-y-2 pb-2">
            <label className="block text-sm font-semibold">Audit Log Retention Period</label>
            <select
              value={retentionDays}
              onChange={(e) => setRetentionDays(e.target.value)}
              className={inputClass}
            >
              <option value="30">30 Days</option>
              <option value="90">90 Days</option>
              <option value="365">1 Year (Compliance Standard)</option>
            </select>
          </div>
        </div>

        <div className={`mt-6 border rounded-xl p-6 ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'}`}>
          <div className="flex items-center justify-between mb-3">
            <div>
              <h3 className="text-sm font-semibold">Recent operator activity</h3>
              <p className={`text-xs ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Policy, key, connector, and settings changes recorded by the gateway.
              </p>
            </div>
            <button
              onClick={fetchActivity}
              className={`px-3 py-1.5 rounded-lg border text-xs font-medium ${
                isDark
                  ? 'bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800'
                  : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-100'
              }`}
            >
              Refresh
            </button>
          </div>
          {activity.length === 0 ? (
            <p className={`text-xs ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>
              No operator actions recorded yet.
            </p>
          ) : (
            <ul className={`divide-y text-xs ${isDark ? 'divide-neutral-900' : 'divide-slate-100'}`}>
              {activity.map((entry) => (
                <li key={entry.id} className="py-2 flex items-center justify-between gap-4">
                  <div>
                    <span className="font-mono text-indigo-400">{entry.action}</span>
                    {entry.target && (
                      <span className={`ml-2 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                        {entry.target}
                      </span>
                    )}
                  </div>
                  <span className={`whitespace-nowrap ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>
                    {entry.created_at ? new Date(entry.created_at).toLocaleString() : ''}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        <div className="mt-6 flex items-center justify-between">
          {settingsSaved ? (
            <span className="text-xs text-emerald-400 font-medium animate-pulse">
              ✓ Organization settings updated successfully.
            </span>
          ) : (
            <span />
          )}
          <button
            onClick={handleSave}
            disabled={saving}
            className={`ml-auto font-medium px-6 py-2.5 rounded-xl text-sm transition-all shadow-sm ${
              isDark ? 'bg-white text-black hover:bg-neutral-200' : 'bg-slate-900 text-white hover:bg-slate-800'
            }`}
          >
            {saving ? 'Saving...' : 'Save Changes'}
          </button>
        </div>
      </div>
    </div>
  );
}