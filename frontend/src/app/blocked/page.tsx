"use client";

import { useEffect, useState } from "react";
import { Shield, AlertTriangle, XCircle, FileText, Search, Filter } from "lucide-react";
import { api } from "@/lib/api";
import { trustLabel, trustClass, formatPercent } from "@/lib/utils";

interface BlockedData {
  quarantined: Array<any>;
  held_unverified: Array<any>;
  rejected: Array<any>;
}

export default function BlockedPage() {
  const [data, setData] = useState<BlockedData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<"quarantined" | "held" | "rejected">("quarantined");
  const [searchQuery, setSearchQuery] = useState("");

  useEffect(() => {
    const loadData = async () => {
      try {
        const result = await api.blocked();
        setData(result);
      } catch (err) {
        setError(err instanceof Error ? err.message : "Failed to load blocked items");
      } finally {
        setLoading(false);
      }
    };
    loadData();
  }, []);

  const filteredItems = (items: Array<any>) => {
    if (!searchQuery) return items;
    const query = searchQuery.toLowerCase();
    return items.filter((item) =>
      item.excerpt?.toLowerCase().includes(query) ||
      item.source_name?.toLowerCase().includes(query) ||
      item.reasons?.some((r: string) => r.toLowerCase().includes(query)) ||
      item.what_would_verify?.toLowerCase().includes(query)
    );
  };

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
        <h2 className="text-xl font-semibold text-gray-900 mb-2">Failed to load blocked items</h2>
        <p className="text-gray-600 mb-4">{error}</p>
      </div>
    );
  }

  const tabs = [
    { id: "quarantined", label: "Quarantined (Injection)", count: data?.quarantined?.length || 0, icon: Shield },
    { id: "held", label: "Held (Unverified)", count: data?.held_unverified?.length || 0, icon: AlertTriangle },
    { id: "rejected", label: "Rejected (Hype/Contradicted)", count: data?.rejected?.length || 0, icon: XCircle },
  ];

  const currentItems = activeTab === "quarantined" ? data?.quarantined || [] : activeTab === "held" ? data?.held_unverified || [] : data?.rejected || [];
  const filtered = filteredItems(currentItems);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Blocked &amp; Held Items</h1>
        <p className="text-gray-600">Items blocked by firewall, held for verification, or rejected by manipulation detector</p>
      </div>

      <div className="card">
        <div className="flex flex-col sm:flex-row gap-4 mb-6">
          <div className="flex-1 relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 text-gray-400 h-4 w-4" />
            <input
              type="text"
              placeholder="Search by source, reason, excerpt..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="input pl-10"
            />
          </div>
          <div className="flex gap-2">
            {tabs.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id as any)}
                className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                  activeTab === tab.id
                    ? "bg-primary-600 text-white"
                    : "bg-gray-100 text-gray-700 hover:bg-gray-200"
                }`}
              >
                <tab.icon className="h-4 w-4" />
                {tab.label} <span className="bg-white/20 text-white px-2 py-0.5 rounded-full text-xs">{tab.count}</span>
              </button>
            ))}
          </div>
        </div>

        {filtered.length === 0 ? (
          <div className="text-center py-12 text-gray-500">
            <FileText className="h-12 w-12 mx-auto mb-4 text-gray-300" />
            <p>No items found</p>
          </div>
        ) : (
          <div className="space-y-4">
            {filtered.map((item, index) => (
              <div key={`${activeTab}-${index}`} className="p-4 bg-gray-50 rounded-lg border border-gray-200">
                <div className="flex flex-col md:flex-row md:items-start md:justify-between gap-4">
                  <div className="flex-1">
                    <div className="flex items-center gap-3 mb-2">
                      <span className={`trust-badge ${trustClass(item.trust || 1)}`}>
                        {trustLabel(item.trust || 1)}
                      </span>
                      <span className="text-sm text-gray-500">{item.source_name}</span>
                      {item.url && (
                        <a href={item.url} target="_blank" rel="noopener noreferrer" className="text-xs text-primary-600 hover:underline">
                          Source
                        </a>
                      )}
                      <span className="text-xs text-gray-400">{item.published_at}</span>
                    </div>
                    <p className="text-gray-700 mb-2">{item.excerpt}</p>
                    <div className="flex flex-wrap gap-2">
                      {item.reasons?.map((reason: string, i: number) => (
                        <span key={i} className="badge badge-gray">{reason}</span>
                      ))}
                      {item.regex_hits?.map((hit: string, i: number) => (
                        <span key={i} className="badge badge-danger">Pattern: {hit.split(":")[1] || hit}</span>
                      ))}
                    </div>
                  </div>
                  <div className="md:w-64 flex flex-col gap-2">
                    {item.what_would_verify && (
                      <div className="p-3 bg-primary-50 rounded-lg border border-primary-200">
                        <p className="text-xs font-medium text-primary-800 mb-1">What would verify this</p>
                        <p className="text-sm text-primary-700">{item.what_would_verify}</p>
                      </div>
                    )}
                    {item.verdict && (
                      <span className={`badge ${item.verdict === "rejected" ? "badge-danger" : item.verdict === "unverified" ? "badge-warning" : "badge-gray"}`}>
                        {item.verdict}
                      </span>
                    )}
                    {item.injection && (
                      <span className="badge badge-danger">Injection Detected</span>
                    )}
                  </div>
                </div>
              </div>
              ))}
          </div>
        )}
      </div>
    </div>
  );
}