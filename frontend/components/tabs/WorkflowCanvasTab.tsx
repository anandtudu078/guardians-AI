'use client';

import React from 'react';
import {
  ReactFlow,
  MiniMap,
  Controls,
  Background,
} from '@xyflow/react';
import '@xyflow/react/dist/style.css';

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
  isDark
}: WorkflowCanvasTabProps) {
  return (
    <div className="w-full h-full">
      <ReactFlow
        nodes={nodes.map((n: any) => ({
          ...n,
          style: {
            ...n.style,
            background: isDark ? '#0a0a0a' : '#ffffff',
            color: isDark ? '#ffffff' : '#1e293b',
            borderColor: isDark ? '#262626' : '#cbd5e1',
          }
        }))}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        onConnect={onConnect}
        fitView
        colorMode={isDark ? 'dark' : 'light'}
      >
        <Controls className={`${isDark ? 'bg-neutral-900 border-neutral-800 fill-white' : 'bg-white border-slate-200 fill-slate-800'} rounded-lg shadow-md`} />
        <MiniMap className={`${isDark ? 'bg-neutral-900 border-neutral-800' : 'bg-white border-slate-200'} rounded-lg overflow-hidden shadow-md`} zoomable pannable />
        <Background gap={20} size={1} color={isDark ? '#262626' : '#cbd5e1'} />
      </ReactFlow>
    </div>
  );
}