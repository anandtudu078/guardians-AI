'use client';

import React, { useState, useEffect, useCallback, useMemo } from 'react';
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Shield, Webhook, CheckCircle2, AlertCircle } from 'lucide-react';
import { guardiansFetch } from '@/utils/guardiansApi';

interface WorkflowCanvasTabProps {
  nodes: any[];
  edges: any[];
  onNodesChange: any;
  onEdgesChange: any;
  onConnect: any;
  isDark: boolean;
}

export default function WorkflowCanvasTab({
  nodes,
  edges,
  onNodesChange,
  onEdgesChange,
  onConnect,
  isDark,
}: WorkflowCanvasTabProps) {
  const [activeIntegrations, setActiveIntegrations] = useState<any[]>([]);
  const [policies, setPolicies] = useState<any>(null);

  const fetchLiveTopology = useCallback(async () => {
    try {
      const [intRes, polRes] = await Promise.allSettled([
        guardiansFetch('/v1/integrations/'),
        guardiansFetch('/v1/policies/'),
      ]);

      if (intRes.status === 'fulfilled' && intRes.value.ok) {
        const intData = await intRes.value.json();
        setActiveIntegrations(Array.isArray(intData) ? intData.filter((i: any) => i.active) : []);
      }

      if (polRes.status === 'fulfilled' && polRes.value.ok) {
        const polData = await polRes.value.json();
        setPolicies(polData);
      }
    } catch (err) {
      console.error('Failed to sync live workflow topology:', err);
    }
  }, []);

  useEffect(() => {
    fetchLiveTopology();
  }, [fetchLiveTopology]);

  const enrichedNodes = useMemo(() => {
    return nodes.map((n: any, index: number) => {
      const isNode2 = n.id === '2' || index === 1;
      const isNode4 = n.id === '4' || index === 3;

      let updatedData = { ...n.data };
      let borderColor = isDark ? '#262626' : '#cbd5e1';
      let boxShadow = n.style?.boxShadow;

      // Node 2: Reflect live Security Policies toggles
      if (isNode2 && policies) {
        borderColor = '#10b981';
        boxShadow = '0 0 24px rgba(16, 185, 129, 0.18)';
        updatedData = {
          ...updatedData,
          label: (
            <div className="p-2 text-center">
              <div className="flex items-center justify-center space-x-1.5 font-bold text-sm mb-1">
                <Shield className="w-4 h-4 text-emerald-400" />
                <span>2. Guardians AI</span>
              </div>
              <div className={`text-[11px] mb-2 ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Security Interceptor (&lt;15ms)
              </div>
              <div className="space-y-1 text-left">
                <div
                  className={`text-[10px] px-2 py-1 rounded border font-mono ${
                    policies.prompt_injection_guard !== false
                      ? 'bg-emerald-950/60 border-emerald-800/70 text-emerald-400'
                      : 'bg-neutral-900 border-neutral-800 text-neutral-500'
                  }`}
                >
                  {policies.prompt_injection_guard !== false ? '✓' : '✕'} Prompt Injection Shield
                </div>
                <div
                  className={`text-[10px] px-2 py-1 rounded border font-mono ${
                    policies.pii_sanitization !== false
                      ? 'bg-emerald-950/60 border-emerald-800/70 text-emerald-400'
                      : 'bg-neutral-900 border-neutral-800 text-neutral-500'
                  }`}
                >
                  {policies.pii_sanitization !== false ? '✓' : '✕'} PII Scrubbing Active
                </div>
                <div className="text-[10px] px-2 py-1 rounded border font-mono bg-cyan-950/50 border-cyan-800/60 text-cyan-300">
                  ✓ Cap: ${Number(policies.financial_threshold ?? 5000).toLocaleString()}
                </div>
              </div>
            </div>
          ),
        };
      }

      // Node 4: Reflect live enabled Integrations from /v1/integrations/
      if (isNode4) {
        const hasLiveAgents = activeIntegrations.length > 0;
        borderColor = hasLiveAgents ? '#10b981' : '#d97706';
        boxShadow = hasLiveAgents
          ? '0 0 24px rgba(16, 185, 129, 0.16)'
          : '0 0 20px rgba(217, 119, 6, 0.12)';

        updatedData = {
          ...updatedData,
          label: hasLiveAgents ? (
            <div className="p-2 text-center">
              <div className="flex items-center justify-center space-x-1.5 text-[11px] font-bold uppercase tracking-wider text-emerald-400 mb-1">
                <CheckCircle2 className="w-3.5 h-3.5" />
                <span>4. Target Execution</span>
              </div>
              <div className="font-bold text-xs mb-2">
                {activeIntegrations.length} Live {activeIntegrations.length === 1 ? 'Agent' : 'Agents'} Connected
              </div>
              <div className="space-y-1 text-left">
                {activeIntegrations.slice(0, 3).map((item: any) => (
                  <div
                    key={item.id}
                    className={`flex items-center justify-between text-[10px] px-2 py-1 rounded border ${
                      isDark
                        ? 'bg-neutral-900/90 border-neutral-800 text-emerald-300'
                        : 'bg-emerald-50 border-emerald-200 text-emerald-800'
                    }`}
                  >
                    <span className="flex items-center space-x-1 truncate max-w-[130px]">
                      <Webhook className="w-3 h-3 shrink-0" />
                      <span className="truncate">{item.name}</span>
                    </span>
                    <span className="text-[9px] uppercase font-mono opacity-80">LIVE</span>
                  </div>
                ))}
                {activeIntegrations.length > 3 && (
                  <div className="text-[10px] text-center opacity-70 pt-0.5">
                    +{activeIntegrations.length - 3} more active
                  </div>
                )}
              </div>
            </div>
          ) : (
            <div className="p-2 text-center">
              <div className="flex items-center justify-center space-x-1 text-[11px] font-bold uppercase tracking-wider text-amber-400 mb-1">
                <AlertCircle className="w-3.5 h-3.5" />
                <span>4. Target Execution</span>
              </div>
              <div className="font-bold text-xs mb-1">Demo Mode (No Agent Connected)</div>
              <p className={`text-[10px] leading-snug ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>
                Enable an integration in the Integrations tab to route requests to your live agent tool.
              </p>
            </div>
          ),
        };
      }

      return {
        ...n,
        data: updatedData,
        style: {
          ...n.style,
          background: isDark ? '#0a0a0a' : '#ffffff',
          color: isDark ? '#ffffff' : '#1e293b',
          borderColor,
          boxShadow,
        },
      };
    });
  }, [nodes, isDark, activeIntegrations, policies]);

  const enrichedEdges = useMemo(() => {
    const hasLiveAgents = activeIntegrations.length > 0;
    return edges.map((e: any) => {
      if (e.target === '4' || e.id?.includes('4')) {
        return {
          ...e,
          animated: true,
          style: {
            ...e.style,
            stroke: hasLiveAgents ? '#10b981' : '#d97706',
            strokeWidth: 2,
          },
        };
      }
      return e;
    });
  }, [edges, activeIntegrations]);

  return (
    <div className="w-full h-full">
      <ReactFlow
        nodes={enrichedNodes}
        edges={enrichedEdges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        fitView
        forceColorMode={isDark ? 'dark' : 'light'}
      >
        <Controls
          className={`${
            isDark ? 'bg-neutral-900 border-neutral-800 fill-white' : 'bg-white border-slate-200 fill-slate-800'
          } rounded-lg shadow-md`}
        />
        <MiniMap
          className={`${
            isDark ? 'bg-neutral-900 border-neutral-800' : 'bg-white border-slate-200'
          } rounded-lg overflow-hidden shadow-md`}
          zoomable
          pannable
        />
        <Background gap={20} size={1} color={isDark ? '#262626' : '#cbd5e1'} />
      </ReactFlow>
    </div>
  );
}