import React from 'react';

interface AuditLogsTabProps {
  auditLogs: any[];
  onRefresh: () => void;
  isDark: boolean;
}

export default function AuditLogsTab({ auditLogs, onRefresh, isDark }: AuditLogsTabProps) {
  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-6xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h2 className="text-xl font-bold mb-1">Live Execution Audit Stream</h2>
            <p className={`text-sm ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Real-time immutable action logs recorded from Supabase PostgreSQL.</p>
          </div>
          <button
            onClick={onRefresh}
            className={`px-3 py-1.5 rounded-lg border text-xs font-medium transition-all ${
              isDark ? 'bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800' : 'bg-white border-slate-200 text-slate-700 hover:bg-slate-100'
            }`}
          >
            Refresh Logs
          </button>
        </div>

        <div className={`border rounded-xl overflow-hidden shadow-sm ${isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white'}`}>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className={`border-b text-xs font-semibold uppercase ${
                isDark ? 'border-neutral-900 bg-neutral-950 text-neutral-400' : 'border-slate-200 bg-slate-50 text-slate-500'
              }`}>
                <th className="p-4">Timestamp</th>
                <th className="p-4">Workflow ID</th>
                <th className="p-4">Proposed Action</th>
                <th className="p-4">Risk Level</th>
                <th className="p-4">Status</th>
                <th className="p-4">Latency</th>
              </tr>
            </thead>
            <tbody className={`divide-y text-sm ${isDark ? 'divide-neutral-900 text-slate-300' : 'divide-slate-100 text-slate-700'}`}>
              {auditLogs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="p-8 text-center opacity-60 text-xs">
                    No logs found yet. Send a test POST request to <code className="text-indigo-400">/v1/intercept/</code> to see live events stream here!
                  </td>
                </tr>
              ) : (
                auditLogs.map((log) => (
                  <tr key={log.id || log.created_at} className={isDark ? 'hover:bg-neutral-900/50' : 'hover:bg-slate-50'}>
                    <td className="p-4 opacity-70 text-xs">{new Date(log.created_at).toLocaleTimeString()}</td>
                    <td className="p-4 font-mono text-xs text-indigo-400">{log.workflow_id}</td>
                    <td className="p-4 font-mono text-xs">{log.action_type}</td>
                    <td className="p-4">
                      <span className={`text-xs px-2 py-0.5 rounded border ${
                        log.risk_level === 'Critical' ? 'bg-red-500/10 text-red-500 border-red-500/30' :
                        log.risk_level === 'High' ? 'bg-amber-500/10 text-amber-500 border-amber-500/30' :
                        'bg-emerald-500/10 text-emerald-500 border-emerald-500/30'
                      }`}>
                        {log.risk_level}
                      </span>
                    </td>
                    <td className="p-4">
                      <span className={`font-medium ${log.status === 'blocked' ? 'text-red-400' : 'text-emerald-400'}`}>
                        {log.status}
                      </span>
                    </td>
                    <td className="p-4 opacity-70 text-xs">{log.latency_ms}</td>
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