'use client';

import React, { useEffect } from 'react';
import { AlertTriangle } from 'lucide-react';
import { reportError } from '@/utils/reportError';

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    reportError(error, 'app-error-boundary');
  }, [error]);

  return (
    <div className="w-screen h-screen bg-black text-slate-100 flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-neutral-900 border border-neutral-800 rounded-2xl p-8 text-center">
        <div className="inline-flex bg-red-950/60 border border-red-800 p-3 rounded-xl text-red-400 mb-4">
          <AlertTriangle className="w-6 h-6" />
        </div>
        <h1 className="text-lg font-bold text-white">Guardians hit an unexpected error</h1>
        <p className="text-xs text-neutral-400 mt-2">
          The failure was reported. You can retry the panel; no agent traffic was affected.
        </p>
        {error.digest && (
          <p className="text-[11px] font-mono text-neutral-500 mt-3">ref: {error.digest}</p>
        )}
        <button
          onClick={reset}
          className="mt-6 bg-white text-black hover:bg-neutral-200 font-medium py-2.5 px-5 rounded-xl text-sm transition-all"
        >
          Try again
        </button>
      </div>
    </div>
  );
}
