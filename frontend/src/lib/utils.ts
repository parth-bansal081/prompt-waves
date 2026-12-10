export function formatPercent(value: number, decimals = 1): string {
  return `${(value * 100).toFixed(decimals)}%`;
}

export function formatNumber(value: number, decimals = 2): string {
  return value.toFixed(decimals);
}

export function formatCurrency(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(value);
}

export function directionLabel(direction: string): string {
  switch (direction) {
    case 'likely_outperform':
      return 'Likely Outperform';
    case 'likely_underperform':
      return 'Likely Underperform';
    case 'no_edge':
      return 'No Clear Edge';
    default:
      return direction;
  }
}

export function directionClass(direction: string): string {
  switch (direction) {
    case 'likely_outperform':
      return 'direction-outperform';
    case 'likely_underperform':
      return 'direction-underperform';
    case 'no_edge':
      return 'direction-no-edge';
    default:
      return 'direction-no-edge';
  }
}

export function trustLabel(trust: number): string {
  switch (trust) {
    case 3:
      return 'Official';
    case 2:
      return 'Mid-tier';
    case 1:
      return 'Unverified';
    default:
      return 'Unknown';
  }
}

export function trustClass(trust: number): string {
  switch (trust) {
    case 3:
      return 'trust-official';
    case 2:
      return 'trust-mid';
    case 1:
      return 'trust-unverified';
    default:
      return 'trust-unverified';
  }
}

export function confidenceLabel(label: string | null | undefined): string {
  return label ? label.charAt(0).toUpperCase() + label.slice(1) : 'Low';
}

export function confidenceClass(label: string | null | undefined): string {
  switch (label) {
    case 'medium':
      return 'badge-warning';
    case 'low':
    default:
      return 'badge-gray';
  }
}

export function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms));
}

export function getSectorColor(sector: string): string {
  const colors: Record<string, string> = {
    'Energy/Conglomerate': '#0ea5e9',
    'IT Services': '#22c55e',
    'Banking': '#f59e0b',
    'NBFC': '#8b5cf6',
    'FMCG/Conglomerate': '#ec4899',
    'FMCG': '#ef4444',
    'Engineering/Construction': '#14b8a6',
    'Pharmaceuticals': '#6366f1',
    'Automobile': '#f97316',
    'Telecom': '#06b6d4',
    'Other': '#64748b',
  };
  return colors[sector] || colors['Other'];
}