"use client";

import { useEffect, useState } from "react";
import { CheckCircle, Shield, Zap, Database, Clock, TrendingUp, AlertTriangle, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import { formatPercent, formatNumber } from "@/lib/utils";

interface MetricsData {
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
}

export default function MetricsPage() {
  const [metrics, setMetrics] = useState<MetricsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadData = async () => {
      try {
        const data = await api.metrics();
        setMetrics(data);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load metrics");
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
        <div className="animate-spin rounded-full h-12 w-12 border-4 border-primary-500 border-t-transparent" />
      </div>
    );
  }

  if (error) {
    return (
      <div className="card text-center">
        <AlertTriangle className="h-12 w-12 text-danger-500 mx-auto mb-4" />
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load metrics</h2>
        <p className="text-gray-600 mb-4">{error}</p>
      </div>
    );
  }

  if (!metrics) return null;

  const totalBlocked = (metrics.items_blocked?.injection || 0) + (metrics.items_blocked?.unverified || 0) + (metrics.items_blocked?.rejected || 0);
  const totalLLMCalls = metrics.llm_calls || 0;
  const cacheHitRate = totalLLMCalls > 0 ? metrics.cache_hits / totalLLMCalls : 0;

  const hasBaselineScores = metrics.baseline_brier !== null && metrics.baseline_brier_base_rate !== null;
  const baseRate = metrics.baseline_brier_base_rate ?? 0;
  const modelRate = metrics.baseline_brier ?? 0;
  const progressValue = hasBaselineScores && baseRate > 0
    ? Math.max(0, (baseRate - modelRate) / baseRate * 100)
    : 0;
  const progressWidth = `${progressValue}%`;
  const beatsBaseRate = hasBaselineScores && modelRate < baseRate;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">System Metrics</h1>
        <p className="text-gray-600">Real-time system health and performance indicators</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-primary-100 rounded-lg">
              <CheckCircle className="h-6 w-6 text-primary-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Citation Pass Rate</p>
              <p className="text-3xl font-bold text-gray-900">{formatPercent(metrics.citation_pass_rate)}</p>
            </div>
          </div>
        </div>
        
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-success-100 rounded-lg">
              <Shield className="h-6 w-6 text-success-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Claims Verified</p>
              <p className="text-3xl font-bold text-gray-900">{metrics.claims_verified}</p>
            </div>
          </div>
        </div>
        
        <div className="card">
          <div className="flex items-center gap-3">
            <div className="p-2 bg-warning-100 rounded-lg">
              <AlertTriangle className="h-6 w-6 text-warning-600" />
            </div>
            <div>
              <p className="text-sm text-gray-500">Claims Rejected</p>
              <p className="text-3xl font-bold text-gray-900">{metrics.claims_rejected}</p>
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
              <p className="text-3xl font-bold text-gray-900">{metrics.injections_caught}</p>
            </div>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Items Blocked</h2>
          <div className="space-y-3">
            <div className="flex justify-between items-center p-3 bg-danger-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-danger-100 rounded-lg">
                  <Shield className="h-5 w-5 text-danger-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Injection Detected</p>
                  <p className="text-sm text-gray-500">Hidden instructions, prompt injection</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-danger-600">{metrics.items_blocked?.injection || 0}</p>
              </div>
            </div>
            
            <div className="flex justify-between items-center p-3 bg-warning-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-warning-100 rounded-lg">
                  <AlertTriangle className="h-5 w-5 text-warning-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Unverified (Held)</p>
                  <p className="text-sm text-gray-500">Single source, needs corroboration</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-warning-600">{metrics.items_blocked?.unverified || 0}</p>
              </div>
            </div>
            
            <div className="flex justify-between items-center p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-gray-100 rounded-lg">
                  <XCircle className="h-5 w-5 text-gray-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Rejected</p>
                  <p className="text-sm text-gray-500">Hype, coordinated, contradicted</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-gray-600">{metrics.items_blocked?.rejected || 0}</p>
              </div>
            </div>
            
            <div className="flex justify-between items-center p-3 bg-primary-50 rounded-lg border border-primary-200">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-primary-100 rounded-lg">
                  <Database className="h-5 w-5 text-primary-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Total Blocked</p>
                  <p className="text-sm text-gray-500">All categories combined</p>
                </div>
              </div>
              <div className="text-right">
                <p className="text-2xl font-bold text-primary-600">
                  {(metrics.items_blocked?.injection || 0) + (metrics.items_blocked?.unverified || 0) + (metrics.items_blocked?.rejected || 0)}
                </p>
              </div>
            </div>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-1">Baseline Model Performance</h2>
          <p className="text-sm text-gray-500 mb-4">
            Historical holdout scores, not a measure of future accuracy.
            {metrics.baseline_test_period?.length === 2
              ? ` Test period: ${metrics.baseline_test_period[0]} to ${metrics.baseline_test_period[1]}.`
              : ""}
          </p>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-4">
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Brier Score (Model)</p>
                <p className="text-2xl font-bold text-gray-900">{hasBaselineScores ? modelRate.toFixed(4) : "N/A"}</p>
              </div>
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Brier Score (Base Rate)</p>
                <p className="text-2xl font-bold text-gray-900">{hasBaselineScores ? baseRate.toFixed(4) : "N/A"}</p>
              </div>
            </div>
            
            <div className="p-3 bg-gray-50 rounded-lg">
              <div className="flex justify-between text-sm mb-2">
                <span className="text-gray-500">Model vs Base Rate</span>
                <span className="font-medium" style={{ color: hasBaselineScores ? (beatsBaseRate ? "#16a34a" : "#dc2626") : "#64748b" }}>
                  {hasBaselineScores ? (beatsBaseRate ? "Better than base rate" : "No edge over base rate") : "Awaiting trained baseline"}
                </span>
              </div>
              <div className="h-2 bg-gray-200 rounded overflow-hidden">
                <div 
                  className="h-full bg-primary-600 rounded" 
                  style={{ width: progressWidth }}
                />
              </div>
            </div>
            
            <div className="grid grid-cols-2 gap-4">
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Lambda (Shrinkage)</p>
                <p className="text-xl font-bold text-gray-900">{metrics.baseline_lambda?.toFixed(2) ?? "N/A"}</p>
              </div>
              <div className="p-3 bg-gray-50 rounded-lg">
                <p className="text-xs text-gray-500">Reliability Bins</p>
                <p className="text-xl font-bold text-gray-900">{hasBaselineScores ? "5" : "N/A"}</p>
              </div>
            </div>
            <p className="text-xs text-gray-500">
              Holdout samples: {metrics.baseline_test_samples ?? "N/A"}
            </p>
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">LLM Usage</h2>
          <div className="space-y-3">
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-primary-100 rounded-lg">
                  <Zap className="h-5 w-5 text-primary-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Total LLM Calls</p>
                  <p className="text-sm text-gray-500">All providers combined</p>
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">{metrics.llm_calls || 0}</p>
            </div>
            
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-success-100 rounded-lg">
                  <CheckCircle className="h-5 w-5 text-success-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Cache Hits</p>
                  <p className="text-sm text-gray-500">Avoided provider calls</p>
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">{metrics.cache_hits || 0}</p>
            </div>
            
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-warning-100 rounded-lg">
                  <Clock className="h-5 w-5 text-warning-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Cache Hit Rate</p>
                  <p className="text-sm text-gray-500">Hits / Total calls</p>
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">
                {metrics.llm_calls > 0 ? ((metrics.cache_hits || 0) / metrics.llm_calls * 100).toFixed(1) + "%" : "0%"}
              </p>
            </div>

            <div className="pt-3 border-t border-gray-200">
              <h4 className="font-medium text-gray-900 mb-3">Providers Used</h4>
              <div className="flex flex-wrap gap-2">
                {Object.entries(metrics.providers_used || {}).map(([provider, count]) => (
                  <span key={provider} className="badge badge-primary">
                    {provider}: {count}
                  </span>
                ))}
              </div>
            </div>
          </div>
        </div>

        <div className="card">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Pipeline Performance</h2>
          <div className="space-y-3">
            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-gray-100 rounded-lg">
                  <Clock className="h-5 w-5 text-gray-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Avg Analyze Latency</p>
                  <p className="text-sm text-gray-500">End-to-end for one company</p>
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">
                {metrics.avg_analyze_latency_ms !== null
                  ? `${(metrics.avg_analyze_latency_ms / 1000).toFixed(1)}s`
                  : "Not measured"}
              </p>
            </div>

            <div className="flex justify-between p-3 bg-gray-50 rounded-lg">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-primary-100 rounded-lg">
                  <TrendingUp className="h-5 w-5 text-primary-600" />
                </div>
                <div>
                  <p className="font-medium text-gray-900">Target</p>
                  <p className="text-sm text-gray-500">Live re-run &lt; 60s</p>
                </div>
              </div>
              <p className="text-2xl font-bold text-gray-900">&lt; 60s</p>
            </div>

            <div className="pt-3 border-t border-gray-200">
              <h4 className="font-medium text-gray-900 mb-3">Cache Status</h4>
              <div className="grid grid-cols-2 gap-4">
                <div className="p-3 bg-gray-50 rounded-lg">
                  <p className="text-xs text-gray-500">Extraction Cache</p>
                  <p className="text-xl font-bold text-gray-900">Enabled</p>
                </div>
                <div className="p-3 bg-gray-50 rounded-lg">
                  <p className="text-xs text-gray-500">LLM Response Cache</p>
                  <p className="text-xl font-bold text-gray-900">Enabled</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="card bg-gray-50">
        <h3 className="font-semibold text-gray-900 mb-3">Last Updated</h3>
        <p className="text-gray-600">{new Date().toLocaleString()}</p>
        <p className="text-xs text-gray-500 mt-1">Auto-refreshes every 30 seconds</p>
      </div>
    </div>
  );
}