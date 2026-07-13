export function createCandlestickChart(targetEl, ohlcData, options = {}) {
  if (!window.uPlot || !ohlcData || !ohlcData.length) return null;

  const timestamps = ohlcData.map(d => new Date(d.x).getTime() / 1000);
  const opens = ohlcData.map(d => d.o);
  const highs = ohlcData.map(d => d.h);
  const lows = ohlcData.map(d => d.l);
  const closes = ohlcData.map(d => d.c);

  const data = [timestamps, opens, highs, lows, closes];

  const opts = {
    width: targetEl.clientWidth || 800,
    height: options.height || 400,
    series: [
      {},
      { stroke: '#22C55E', fill: 'rgba(34,197,94,0.1)', width: 1 },
      { stroke: '#EF4444', fill: 'rgba(239,68,68,0.1)', width: 1 },
      { stroke: '#3B82F6', fill: 'none', width: 1 },
      { stroke: '#8B5CF6', fill: 'none', width: 1.5 },
    ],
    axes: [
      { stroke: '#6B7280', grid: { stroke: 'rgba(42,43,53,0.5)' } },
      { stroke: '#6B7280', grid: { stroke: 'rgba(42,43,53,0.5)' } },
    ],
  };

  const chart = new uPlot(opts, data, targetEl);
  return chart;
}

export function createLineChart(targetEl, timestamps, values, color = '#3B82F6', label = '') {
  if (!window.uPlot || !values || !values.length) return null;

  const times = timestamps.map(t => new Date(t).getTime() / 1000);

  const opts = {
    width: targetEl.clientWidth || 800,
    height: 200,
    series: [
      {},
      { stroke: color, fill: color + '20', width: 2 },
    ],
    axes: [
      { stroke: '#6B7280', grid: { stroke: 'rgba(42,43,53,0.5)' } },
      { stroke: '#6B7280', grid: { stroke: 'rgba(42,43,53,0.5)' } },
    ],
  };

  return new uPlot(opts, [times, values], targetEl);
}
