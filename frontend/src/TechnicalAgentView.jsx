import React from 'react';
import { HistoricalPriceChart, VolatilityScale, MacdHistogram } from './components/DashboardCharts';

export default function TechnicalAgentView({
  predictionData,
  predictionLoading,
  predictionError,
  currentFundTicker,
  currentFundMarket,
  ohlcvData,
  activeResult,
  onRerun
}) {
  return (
    <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800, color: '#0f172a' }}>
            📈 Technical & ML Trend Prediction{(predictionData?.ticker || currentFundTicker) ? `: ${predictionData?.ticker || currentFundTicker}` : ''}
          </h2>
          <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.82rem', color: 'var(--text-muted)' }}>
            {predictionData?.model || 'HistGradientBoostingClassifier (Trained on NSE Equity Features)'}
          </p>
        </div>
        {(predictionData?.ticker || currentFundTicker) && (
          <button type="button" onClick={() => onRerun(predictionData?.ticker || currentFundTicker, predictionData?.market || currentFundMarket)} disabled={predictionLoading} style={{ padding: '0.45rem 0.9rem', background: '#f8fafc', color: '#0f172a', border: '1px solid var(--border-soft)', borderRadius: '8px', cursor: 'pointer', fontSize: '0.82rem', fontWeight: 700 }}>
            {predictionLoading ? 'Running Model...' : '↻ Re-run Model'}
          </button>
        )}
      </div>

      {predictionError && (
        <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.85rem', borderRadius: '8px', fontSize: '0.88rem', marginBottom: '1rem' }}>⚠️ {predictionError}</div>
      )}

      {predictionLoading && (
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Running HistGradientBoosting inference on latest market data...</p>
      )}

      {!predictionLoading && !predictionData && !predictionError && (
        <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Enter a ticker above and click <strong>🚀 Analyze Stock</strong>, or click <strong>↻ Re-run Model</strong> to generate a directional prediction.</p>
      )}

      {predictionData && !predictionLoading && (
        <div>
          <HistoricalPriceChart ohlcvData={ohlcvData} currency={predictionData?.market === 'NSE' || predictionData?.market === 'BSE' ? '₹' : '$'} ticker={predictionData?.ticker || activeResult?.ticker} />

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
            <div style={{ background: predictionData.target_up === 1 ? '#ecfdf5' : '#fef2f2', border: `1px solid ${predictionData.target_up === 1 ? '#a7f3d0' : '#fecaca'}`, borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: '#475569', fontWeight: 700, letterSpacing: '0.03em' }}>PREDICTED TREND</div>
              <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: predictionData.target_up === 1 ? '#047857' : '#b91c1c' }}>{predictionData.prediction}</div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>{predictionData.direction}</div>
            </div>
            <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>UPWARD PROBABILITY</div>
              <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>{predictionData.confidence != null ? `${predictionData.confidence}%` : 'N/A'}</div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>Bullish class probability</div>
            </div>
            <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>LATEST CLOSE ({predictionData.market})</div>
              <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>
                {predictionData.latest_close != null ? `${predictionData.market === 'NSE' || predictionData.market === 'BSE' ? '₹' : '$'}${predictionData.latest_close}` : 'N/A'}
              </div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>Latest daily session</div>
            </div>
          </div>

          {predictionData.technical && (
            <>
              <div style={{ marginTop: '1rem', marginBottom: '1rem', display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1rem' }}>
                <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                  <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>Moving Averages & Trend</div>
                  <div style={{ fontSize: '0.84rem', color: '#334155', lineHeight: 1.6 }}>
                    <div><strong>Trend Signal:</strong> {predictionData.technical.trend_signal}</div>
                    <div><strong>SMA (20 / 50):</strong> {predictionData.technical.moving_averages?.sma_20 ?? 'N/A'} / {predictionData.technical.moving_averages?.sma_50 ?? 'N/A'}</div>
                    <div><strong>EMA (12 / 26):</strong> {predictionData.technical.moving_averages?.ema_12 ?? 'N/A'} / {predictionData.technical.moving_averages?.ema_26 ?? 'N/A'}</div>
                    <div><strong>20D / 60D Return:</strong> {predictionData.technical.price_trend?.return_20d_pct ?? 'N/A'}% / {predictionData.technical.price_trend?.return_60d_pct ?? 'N/A'}%</div>
                  </div>
                </div>

                <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                  <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>Momentum & Volatility</div>
                  <div style={{ fontSize: '0.84rem', color: '#334155', lineHeight: 1.6 }}>
                    <div><strong>RSI (14):</strong> {predictionData.technical.momentum?.rsi_14 ?? 'N/A'}</div>
                    <div><strong>MACD / Signal:</strong> {predictionData.technical.momentum?.macd ?? 'N/A'} / {predictionData.technical.momentum?.macd_signal ?? 'N/A'}</div>
                    <div><strong>MACD Histogram:</strong> {predictionData.technical.momentum?.macd_histogram ?? predictionData.technical.macd?.histogram ?? 'N/A'}</div>
                    <div style={{ marginTop: '0.35rem' }}>
                      <strong>Annualized Volatility Scale:</strong>
                      <VolatilityScale volatilityPct={predictionData.technical.volatility?.annualized_volatility_pct} />
                    </div>
                  </div>
                </div>

                <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
                  <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.5rem' }}>Predefined Technical Conditions</div>
                  <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.83rem', color: '#334155', lineHeight: 1.55 }}>
                    {(predictionData.technical.technical_conditions || []).map((cond, i) => (<li key={i}>{cond}</li>))}
                  </ul>
                </div>
              </div>

              <MacdHistogram ohlcvData={ohlcvData} ticker={predictionData?.ticker || activeResult?.ticker} fallbackValue={predictionData.technical.momentum?.macd_histogram ?? predictionData.technical.macd?.histogram} />
            </>
          )}

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem 1rem', fontSize: '0.82rem', color: '#475569' }}>
            Technical indicators describe historical market conditions and should not be treated as guaranteed predictions.
          </div>
        </div>
      )}
    </section>
  );
}