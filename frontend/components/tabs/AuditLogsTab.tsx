"use client";

import React, { useState, useEffect, useCallback } from "react";
import { guardiansFetch } from "@/utils/guardiansApi";

interface AuditLogsTabProps {
  isDark?: boolean;
}

interface AuditLogRecord {
  id?: string | number;
  status?: string;
  latency_ms?: number | string;
  created_at?: string;
  workflow_id?: string;
  proposed_action?: string;
  action_type?: string;
  reason?: string;
  risk_level?: string;
}

export default function AuditLogsTab({ isDark = true }: AuditLogsTabProps) {
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>("");

  const fetchAuditLogs = useCallback(async () => {
    try {
      setLoading(true);
      const res = await guardiansFetch("/v1/intercept/audit-logs");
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
    } catch (err: unknown) {
      console.error("Failed to fetch audit logs:", err);
      setError(err instanceof Error ? err.message : "Failed to connect to Guardians Gateway");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchAuditLogs();
    const interval = setInterval(fetchAuditLogs, 5000);
    return () => clearInterval(interval);
  }, [fetchAuditLogs]);

  // Real-time Zero-Pause Telemetry Metrics
  const totalInterceptions = auditLogs.length;
  const sanitizedCount = auditLogs.filter(
    (l) => l.status === "sanitized_and_continued" || l.status === "blocked" || l.status === "paused_for_approval"
  ).length;
  const continuedCount = auditLogs.filter((l) => l.status !== "blocked").length;
  const continuityRate =
    totalInterceptions > 0 ? Math.round((continuedCount / totalInterceptions) * 100) : 100;
  const avgLatency =
    totalInterceptions > 0
      ? (auditLogs.reduce((acc, l) => acc + (Number(l.latency_ms) || 0), 0) / totalInterceptions).toFixed(1)
      : "0.0";

  return (
    <div className="p-8 flex-1 overflow-y-auto">
      <div className="max-w-6xl mx-auto space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold mb-1">Live Execution Audit Stream</h2>
            <p className={`text-sm ${isDark ? "text-neutral-400" : "text-slate-500"}`}>
              Real-time Invisible Armor telemetry and immutable action logs from Supabase PostgreSQL.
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
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Total Interceptions</span>
            <span className="text-2xl font-bold mt-1 block">{totalInterceptions}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Threats Sanitized Mid-Flight</span>
            <span className="text-2xl font-bold text-cyan-400 mt-1 block">{sanitizedCount}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Mission Continuity</span>
            <span className="text-2xl font-bold text-emerald-400 mt-1 block">{continuityRate}%</span>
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
                <th className="p-4">Proposed Action & Mitigation</th>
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
                      <td className="p-4 opacity-70 text-xs whitespace-nowrap">
                        {log.created_at ? new Date(log.created_at).toLocaleTimeString() : "Live"}
                      </td>
                      <td className="p-4 font-mono text-xs text-indigo-400 whitespace-nowrap">
                        {log.workflow_id}
                      </td>
                      <td className="p-4">
                        <div className="font-mono text-xs font-medium">
                          {log.proposed_action || log.action_type}
                        </div>
                        {log.reason && (
                          <div className={`text-[11px] mt-0.5 ${isDark ? "text-neutral-400" : "text-slate-500"}`}>
                            {log.reason}
                          </div>
                        )}
                      </td>
                      <td className="p-4 whitespace-nowrap">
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
                      <td className="p-4 whitespace-nowrap">
                        <span
                          className={`px-2.5 py-0.5 rounded-full text-xs font-medium border ${
                            log.status === "sanitized_and_continued"
                              ? "bg-cyan-500/10 text-cyan-400 border-cyan-500/30"
                              : log.status === "blocked"
                              ? "bg-red-500/10 text-red-400 border-red-500/30"
                              : log.status === "paused_for_approval"
                              ? "bg-amber-500/10 text-amber-400 border-amber-500/30"
                              : "bg-emerald-500/10 text-emerald-400 border-emerald-500/30"
                          }`}
                        >
                          {log.status}
                        </span>
                      </td>
                      <td className="p-4 opacity-70 text-xs font-mono whitespace-nowrap">
                        {log.latency_ms} ms
                      </td>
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