export const formatNumber = (val, decimals = 2) => {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  return Number(val).toLocaleString(undefined, { maximumFractionDigits: decimals });
};

export const formatCompact = (val, currency = '') => {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  const num = Number(val);
  const abs = Math.abs(num);
  const sign = num < 0 ? '-' : '';
  if (abs >= 1e12) return `${sign}${currency}${(abs / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `${sign}${currency}${(abs / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${sign}${currency}${(abs / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${sign}${currency}${(abs / 1e3).toFixed(1)}K`;
  return `${sign}${currency}${abs.toLocaleString(undefined, { maximumFractionDigits: 2 })}`;
};

export const formatPct = (val, signed = false) => {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return 'N/A';
  const num = Number(val);
  return `${signed && num > 0 ? '+' : ''}${num.toFixed(2)}%`;
};

export const getCurrencySymbol = (mkt) => {
  const m = (mkt || '').toUpperCase();
  return m === 'NSE' || m === 'BSE' ? '₹' : '$';
};