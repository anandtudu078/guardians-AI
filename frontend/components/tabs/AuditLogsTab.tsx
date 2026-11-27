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
  api_key_id?: string;
}

interface AuditSummary {
  total: number;
  sanitized: number;
  blocked: number;
  continuity_rate: number;
  avg_latency_ms: number;
}

const PAGE_SIZE = 25;

function deriveSummary(logs: AuditLogRecord[]): AuditSummary {
  const total = logs.length;
  const sanitized = logs.filter((l) => l.status === "sanitized_and_continued").length;
  const blocked = logs.filter((l) => l.status === "blocked").length;
  const latency = logs.reduce((acc, l) => acc + (Number(l.latency_ms) || 0), 0);

  return {
    total,
    sanitized,
    blocked,
    continuity_rate: total > 0 ? Math.round(((total - blocked) / total) * 1000) / 10 : 100,
    avg_latency_ms: total > 0 ? latency / total : 0,
  };
}

export default function AuditLogsTab({ isDark = true }: AuditLogsTabProps) {
  const [auditLogs, setAuditLogs] = useState<AuditLogRecord[]>([]);
  const [summary, setSummary] = useState<AuditSummary>(deriveSummary([]));
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>("");
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [offset, setOffset] = useState(0);

  const queryString = useCallback(
    (includePage: boolean) => {
      const params = new URLSearchParams();
      if (search) params.set("q", search);
      if (riskFilter) params.set("risk_level", riskFilter);
      if (statusFilter) params.set("status", statusFilter);
      if (includePage) {
        params.set("limit", String(PAGE_SIZE));
        params.set("offset", String(offset));
      }
      return params.toString();
    },
    [search, riskFilter, statusFilter, offset],
  );

  const fetchAuditLogs = useCallback(async () => {
    try {
      setLoading(true);
      const [logsRes, summaryRes] = await Promise.all([
        guardiansFetch(`/v1/intercept/audit-logs?${queryString(true)}`),
        guardiansFetch(`/v1/intercept/audit-logs/summary?${queryString(false)}`),
      ]);
      if (!logsRes.ok) {
        throw new Error(`HTTP ${logsRes.status}: ${logsRes.statusText}`);
      }
      const data = await logsRes.json();

      // Unwrap whether FastAPI returns [...] or { logs: [...] } / { data: [...] }
      const logsArray = Array.isArray(data)
        ? data
        : Array.isArray(data?.logs)
          ? data.logs
          : Array.isArray(data?.data)
            ? data.data
            : [];

      setAuditLogs(logsArray);

      if (summaryRes.ok) {
        const raw = await summaryRes.json();
        if (typeof raw?.total === "number") {
          setSummary(raw as AuditSummary);
        } else {
          setSummary(deriveSummary(logsArray));
        }
      } else {
        setSummary(deriveSummary(logsArray));
      }
      setError("");
    } catch (err: unknown) {
      console.error("Failed to fetch audit logs:", err);
      setError(err instanceof Error ? err.message : "Failed to connect to Guardians Gateway");
    } finally {
      setLoading(false);
    }
  }, [queryString]);

  useEffect(() => {
    fetchAuditLogs();
    const interval = setInterval(fetchAuditLogs, 5000);
    return () => clearInterval(interval);
  }, [fetchAuditLogs]);

  const applyFilters = () => {
    setSearch(searchInput.trim());
    setOffset(0);
  };

  const handleExport = async () => {
    try {
      const res = await guardiansFetch(`/v1/intercept/audit-logs/export?${queryString(false)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "guardians-audit.csv";
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to export audit logs");
    }
  };

  const inputClass = `rounded-lg border px-3 py-1.5 text-xs focus:outline-none ${
    isDark
      ? "bg-neutral-900 border-neutral-800 text-slate-200 focus:border-neutral-600"
      : "bg-white border-slate-200 text-slate-700 focus:border-slate-400"
  }`;

  const total = summary.total;
  const pageEnd = Math.min(offset + auditLogs.length, total);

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
          <div className="flex items-center space-x-2">
            <button
              onClick={handleExport}
              className={`px-3 py-1.5 rounded-lg border text-xs font-medium transition-all ${
                isDark
                  ? "bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800"
                  : "bg-white border-slate-200 text-slate-700 hover:bg-slate-100"
              }`}
            >
              Export CSV
            </button>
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
        </div>

        {/* Error Banner */}
        {error && (
          <div className="bg-red-950/60 border border-red-800 text-red-200 px-4 py-3 rounded-xl text-xs">
            ⚠️ {error}
          </div>
        )}

        {/* Telemetry Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Total Interceptions</span>
            <span className="text-2xl font-bold mt-1 block">{total}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Threats Sanitized Mid-Flight</span>
            <span className="text-2xl font-bold text-cyan-400 mt-1 block">{summary.sanitized}</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Mission Continuity</span>
            <span className="text-2xl font-bold text-emerald-400 mt-1 block">{summary.continuity_rate}%</span>
          </div>
          <div className={`p-4 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
            <span className={`text-xs block ${isDark ? "text-neutral-400" : "text-slate-500"}`}>Avg Interception Latency</span>
            <span className="text-2xl font-bold text-indigo-400 mt-1 block">
              {summary.avg_latency_ms.toFixed(3)} ms
            </span>
          </div>
        </div>

        {/* Filters */}
        <div className={`flex flex-wrap items-center gap-2 p-3 rounded-xl border ${isDark ? "bg-neutral-950 border-neutral-900" : "bg-white border-slate-200"}`}>
          <input
            type="text"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && applyFilters()}
            placeholder="Search workflow, action, or reason"
            className={`${inputClass} flex-1 min-w-[220px]`}
          />
          <select
            value={riskFilter}
            onChange={(e) => {
              setRiskFilter(e.target.value);
              setOffset(0);
            }}
            className={inputClass}
            aria-label="Filter by risk level"
          >
            <option value="">All risk levels</option>
            <option value="standard">Standard</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value);
              setOffset(0);
            }}
            className={inputClass}
            aria-label="Filter by status"
          >
            <option value="">All statuses</option>
            <option value="auto_approved">Auto approved</option>
            <option value="sanitized_and_continued">Sanitized</option>
          </select>
          <button
            onClick={applyFilters}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium ${
              isDark ? "bg-white text-black hover:bg-neutral-200" : "bg-slate-900 text-white hover:bg-slate-800"
            }`}
          >
            Apply
          </button>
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
                <th className="p-4">Key</th>
                <th className="p-4">Risk Level</th>
                <th className="p-4">Status</th>
                <th className="p-4">Latency</th>
              </tr>
            </thead>
            <tbody className={`divide-y text-sm ${isDark ? "divide-neutral-900 text-slate-300" : "divide-slate-100 text-slate-700"}`}>
              {auditLogs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-8 text-center opacity-60 text-xs">
                    {loading
                      ? "Loading live telemetry from Guardians Gateway..."
                      : "No logs match these filters. Send a test POST request to /v1/intercept/ or widen the filters."}
                  </td>
                </tr>
              ) : (
                auditLogs.map((log, idx) => {
                  const risk = (log.risk_level || "standard").toLowerCase();
                  return (
                    <tr key={log.id || idx} className={isDark ? "hover:bg-neutral-900/50" : "hover:bg-slate-50"}>
                      <td className="p-4 opacity-70 text-xs whitespace-nowrap">
                        {log.created_at ? new Date(log.created_at).toLocaleString() : "Live"}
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
                      <td className="p-4 font-mono text-[11px] opacity-70 whitespace-nowrap">
                        {log.api_key_id || "—"}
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

        {/* Pagination */}
        <div className="flex items-center justify-between text-xs">
          <span className={isDark ? "text-neutral-400" : "text-slate-500"}>
            {total === 0
              ? "No results"
              : `Showing ${offset + 1}–${pageEnd} of ${total}`}
          </span>
          <div className="flex items-center space-x-2">
            <button
              onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}
              disabled={offset === 0}
              className={`px-3 py-1.5 rounded-lg border font-medium disabled:opacity-40 ${
                isDark
                  ? "bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800"
                  : "bg-white border-slate-200 text-slate-700 hover:bg-slate-100"
              }`}
            >
              Previous
            </button>
            <button
              onClick={() => setOffset(offset + PAGE_SIZE)}
              disabled={pageEnd >= total}
              className={`px-3 py-1.5 rounded-lg border font-medium disabled:opacity-40 ${
                isDark
                  ? "bg-neutral-900 border-neutral-800 text-slate-300 hover:bg-neutral-800"
                  : "bg-white border-slate-200 text-slate-700 hover:bg-slate-100"
              }`}
            >
              Next
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
