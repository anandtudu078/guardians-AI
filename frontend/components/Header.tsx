import React from 'react';
import { Shield, Sun, Moon, LogOut } from 'lucide-react';

interface HeaderProps {
  isDark: boolean;
  toggleTheme: () => void;
  userEmail: string | null;
  onSignOut: () => void;
}

export default function Header({ isDark, toggleTheme, userEmail, onSignOut }: HeaderProps) {
  return (
    <header className={`h-16 border-b px-6 flex items-center justify-between z-20 shrink-0 transition-colors ${
      isDark ? 'border-neutral-900 bg-black' : 'border-slate-200 bg-white/70 shadow-sm'
    } backdrop-blur`}>
      <div className="flex items-center space-x-3">
        <div className="bg-neutral-900 border border-neutral-800 p-2 rounded-lg text-white">
          <Shield className="w-5 h-5" />
        </div>
        <div>
          <h1 className="font-bold text-lg tracking-wide">Guardians AI</h1>
          <p className={`text-xs ${isDark ? 'text-neutral-400' : 'text-slate-500'}`}>Autonomous Agent Safety Middleware</p>
        </div>
      </div>

      <div className="flex items-center space-x-4">
        <div className={`flex items-center space-x-2 px-3 py-1 rounded-full border ${
          isDark ? 'bg-neutral-900 border-neutral-800 text-emerald-400' : 'bg-emerald-50 border-emerald-200 text-emerald-700'
        }`}>
          <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
          <span className="text-xs font-medium">Cluster Operational</span>
        </div>

        <button
          onClick={toggleTheme}
          className={`p-2 rounded-xl border transition-all flex items-center justify-center ${
            isDark ? 'bg-neutral-900 border-neutral-800 text-amber-400 hover:bg-neutral-800' : 'bg-amber-50 border-amber-200 text-slate-700 hover:bg-amber-100'
          }`}
          title="Toggle theme"
        >
          {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4 text-slate-700" />}
        </button>

        <div className="flex items-center space-x-2 pl-2 border-l border-neutral-800">
          <div className={`w-8 h-8 rounded-full border flex items-center justify-center font-semibold text-sm ${
            isDark ? 'bg-neutral-900 border-neutral-800 text-slate-200' : 'bg-slate-200 border-slate-300 text-slate-700'
          }`}>
            {userEmail ? userEmail.substring(0, 2).toUpperCase() : 'AT'}
          </div>
          <button
            onClick={onSignOut}
            className={`p-2 rounded-xl border transition-all ${
              isDark ? 'bg-neutral-900 border-neutral-800 text-red-400 hover:bg-red-950/40' : 'bg-red-50 border-red-200 text-red-600 hover:bg-red-100'
            }`}
            title="Sign Out"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </header>
  );
}