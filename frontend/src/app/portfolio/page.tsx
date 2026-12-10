'use client';

import { useEffect, useState } from 'react';
import { BarChart2, DollarSign, AlertTriangle, CheckCircle, TrendingDown, RefreshCw } from 'lucide-react';
import { api } from '@/lib/api';
import { formatPercent, formatCurrency, formatNumber, getSectorColor } from '@/lib/utils';

interface PortfolioData {
  weights: Record<string, number>;
  cash: number;
  sector_exposure: Record<string, number>;
  positions: Array<any>;
  rationale: Record<string, string>;
  ledger: Array<any>;
  validation: string[];
}

interface StressData {
  historical_worst_20d: number;
  max_drawdown: number;
  var_95_1d: number;
  hypothetical_sharpe: number;
  scenario_results: Record<string, number>;
  limit_actions: string[];
  scaled_weights: Record<string, number>;
  final_cash: number;
}

const NOTIONAL = 10_000_000; // 1 Crore

export default function PortfolioPage() {
  const [portfolio, setPortfolio] = useState<PortfolioData | null>(null);
  const [stress, setStress] = useState<StressData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadData = async () => {
    try {
      const [portfolioData, stressData] = await Promise.all([
        api.portfolio(),
        api.stress(),
      ]);
      setPortfolio(portfolioData);
      setStress(stressData);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load portfolio');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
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
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load portfolio</h2>
        <p className="text-gray-600 mb-4">{error}</p>
        <button onClick={loadData} className="btn-primary">Retry</button>
      </div>
    );
  }

  if (!portfolio) return null;

  const totalInvested = 1 - portfolio.cash;
  const totalValue = NOTIONAL;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900">Paper Portfolio</h1>
          <p className="text-gray-600">Notional: {formatCurrency(NOTIONAL)} · Rebalanced on latest forecasts</p>
        </div>
        <div className="flex gap-2">
          <button onClick={loadData} className="btn-secondary">
            <RefreshCw className="h-4 w-4 mr-2" />
            Refresh
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card bg-primary-50 border-primary-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-primary-100 rounded-lg">
              <DollarSign className="h-6 w-6 text-primary-600" />
            </div>
            <div>
              <p className="text-sm text-primary-700">Total Invested</p>
              <p className="text-2xl font-bold text-primary-800">{formatPercent(totalInvested)}</p>
            </div>
          </div>
        </div>
        
        <div className="card bg-success-50 border-success-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-success-100 rounded-lg">
              <DollarSign className="h-6 w-6 text-success-600" />
            </div>
            <div>
              <p className="text-sm text-success-700">Cash Reserve</p>
              <p className="text-2xl font-bold text-success-800">{formatPercent(portfolio.cash)}</p>
            </div>
          </div>
        </div>
        
        <div className="card bg-warning-50 border-warning-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-warning-100 rounded-lg">
              <BarChart2 className="h-6 w-6 text-warning-600" />
            </div>
            <div>
              <p className="text-sm text-warning-700">Positions</p>
              <p className="text-2xl font-bold text-warning-800">{portfolio.positions.length}</p>
            </div>
          </div>
        </div>
        
        <div className="card bg-danger-50 border-danger-200">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-danger-100 rounded-lg">
              <TrendingDown className="h-6 w-6 text-danger-600" />
            </div>
            <div>
              <p className="text-sm text-danger-700">Max Drawdown Limit</p>
              <p className="text-2xl font-bold text-danger-800">{formatPercent(0.15)}</p>
            </div>
          </div>
        </div>
      </div>

      {portfolio.validation.length > 0 && (
        <div className="card bg-danger-50 border-danger-200">
          <h3 className="font-semibold text-danger-800 mb-2 flex items-center gap-2">
            <AlertTriangle className="h-5 w-5" />
            Validation Warnings
          </h3>
          <ul className="list-disc list-inside text-sm text-danger-700 space-y-1">
            {portfolio.validation.map((v, i) => (
              <li key={i}>{v}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Holdings</h2>
          <div className="overflow-x-auto">
            <table className="table w-full">
              <thead>
                <tr>
                  <th>Ticker</th>
                  <th>Weight</th>
                  <th>Notional</th>
                  <th>Units</th>
                  <th>Sector</th>
                  <th>Rationale</th>
                </tr>
              </thead>
              <tbody>
                {portfolio.positions.map((pos: any) => {
                  const lastPrice = pos.weight > 0 ? (NOTIONAL * pos.weight) / (pos.units || 1) : 0;
                  return (
                    <tr key={pos.ticker}>
                      <td className="font-medium">{pos.ticker.replace('.NS', '')}</td>
                      <td>
                        <div className="w-32 h-2 bg-gray-200 rounded overflow-hidden">
                          <div 
                            className="h-full bg-primary-600" 
                            style={{ width: `${pos.weight * 100}%` }}
                          />
                        </div>
                        <span className="text-sm font-mono">{formatPercent(pos.weight)}</span>
                      </td>
                      <td className="font-mono">{formatCurrency(pos.weight * NOTIONAL)}</td>
                      <td className="font-mono">{pos.units || 0}</td>
                      <td>
                        <span 
                          className="inline-block px-2 py-0.5 rounded text-xs font-medium"
                          style={{ backgroundColor: getSectorColor(pos.sector) + '20', color: getSectorColor(pos.sector) }}
                        >
                          {pos.sector}
                        </span>
                      </td>
                      <td className="text-sm text-gray-600 max-w-xs truncate">{portfolio.rationale[pos.ticker]}</td>
                    </tr>
                  );
                })}
                {portfolio.positions.length === 0 && (
                  <tr>
                    <td colSpan={6} className="text-center py-8 text-gray-500">
                      No eligible positions (p_final ≥ 55% required)
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Sector Exposure vs Caps</h2>
          <div className="space-y-4">
            {Object.entries(portfolio.sector_exposure).map(([sector, weight]) => {
              const cap = 0.30; // MAX_SECTOR
              const pct = weight / cap;
              return (
                <div key={sector} className="space-y-1">
                  <div className="flex justify-between text-sm">
                    <span className="font-medium">{sector}</span>
                    <span className="font-mono">{formatPercent(weight)} / {formatPercent(cap)}</span>
                  </div>
                  <div className="h-2 bg-gray-200 rounded overflow-hidden">
                    <div 
                      className={`h-full rounded ${pct > 1 ? 'bg-danger-500' : pct > 0.8 ? 'bg-warning-500' : 'bg-success-500'}`}
                      style={{ width: `${Math.min(pct * 100, 100)}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Stress Test Results</h2>
          
          <div className="grid grid-cols-2 gap-4 mb-6">
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="text-xs text-gray-500">Historical Worst 20d</p>
              <p className="font-bold text-gray-900">{formatPercent(stress?.historical_worst_20d || 0)}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="text-xs text-gray-500">Max Drawdown</p>
              <p className="font-bold text-gray-900">{formatPercent(stress?.max_drawdown || 0)}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="text-xs text-gray-500">95% 1-day VaR</p>
              <p className="font-bold text-gray-900">{formatPercent(stress?.var_95_1d || 0)}</p>
            </div>
            <div className="p-3 bg-gray-50 rounded-lg">
              <p className="text-xs text-gray-500">Hypothetical Sharpe</p>
              <p className="font-bold text-gray-900">{formatNumber(stress?.hypothetical_sharpe || 0, 2)}</p>
            </div>
          </div>

          <div className="space-y-2">
            <h3 className="font-medium text-gray-900">Scenario Analysis</h3>
            {Object.entries(stress?.scenario_results || {}).map(([name, loss]) => (
              <div key={name} className="flex justify-between p-3 bg-gray-50 rounded-lg">
                <span className="text-sm text-gray-700">{name.replace(/_/g, ' ')}</span>
                <span className="font-bold" style={{ color: loss > 0.1 ? '#dc2626' : loss > 0.05 ? '#d97706' : '#16a34a' }}>
                  {formatPercent(loss)}
                </span>
              </div>
            ))}
          </div>

          {stress && stress.limit_actions.length > 0 && (
            <div className="mt-4 p-3 bg-warning-50 border border-warning-200 rounded-lg">
              <h4 className="font-semibold text-warning-800 mb-2">Limit Actions Taken</h4>
              <ul className="list-disc list-inside text-sm text-warning-700 space-y-1">
                {stress.limit_actions.map((action, i) => (
                  <li key={i}>{action}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="mt-4 p-3 bg-gray-50 rounded-lg">
            <div className="flex justify-between">
              <span className="text-sm text-gray-500">Scaled Cash</span>
              <span className="font-bold text-gray-900">{formatPercent(stress?.final_cash || 0)}</span>
            </div>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Trade Ledger (Paper)</h2>
          <div className="overflow-x-auto">
            <table className="table w-full">
              <thead>
                <tr>
                  <th>Date</th>
                  <th>Action</th>
                  <th>Ticker</th>
                  <th>Units</th>
                  <th>Price</th>
                  <th>Notional</th>
                </tr>
              </thead>
              <tbody>
                {portfolio.ledger.map((trade: any, i: number) => (
                  trade.action && (
                    <tr key={i}>
                      <td className="text-sm">{trade.date}</td>
                      <td>
                        <span className={`badge ${trade.action === 'BUY' ? 'badge-success' : 'badge-danger'}`}>
                          {trade.action}
                        </span>
                      </td>
                      <td className="font-medium">{trade.ticker}</td>
                      <td className="font-mono">{trade.units?.toLocaleString()}</td>
                      <td className="font-mono">{formatCurrency(trade.price)}</td>
                      <td className="font-mono">{formatCurrency(trade.notional)}</td>
                    </tr>
                  )
                ))}
                {portfolio.ledger.filter(t => t.action).length === 0 && (
                  <tr>
                    <td colSpan={6} className="text-center py-8 text-gray-500">
                      No trades generated (all positions within tolerance)
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <p className="text-xs text-gray-500 mt-2 text-center">
            PAPER TRADES ONLY — NO REAL MONEY
          </p>
        </div>
      </div>
    </div>
  );
}