import React, { useState } from 'react';

interface SettingsTabProps {
  isDark: boolean;
}

export default function SettingsTab({ isDark }: SettingsTabProps) {
  const [orgName, setOrgName] = useState('Guardians AI Production');
  const [clusterRegion, setClusterRegion] = useState('us-east-1 (Primary)');
  const [webhookUrl, setWebhookUrl] = useState('https://hooks.slack.com/services/T00/B00/XX');
  const [retentionDays, setRetentionDays] = useState('90');
  const [settingsSaved, setSettingsSaved] = useState(false);

  const handleSave = () => {
    setSettingsSaved(true);
    setTimeout(() => setSettingsSaved(false), 3000);
  };

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <h2 className="text-xl font-bold mb-1">Cluster & Organization Settings</h2>
          <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Manage organization profile, webhook alerts, and data retention policies.</p>
        </div>

        <div className={`border rounded-xl p-6 space-y-6 ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white shadow-sm'}`}>
          <div className="space-y-2 pb-6 border-b border-neutral-800/60">
            <label className="block text-sm font-semibold">Organization / Project Name</label>
            <input
              type="text"
              value={orgName}
              onChange={(e) => setOrgName(e.target.value)}
              className={`w-full bg-neutral-900 border border-neutral-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-neutral-600`}
            />
          </div>

          <div className="space-y-2 pb-6 border-b border-neutral-800/60">
            <label className="block text-sm font-semibold">Primary Cluster Region</label>
            <select
              value={clusterRegion}
              onChange={(e) => setClusterRegion(e.target.value)}
              className={`w-full bg-neutral-900 border border-neutral-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-neutral-600`}
            >
              <option value="us-east-1 (Primary)">us-east-1 (Primary - Virginia)</option>
              <option value="eu-central-1 (Frankfurt)">eu-central-1 (Frankfurt)</option>
              <option value="ap-south-1 (Mumbai)">ap-south-1 (Mumbai)</option>
            </select>
          </div>

          <div className="space-y-2 pb-6 border-b border-neutral-800/60">
            <label className="block text-sm font-semibold">Incident Webhook Alert URL (Slack / Discord)</label>
            <input
              type="text"
              value={webhookUrl}
              onChange={(e) => setWebhookUrl(e.target.value)}
              className={`w-full bg-neutral-900 border border-neutral-800 rounded-xl px-4 py-2.5 text-sm font-mono text-emerald-400 focus:outline-none focus:border-neutral-600`}
            />
          </div>

          <div className="space-y-2 pb-2">
            <label className="block text-sm font-semibold">Audit Log Retention Period</label>
            <select
              value={retentionDays}
              onChange={(e) => setRetentionDays(e.target.value)}
              className={`w-full bg-neutral-900 border border-neutral-800 rounded-xl px-4 py-2.5 text-sm text-white focus:outline-none focus:border-neutral-600`}
            >
              <option value="30">30 Days</option>
              <option value="90">90 Days</option>
              <option value="365">1 Year (Compliance Standard)</option>
            </select>
          </div>
        </div>

        <div className="mt-6 flex items-center justify-between">
          {settingsSaved && (
            <span className="text-xs text-emerald-400 font-medium animate-pulse">✓ Organization settings updated successfully.</span>
          )}
          {!settingsSaved && <span />}
          <button
            onClick={handleSave}
            className="ml-auto bg-white text-black hover:bg-neutral-200 font-medium px-6 py-2.5 rounded-xl text-sm transition-all shadow-sm"
          >
            Save Changes
          </button>
        </div>
      </div>
    </div>
  );
}