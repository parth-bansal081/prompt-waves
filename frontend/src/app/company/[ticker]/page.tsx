'use client';

import { useEffect, useState } from 'react';
import { useParams } from 'next/navigation';
import Link from 'next/link';
import { TrendingUp, TrendingDown, Minus, ExternalLink, FileText, AlertTriangle, XCircle, Loader2, Sparkles, Brain, Shield } from 'lucide-react';
import { api } from '@/lib/api';
import type { CompanyEvidence } from '@/lib/api';
import { formatPercent, directionLabel, directionClass, trustLabel, getSectorColor } from '@/lib/utils';

interface ForecastData {
  forecast: any;
  evidence: CompanyEvidence[];
  evidence_warning: string | null;
  price_series: Array<{ date: string; close: number }>;
  nifty_series: Array<{ date: string; close: number }>;
  rejected_claims: number;
  baseline_metrics: any;
  disclaimer: string;
}

export default function CompanyPage() {
  const params = useParams();
  const ticker = params.ticker as string;
  
  const [data, setData] = useState<ForecastData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [citationDrawer, setCitationDrawer] = useState<{
    open: boolean;
    evidence: CompanyEvidence | null;
    document: Awaited<ReturnType<typeof api.document>> | null;
    loading: boolean;
    error: string | null;
  }>({ open: false, evidence: null, document: null, loading: false, error: null });
  const [reanalyzing, setReanalyzing] = useState(false);

  useEffect(() => {
    const loadData = async () => {
      try {
        const result = await api.company(ticker);
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load company data');
      } finally {
        setLoading(false);
      }
    };
    loadData();
  }, [ticker]);

  const handleReanalyze = async () => {
    setReanalyzing(true);
    try {
      await api.analyze(ticker);
      setData(await api.company(ticker));
    } catch (err) {
      alert('Re-analysis failed: ' + (err instanceof Error ? err.message : 'Unknown error'));
    } finally {
      setReanalyzing(false);
    }
  };

  const openCitation = async (evidence: CompanyEvidence) => {
    setCitationDrawer({
      open: true,
      evidence,
      document: null,
      loading: evidence.citation.kind === 'doc',
      error: null,
    });

    if (evidence.citation.kind !== 'doc' || !evidence.citation.doc_id) return;

    try {
      const document = await api.document(
        evidence.citation.doc_id,
        evidence.citation.match_start ?? evidence.citation.start,
        evidence.citation.match_end ?? evidence.citation.end,
      );
      setCitationDrawer((current) => current.evidence?.claim_id === evidence.claim_id
        ? { ...current, document, loading: false }
        : current);
    } catch (err) {
      setCitationDrawer((current) => current.evidence?.claim_id === evidence.claim_id
        ? {
            ...current,
            loading: false,
            error: err instanceof Error ? err.message : 'Failed to load source document',
          }
        : current);
    }
  };

  const closeCitation = () => setCitationDrawer({
    open: false,
    evidence: null,
    document: null,
    loading: false,
    error: null,
  });

  if (loading) {
    return (
      <div className="flex justify-center items-center h-64">
        <Loader2 className="h-12 w-12 animate-spin text-primary-600" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="card text-center">
        <AlertTriangle className="h-12 w-12 text-danger-500 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load company</h2>
        <p className="text-gray-600 mb-4">{error}</p>
        <Link href="/" className="btn-primary">Back to Dashboard</Link>
      </div>
    );
  }

  if (!data) return null;

  const { forecast, evidence, evidence_warning, price_series, nifty_series, rejected_claims, disclaimer } = data;
  const pFinal = forecast.p_final || 0.5;
  const direction = forecast.direction || 'no_edge';
  const evidenceById = new Map<string, CompanyEvidence>(
    evidence.map((item) => [item.claim_id, item]),
  );

  const DirectionIcon = direction === 'likely_outperform' ? TrendingUp : direction === 'likely_underperform' ? TrendingDown : Minus;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Link href="/" className="text-primary-600 hover:underline text-sm mb-2 inline-block">
            ← Back to Dashboard
          </Link>
          <div className="flex items-center gap-3">
            <h1 className="text-2xl font-bold text-gray-900">
              {forecast.company?.replace('.NS', '')} ({forecast.company})
            </h1>
            <span 
              className="inline-block px-3 py-1 rounded-full text-sm font-medium"
              style={{ backgroundColor: getSectorColor(data.forecast?.sector || '') + '20', color: getSectorColor(data.forecast?.sector || '') }}
            >
              {data.forecast?.sector || 'Unknown'}
            </span>
          </div>
          <p className="text-sm text-gray-500 mt-1">20 trading days vs Nifty 50 · Paper trading only</p>
        </div>
        <div className="flex gap-2">
          <button onClick={handleReanalyze} disabled={reanalyzing} className="btn-primary">
            <Sparkles className="h-4 w-4 mr-2" />
            Re-analyze
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {evidence_warning && (
            <div role="alert" className="card border-warning-300 bg-warning-50 text-warning-800">
              <p className="flex items-start gap-2 text-sm">
                <AlertTriangle className="h-5 w-5 shrink-0" />
                <span>{evidence_warning}</span>
              </p>
            </div>
          )}

          <div className="card">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-900">Probability Gauge</h2>
              <span className={`direction-chip ${directionClass(direction)}`}>
                <DirectionIcon className="h-3 w-3 mr-1" />
                {directionLabel(direction)}
              </span>
            </div>
            
            <div className="relative h-32">
              <div className="absolute inset-0 flex items-center justify-center">
                <div className="w-48 h-48 relative">
                  <svg className="w-full h-full transform -rotate-90">
                    <circle
                      cx="96" cy="96" r="88"
                      fill="none" stroke="#e5e7eb" strokeWidth="12"
                    />
                    <circle
                      cx="96" cy="96" r="88"
                      fill="none"
                      stroke={direction === 'likely_outperform' ? '#22c55e' : direction === 'likely_underperform' ? '#ef4444' : '#64748b'}
                      strokeWidth="12"
                      strokeLinecap="round"
                      strokeDasharray={`${(pFinal * 100).toFixed(1)} 100`}
                      className="transition-all duration-1000"
                    />
                  </svg>
                  <div className="absolute inset-0 flex items-center justify-center flex-col">
                    <span className="text-prob font-mono" style={{ color: direction === 'likely_outperform' ? '#16a34a' : direction === 'likely_underperform' ? '#dc2626' : '#475569' }}>
                      {formatPercent(pFinal)}
                    </span>
                    <span className="text-xs text-gray-500">vs Nifty 50</span>
                  </div>
                </div>
              </div>
            </div>
            
            <div className="grid grid-cols-3 mt-4 text-center">
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Baseline</p>
                <p className="font-semibold text-gray-900">{formatPercent(forecast.p_baseline || 0.5)}</p>
              </div>
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Nudge</p>
                <p className="font-semibold" style={{ color: (forecast.nudge || 0) >= 0 ? '#16a34a' : '#dc2626' }}>
                  {(forecast.nudge || 0) >= 0 ? '+' : ''}{formatPercent(forecast.nudge || 0)}
                </p>
              </div>
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Confidence</p>
                <p className="font-semibold text-gray-900 capitalize">{forecast.confidence_label || 'low'}</p>
              </div>
            </div>
          </div>

          <div className="card bg-success-50 border-success-200">
            <h3 className="font-semibold text-success-800 mb-3 flex items-center gap-2">
              <Brain className="h-5 w-5" />
              Plain-Language Explanation
            </h3>
            <div className="prose prose-sm max-w-none text-success-700">
              {forecast.thesis ? forecast.thesis.split(' ').map((word: string, i: number) => {
                const match = word.match(/\[(cl_[^\]]+)\]/);
                if (match) {
                  const sourceEvidence = evidenceById.get(match[1]);
                  return (
                    <span key={i} className="inline-flex items-center gap-1">
                      {word.replace(match[0], '')} 
                      {sourceEvidence ? (
                        <button
                          type="button"
                          className="citation-chip cursor-pointer"
                          onClick={() => openCitation(sourceEvidence)}
                        >
                          {match[0].replace('[', '').replace(']', '')}
                        </button>
                      ) : null}
                    </span>
                  );
                }
                return <span key={i}>{word} </span>;
              }) : <p className="text-gray-500">Limited verified evidence available for a directional thesis.</p>}
            </div>
          </div>

          <div className="card">
            <h3 className="font-semibold text-gray-900 mb-4">Thesis with Citations</h3>
            <div className="prose prose-sm max-w-none text-gray-700">
              {forecast.thesis ? forecast.thesis.split(' ').map((word: string, i: number) => {
                const match = word.match(/\[(cl_[^\]]+)\]/);
                if (match) {
                  const sourceEvidence = evidenceById.get(match[1]);
                  return (
                    <span key={i} className="inline-flex items-center gap-1">
                      {word.replace(match[0], '')} 
                      {sourceEvidence ? (
                        <button
                          type="button"
                          className="citation-chip cursor-pointer"
                          onClick={() => openCitation(sourceEvidence)}
                        >
                          {match[0].replace('[', '').replace(']', '')}
                        </button>
                      ) : null}
                    </span>
                  );
                }
                return <span key={i}>{word} </span>;
              }) : <p className="text-gray-500">No thesis available.</p>}
            </div>
            
            {evidence.length > 0 && (
              <div className="mt-4 pt-4 border-t border-gray-200">
                <h4 className="font-medium text-gray-900 mb-2">Supporting Claims ({evidence.length})</h4>
                <div className="flex flex-wrap gap-2">
                  {evidence.map((item) => (
                    <button
                      type="button"
                      key={item.claim_id}
                      className="citation-chip bg-primary-50 text-primary-700"
                      onClick={() => openCitation(item)}
                    >
                      {item.claim_id}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <div className="card">
              <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2 text-success-700">
                <TrendingUp className="h-4 w-4" /> Bull Case
              </h4>
              <div className="text-sm text-gray-700 space-y-2">
                {forecast.thesis && forecast.thesis.includes('outperform') ? (
                  <p>{forecast.thesis}</p>
                ) : (
                  <p className="text-gray-500">Bull arguments derived from positive verified claims supporting outperformance.</p>
                )}
              </div>
            </div>
            <div className="card">
              <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2 text-danger-700">
                <TrendingDown className="h-4 w-4" /> Bear Case
              </h4>
              <div className="text-sm text-gray-700 space-y-2">
                <p className="text-gray-500">Bear arguments derived from negative verified claims or missing evidence.</p>
              </div>
            </div>
            <div className="card">
              <h4 className="font-semibold text-gray-900 mb-3 flex items-center gap-2 text-warning-700">
                <Shield className="h-4 w-4" /> Risks
              </h4>
              <div className="text-sm text-gray-700 space-y-2">
                {(forecast.risks || []).length > 0 ? (
                  <ul className="list-disc list-inside space-y-1">
                    {(forecast.risks || []).map((risk: string, i: number) => (
                      <li key={i}>{risk}</li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-gray-500">Key risks will appear here based on verified evidence gaps.</p>
                )}
              </div>
            </div>
          </div>

          <div className="card">
            <h3 className="font-semibold text-gray-900 mb-4">Price vs Nifty 50 (1 Year)</h3>
            <div className="h-80">
              <PriceChart priceSeries={price_series} niftySeries={nifty_series} />
            </div>
          </div>

          <div className="card">
            <h3 className="font-semibold text-gray-900 mb-4 flex items-center gap-2">
              <FileText className="h-5 w-5" /> Evidence List
            </h3>
            <div className="space-y-3">
              {evidence.length > 0 ? (
                evidence.map((item) => (
                  <div key={item.claim_id} className="p-3 bg-gray-50 rounded-lg border border-gray-200">
                    <div className="flex items-start justify-between gap-3">
                      <p className="font-medium text-sm text-gray-900">{item.text}</p>
                      <button
                        type="button"
                        onClick={() => openCitation(item)}
                        className="shrink-0 text-primary-600 hover:underline text-sm"
                      >
                        {item.citation.kind === 'calc' ? 'View calculation' : 'View source'}
                      </button>
                    </div>
                    <blockquote className="mt-2 border-l-2 border-gray-300 pl-3 text-sm text-gray-600">
                      “{item.citation.quote || item.text}”
                    </blockquote>
                    <p className="text-xs text-gray-500 mt-2">
                      {item.source_name || item.title || 'Source unavailable'}
                      {item.published_at ? ` · ${item.published_at}` : ''}
                      {' · '}
                      {item.citation.kind === 'calc'
                        ? 'Calculated from price history'
                        : `Trust: ${trustLabel(item.trust)}`}
                    </p>
                    {item.url && (
                      <a
                        href={item.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="mt-1 inline-flex items-center gap-1 text-xs text-primary-600 hover:underline"
                      >
                        Open original source <ExternalLink className="h-3 w-3" />
                      </a>
                    )}
                  </div>
                ))
              ) : (
                <p className="text-gray-500 text-center py-8">
                  No verified company evidence is attached to this result. The displayed probability is a historical price-only baseline, not a document-supported forecast.
                </p>
              )}
            </div>
          </div>
        </div>

        <div className="lg:col-span-1 space-y-6">
          <div className="card">
            <h3 className="font-semibold text-gray-900 mb-4">Key Metrics</h3>
            <dl className="space-y-3 text-sm">
              <div className="flex justify-between">
                <dt className="text-gray-500">Baseline Probability</dt>
                <dd className="font-medium text-gray-900">{formatPercent(forecast.p_baseline || 0.5)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">LLM Nudge</dt>
                <dd className="font-medium" style={{ color: (forecast.nudge || 0) >= 0 ? '#16a34a' : '#dc2626' }}>
                  {(forecast.nudge || 0) >= 0 ? '+' : ''}{formatPercent(forecast.nudge || 0)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Final Probability</dt>
                <dd className="font-bold text-gray-900 text-lg">{formatPercent(pFinal)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Direction</dt>
                <dd className="font-medium">{directionLabel(direction)}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Status</dt>
                <dd className="font-medium capitalize">{forecast.status?.replace('_', ' ')}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Evidence Count</dt>
                <dd className="font-medium text-gray-900">{evidence.length}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Rejected Claims</dt>
                <dd className="font-medium text-danger-600">{rejected_claims}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Baseline Brier</dt>
                <dd className="font-mono text-gray-900">{data.baseline_metrics?.brier?.toFixed(4) || 'N/A'}</dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-gray-500">Baseline AUC</dt>
                <dd className="font-mono text-gray-900">{data.baseline_metrics?.auc?.toFixed(4) || 'N/A'}</dd>
              </div>
            </dl>
          </div>

          <div className="card bg-warning-50 border-warning-200">
            <h4 className="font-semibold text-warning-800 mb-2 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4" />
              Disclaimer
            </h4>
            <p className="text-sm text-warning-700">{disclaimer}</p>
          </div>
        </div>
      </div>

      {citationDrawer.open && citationDrawer.evidence && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          onClick={closeCitation}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="evidence-dialog-title"
            className="relative max-h-[85vh] w-full max-w-2xl overflow-y-auto rounded-xl bg-white p-6 shadow-xl"
            onClick={(event) => event.stopPropagation()}
          >
            <button
              type="button"
              onClick={closeCitation}
              aria-label="Close evidence details"
              className="absolute right-4 top-4 text-gray-500 hover:text-gray-800"
            >
              <XCircle className="h-5 w-5" />
            </button>
            <h2 id="evidence-dialog-title" className="mb-1 pr-8 text-lg font-semibold text-gray-900">
              Evidence source
            </h2>
            <p className="text-sm text-gray-500">
              {citationDrawer.evidence.source_name || citationDrawer.evidence.title}
              {citationDrawer.evidence.published_at ? ` · ${citationDrawer.evidence.published_at}` : ''}
            </p>
            <p className="mt-4 font-medium text-gray-900">{citationDrawer.evidence.text}</p>

            {citationDrawer.evidence.citation.kind === 'calc' ? (
              <div className="mt-4 rounded-lg bg-gray-50 p-4 text-sm text-gray-700">
                <p><strong>Formula:</strong> {citationDrawer.evidence.citation.formula || 'Not recorded'}</p>
                <p><strong>Value:</strong> {citationDrawer.evidence.citation.value ?? 'Not recorded'}</p>
                <p><strong>Data:</strong> {citationDrawer.evidence.citation.table || 'Historical price data'}</p>
                <p>
                  <strong>Period:</strong>{' '}
                  {citationDrawer.evidence.citation.date_from || '—'} to {citationDrawer.evidence.citation.date_to || '—'}
                </p>
              </div>
            ) : (
              <div className="mt-4">
                {citationDrawer.loading && <p className="text-sm text-gray-500">Loading source document…</p>}
                {citationDrawer.error && <p role="alert" className="text-sm text-danger-700">{citationDrawer.error}</p>}
                <blockquote className="rounded-lg border-l-4 border-primary-500 bg-primary-50 p-4 text-sm text-gray-800">
                  {citationDrawer.evidence.citation.quote || citationDrawer.document?.highlighted || 'No source quote is available.'}
                </blockquote>
                {(citationDrawer.document?.url || citationDrawer.evidence.url) && (
                  <a
                    href={citationDrawer.document?.url || citationDrawer.evidence.url || undefined}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="mt-3 inline-flex items-center gap-1 text-sm text-primary-600 hover:underline"
                  >
                    Open original document <ExternalLink className="h-4 w-4" />
                  </a>
                )}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

function PriceChart({ priceSeries, niftySeries }: { priceSeries: Array<{ date: string; close: number }>; niftySeries: Array<{ date: string; close: number }> }) {
  if (!priceSeries.length || !niftySeries.length) {
    return <div className="h-full flex items-center justify-center text-gray-500">No price data available</div>;
  }

  const normalizedPrice = priceSeries.map(p => ({ date: p.date, value: p.close }));
  const normalizedNifty = niftySeries.map(n => ({ date: n.date, value: n.close }));

  const priceMin = Math.min(...normalizedPrice.map(p => p.value));
  const priceMax = Math.max(...normalizedPrice.map(p => p.value));
  const niftyMin = Math.min(...normalizedNifty.map(n => n.value));
  const niftyMax = Math.max(...normalizedNifty.map(n => n.value));

  const minVal = Math.min(priceMin, niftyMin) * 0.98;
  const maxVal = Math.max(priceMax, niftyMax) * 1.02;

  return (
    <svg viewBox="0 0 800 300" className="w-full h-full" preserveAspectRatio="none">
      <defs>
        <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#0ea5e9" stopOpacity="0.3" />
          <stop offset="100%" stopColor="#0ea5e9" stopOpacity="0" />
        </linearGradient>
        <linearGradient id="niftyGradient" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#64748b" stopOpacity="0.2" />
          <stop offset="100%" stopColor="#64748b" stopOpacity="0" />
        </linearGradient>
      </defs>
      
      <rect x="50" y="20" width="700" height="240" fill="none" stroke="#e2e8f0" strokeWidth="0.5" />
      
      <path
        d={normalizedPrice.map((p, i) => {
          const x = 50 + (i / (normalizedPrice.length - 1)) * 700;
          const y = 260 - ((p.value - minVal) / (maxVal - minVal)) * 240;
          return `${i === 0 ? 'M' : 'L'} ${x} ${y}`;
        }).join(' ')}
        fill="none"
        stroke="#0ea5e9"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      
      <path
        d={normalizedNifty.map((n, i) => {
          const x = 50 + (i / (normalizedNifty.length - 1)) * 700;
          const y = 260 - ((n.value - minVal) / (maxVal - minVal)) * 240;
          return `${i === 0 ? 'M' : 'L'} ${x} ${y}`;
        }).join(' ')}
        fill="none"
        stroke="#64748b"
        strokeWidth="1.5"
        strokeDasharray="5,5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      
      <g fontSize="10" fill="#64748b">
        <text x="60" y="370" fill="#64748b" fontSize="11" fontWeight="bold">Stock</text>
        <text x="60" y="385" fill="#64748b" fontSize="11" fontWeight="bold" stroke="#64748b" strokeWidth="2" strokeDasharray="5,5">Nifty 50</text>
      </g>
    </svg>
  );
}