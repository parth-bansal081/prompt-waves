'use client';

import { useState, useRef, useEffect } from 'react';
import { Send, Zap, Shield, AlertTriangle, XCircle, CheckCircle, Loader2, RotateCcw, Trash2, Terminal, ChevronRight } from 'lucide-react';
import { api } from '@/lib/api';
import { formatPercent, trustLabel, trustClass } from '@/lib/utils';

interface ShockResult {
  event_type: string;
  verdict: any;
  affected: string[];
  diff: Array<any>;
  blocked_reason: string | null;
  steps: string[];
  fixture?: string;
  note?: string;
}

const demoShocks = [
  { kind: 'rate_hike', label: 'Rate Hike', desc: 'RBI raises repo rate 50bps', icon: Zap },
  { kind: 'fake_fraud', label: 'Fake Fraud', desc: 'Anonymous whistleblower claim', icon: AlertTriangle },
  { kind: 'poisoned', label: 'Poisoned Doc', desc: 'Filing with hidden injection', icon: Shield },
];

export default function LivePage() {
  const [customText, setCustomText] = useState('');
  const [customSource, setCustomSource] = useState('');
  const [customUrl, setCustomUrl] = useState('');
  const [customDeclaredType, setCustomDeclaredType] = useState('live_feed');
  const [result, setResult] = useState<ShockResult | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [activeStep, setActiveStep] = useState(0);
  const [showCustom, setShowCustom] = useState(false);
  const terminalRef = useRef<HTMLDivElement>(null);

  const steps = [
    { id: 'firewall', label: 'Firewall Scan', icon: Shield },
    { id: 'source', label: 'Source Check', icon: AlertTriangle },
    { id: 'corroboration', label: 'Corroboration', icon: CheckCircle },
    { id: 'reanalysis', label: 'Re-analysis', icon: RotateCcw },
    { id: 'portfolio', label: 'Portfolio Update', icon: RotateCcw },
  ];

  const runShock = async (kind: string) => {
    setLoading(true);
    setError(null);
    setResult(null);
    setActiveStep(0);
    try {
      const res = await api.shockDemo(kind);
      setResult(res);
      animateSteps(res.steps);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Shock demo failed');
    } finally {
      setLoading(false);
    }
  };

  const submitCustom = async () => {
    if (!customText.trim() || !customSource.trim()) {
      setError('Text and source label are required');
      return;
    }
    setLoading(true);
    setError(null);
    setResult(null);
    setActiveStep(0);
    try {
      const res = await api.feed({
        text: customText,
        source_label: customSource,
        url: customUrl || undefined,
        declared_type: customDeclaredType,
      });
      setResult(res);
      animateSteps(res.steps);
      setShowCustom(false);
      setCustomText('');
      setCustomSource('');
      setCustomUrl('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Feed submission failed');
    } finally {
      setLoading(false);
    }
  };

  const animateSteps = (stepList: string[]) => {
    let i = 0;
    const interval = setInterval(() => {
      if (i < steps.length) {
        setActiveStep(i);
        i++;
      } else {
        clearInterval(interval);
        setActiveStep(steps.length);
      }
    }, 1500);
  };

  const resetFeed = async () => {
    setLoading(true);
    try {
      await api.resetFeed();
      setResult(null);
      setActiveStep(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Reset failed');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Live Console</h1>
          <p className="text-gray-600">Judge-facing console — submit feed items, trigger demo shocks, watch re-analysis in real-time</p>
        </div>
        <button onClick={resetFeed} disabled={loading} className="btn-danger">
          <Trash2 className="h-4 w-4 mr-2" />
          Reset Live Feed
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="card">
            <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <Terminal className="h-5 w-5" />
              Progress
            </h2>
            <div className="space-y-3">
              {steps.map((step, i) => (
                <div key={step.id} className={`flex items-center gap-3 p-3 rounded-lg transition-all ${
                  i < activeStep ? 'bg-success-50 border border-success-200' :
                  i === activeStep ? 'bg-primary-50 border border-primary-200 animate-pulse' :
                  'bg-gray-50 border border-gray-200'
                }`}>
                  <div className={`flex items-center justify-center w-8 h-8 rounded-full text-xs font-medium ${
                    i < activeStep ? 'bg-success-600 text-white' :
                    i === activeStep ? 'bg-primary-600 text-white' :
                    'bg-gray-200 text-gray-500'
                  }`}>
                    {i < activeStep ? <CheckCircle className="h-4 w-4" /> : <span>{i + 1}</span>}
                  </div>
                  <div className="flex-1">
                    <div className="flex items-center gap-2">
                      <step.icon className={`h-4 w-4 ${i < activeStep ? 'text-success-600' : i === activeStep ? 'text-primary-600' : 'text-gray-400'}`} />
                      <span className={`font-medium ${i < activeStep ? 'text-success-700' : i === activeStep ? 'text-primary-700' : 'text-gray-600'}`}>
                        {step.label}
                      </span>
                    </div>
                    {i === activeStep && <Loader2 className="h-5 w-5 animate-spin text-primary-600" />}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {result && (
            <div className="card">
              <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
                {result.fixture ? (
                  <>
                    <Zap className="h-5 w-5 text-warning-600" />
                    Demo Shock: {result.fixture} ({result.note})
                  </>
                ) : (
                  <>
                    <CheckCircle className="h-5 w-5 text-success-600" />
                    Custom Feed Result
                  </>
                )}
              </h2>
              
              <div className="space-y-4">
                <div className="p-3 rounded-lg" style={{ 
                  backgroundColor: result.verdict?.verdict === 'rejected' ? '#fef2f2' : 
                                 result.verdict?.verdict === 'unverified' ? '#fffbeb' : '#f0fdf4',
                  borderColor: result.verdict?.verdict === 'rejected' ? '#fecaca' : 
                               result.verdict?.verdict === 'unverified' ? '#fde68a' : '#bbf7d0',
                }}>
                  <div className="flex items-center gap-3 mb-2">
                    <span className={`badge ${result.verdict?.verdict === 'rejected' ? 'badge-danger' : result.verdict?.verdict === 'unverified' ? 'badge-warning' : 'badge-success'}`}>
                      {result.verdict?.verdict || 'unknown'}
                    </span>
                    <span className={`trust-badge ${trustClass(result.verdict?.effective_trust || 1)}`}>
                      {trustLabel(result.verdict?.effective_trust || 1)}
                    </span>
                    {result.verdict?.injection && <span className="badge badge-danger">Injection</span>}
                  </div>
                  <div className="text-sm text-gray-700">
                    <p><strong>Event Type:</strong> {result.event_type}</p>
                    <p><strong>Reason:</strong> {result.verdict?.reasons?.join(', ') || 'N/A'}</p>
                    {result.blocked_reason && <p className="text-danger-600"><strong>Blocked:</strong> {result.blocked_reason}</p>}
                  </div>
                </div>

                {result.affected?.length > 0 && (
                  <div>
                    <h4 className="font-medium text-gray-900 mb-2">Affected Companies</h4>
                    <div className="flex flex-wrap gap-2">
                      {result.affected.map((t: string) => (
                        <span key={t} className="badge badge-primary">{t.replace('.NS', '')}</span>
                      ))}
                    </div>
                  </div>
                )}

                {result.diff?.length > 0 && (
                  <div>
                    <h4 className="font-medium text-gray-900 mb-2">Before → After</h4>
                    <div className="overflow-x-auto">
                      <table className="table w-full text-sm">
                        <thead>
                          <tr>
                            <th>Company</th>
                            <th>P Before</th>
                            <th>P After</th>
                            <th>Δ Prob</th>
                            <th>W Before</th>
                            <th>W After</th>
                            <th>Why</th>
                          </tr>
                        </thead>
                        <tbody>
                          {result.diff.map((d: any, i: number) => (
                            <tr key={i}>
                              <td className="font-medium">{d.company?.replace?.('.NS', '') || d.company}</td>
                              <td>{formatPercent(d.p_before || 0)}</td>
                              <td>{formatPercent(d.p_after || 0)}</td>
                              <td className="font-mono" style={{ color: (d.p_after - d.p_before) >= 0 ? '#16a34a' : '#dc2626' }}>
                                {(d.p_after - d.p_before) >= 0 ? '+' : ''}{formatPercent((d.p_after || 0) - (d.p_before || 0))}
                              </td>
                              <td>{formatPercent(d.weight_before || 0)}</td>
                              <td>{formatPercent(d.weight_after || 0)}</td>
                              <td className="text-gray-600 max-w-xs truncate">{d.why}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Submit Custom Feed Item</h2>
          <button 
            onClick={() => setShowCustom(!showCustom)} 
            className="btn-secondary mb-4"
          >
            {showCustom ? 'Hide Form' : 'Show Form'}
          </button>
          {showCustom && (
            <div className="space-y-4">
              <div>
                <label className="label">Source Label *</label>
                <input
                  type="text"
                  value={customSource}
                  onChange={(e) => setCustomSource(e.target.value)}
                  placeholder="e.g., Reuters, Twitter @user, Company Filing"
                  className="input"
                />
              </div>
              <div>
                <label className="label">URL (optional)</label>
                <input
                  type="url"
                  value={customUrl}
                  onChange={(e) => setCustomUrl(e.target.value)}
                  placeholder="https://example.com/article"
                  className="input"
                />
              </div>
              <div>
                <label className="label">Declared Type (optional)</label>
                <select value={customDeclaredType} onChange={(e) => setCustomDeclaredType(e.target.value)} className="input">
                  <option value="live_feed">Live Feed</option>
                  <option value="filing">Filing</option>
                  <option value="news">News</option>
                  <option value="social">Social Media</option>
                  <option value="official">Official</option>
                </select>
              </div>
              <div>
                <label className="label">Feed Text *</label>
                <textarea
                  value={customText}
                  onChange={(e) => setCustomText(e.target.value)}
                  rows={6}
                  placeholder="Paste market news, filing excerpt, or any text to analyze..."
                  className="input font-mono text-sm"
                />
              </div>
              <button 
                onClick={submitCustom} 
                disabled={loading || !customText.trim() || !customSource.trim()}
                className="btn-primary"
              >
                {loading ? <Loader2 className="h-4 w-4 mr-2 animate-spin" /> : <Send className="h-4 w-4 mr-2" />}
                Submit for Analysis
              </button>
            </div>
          )}
        </div>
      </div>

      <div className="space-y-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Demo Shocks</h2>
          <p className="text-sm text-gray-600 mb-4">Pre-loaded synthetic fixtures for judge demo. All clearly marked SYNTHETIC.</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
            {demoShocks.map((shock) => (
              <button
                key={shock.kind}
                onClick={() => runShock(shock.kind)}
                disabled={loading}
                className="p-4 border-2 border-gray-200 rounded-lg hover:border-primary-500 hover:bg-primary-50 transition-colors text-left"
              >
                <div className="flex items-center gap-3 mb-2">
                  <shock.icon className="h-6 w-6 text-primary-600" />
                  <div>
                    <p className="font-semibold text-gray-900">{shock.label}</p>
                    <p className="text-sm text-gray-500">{shock.desc}</p>
                  </div>
                </div>
                <span className="badge badge-warning">SYNTHETIC</span>
              </button>
            ))}
          </div>
        </div>

        <div className="card bg-gray-50">
          <h3 className="font-semibold text-gray-900 mb-3">Event Type Reference</h3>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
            <div className="p-3 bg-white rounded border">
              <p className="font-medium text-gray-900">rate_hike / rate_cut</p>
              <p className="text-gray-600">RBI repo rate changes. Affects Banks, NBFCs, Rate-sensitive sectors.</p>
            </div>
            <div className="p-3 bg-white rounded border">
              <p className="font-medium text-gray-900">inflation</p>
              <p className="text-gray-600">CPI/WPI releases. Affects Consumption, FMCG, Rate-sensitive.</p>
            </div>
            <div className="p-3 bg-white rounded border">
              <p className="font-medium text-gray-900">regulatory</p>
              <p className="text-gray-600">SEBI/RBI circulars, guidelines. Sector-specific impacts.</p>
            </div>
            <div className="p-3 bg-white rounded border">
              <p className="font-medium text-gray-900">company_specific</p>
              <p className="text-gray-600">Earnings, M&A, management changes. Single-ticker focus.</p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function formatPercent(value: number): string {
  return `${(value * 100).toFixed(1)}%`;
}