'use client';

import React, { useState } from 'react';
import { Check, Shield, Sparkles, ArrowRight, X } from 'lucide-react';

interface PricingTier {
  id: string;
  name: string;
  badge?: string;
  price: string;
  period: string;
  description: string;
  features: string[];
  cta: string;
  highlighted?: boolean;
}

const PRICING_TIERS: PricingTier[] = [
  {
    id: 'developer',
    name: 'Developer',
    price: '$0',
    period: '/ forever',
    description: 'Everything you need to shield personal agents, prototypes, and hackathon builds.',
    features: [
      '10,000 mid-flight interceptions / mo',
      'Sub-15ms deterministic rule engine',
      'Prompt injection & nested PII redaction',
      'Up to 2 active gkey_live API keys',
      '7-day Supabase PostgreSQL audit logs',
    ],
    cta: 'Start Free in Sandbox',
  },
  {
    id: 'pro',
    name: 'Pro',
    badge: 'Most Popular',
    price: '$29',
    period: '/ month',
    description: 'For production AI workflows requiring custom caps, alerts, and extended compliance trails.',
    features: [
      '250,000 mid-flight interceptions / mo',
      'Custom financial caps & regex policies',
      'Destructive action dry-run sandboxing',
      'Up to 15 active API keys with instant revocation',
      '90-day immutable audit log retention',
      'Real-time Slack & webhook anomaly alerts',
    ],
    cta: 'Join Pro Early Access',
    highlighted: true,
  },
  {
    id: 'enterprise',
    name: 'Enterprise',
    price: 'Custom',
    period: '',
    description: 'Dedicated single-tenant gateway deployment inside your VPC with strict SLA guarantees.',
    features: [
      'Unlimited interceptions & custom throughput',
      'Self-hosted Docker / VPC gateway deployment',
      'SOC 2 & GDPR compliance CSV/JSON exports',
      'Role-based access control & SSO',
      'Dedicated security engineer support',
    ],
    cta: 'Request Custom Deployment',
  },
];

interface PricingSectionProps {
  onStartFree?: () => void;
}

export default function PricingSection({ onStartFree }: PricingSectionProps) {
  const [selectedPlan, setSelectedPlan] = useState<PricingTier | null>(null);
  const [email, setEmail] = useState('');
  const [company, setCompany] = useState('');
  const [submitted, setSubmitted] = useState(false);

  const handleTierClick = (tier: PricingTier) => {
    if (tier.id === 'developer') {
      if (onStartFree) {
        onStartFree();
      } else {
        window.scrollTo({ top: 0, behavior: 'smooth' });
      }
      return;
    }
    setSelectedPlan(tier);
    setSubmitted(false);
  };

  const handleWaitlistSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!email.trim()) return;
    setSubmitted(true);
  };

  return (
    <section id="pricing" className="py-20 px-6 border-t border-neutral-900 bg-black text-slate-100">
      <div className="max-w-6xl mx-auto">
        {/* Header */}
        <div className="text-center max-w-2xl mx-auto mb-14">
          <div className="inline-flex items-center space-x-2 px-3 py-1 rounded-full border border-neutral-800 bg-neutral-950 text-xs text-emerald-400 mb-4">
            <Shield className="w-3.5 h-3.5" />
            <span>Predictable Runtime Security Pricing</span>
          </div>
          <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-white mb-4">
            Pay for Interceptions, Not Token Bloat
          </h2>
          <p className="text-sm md:text-base text-neutral-400">
            Start shielding your autonomous agents in under 3 minutes for free. Upgrade only when your production traffic scales.
          </p>
        </div>

        {/* Pricing Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          {PRICING_TIERS.map((tier) => (
            <div
              key={tier.id}
              className={`rounded-2xl p-7 flex flex-col justify-between transition-all ${
                tier.highlighted
                  ? 'bg-neutral-950 border-2 border-emerald-500/60 shadow-[0_0_40px_-15px_rgba(16,185,129,0.25)]'
                  : 'bg-neutral-950/60 border border-neutral-900 hover:border-neutral-800'
              }`}
            >
              <div>
                <div className="flex items-center justify-between mb-4">
                  <h3 className="text-lg font-semibold text-white">{tier.name}</h3>
                  {tier.badge && (
                    <span className="inline-flex items-center space-x-1 text-[11px] font-medium px-2.5 py-0.5 rounded-full bg-emerald-950 text-emerald-400 border border-emerald-800">
                      <Sparkles className="w-3 h-3" />
                      <span>{tier.badge}</span>
                    </span>
                  )}
                </div>

                <div className="flex items-baseline space-x-1 mb-3">
                  <span className="text-4xl font-bold tracking-tight text-white">{tier.price}</span>
                  {tier.period && <span className="text-sm text-neutral-500">{tier.period}</span>}
                </div>

                <p className="text-xs text-neutral-400 leading-relaxed mb-6">{tier.description}</p>

                <ul className="space-y-3 mb-8">
                  {tier.features.map((feature) => (
                    <li key={feature} className="flex items-start space-x-2.5 text-xs text-neutral-300">
                      <Check className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{feature}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <button
                onClick={() => handleTierClick(tier)}
                className={`w-full py-2.5 px-4 rounded-xl text-xs font-semibold flex items-center justify-center space-x-2 transition-all ${
                  tier.highlighted
                    ? 'bg-white text-black hover:bg-neutral-200'
                    : 'bg-neutral-900 text-white border border-neutral-800 hover:bg-neutral-800'
                }`}
              >
                <span>{tier.cta}</span>
                <ArrowRight className="w-3.5 h-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>

      {/* Early Access / Custom Plan Modal */}
      {selectedPlan && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4">
          <div className="w-full max-w-md rounded-2xl bg-neutral-950 border border-neutral-800 p-6 shadow-2xl">
            <div className="flex items-center justify-between mb-4">
              <div>
                <h3 className="text-base font-bold text-white">
                  {selectedPlan.name} Plan — Early Access
                </h3>
                <p className="text-xs text-neutral-400">
                  Lock in priority onboarding and early adopter rates.
                </p>
              </div>
              <button
                onClick={() => setSelectedPlan(null)}
                className="p-1.5 rounded-lg text-neutral-400 hover:text-white hover:bg-neutral-900"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            {submitted ? (
              <div className="py-6 text-center space-y-3">
                <div className="w-10 h-10 rounded-full bg-emerald-950 border border-emerald-800 text-emerald-400 flex items-center justify-center mx-auto">
                  <Check className="w-5 h-5" />
                </div>
                <h4 className="text-sm font-semibold text-white">You&apos;re on the priority list!</h4>
                <p className="text-xs text-neutral-400">
                  We&apos;ve reserved <span className="text-white font-medium">{selectedPlan.name}</span> access for{' '}
                  <span className="text-emerald-400">{email}</span>. You can continue using the Developer tier immediately.
                </p>
                <button
                  onClick={() => setSelectedPlan(null)}
                  className="mt-2 px-4 py-2 rounded-xl bg-white text-black text-xs font-semibold hover:bg-neutral-200"
                >
                  Done
                </button>
              </div>
            ) : (
              <form onSubmit={handleWaitlistSubmit} className="space-y-4">
                <div>
                  <label className="block text-[11px] font-semibold uppercase text-neutral-400 mb-1">
                    Work Email
                  </label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    className="w-full rounded-xl bg-black border border-neutral-800 px-3.5 py-2 text-sm text-white placeholder-neutral-600 focus:outline-none focus:border-emerald-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold uppercase text-neutral-400 mb-1">
                    Project / Monthly Agent Volume (Optional)
                  </label>
                  <input
                    type="text"
                    value={company}
                    onChange={(e) => setCompany(e.target.value)}
                    placeholder="e.g., FinPulse — ~80k tool calls/mo"
                    className="w-full rounded-xl bg-black border border-neutral-800 px-3.5 py-2 text-sm text-white placeholder-neutral-600 focus:outline-none focus:border-emerald-500"
                  />
                </div>
                <button
                  type="submit"
                  className="w-full py-2.5 rounded-xl bg-white text-black text-xs font-semibold hover:bg-neutral-200 transition-all"
                >
                  Request {selectedPlan.name} Access
                </button>
              </form>
            )}
          </div>
        </div>
      )}
    </section>
  );
}