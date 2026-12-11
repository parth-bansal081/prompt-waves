const API_BASE = process.env.NEXT_PUBLIC_API_URL
  || (process.env.NODE_ENV === 'production' ? 'https://prompt-waves.onrender.com' : 'http://localhost:8000');

export interface CompanyEvidence {
  claim_id: string;
  text: string;
  trust: number;
  citation: {
    kind: string;
    doc_id?: string;
    chunk_id?: string;
    start?: number;
    end?: number;
    match_start?: number;
    match_end?: number;
    quote?: string;
    table?: string;
    date_from?: string;
    date_to?: string;
    formula?: string;
    value?: number;
  };
  source_name: string | null;
  title: string | null;
  url: string | null;
  published_at: string | null;
}

async function fetchJson<T>(path: string, options?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: {
      'Content-Type': 'application/json',
      ...options?.headers,
    },
    ...options,
  });
  
  if (!res.ok) {
    const error = await res.json().catch(() => ({ error: 'Request failed' }));
    throw new Error(error.error || error.hint || `HTTP ${res.status}`);
  }
  
  return res.json();
}

export const api = {
  health: () => fetchJson<{ ok: boolean; db_docs: number; last_precompute: string | null; llm_providers_available: Record<string, boolean> }>('/api/health'),
  
  companies: () => fetchJson<Array<{
    ticker: string;
    name: string;
    sector: string;
    p_final: number;
    direction: string;
    status: string;
    confidence_label: string | null;
    evidence_count: number;
  }>>('/api/companies'),
  
  company: (ticker: string) => fetchJson<{
    forecast: any;
    evidence: CompanyEvidence[];
    evidence_warning: string | null;
    price_series: Array<{ date: string; close: number }>;
    nifty_series: Array<{ date: string; close: number }>;
    rejected_claims: number;
    baseline_metrics: any;
    disclaimer: string;
  }>(`/api/company/${ticker}`),
  
  analyze: (ticker: string, as_of?: string) => fetchJson<{
    forecast: any;
    trace: any;
  }>(`/api/analyze/${ticker}`, {
    method: 'POST',
    body: JSON.stringify({ as_of }),
  }),
  
  document: (docId: string, highlightStart?: number, highlightEnd?: number) => {
    const params = new URLSearchParams();
    if (highlightStart !== undefined) params.set('highlight_start', String(highlightStart));
    if (highlightEnd !== undefined) params.set('highlight_end', String(highlightEnd));
    return fetchJson<{
      doc_id: string;
      source_name: string | null;
      url: string | null;
      trust: number;
      published_at: string | null;
      title: string | null;
      full_text: string;
      highlighted: string | null;
      status: string;
    }>(`/api/document/${docId}?${params.toString()}`);
  },
  
  blocked: () => fetchJson<{
    quarantined: Array<any>;
    held_unverified: Array<any>;
    rejected: Array<any>;
  }>('/api/blocked'),
  
  feed: (data: { text: string; source_label: string; url?: string; declared_type?: string }) => fetchJson<{
    event_type: string;
    verdict: any;
    affected: string[];
    diff: Array<any>;
    blocked_reason: string | null;
    steps: string[];
  }>('/api/feed', {
    method: 'POST',
    body: JSON.stringify(data),
  }),
  
  shockDemo: (kind: string) => fetchJson<{
    event_type: string;
    verdict: any;
    affected: string[];
    diff: Array<any>;
    blocked_reason: string | null;
    steps: string[];
    fixture: string;
    note: string;
  }>(`/api/shock/demo/${kind}`, { method: 'POST' }),
  
  resetFeed: () => fetchJson<{ status: string; message: string }>('/api/feed/reset', { method: 'POST' }),
  
  portfolio: () => fetchJson<{
    weights: Record<string, number>;
    cash: number;
    sector_exposure: Record<string, number>;
    positions: Array<any>;
    rationale: Record<string, string>;
    ledger: Array<any>;
    validation: string[];
  }>('/api/portfolio'),
  
  stress: () => fetchJson<{
    historical_worst_20d: number;
    max_drawdown: number;
    var_95_1d: number;
    hypothetical_sharpe: number;
    scenario_results: Record<string, number>;
    limit_actions: string[];
    scaled_weights: Record<string, number>;
    final_cash: number;
  }>('/api/stress'),
  
  metrics: () => fetchJson<{
    citation_pass_rate: number;
    claims_verified: number;
    claims_rejected: number;
    items_blocked: Record<string, number>;
    injections_caught: number;
    baseline_brier: number | null;
    baseline_brier_base_rate: number | null;
    baseline_lambda: number | null;
    baseline_test_samples: number | null;
    baseline_test_period: string[] | null;
    llm_calls: number;
    cache_hits: number;
    providers_used: Record<string, number>;
    avg_analyze_latency_ms: number | null;
  }>('/api/metrics'),
  
  disclosures: () => fetchJson<{
    position_limit: number;
    sector_limit: number;
    min_cash: number;
    max_drawdown_limit: number;
    disclaimer: string;
    data_sources: string[];
    models_used: string[];
    ai_assistants_used: string[];
  }>('/api/disclosures'),
  
  refresh: () => fetchJson<{ status: string; result: any }>('/api/refresh', { method: 'POST' }),
};