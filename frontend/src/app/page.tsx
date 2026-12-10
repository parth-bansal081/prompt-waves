'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';
import { Building2, TrendingUp, TrendingDown, Minus, CheckCircle, AlertTriangle, Shield, Zap, BarChart2 } from 'lucide-react';
import { api } from '@/lib/api';
import { formatPercent, directionLabel, directionClass, confidenceLabel, confidenceClass, trustLabel, trustClass, getSectorColor } from '@/lib/utils';

interface CompanySummary {
  ticker: string;
  name: string;
  sector: string;
  p_final: number;
  direction: string;
  status: string;
  confidence_label: string | null;
  evidence_count: number;
}

export default function Dashboard() {
  const [companies, setCompanies] = useState<CompanySummary[]>([]);
  const [metrics, setMetrics] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const [companiesData, metricsData] = await Promise.all([
          api.companies(),
          api.metrics(),
        ]);
        setCompanies(companiesData);
        setMetrics(metricsData);
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load dashboard');
      } finally {
        setLoading(false);
      }
    };

    loadData();
    const interval = setInterval(loadData, 30000);
    return () => clearInterval(interval);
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
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load dashboard</h2>
        <p className="text-gray-600 mb-4">{error}</p>
        <button onClick={() => window.location.reload()} className="btn-primary">
          Retry
        </button>
      </div>
    );
  }

  const sortedCompanies = [...companies].sort((a, b) => {
    const dirOrder = { likely_outperform: 0, no_edge: 1, likely_underperform: 2 };
    return (dirOrder[a.direction as keyof typeof dirOrder] ?? 3) - (dirOrder[b.direction as keyof typeof dirOrder] ?? 3);
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
          <p className="text-gray-600">{companies.length} core Nifty-50 companies · 20-day horizon vs Nifty 50</p>
        </div>
        <div className="flex gap-2">
          <button onClick={() => api.refresh()} className="btn-primary">
            <Zap className="h-4 w-4 mr-2" />
            Refresh All
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-primary-100 rounded-lg">
              <CheckCircle className="h-6 w-6 text-primary-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Citations Verified</p>
              <p className="text-2xl font-bold text-gray-900">{formatPercent(metrics?.citation_pass_rate || 0)}</p>
            </div>
          </div>
        </div>
        
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-warning-100 rounded-lg">
              <Shield className="h-6 w-6 text-warning-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Items Blocked</p>
              <p className="text-2xl font-bold text-gray-900">
                {(metrics?.items_blocked?.injection || 0) + (metrics?.items_blocked?.unverified || 0) + (metrics?.items_blocked?.rejected || 0)}
              </p>
            </div>
          </div>
        </div>
        
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-danger-100 rounded-lg">
              <Zap className="h-6 w-6 text-danger-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Injections Caught</p>
              <p className="text-2xl font-bold text-gray-900">{metrics?.injections_caught || 0}</p>
            </div>
          </div>
        </div>
        
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-success-100 rounded-lg">
              <BarChart2 className="h-6 w-6 text-success-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Historical Test Brier</p>
              <p className="text-2xl font-bold text-gray-900">{metrics?.baseline_brier?.toFixed(4) ?? 'N/A'}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="table w-full">
            <thead>
              <tr>
                <th className="w-40">Company</th>
                <th className="w-24">Sector</th>
                <th className="w-28 text-center">Chance to Beat Nifty</th>
                <th className="w-36 text-center">Direction</th>
                <th className="w-24 text-center">Confidence</th>
                <th className="w-20 text-center">Evidence</th>
                <th className="w-20 text-center">Status</th>
                <th className="w-16"></th>
              </tr>
            </thead>
            <tbody>
              {sortedCompanies.map((company) => (
                <tr key={company.ticker}>
                  <td>
                    <Link href={`/company/${company.ticker}`} className="font-medium text-gray-900 hover:text-primary-600">
                      {company.name} ({company.ticker.replace('.NS', '')})
                    </Link>
                  </td>
                  <td>
                    <span 
                      className="inline-block px-2 py-0.5 rounded text-xs font-medium"
                      style={{ backgroundColor: getSectorColor(company.sector) + '20', color: getSectorColor(company.sector) }}
                    >
                      {company.sector}
                    </span>
                  </td>
                  <td className="text-center">
                    <span className="text-prob-sm font-mono">{formatPercent(company.p_final)}</span>
                  </td>
                  <td className="text-center">
                    <span className={`direction-chip ${directionClass(company.direction)}`}>
                      {directionLabel(company.direction)}
                    </span>
                  </td>
                  <td className="text-center">
                    <span className={`badge ${confidenceClass(company.confidence_label)}`}>
                      {confidenceLabel(company.confidence_label)}
                    </span>
                  </td>
                  <td className="text-center font-mono text-sm">{company.evidence_count}</td>
                  <td className="text-center">
                    <span className={`badge ${company.status === 'ok' ? 'badge-success' : ['insufficient_evidence', 'baseline_only'].includes(company.status) ? 'badge-warning' : 'badge-danger'}`}>
                      {company.status.replace('_', ' ')}
                    </span>
                  </td>
                  <td className="text-center">
                    <Link href={`/company/${company.ticker}`} className="text-primary-600 hover:underline text-sm">
                      View
                    </Link>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}