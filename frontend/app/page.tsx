'use client';

import React, { useState, useEffect, useCallback } from 'react';
import { useRouter } from 'next/navigation';
import { supabase } from '@/utils/supabaseClient';
import { useNodesState, useEdgesState, addEdge, Connection, Edge, Node } from '@xyflow/react';
import '@xyflow/react/dist/style.css';
import { Activity, Shield, Database, CheckCircle2 } from 'lucide-react';

// Components
import Header from '../components/Header';
import Sidebar from '../components/Sidebar';

// Tabs
import WorkflowCanvasTab from '../components/tabs/WorkflowCanvasTab';
import AuditLogsTab from '../components/tabs/AuditLogsTab';
import SecurityPoliciesTab from '../components/tabs/SecurityPoliciesTab';
import IntegrationsTab from '../components/tabs/IntegrationsTab';
import ApiKeysTab from '../components/tabs/ApiKeysTab';
import SettingsTab from '../components/tabs/SettingsTab';

export default function Dashboard() {
  const [activeTab, setActiveTab] = useState<'canvas' | 'audits' | 'policies' | 'integrations' | 'keys' | 'settings'>('canvas');
  const [theme, setTheme] = useState<'dark' | 'cream'>('dark');
  const [userEmail, setUserEmail] = useState<string | null>(null);
  const [auditLogs, setAuditLogs] = useState<any[]>([]);
  const router = useRouter();

  // Lifted Integrations State
  const [integrationsList, setIntegrationsList] = useState([
    { id: 'shopify', name: 'Shopify Storefront', type: 'E-commerce Agent', active: false, endpoint: 'https://api.guardians.ai/v1/intercept/shopify' },
    { id: 'gmail', name: 'Google Gmail', type: 'Communications Agent', active: false, endpoint: 'https://api.guardians.ai/v1/intercept/gmail' },
    { id: 'whatsapp', name: 'WhatsApp Cloud API', type: 'Messaging Agent', active: false, endpoint: 'https://api.guardians.ai/v1/intercept/whatsapp' },
    { id: 'webhook', name: 'Custom Generic Webhook', type: 'n8n / Make.com Node', active: false, endpoint: 'https://api.guardians.ai/v1/intercept/' },
  ]);

  const [nodes, setNodes, onNodesChange] = useNodesState([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState([]);

  // Authentication Session Guard
  useEffect(() => {
    supabase.auth.getSession().then(({ data: { session } }) => {
      if (!session) {
        router.push('/login');
      } else {
        setUserEmail(session.user.email || 'Developer');
      }
    });

    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      if (!session) {
        router.push('/login');
      } else {
        setUserEmail(session?.user.email || 'Developer');
      }
    });

    return () => subscription.unsubscribe();
  }, [router]);

  // Fetch audit logs
  const fetchLogs = async () => {
    const { data } = await supabase
      .from('action_audit_logs')
      .select('*')
      .order('created_at', { ascending: false });
    if (data) setAuditLogs(data);
  };

  useEffect(() => {
    fetchLogs();
  }, [activeTab]);

  // Dynamic React Flow Canvas Generator visualizing Interception & Monitoring Architecture
  useEffect(() => {
    const activeIntegrations = integrationsList.filter(item => item.active);

    // Step 1: Inbound Agent Action
    const baseNodes: Node[] = [
      {
        id: 'trigger',
        type: 'default',
        position: { x: 30, y: 180 },
        data: {
          label: (
            <div className="flex items-center space-x-2 p-2">
              <Activity className="w-5 h-5 text-cyan-400" />
              <div>
                <div className="font-semibold text-sm">1. Agent Payload</div>
                <div className="text-xs opacity-70">inbound: action_request</div>
              </div>
            </div>
          ),
        },
        style: { background: 'inherit', border: '1px solid #06b6d4', borderRadius: '12px' },
      },
      // Step 2: Guardians AI Interceptor Middleware
      {
        id: 'guardians-core',
        type: 'default',
        position: { x: 340, y: 150 },
        data: {
          label: (
            <div className="p-3">
              <div className="flex items-center space-x-2 mb-1">
                <Shield className="w-6 h-6 text-emerald-400 animate-pulse" />
                <span className="font-bold text-base">2. Guardians AI</span>
              </div>
              <div className="text-xs text-neutral-400">Security Interceptor (&lt;50ms)</div>
              <div className="mt-2 space-y-1 text-left">
                <div className="text-[10px] bg-neutral-900 text-emerald-400 px-2 py-0.5 rounded border border-neutral-800">✓ Prompt Injection Check</div>
                <div className="text-[10px] bg-neutral-900 text-emerald-400 px-2 py-0.5 rounded border border-neutral-800">✓ PII Scrubbing Active</div>
              </div>
            </div>
          ),
        },
        style: { background: 'inherit', border: '2px solid #10b981', borderRadius: '16px', boxShadow: '0 0 25px rgba(16, 185, 129, 0.2)' },
      },
      // Step 3: Real-Time Monitoring & Audit Logging Node
      {
        id: 'monitoring-node',
        type: 'default',
        position: { x: 670, y: 60 },
        data: {
          label: (
            <div className="p-2.5">
              <div className="flex items-center space-x-2 mb-1">
                <Database className="w-4 h-4 text-indigo-400" />
                <span className="font-semibold text-xs text-indigo-300">3. Live Monitoring</span>
              </div>
              <div className="text-[11px] text-neutral-300">Syncing immutable audit logs to Supabase PostgreSQL</div>
            </div>
          ),
        },
        style: { background: 'inherit', border: '1px solid #6366f1', borderRadius: '12px', maxWidth: '240px' },
      },
    ];

    const baseEdges: Edge[] = [
      { id: 'e-trigger-guardians', source: 'trigger', target: 'guardians-core', animated: true, style: { stroke: '#06b6d4', strokeWidth: 2 } },
      { id: 'e-guardians-monitoring', source: 'guardians-core', target: 'monitoring-node', animated: true, style: { stroke: '#6366f1', strokeWidth: 2, strokeDasharray: '4 4' } },
    ];

    if (activeIntegrations.length === 0) {
      // Step 4a: DEMO MODE Target Execution
      baseNodes.push({
        id: 'demo-node',
        type: 'default',
        position: { x: 670, y: 240 },
        data: {
          label: (
            <div className="p-3 text-center">
              <div className="text-xs font-semibold text-amber-400 uppercase tracking-wide mb-1">4. Target Execution</div>
              <div className="font-bold text-sm">Demo Mode (No Agent Connected)</div>
              <div className="text-[11px] text-neutral-400 mt-1">Enable an integration in the Integrations tab to route requests to your live agent tool.</div>
            </div>
          ),
        },
        style: { background: 'inherit', border: '1px dashed #d97706', borderRadius: '12px', maxWidth: '240px' },
      });
      baseEdges.push({
        id: 'e-guardians-demo',
        source: 'guardians-core',
        target: 'demo-node',
        animated: false,
        style: { stroke: '#d97706', strokeWidth: 2 },
      });
    } else {
      // Step 4b: LIVE MODE Connected Agent Execution
      activeIntegrations.forEach((item, index) => {
        const nodeId = `integration-${item.id}`;
        const yOffset = 220 + index * 120;

        baseNodes.push({
          id: nodeId,
          type: 'default',
          position: { x: 670, y: yOffset },
          data: {
            label: (
              <div className="p-2.5">
                <div className="text-xs font-semibold text-emerald-400 uppercase tracking-wide">4. Target Execution</div>
                <div className="font-bold text-sm">{item.name}</div>
                <div className="text-xs opacity-70 mt-0.5">{item.type}</div>
                <div className="mt-1.5 inline-flex items-center space-x-1 bg-emerald-950/80 text-emerald-400 text-[10px] px-2 py-0.5 rounded-full border border-emerald-800">
                  <CheckCircle2 className="w-3 h-3" />
                  <span>Secured & Passed</span>
                </div>
              </div>
            ),
          },
          style: { background: 'inherit', border: '1px solid #10b981', borderRadius: '12px', maxWidth: '240px' },
        });

        baseEdges.push({
          id: `e-guardians-${nodeId}`,
          source: 'guardians-core',
          target: nodeId,
          animated: true,
          style: { stroke: '#10b981', strokeWidth: 2 },
        });
      });
    }

    setNodes(baseNodes);
    setEdges(baseEdges);
  }, [integrationsList, setNodes, setEdges]);

  const handleSignOut = async () => {
    await supabase.auth.signOut();
    router.push('/login');
  };

  const onConnect = useCallback(
    (params: Connection) => setEdges((eds) => addEdge({ ...params, animated: true }, eds)),
    [setEdges]
  );

  const isDark = theme === 'dark';

  return (
    <div className={`w-screen h-screen flex flex-col overflow-hidden transition-colors duration-300 ${
      isDark ? 'bg-black text-slate-100' : 'bg-[#FDFBF7] text-slate-800'
    }`}>
      <Header
        isDark={isDark}
        toggleTheme={() => setTheme(isDark ? 'cream' : 'dark')}
        userEmail={userEmail}
        onSignOut={handleSignOut}
      />

      <div className="flex-1 flex overflow-hidden">
        <Sidebar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          isDark={isDark}
        />

.        <main className={`flex-1 relative flex flex-col overflow-hidden ${isDark ? 'bg-neutral-950' : 'bg-[#FDFBF7]'}`}>
          {activeTab === 'canvas' && (
            <WorkflowCanvasTab
              nodes={nodes}
              edges={edges}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onConnect={onConnect}
              isDark={isDark}
            />
          )}

          {activeTab === 'audits' && (
            <AuditLogsTab
              auditLogs={auditLogs}
              onRefresh={fetchLogs}
              isDark={isDark}
            />
          )}

          {activeTab === 'policies' && (
            <SecurityPoliciesTab isDark={isDark} />
          )}

          {activeTab === 'integrations' && (
            <IntegrationsTab
              isDark={isDark}
              integrationsList={integrationsList}
              setIntegrationsList={setIntegrationsList}
            />
          )}

          {activeTab === 'keys' && (
            <ApiKeysTab isDark={isDark} />
          )}

          {activeTab === 'settings' && (
            <SettingsTab isDark={isDark} />
          )}
        </main>
      </div>
    </div>
  );
}