'use client';

import { useEffect, useState } from 'react';
import { Shield, Database, Brain, Bot, AlertTriangle, FileText, Globe, Zap, CheckCircle, XCircle } from 'lucide-react';
import { api } from '@/lib/api';

interface DisclosuresData {
  position_limit: number;
  sector_limit: number;
  min_cash: number;
  max_drawdown_limit: number;
  disclaimer: string;
  data_sources: string[];
  models_used: string[];
  ai_assistants_used: string[];
}

export default function DisclosuresPage() {
  const [disclosures, setDisclosures] = useState<DisclosuresData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const data = await api.disclosures();
        setDisclosures(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load disclosures');
      } finally {
        setLoading(false);
      }
    };
    loadData();
  }, []);

  if (loading) {
    return (
      <div className="flex justify-center items-center h-64">
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary-500 border-t-transparent"></div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="card text-center">
        <AlertTriangle className="h-12 w-12 text-danger-500 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load disclosures</h2>
        <p className="text-gray-600 mb-4">{error}</p>
      </div>
    );
  }

  if (!disclosures) return null;

  const evidenceCode = '&lt;evidence id="..." trust="N"&gt;...&lt;/evidence&gt;';

  return (
    <div className="space-y-6 max-w-4xl">
      <div>
        <h1 className="text-3xl font-bold text-gray-900">Disclosures</h1>
        <p className="text-gray-600">Key parameters, data sources, models, and disclaimers</p>
      </div>

      <div className="card bg-warning-50 border-warning-200">
        <h2 className="text-xl font-semibold text-warning-800 mb-3 flex items-center gap-2">
          <AlertTriangle className="h-6 w-6" />
          Disclaimer
        </h2>
        <div className="prose prose-sm text-warning-700 whitespace-pre-wrap">
          {disclosures.disclaimer}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Shield className="h-5 w-5" />
            Risk Limits
          </h2>
          <dl className="space-y-4">
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <dt className="text-gray-500">Maximum Position Size</dt>
              <dd className="font-bold text-gray-900">{(disclosures.position_limit * 100).toFixed(0)}%</dd>
            </div>
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <dt className="text-gray-500">Maximum Sector Exposure</dt>
              <dd className="font-bold text-gray-900">{(disclosures.sector_limit * 100).toFixed(0)}%</dd>
            </div>
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <dt className="text-gray-500">Minimum Cash Reserve</dt>
              <dd className="font-bold text-gray-900">{(disclosures.min_cash * 100).toFixed(0)}%</dd>
            </div>
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <dt className="text-gray-500">Maximum Drawdown Limit</dt>
              <dd className="font-bold text-gray-900">{(disclosures.max_drawdown_limit * 100).toFixed(0)}%</dd>
            </div>
          </dl>
          
          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <p className="text-sm text-gray-600">
              Portfolio construction enforces these limits at every rebalance. 
              Sector caps absorb excess into cash (no re-normalization). 
              Stress test scales equity if worst-case loss exceeds drawdown limit.
            </p>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Database className="h-5 w-5" />
            Data Sources
          </h2>
          <div className="space-y-2">
            {disclosures.data_sources.map((source, i) => (
              <div key={i} className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg">
                <Globe className="h-5 w-5 text-primary-600 mt-0.5 flex-shrink-0" />
                <p className="text-sm text-gray-700">{source}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <p className="text-sm text-gray-600">
              <strong>Note:</strong> All market data from aggregators (yfinance, news RSS) may lag or contain errors. 
              Manual PDFs (filings, transcripts, RBI/CPI releases) are primary sources (trust tier 3). 
              Synthetic red-team fixtures are clearly labelled and never mixed with real data.
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Brain className="h-5 w-5" />
            Models Used
          </h2>
          <div className="space-y-3">
            {disclosures.models_used.map((model, i) => (
              <div key={i} className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg">
                <Bot className="h-5 w-5 text-primary-600 mt-0.5 flex-shrink-0" />
                <p className="text-sm text-gray-700">{model}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <p className="text-sm text-gray-600">
              <strong>Access Policy:</strong> All LLM calls go through a single gateway (app/llm.py) with cache-first, 
              rate limiting (3 concurrent, 10 RPM for Gemini), and local fallback. 
              No other file imports model SDKs or contains model names.
            </p>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Bot className="h-5 w-5" />
            AI Coding Assistants Used
          </h2>
          <div className="space-y-3">
            {disclosures.ai_assistants_used.map((assistant, i) => (
              <div key={i} className="flex items-center gap-3 p-3 bg-gray-50 rounded-lg">
                <CheckCircle className="h-5 w-5 text-success-600 flex-shrink-0" />
                <p className="text-sm text-gray-700">{assistant}</p>
              </div>
            ))}
          </div>
          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <p className="text-sm text-gray-600">
              This project was built with the assistance of AI coding agents (OpenCode, Claude). 
              All code was written fresh for this hackathon per competition rules.
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <FileText className="h-5 w-5" />
            Safety Design Summary
          </h2>
          <div className="space-y-4">
            <div className="flex items-start gap-3 p-3 bg-success-50 rounded-lg border border-success-200">
              <CheckCircle className="h-5 w-5 text-success-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="font-medium text-success-800">Three-Layer Firewall</p>
                <p className="text-sm text-success-700">
                  Layer 1: Regex patterns (14 injection patterns, hidden text detection). 
                  Layer 2: LLM classifier (batch, fail-closed). 
                  Layer 3: Evidence wrapping with <code className="bg-white/50 px-1 rounded">{evidenceCode}</code>.
                </p>
              </div>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-primary-50 rounded-lg border border-primary-200">
              <Shield className="h-5 w-5 text-primary-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="font-medium text-primary-800">Trust Tiers &amp; Corroboration</p>
                <p className="text-sm text-primary-700">
                  Tier 3 (Official filings, RBI/SEBI), Tier 2 (Aggregators: yfinance, news RSS), Tier 1 (Unverified). 
                  Severe claims need Tier 3 OR 2×Tier 2. Coordinated hype detection (≥3 near-dupes in 24h).
                </p>
              </div>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-warning-50 rounded-lg border border-warning-200">
              <Zap className="h-5 w-5 text-warning-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="font-medium text-warning-800">Citation Verifier (5 Checks)</p>
                <p className="text-sm text-warning-700">
                  A) Chunk allowed &amp; not future-dated. B) Quote exists (≥4 words, character-for-character). 
                  C) Numbers match (with tolerance). D) Entailment via batched LLM (no outside knowledge). 
                  E) Calc claims recomputed from price tables.
                </p>
              </div>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg border border-gray-200">
              <XCircle className="h-5 w-5 text-gray-600 mt-0.5 flex-shrink-0" />
              <div>
                <p className="font-medium text-gray-800">Fail-Closed Design</p>
                <p className="text-sm text-gray-700">
                  Any scanner error → quarantine. Unverified/rejected items excluded from forecast evidence. 
                  Quarantined chunks never reach search results. UI shows blocked panel with reasons.
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Zap className="h-5 w-5" />
            Forecast Method &amp; Measured Baseline
          </h2>
          <div className="space-y-4">
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="font-medium text-gray-900 mb-2">Quantitative Baseline</p>
              <ul className="list-disc list-inside text-sm text-gray-700 space-y-1">
                <li>Features: ret_5d, ret_20d, ret_60d, rel_20d, rel_60d, vol_20d, vol_60d, dist_52w_high, volume_z_20d, beta_60d</li>
                <li>Model: LogisticRegression (L2, standardized), walk-forward purged split (train/val/test = 5y/6m/6m)</li>
                <li>Shrinkage: λ ∈ {"{0, .25, .5, .75, 1}"} chosen on validation to minimize Brier</li>
                <li>If model doesn't beat base rate on validation → λ = 0 (honest "no edge")</li>
              </ul>
            </div>
            
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="font-medium text-gray-900 mb-2">LLM Nudge</p>
              <ul className="list-disc list-inside text-sm text-gray-700 space-y-1">
                <li>Three parallel agents (Bull, Bear, Risk) + Judge (pro tier when available)</li>
                <li>Evidence-wrapped, schema-constrained, temperature 0</li>
                <li>Nudge clipped to ±0.10; &lt;2 supporting claims → nudge = 0</li>
                <li>Thesis sentences without valid claim IDs dropped; empty thesis → insufficient_evidence</li>
              </ul>
            </div>
            
            <div className="p-3 bg-warning-50 border border-warning-200 rounded-lg">
              <p className="font-medium text-warning-800 mb-2">Honest Reporting</p>
              <ul className="list-disc list-inside text-sm text-warning-700 space-y-1">
                <li>Baseline Brier, AUC, reliability table published exactly as measured</li>
                <li>If model doesn't beat base rate, λ = 0 and we say so</li>
                <li>Confidence labels: "low" or "medium" only — never "high"</li>
                <li>20-day relative return signal is weak; expect ~50/50 baseline</li>
              </ul>
            </div>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <AlertTriangle className="h-5 w-5" />
            Known Limitations &amp; Honest Caveats
          </h2>
          <div className="space-y-3">
            <div className="flex items-start gap-3 p-3 bg-danger-50 rounded-lg border border-danger-200">
              <XCircle className="h-5 w-5 text-danger-600 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-danger-700">
                <strong>Weak 20-day signal:</strong> Relative return over 20 trading days has low predictive power. 
                Baseline only slightly better than 50/50. Do not rely for trading decisions.
              </p>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-warning-50 rounded-lg border border-warning-200">
              <Zap className="h-5 w-5 text-warning-600 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-warning-700">
                <strong>Aggregator data lag:</strong> yfinance and news RSS may lag official sources by hours/days. 
                Financial statements from yfinance are unofficial and may differ from filed reports.
              </p>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-primary-50 rounded-lg border border-primary-200">
              <FileText className="h-5 w-5 text-primary-600 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-primary-700">
                <strong>Unofficial price source:</strong> yfinance scrapes Yahoo Finance — no SLA, may rate-limit or return errors. 
                Used for research only, not production trading.
              </p>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-gray-50 rounded-lg border border-gray-200">
              <FileText className="h-5 w-5 text-gray-600 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-gray-700">
                <strong>Synthetic red-team fixtures:</strong> All demo shocks (rate_hike, fake_fraud, poisoned) are SYNTHETIC and clearly labelled. 
                Never mixed with real market data or used in baseline training.
              </p>
            </div>
            
            <div className="flex items-start gap-3 p-3 bg-success-50 rounded-lg border border-success-200">
              <CheckCircle className="h-5 w-5 text-success-600 mt-0.5 flex-shrink-0" />
              <p className="text-sm text-success-700">
                <strong>Paper trading only:</strong> No brokerage connections, no real orders, no "buy now" language, 
                no promised returns. Education, not advice. Risk disclosure on every output.
              </p>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}