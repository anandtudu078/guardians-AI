"use client";

import React, { useState, useEffect, useCallback } from "react";

interface AuditLogsTabProps {
  isDark?: boolean;
}

export default function AuditLogsTab({ isDark = true }: AuditLogsTabProps) {
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>("");

  const fetchAuditLogs = useCallback(async () => {
    try {
      setLoading(true);
      const res = await fetch("http://127.0.0.1:8000/v1/intercept/audit-logs");
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${res.statusText}`);
      }
      const data = await res.json();

      // Unwrap whether FastAPI returns [...] or { logs: [...] } / { data: [...] }
      const logsArray = Array.isArray(data)
        ? data
        : Array.isArray(data?.logs)
        ? data.logs
        : Array.isArray(data?.data)
        ? data.data
        : [];

      setAuditLogs(logsArray);
      setError("");
    } catch (err: any) {
      console.error("Failed to fetch audit logs:", err);
      setError(err.message || "Failed to connect to Guardians Gateway");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAuditLogs();
    const interval = setInterval(fetchAuditLogs, 5000);
    return () => clearInterval(interval);
  }, [fetchAuditLogs]);

  // Real-time telemetry metrics
  const totalInterceptions = auditLogs.length;
  const neutralizedCount = auditLogs.filter(
    (l) => l.status === "blocked" || l.status === "sanitized" || l.status === "paused_for_approval"
  ).length;
  const avgLatency =
    auditLogs.length > 0
      ? (auditLogs.reduce((acc, l) => acc + (Number(l.latency_ms) || 0), 0) / auditLogs.length).toFixed(1)
      : "0.0";

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold mb-1">Live Execution Audit Stream</h2>
            <p className={`text-sm ${isDark ? "text-neutral-400" : "text-slate-500"}`}>
              Real-time immutable action logs and runtime protection telemetry from Supabase PostgreSQL.
            </p>
          </div>
          <button
            onClick={fetchAuditLogs}
            className={`px-3 py-1.5 rounded-lg border text-xs font-medium transition-all ${
              isDark
                ? "bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800"
                : "bg-white border-slate-200 text-slate-700 hover:bg-slate-100"
            }`}
          >
            {loading ? "Syncing..." : "Refresh Logs"}
          </button>
        </div>

        {/* Error Banner */}
        {error && (
          <div className="bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {error} — Ensure FastAPI is running on port 8000.
          </div>
        )}

        {/* Telemetry Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Total Interceptions</span>
            <span className="text-2xl font-bold mt-1 block">{totalInterceptions}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Threats Neutralized / Flagged</span>
            <span className="text-2xl font-bold text-emerald-400 mt-1 block">{neutralizedCount}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Avg Interception Latency</span>
            <span className="text-2xl font-bold text-indigo-400 mt-1 block">{avgLatency} ms</span>
          </div>
        </div>

        {/* Audit Logs Table */}
        <div className={`border rounded-xl overflow-hidden shadow-sm ${isDark ? "border-neutral-900 bg-black" : "border-slate-200 bg-white"}`}>
          <table className="w-full text-left border-collapse">
            <thead>
              <tr
                className={`border-b text-xs font-semibold uppercase ${
                  isDark ? "border-neutral-900 bg-neutral-950 text-neutral-400" : "border-slate-200 bg-slate-50 text-slate-500"
                }`}
              >
                <th className="p-4">Timestamp</th>
                <th className="p-4">Workflow ID</th>
                <th className="p-4">Proposed Action</th>
                <th className="p-4">Risk Level</th>
                <th className="p-4">Status</th>
                <th className="p-4">Latency</th>
              </tr>
            </thead>
            <tbody className={`divide-y text-sm ${isDark ? "divide-neutral-900 text-slate-300" : "divide-slate-100 text-slate-700"}`}>
              {auditLogs.length === 0 ? (
                <tr>
                  <td colSpan={6} className="p-8 text-center opacity-60 text-xs">
                    {loading
                      ? "Loading live telemetry from Guardians Gateway..."
                      : "No logs found yet. Send a test POST request to /v1/intercept/ to see live events stream here!"}
                  </td>
                </tr>
              ) : (
                auditLogs.map((log, idx) => {
                  const risk = (log.risk_level || "standard").toLowerCase();
                  return (
                    <tr key={log.id || idx} className={isDark ? "hover:bg-neutral-900/50" : "hover:bg-slate-50"}>
                      <td className="p-4 opacity-70 text-xs">
                        {log.created_at ? new Date(log.created_at).toLocaleTimeString() : "Live"}
                      </td>
                      <td className="p-4 font-mono text-xs text-indigo-400">{log.workflow_id}</td>
                      <td className="p-4 font-mono text-xs">{log.proposed_action || log.action_type}</td>
                      <td className="p-4">
                        <span
                          className={`text-xs px-2 py-0.5 rounded border uppercase ${
                            risk === "critical"
                              ? "bg-red-500/10 text-red-500 border-red-500/30"
                              : risk === "high"
                              ? "bg-amber-500/10 text-amber-500 border-amber-500/30"
                              : "bg-emerald-500/10 text-emerald-500 border-emerald-500/30"
                          }`}
                        >
                          {log.risk_level}
                        </span>
                      </td>
                      <td className="p-4">
                        <span
                          className={`font-medium ${
                            log.status === "blocked"
                              ? "text-red-400"
                              : log.status === "paused_for_approval"
                              ? "text-amber-400"
                              : "text-emerald-400"
                          }`}
                        >
                          {log.status}
                        </span>
                      </td>
                      <td className="p-4 opacity-70 text-xs font-mono">{log.latency_ms} ms</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}