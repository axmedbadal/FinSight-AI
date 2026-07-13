export function formatPrice(val, decimals = 2) {
  if (val == null || isNaN(val)) return '--';
  return '$' + Number(val).toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

export function formatPercent(val) {
  if (val == null || isNaN(val)) return '--';
  return (val * 100).toFixed(2) + '%';
}

export function formatConfidence(val) {
  if (val == null || isNaN(val)) return '--';
  return (val * 100).toFixed(1) + '%';
}

export function formatNumber(val, decimals = 2) {
  if (val == null || isNaN(val)) return '--';
  return Number(val).toLocaleString(undefined, { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
}

export function formatDate(dateStr) {
  if (!dateStr) return '--';
  try { return new Date(dateStr).toLocaleString(); } catch { return dateStr; }
}

export function formatShortDate(dateStr) {
  if (!dateStr) return '--';
  try { return new Date(dateStr).toLocaleDateString('en-US', { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' }); } catch { return dateStr; }
}

export function pnlColor(val) {
  if (val >= 0) return 'var(--colors-semantic-bullish)';
  return 'var(--colors-semantic-bearish)';
}
