import React from 'react';
import { LayoutDashboard, FileText, Lock, Cpu, Key, Settings, Server, type LucideIcon } from 'lucide-react';

type TabType = 'canvas' | 'audits' | 'policies' | 'integrations' | 'keys' | 'settings';

interface SidebarProps {
  activeTab: TabType;
  setActiveTab: (tab: TabType) => void;
  isDark: boolean;
}

export default function Sidebar({ activeTab, setActiveTab, isDark }: SidebarProps) {
  const navItems = [
    { id: 'canvas', label: 'Workflow Canvas', icon: LayoutDashboard },
    { id: 'audits', label: 'Audit Logs', icon: FileText },
    { id: 'policies', label: 'Security Policies', icon: Lock },
    { id: 'integrations', label: 'Integrations', icon: Cpu },
  ];

  const configItems = [
    { id: 'keys', label: 'API Keys', icon: Key },
    { id: 'settings', label: 'Settings', icon: Settings },
  ];

  const renderButton = (item: { id: string; label: string; icon: LucideIcon }) => {
    const Icon = item.icon;
    const isActive = activeTab === item.id;
    return (
      <button
        key={item.id}
        onClick={() => setActiveTab(item.id as TabType)}
        className={`w-full flex items-center space-x-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all ${
          isActive 
            ? 'bg-neutral-800 text-white border border-neutral-700 shadow-sm' 
            : isDark ? 'text-neutral-400 hover:text-white hover:bg-neutral-900' : 'text-slate-600 hover:text-slate-900 hover:bg-slate-200/50'
        }`}
      >
        <Icon className="w-4 h-4" />
        <span>{item.label}</span>
      </button>
    );
  };

  return (
    <aside className={`w-64 border-r p-4 flex flex-col justify-between shrink-0 transition-colors ${
      isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-[#F7F4EC]'
    }`}>
      <nav className="space-y-1.5">
        <div className={`text-[10px] font-semibold uppercase tracking-wider px-3 mb-2 ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>Platform</div>
        {navItems.map(renderButton)}

        <div className={`pt-4 text-[10px] font-semibold uppercase tracking-wider px-3 mb-2 ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>Security & Config</div>
        {configItems.map(renderButton)}
      </nav>

      <div className={`border p-3 rounded-xl ${isDark ? 'bg-neutral-900 border-neutral-800 text-slate-300' : 'bg-white border-slate-200 text-slate-700 shadow-sm'}`}>
        <div className="flex items-center space-x-2 text-xs font-medium mb-1">
          <Server className="w-3.5 h-3.5 text-emerald-400" />
          <span>Supabase Connected</span>
        </div>
        <p className={`text-[10px] ${isDark ? 'text-neutral-500' : 'text-slate-400'}`}>PostgreSQL table active with RLS enabled.</p>
      </div>
    </aside>
  );
}