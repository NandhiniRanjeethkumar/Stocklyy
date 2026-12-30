import React, { useState, useEffect, useRef, useMemo } from 'react';
import api from '../api/client';
import {
  Activity, Search, Building2, TrendingUp, BarChart2,
  ShieldCheck, AlertTriangle, AlertCircle, CheckCircle, Clock,
  Trash2, ChevronRight, Printer, Bookmark, RefreshCw,
  Sparkles, Cpu, Layers, Plus, X
} from 'lucide-react';

const EXCHANGES = [
  { id: 'NSE', name: 'NSE', full: 'National Stock Exchange of India', country: 'India', flag: '🇮🇳' },
  { id: 'BSE', name: 'BSE', full: 'Bombay Stock Exchange', country: 'India', flag: '🇮🇳' },
  { id: 'NASDAQ', name: 'NASDAQ', full: 'NASDAQ Stock Market', country: 'United States', flag: '🇺🇸' },
  { id: 'NYSE', name: 'NYSE', full: 'New York Stock Exchange', country: 'United States', flag: '🇺🇸' },
];

const PERIOD_OPTIONS = ['3 Months', '6 Months', '1 Year', '2 Years'];
const FORECAST_OPTIONS = [
  { value: 7, label: '7 Trading Days' },
  { value: 14, label: '14 Trading Days' },
  { value: 30, label: '30 Trading Days' },
  { value: 60, label: '60 Trading Days' },
];

const TAG_COLORS = [
  '#38bdf8', // Sky
  '#f472b6', // Pink
  '#34d399', // Emerald
  '#fbbf24', // Amber
  '#fb923c', // Orange
  '#c084fc', // Violet
];

export default function TechnicalAnalysisTab({ onAddToWatchlist, watchlist = [] }) {
  const [selectedExchange, setSelectedExchange] = useState('NASDAQ');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCompany, setSelectedCompany] = useState({
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    country: 'United States',
  });
  const [period, setPeriod] = useState('1 Year');
  const [includeForecast, setIncludeForecast] = useState(true);
  const [forecastDays, setForecastDays] = useState(14);

  // Autocomplete State (Primary Search)
  const [suggestions, setSuggestions] = useState([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const autocompleteRef = useRef(null);
  const debounceTimerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const latestRequestIdRef = useRef(0);

  // Tagged Multi-Company Comparison State
  const [taggedSeries, setTaggedSeries] = useState([]);
  const [tagExchange, setTagExchange] = useState('NASDAQ');
  const [tagQuery, setTagQuery] = useState('');
  const [tagSuggestions, setTagSuggestions] = useState([]);
  const [loadingTagSuggestions, setLoadingTagSuggestions] = useState(false);
  const [showTagDropdown, setShowTagDropdown] = useState(false);
  const [addingTag, setAddingTag] = useState(false);
  const [multiCompareScale, setMultiCompareScale] = useState('pct'); // 'pct' | 'price'
  const tagBoxRef = useRef(null);
  const tagDebounceRef = useRef(null);
  const tagAbortRef = useRef(null);
  const latestTagReqIdRef = useRef(0);

  // Analysis State
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisError, setAnalysisError] = useState('');
  const [modelBenchmarkInfo, setModelBenchmarkInfo] = useState(null);

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // View Sub-Tab: 'charts' | 'signals' | 'indicators' | 'ml-model'
  const [activeSubTab, setActiveSubTab] = useState('charts');

  // Overlay Toggles
  const [overlays, setOverlays] = useState({
    sma20: true,
    sma50: true,
    sma200: false,
    ema12: false,
    ema26: false,
  });

  // Hover Index for Interactive Chart Tooltip
  const [hoverIdx, setHoverIdx] = useState(null);

  // Toast State
  const [toast, setToast] = useState({ message: '', type: '' });
  const showToast = (message, type = 'success') => {
    setToast({ message, type });
    setTimeout(() => setToast({ message: '', type: '' }), 4000);
  };

  useEffect(() => {
    function handleClickOutside(e) {
      if (autocompleteRef.current && !autocompleteRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
      if (tagBoxRef.current && !tagBoxRef.current.contains(e.target)) {
        setShowTagDropdown(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Primary company suggestions scoped to selectedExchange with stale-response protection
  useEffect(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (abortControllerRef.current) abortControllerRef.current.abort();

    const trimmed = searchQuery.trim();
    if (!trimmed) {
      latestRequestIdRef.current += 1;
      setSuggestions([]);
      setLoadingSuggestions(false);
      return;
    }

    const reqId = ++latestRequestIdRef.current;
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setLoadingSuggestions(true);

    debounceTimerRef.current = setTimeout(async () => {
      try {
        const res = await api.get(
          `/market-data/search?market=${selectedExchange}&q=${encodeURIComponent(trimmed)}`,
          { signal: controller.signal }
        );
        if (reqId !== latestRequestIdRef.current) return;
        setSuggestions(res.data || []);
      } catch (err) {
        if (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED') {
          console.error('Failed to search companies:', err);
          if (reqId === latestRequestIdRef.current) setSuggestions([]);
        }
      } finally {
        if (reqId === latestRequestIdRef.current) {
          setLoadingSuggestions(false);
        }
      }
    }, 150);

    return () => {
      clearTimeout(debounceTimerRef.current);
      controller.abort();
    };
  }, [searchQuery, selectedExchange]);

  // Tag-company suggestions scoped to tagExchange with stale-response protection
  useEffect(() => {
    if (tagDebounceRef.current) clearTimeout(tagDebounceRef.current);
    if (tagAbortRef.current) tagAbortRef.current.abort();

    const trimmed = tagQuery.trim();
    if (!showTagDropdown || !trimmed) {
      latestTagReqIdRef.current += 1;
      setTagSuggestions([]);
      setLoadingTagSuggestions(false);
      return;
    }

    const reqId = ++latestTagReqIdRef.current;
    const controller = new AbortController();
    tagAbortRef.current = controller;
    setLoadingTagSuggestions(true);

    tagDebounceRef.current = setTimeout(async () => {
      try {
        const res = await api.get(
          `/market-data/search?market=${tagExchange}&q=${encodeURIComponent(trimmed)}`,
          { signal: controller.signal }
        );
        if (reqId !== latestTagReqIdRef.current) return;
        setTagSuggestions(res.data || []);
      } catch (err) {
        if (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED') {
          console.error('Failed to search companies for tagging:', err);
          if (reqId === latestTagReqIdRef.current) setTagSuggestions([]);
        }
      } finally {
        if (reqId === latestTagReqIdRef.current) {
          setLoadingTagSuggestions(false);
        }
      }
    }, 150);

    return () => {
      clearTimeout(tagDebounceRef.current);
      controller.abort();
    };
  }, [tagQuery, tagExchange, showTagDropdown]);

  const loadHistory = async () => {
    try {
      setLoadingHistory(true);
      const res = await api.get('/technical/history');
      setHistory(res.data || []);
    } catch (err) {
      console.error('Failed to load technical history:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  const loadModelInfo = async () => {
    try {
      const res = await api.get('/technical/model-info');
      setModelBenchmarkInfo(res.data);
    } catch (err) {
      console.error('Failed to load model benchmark info:', err);
    }
  };

  useEffect(() => {
    loadHistory();
    loadModelInfo();
  }, []);

  const handleSelectExchange = (exch) => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (abortControllerRef.current) abortControllerRef.current.abort();
    latestRequestIdRef.current += 1;
    setSelectedExchange(exch);
    setTagExchange(exch);
    setSearchQuery('');
    setSelectedCompany(null);
    setSuggestions([]);
    setShowSuggestions(false);
    setLoadingSuggestions(false);
  };

  const handleRunAnalysis = async (overrideParams = null) => {
    const targetCompany = overrideParams?.company || selectedCompany;
    const targetMarket = overrideParams?.market || selectedExchange;
    const targetPeriod = overrideParams?.period || period;
    const targetIncludeForecast =
      overrideParams?.includeForecast !== undefined ? overrideParams.includeForecast : includeForecast;
    const targetForecastDays =
      overrideParams?.forecastDays !== undefined ? overrideParams.forecastDays : forecastDays;

    if (!targetCompany?.ticker || targetCompany.market?.toUpperCase() !== targetMarket.toUpperCase()) {
      setAnalysisError(`Please select a valid company listed on ${targetMarket} from the suggestions.`);
      return;
    }

    setAnalyzing(true);
    setAnalysisError('');
    setHoverIdx(null);
    try {
      const payload = {
        ticker: targetCompany.ticker,
        market: targetMarket,
        company_name: targetCompany.name,
        period: targetPeriod,
        include_forecast: Boolean(targetIncludeForecast),
        forecast_days: targetIncludeForecast ? Number(targetForecastDays) : 0,
      };
      const res = await api.post('/technical/analyze', payload);
      setAnalysisResult(res.data);
      if (res.data?.model_benchmark) setModelBenchmarkInfo(res.data.model_benchmark);

      // Refresh any already-tagged peer companies to match the chosen period & forecast horizon
      const existingOthers = taggedSeries.filter(
        (t) => !(t.ticker === res.data.ticker && t.market === res.data.market) && !t.isPrimary
      );
      const primaryItem = {
        ticker: res.data.ticker,
        company_name: res.data.company_name,
        market: res.data.market,
        currency: res.data.currency,
        chart_series: res.data.chart_series,
        forecast: res.data.forecast,
        period_return_pct: res.data.trend_summary?.period_return_pct ?? 0,
        latest_close: res.data.indicators_snapshot?.latest_close,
        isPrimary: true,
        color: TAG_COLORS[0],
      };

      if (existingOthers.length > 0) {
        const refreshedOthers = await Promise.all(
          existingOthers.map(async (item, idx) => {
            try {
              const tagRes = await api.post('/technical/tag-series', {
                ticker: item.ticker,
                market: item.market,
                company_name: item.company_name,
                period: targetPeriod,
                include_forecast: Boolean(targetIncludeForecast),
                forecast_days: targetIncludeForecast ? Number(targetForecastDays) : 0,
              });
              return {
                ...tagRes.data,
                isPrimary: false,
                color: TAG_COLORS[(idx + 1) % TAG_COLORS.length],
              };
            } catch {
              return item;
            }
          })
        );
        setTaggedSeries([primaryItem, ...refreshedOthers]);
      } else {
        setTaggedSeries([primaryItem]);
      }

      setActiveSubTab('charts');
      showToast(`Technical analysis completed for ${targetCompany.ticker}!`, 'success');
      loadHistory();
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Failed to complete technical analysis.';
      setAnalysisError(msg);
      showToast(msg, 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  // Tag an additional company onto the same chart
  const handleAddTaggedCompany = async (companyObj) => {
    if (!companyObj?.ticker || !companyObj?.market) return;
    const key = `${companyObj.ticker.toUpperCase()}:${companyObj.market.toUpperCase()}`;
    if (taggedSeries.some((t) => `${t.ticker}:${t.market}` === key)) {
      showToast(`${companyObj.ticker} (${companyObj.market}) is already tagged on the chart.`, 'error');
      setShowTagDropdown(false);
      return;
    }
    if (taggedSeries.length >= TAG_COLORS.length) {
      showToast(`Maximum ${TAG_COLORS.length} companies can be tagged simultaneously on the chart.`, 'error');
      return;
    }

    setAddingTag(true);
    setShowTagDropdown(false);
    setTagQuery('');
    try {
      const res = await api.post('/technical/tag-series', {
        ticker: companyObj.ticker,
        market: companyObj.market,
        company_name: companyObj.name || companyObj.company_name,
        period,
        include_forecast: Boolean(includeForecast),
        forecast_days: includeForecast ? Number(forecastDays) : 0,
      });
      const nextColor = TAG_COLORS[taggedSeries.length % TAG_COLORS.length];
      setTaggedSeries((prev) => [
        ...prev,
        {
          ...res.data,
          isPrimary: false,
          color: nextColor,
        },
      ]);
      showToast(`Tagged ${res.data.ticker} (${res.data.market}) onto the indicator chart!`, 'success');
    } catch (err) {
      const msg = err.response?.data?.detail || `Failed to tag ${companyObj.ticker}.`;
      showToast(msg, 'error');
    } finally {
      setAddingTag(false);
    }
  };

  const handleRemoveTaggedCompany = (ticker, market) => {
    setTaggedSeries((prev) => {
      if (prev.length <= 1) return prev;
      return prev
        .filter((t) => !(t.ticker === ticker && t.market === market))
        .map((t, idx) => ({ ...t, color: TAG_COLORS[idx % TAG_COLORS.length] }));
    });
    setHoverIdx(null);
  };

  const handleLoadSavedAnalysis = async (analysisId) => {
    try {
      setAnalyzing(true);
      setHoverIdx(null);
      const res = await api.get(`/technical/${analysisId}`);
      setAnalysisResult(res.data);
      setSelectedExchange(res.data.market);
      setTagExchange(res.data.market);
      setSelectedCompany({
        ticker: res.data.ticker,
        name: res.data.company_name,
        market: res.data.market,
        country: res.data.market === 'NSE' || res.data.market === 'BSE' ? 'India' : 'United States',
      });
      setPeriod(res.data.period || '1 Year');
      const loadedForecastDays = res.data.forecast_days ?? 14;
      setIncludeForecast(loadedForecastDays > 0 && Boolean(res.data.forecast?.available));
      if (loadedForecastDays > 0) setForecastDays(loadedForecastDays);

      setTaggedSeries([
        {
          ticker: res.data.ticker,
          company_name: res.data.company_name,
          market: res.data.market,
          currency: res.data.currency,
          chart_series: res.data.chart_series || [],
          forecast: res.data.forecast || {},
          period_return_pct: res.data.trend_summary?.period_return_pct ?? 0,
          latest_close: res.data.indicators_snapshot?.latest_close,
          isPrimary: true,
          color: TAG_COLORS[0],
        },
      ]);
      setActiveSubTab('charts');
      showToast(`Loaded saved technical report for ${res.data.ticker}!`, 'success');
    } catch (err) {
      showToast('Failed to load saved technical report.', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleDeleteSaved = async (analysisId, e) => {
    e.stopPropagation();
    try {
      await api.delete(`/technical/${analysisId}`);
      setHistory((prev) => prev.filter((h) => h.analysis_id !== analysisId));
      if (analysisResult?.analysis_id === analysisId) {
        setAnalysisResult(null);
        setTaggedSeries([]);
      }
      showToast('Saved technical report deleted.', 'success');
    } catch (err) {
      showToast('Failed to delete report.', 'error');
    }
  };

  const currencySym =
    analysisResult?.currency === 'INR' || selectedExchange === 'NSE' || selectedExchange === 'BSE' ? '₹' : '$';

  const isMultiCompany = taggedSeries.length > 1;
  const activeSeriesList = useMemo(() => {
    if (taggedSeries.length > 0) return taggedSeries;
    if (!analysisResult) return [];
    return [
      {
        ticker: analysisResult.ticker,
        company_name: analysisResult.company_name,
        market: analysisResult.market,
        currency: analysisResult.currency,
        chart_series: analysisResult.chart_series || [],
        forecast: analysisResult.forecast || {},
        isPrimary: true,
        color: TAG_COLORS[0],
      },
    ];
  }, [taggedSeries, analysisResult]);

  // Unified SVG Geometry supporting BOTH Single-Company Indicators & Multi-Company Tagged Comparison + Future Forecast
  const chartGeometry = useMemo(() => {
    if (!analysisResult || activeSeriesList.length === 0) return null;
    const primary = activeSeriesList[0];
    const primaryHist = primary.chart_series || [];
    if (primaryHist.length < 2) return null;

    const showForecastLayer = includeForecast && activeSeriesList.some((s) => s.forecast?.available);
    const primaryForecast =
      showForecastLayer && primary.forecast?.available ? primary.forecast.projections || [] : [];

    // Master date timeline built from primary history + primary forecast dates (if forecast enabled)
    const histDates = primaryHist.map((d) => d.date);
    const futDates = primaryForecast.map((p) => p.date);
    const allDates = [...histDates, ...futDates];
    const dateToIdx = new Map(allDates.map((dt, idx) => [dt, idx]));

    const usePctScale = isMultiCompany && multiCompareScale === 'pct';

    const width = 880;
    const height = 275;
    const padL = 62;
    const padR = 20;
    const padTop = 22;
    const padBottom = 30;
    const usableW = width - padL - padR;
    const usableH = height - padTop - padBottom;

    // Prepare aligned series for every tagged company
    const allYValues = [];
    const preparedTagged = activeSeriesList.map((comp) => {
      const compHist = comp.chart_series || [];
      const basePrice = compHist[0]?.close || 1;
      const toVal = (p) => (usePctScale ? ((p / basePrice) - 1) * 100 : p);

      const histMap = new Map();
      const alignedHist = [];
      compHist.forEach((pt) => {
        const idx = dateToIdx.get(pt.date);
        if (idx === undefined || pt.close == null) return;
        const val = toVal(pt.close);
        allYValues.push(val);
        const entry = { idx, date: pt.date, rawPrice: pt.close, yVal: val, pt };
        alignedHist.push(entry);
        histMap.set(idx, entry);
      });

      // Single-company SMA/EMA overlays contribute to Y domain
      if (!isMultiCompany) {
        compHist.forEach((d) => {
          if (overlays.sma20 && d.sma_20 != null) allYValues.push(d.sma_20);
          if (overlays.sma50 && d.sma_50 != null) allYValues.push(d.sma_50);
          if (overlays.sma200 && d.sma_200 != null) allYValues.push(d.sma_200);
          if (overlays.ema12 && d.ema_12 != null) allYValues.push(d.ema_12);
          if (overlays.ema26 && d.ema_26 != null) allYValues.push(d.ema_26);
        });
      }

      const alignedForecast = [];
      const futMap = new Map();
      if (showForecastLayer && comp.forecast?.available && comp.forecast.projections?.length) {
        const lastHistPt = alignedHist[alignedHist.length - 1];
        if (lastHistPt) {
          alignedForecast.push({
            idx: lastHistPt.idx,
            date: lastHistPt.date,
            rawPrice: lastHistPt.rawPrice,
            yVal: lastHistPt.yVal,
            lowerVal: lastHistPt.yVal,
            upperVal: lastHistPt.yVal,
            lowerRaw: lastHistPt.rawPrice,
            upperRaw: lastHistPt.rawPrice,
          });
        }
        comp.forecast.projections.forEach((proj, fOffset) => {
          // Align by date if present, otherwise offset directly after primary todayIdx
          const idx = dateToIdx.get(proj.date) ?? histDates.length + fOffset;
          if (idx >= allDates.length) return;
          const yVal = toVal(proj.predicted_close);
          const lowerVal = toVal(proj.lower_bound);
          const upperVal = toVal(proj.upper_bound);
          allYValues.push(yVal);
          if (!isMultiCompany) {
            allYValues.push(lowerVal, upperVal);
          }
          const fEntry = {
            idx,
            date: proj.date,
            rawPrice: proj.predicted_close,
            yVal,
            lowerVal,
            upperVal,
            lowerRaw: proj.lower_bound,
            upperRaw: proj.upper_bound,
            cumRet: proj.cumulative_return_pct,
          };
          alignedForecast.push(fEntry);
          futMap.set(idx, fEntry);
        });
      }

      return {
        ...comp,
        basePrice,
        alignedHist,
        alignedForecast,
        histMap,
        futMap,
      };
    });

    const minRaw = allYValues.length ? Math.min(...allYValues) : 0;
    const maxRaw = allYValues.length ? Math.max(...allYValues) : 100;
    const padVal = Math.max((maxRaw - minRaw) * 0.08, 0.5);
    const minY = minRaw - padVal;
    const maxY = maxRaw + padVal;
    const rangeY = Math.max(maxY - minY, 1e-6);

    const nTotal = allDates.length;
    const xAt = (i) => padL + (i / Math.max(nTotal - 1, 1)) * usableW;
    const yAt = (val) => padTop + ((maxY - val) / rangeY) * usableH;

    const buildPathXY = (points) => {
      let path = '';
      points.forEach((p) => {
        const x = xAt(p.idx).toFixed(1);
        const y = yAt(p.yVal).toFixed(1);
        path += path === '' ? `M ${x} ${y}` : ` L ${x} ${y}`;
      });
      return path;
    };

    const buildOverlayPath = (arr, accessor) => {
      let path = '';
      arr.forEach((item, idx) => {
        const val = accessor(item);
        if (val === null || val === undefined || isNaN(val)) return;
        const x = xAt(idx).toFixed(1);
        const y = yAt(val).toFixed(1);
        path += path === '' ? `M ${x} ${y}` : ` L ${x} ${y}`;
      });
      return path;
    };

    const companyPaths = preparedTagged.map((comp) => {
      let bandPolygon = '';
      if (!isMultiCompany && comp.alignedForecast.length > 1) {
        const upperPts = comp.alignedForecast.map(
          (p) => `${xAt(p.idx).toFixed(1)},${yAt(p.upperVal).toFixed(1)}`
        );
        const lowerPts = [...comp.alignedForecast]
          .reverse()
          .map((p) => `${xAt(p.idx).toFixed(1)},${yAt(p.lowerVal).toFixed(1)}`);
        bandPolygon = [...upperPts, ...lowerPts].join(' ');
      }
      return {
        ...comp,
        histPath: buildPathXY(comp.alignedHist),
        forecastPath: comp.alignedForecast.length > 1 ? buildPathXY(comp.alignedForecast) : '',
        bandPolygon,
      };
    });

    const sma20Path = !isMultiCompany && overlays.sma20 ? buildOverlayPath(primaryHist, (d) => d.sma_20) : '';
    const sma50Path = !isMultiCompany && overlays.sma50 ? buildOverlayPath(primaryHist, (d) => d.sma_50) : '';
    const sma200Path = !isMultiCompany && overlays.sma200 ? buildOverlayPath(primaryHist, (d) => d.sma_200) : '';
    const ema12Path = !isMultiCompany && overlays.ema12 ? buildOverlayPath(primaryHist, (d) => d.ema_12) : '';
    const ema26Path = !isMultiCompany && overlays.ema26 ? buildOverlayPath(primaryHist, (d) => d.ema_26) : '';

    const todayIdx = histDates.length - 1;
    const todayX = xAt(todayIdx);

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const val = maxY - t * rangeY;
      return {
        y: padTop + t * usableH,
        label: usePctScale ? `${val >= 0 ? '+' : ''}${val.toFixed(1)}%` : `${currencySym}${val.toFixed(2)}`,
      };
    });

    const xTickIndices = [
      0,
      Math.floor(histDates.length * 0.33),
      Math.floor(histDates.length * 0.66),
      todayIdx,
      ...(futDates.length > 0 ? [nTotal - 1] : []),
    ];
    const uniqueXTicks = [...new Set(xTickIndices)].map((idx) => ({
      x: xAt(idx),
      label: allDates[idx] || '',
    }));

    // RSI & MACD sub-charts for primary company
    const rsiH = 115;
    const rsiTop = 14;
    const rsiBot = 22;
    const rsiUsableH = rsiH - rsiTop - rsiBot;
    const yRsi = (r) => rsiTop + ((100 - r) / 100) * rsiUsableH;
    const rsiPath = buildOverlayPath(primaryHist, (d) => d.rsi_14);

    const macdH = 125;
    const macdTop = 14;
    const macdBot = 22;
    const macdUsableH = macdH - macdTop - macdBot;
    const macdVals = [];
    primaryHist.forEach((d) => {
      if (d.macd != null) macdVals.push(d.macd);
      if (d.macd_signal != null) macdVals.push(d.macd_signal);
      if (d.macd_hist != null) macdVals.push(d.macd_hist);
    });
    const maxAbsMacd = Math.max(...macdVals.map((v) => Math.abs(v)), 0.01) * 1.15;
    const yMacd = (v) => macdTop + ((maxAbsMacd - v) / (2 * maxAbsMacd)) * macdUsableH;
    const macdZeroY = yMacd(0);
    const macdLinePath = buildOverlayPath(primaryHist, (d) => d.macd);
    const macdSignalPath = buildOverlayPath(primaryHist, (d) => d.macd_signal);
    const barW = Math.max(1.5, Math.min(6, (usableW / Math.max(nTotal, 1)) * 0.65));

    return {
      width,
      height,
      padL,
      padR,
      padTop,
      padBottom,
      usableW,
      allDates,
      primaryHist,
      futDates,
      todayIdx,
      todayX,
      usePctScale,
      showForecastLayer,
      xAt,
      yAt,
      companyPaths,
      sma20Path,
      sma50Path,
      sma200Path,
      ema12Path,
      ema26Path,
      yTicks,
      uniqueXTicks,
      rsiH,
      yRsi,
      rsiPath,
      macdH,
      yMacd,
      macdZeroY,
      macdLinePath,
      macdSignalPath,
      barW,
    };
  }, [analysisResult, activeSeriesList, includeForecast, isMultiCompany, multiCompareScale, overlays, currencySym]);

  const signalColorClass = (signal) => {
    if (signal === 'Upward Trend') return 'bg-emerald-950 text-emerald-300 border-emerald-800';
    if (signal === 'Downward Trend') return 'bg-rose-950 text-rose-300 border-rose-800';
    return 'bg-amber-950 text-amber-300 border-amber-800';
  };

  return (
    <div className="space-y-6">
      {/* 1. Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 p-5 bg-gradient-to-r from-slate-900 via-sky-950/40 to-slate-900 border border-slate-800 rounded-2xl shadow-xl">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-sky-400 mb-1">
            <Activity size={15} /> Agent 4: Technical Analysis & ML Forecasting Agent
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">
            Multi-Company Indicator Charts, Technical Signals & Optional Future Forecast
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Computes SMA, EMA, RSI (14), MACD, volatility, and compares tagged companies with optional future predictions via{' '}
            <code className="text-sky-300">bestmodel.keras</code>.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-3 py-1 bg-sky-950 text-sky-300 border border-sky-800 rounded-lg text-xs font-semibold flex items-center gap-1.5">
            <Cpu size={14} className="text-sky-400" />
            Keras + Scikit-Learn Engine
          </span>
          <span className="px-3 py-1 bg-slate-800 text-slate-300 border border-slate-700 rounded-lg text-xs font-mono">
            NSE • BSE • NASDAQ • NYSE
          </span>
        </div>
      </div>

      {/* 2. Search & Configuration Controls */}
      <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-lg space-y-4">
        {/* Exchange Selector */}
        <div>
          <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-2 flex items-center gap-1.5">
            <Building2 size={14} className="text-sky-400" /> Select Stock Market / Exchange:
          </label>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {EXCHANGES.map((exch) => (
              <button
                key={exch.id}
                type="button"
                onClick={() => handleSelectExchange(exch.id)}
                className={`p-3 rounded-xl border text-left flex flex-col justify-between transition ${
                  selectedExchange === exch.id
                    ? 'bg-sky-600/20 border-sky-500 text-white shadow-md ring-1 ring-sky-500/50'
                    : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold flex items-center gap-1.5">
                    <span>{exch.flag}</span>
                    <span>{exch.name}</span>
                  </span>
                  <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400">
                    {exch.country}
                  </span>
                </div>
                <span className="text-[11px] text-slate-400 truncate mt-1">{exch.full}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Autocomplete + Period + Include Forecast Toggle + Forecast Horizon + Run */}
        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-4 relative" ref={autocompleteRef}>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-1.5 flex items-center gap-1.5">
              <Search size={13} className="text-sky-400" /> Search Primary Company ({selectedExchange}):
            </label>
            <div className="relative">
              <input
                type="text"
                value={
                  searchQuery !== ''
                    ? searchQuery
                    : selectedCompany?.ticker
                    ? `${selectedCompany.name} (${selectedCompany.ticker})`
                    : ''
                }
                onChange={(e) => {
                  const val = e.target.value;
                  setSearchQuery(val);
                  setSelectedCompany(null);
                  setSuggestions([]);
                  setShowSuggestions(val.trim().length > 0);
                }}
                onFocus={() => {
                  if (searchQuery.trim().length > 0) setShowSuggestions(true);
                }}
                placeholder={`Search ${selectedExchange} (e.g. ${
                  selectedExchange === 'NSE' ? 'TCS, INFY, RELIANCE' : 'AAPL, MSFT, NVDA'
                })...`}
                className="w-full px-4 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white text-xs placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-sky-500 transition"
              />
              {loadingSuggestions && (
                <div className="absolute right-3 top-2.5 text-slate-400">
                  <RefreshCw size={15} className="animate-spin" />
                </div>
              )}
            </div>

            {showSuggestions && searchQuery.trim().length > 0 && (
              <div className="absolute left-0 right-0 top-full mt-1 bg-slate-900 border border-slate-700 rounded-xl shadow-2xl z-30 max-h-64 overflow-y-auto divide-y divide-slate-800/80">
                {loadingSuggestions ? (
                  <div className="p-4 text-center text-xs text-slate-400">
                    Searching {selectedExchange}...
                  </div>
                ) : suggestions.length > 0 ? (
                  suggestions.map((c, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setSelectedCompany(c);
                        setSearchQuery('');
                        setShowSuggestions(false);
                      }}
                      className="w-full px-4 py-2.5 text-left hover:bg-sky-950/40 flex items-center justify-between text-xs transition"
                    >
                      <div className="flex flex-col">
                        <span className="font-bold text-white">{c.name}</span>
                        <span className="text-[11px] text-slate-400 font-mono">{c.ticker}</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-[10px]">
                        <span className="px-2 py-0.5 bg-slate-800 text-sky-300 rounded border border-slate-700 font-semibold font-mono">
                          {c.market}
                        </span>
                        <span className="text-slate-400 font-medium">{c.country}</span>
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="p-4 text-center text-xs text-slate-400">No matching companies found.</div>
                )}
              </div>
            )}
          </div>

          <div className="md:col-span-2">
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-1.5">
              Time Period
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white text-xs focus:outline-none focus:ring-2 focus:ring-sky-500"
            >
              {PERIOD_OPTIONS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          <div className="md:col-span-3">
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-1.5">
              Future Prediction (If Required)
            </label>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setIncludeForecast((v) => !v)}
                className={`px-3 py-2.5 rounded-xl border text-xs font-bold transition shrink-0 ${
                  includeForecast
                    ? 'bg-violet-600/25 border-violet-500 text-violet-200'
                    : 'bg-slate-950 border-slate-700 text-slate-400'
                }`}
              >
                {includeForecast ? 'ON' : 'OFF'}
              </button>
              <select
                value={forecastDays}
                disabled={!includeForecast}
                onChange={(e) => setForecastDays(Number(e.target.value))}
                className="w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white text-xs focus:outline-none focus:ring-2 focus:ring-violet-500 disabled:opacity-40"
              >
                {FORECAST_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="md:col-span-3">
            <button
              type="button"
              onClick={() => handleRunAnalysis()}
              disabled={analyzing}
              className="w-full py-2.5 bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold rounded-xl flex items-center justify-center gap-2 shadow-lg transition disabled:opacity-50"
            >
              {analyzing ? (
                <>
                  <RefreshCw size={14} className="animate-spin" />
                  <span>Computing Indicators...</span>
                </>
              ) : (
                <>
                  <Activity size={14} />
                  <span>Run Technical Analysis</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Error Banner */}
      {analysisError && (
        <div className="p-4 bg-rose-950/60 border border-rose-800 rounded-xl text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle size={16} className="shrink-0 text-rose-400" />
          <span>{analysisError}</span>
        </div>
      )}

      {/* 3. Technical Analysis Result Dashboard */}
      {analysisResult && (
        <div className="space-y-4">
          {/* Header & Signal Scorecard */}
          <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-xl flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-xl font-bold text-white">
                  {analysisResult.company_name} ({analysisResult.ticker})
                </h3>
                <span className="px-2 py-0.5 bg-sky-950 text-sky-300 border border-sky-800 rounded font-mono text-[11px] font-bold">
                  {analysisResult.market}
                </span>
                <span className="px-2 py-0.5 bg-slate-800 text-slate-300 border border-slate-700 rounded text-[11px]">
                  {analysisResult.period} • {analysisResult.trend_summary?.trading_sessions} Sessions
                </span>
              </div>
              <div className="text-xs text-slate-400 flex flex-wrap items-center gap-2 mt-1.5">
                <span>
                  Latest Close:{' '}
                  <strong className="text-white font-mono">
                    {currencySym}
                    {analysisResult.indicators_snapshot?.latest_close}
                  </strong>
                </span>
                <span>•</span>
                <span>
                  Period Return:{' '}
                  <strong
                    className={`font-mono ${
                      (analysisResult.trend_summary?.period_return_pct ?? 0) >= 0
                        ? 'text-emerald-400'
                        : 'text-rose-400'
                    }`}
                  >
                    {(analysisResult.trend_summary?.period_return_pct ?? 0) >= 0 ? '+' : ''}
                    {analysisResult.trend_summary?.period_return_pct}%
                  </strong>
                </span>
                <span>•</span>
                <span>
                  Source: <strong className="text-slate-200">{analysisResult.data_source}</strong>
                </span>
              </div>
            </div>

            {/* Technical Signal Badge Card */}
            <div className="flex items-center gap-3 bg-slate-950/80 p-3 rounded-xl border border-slate-800">
              <div className="text-center">
                <span className="text-[10px] uppercase font-bold text-slate-400 block tracking-wider">
                  Indicator Score
                </span>
                <div className="text-2xl font-black text-sky-400 font-mono">
                  {analysisResult.technical_score}
                  <span className="text-xs font-normal text-slate-500">/100</span>
                </div>
              </div>
              <div className="border-l border-slate-800 pl-3 space-y-0.5">
                <span className="text-[10px] uppercase font-semibold text-slate-400 block">
                  Current Indicator Signal
                </span>
                <span
                  className={`inline-block px-2.5 py-0.5 rounded text-xs font-bold border ${signalColorClass(
                    analysisResult.overall_signal
                  )}`}
                >
                  {analysisResult.overall_signal === 'Upward Trend' &&
                  analysisResult.trend_summary?.trend_regime === 'Downtrend'
                    ? 'Upward Trend (Short-Term Recovery)'
                    : analysisResult.overall_signal === 'Downward Trend' &&
                      analysisResult.trend_summary?.trend_regime === 'Uptrend'
                    ? 'Downward Trend (Short-Term Pullback)'
                    : analysisResult.overall_signal}
                </span>
                <span className="text-[10px] text-slate-400 block">
                  {analysisResult.period} Overall Trend:{' '}
                  <strong className="text-white">
                    {analysisResult.trend_summary?.trend_regime} (
                    {(analysisResult.trend_summary?.period_return_pct ?? 0) >= 0 ? '+' : ''}
                    {analysisResult.trend_summary?.period_return_pct}%)
                  </strong>
                </span>
              </div>
            </div>
          </div>

          {/* Sub-Tabs Navigation */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {[
                { id: 'charts', label: 'Tagged Companies & Forecast Chart', icon: BarChart2 },
                { id: 'signals', label: 'Technical Signals & Conditions', icon: Sparkles },
                { id: 'indicators', label: 'Indicators & Volatility', icon: Activity },
                { id: 'ml-model', label: 'ML Forecast & Model Benchmark', icon: Cpu },
              ].map((tab) => {
                const Icon = tab.icon;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveSubTab(tab.id)}
                    className={`px-3 py-1.5 text-xs font-bold rounded-lg flex items-center gap-1.5 transition ${
                      activeSubTab === tab.id
                        ? 'bg-sky-600 text-white shadow'
                        : 'text-slate-400 hover:text-white hover:bg-slate-800'
                    }`}
                  >
                    <Icon size={13} />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              {onAddToWatchlist && (() => {
                const norm = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
                const alreadySaved = watchlist.some((w) => norm(w.ticker) === norm(analysisResult.ticker));
                return (
                <button
                  type="button"
                  onClick={() =>
                    onAddToWatchlist({
                      ticker: analysisResult.ticker,
                      name: analysisResult.company_name,
                      market: analysisResult.market,
                    })
                  }
                  disabled={alreadySaved}
                  className={`px-2.5 py-1 text-xs rounded-lg font-semibold flex items-center gap-1.5 transition ${
                    alreadySaved
                      ? 'bg-slate-800 text-slate-400 border border-slate-700 cursor-not-allowed'
                      : 'bg-emerald-950 hover:bg-emerald-900 text-emerald-300 border border-emerald-800'
                  }`}
                >
                  <Bookmark
                    size={12}
                    className={alreadySaved ? 'fill-slate-400' : ''}
                  />
                  <span>
                    {alreadySaved ? 'In Watchlist' : '+ Watchlist'}
                  </span>
                </button>
                );
              })()}
              <button
                type="button"
                onClick={() => window.print()}
                className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg text-xs font-medium border border-slate-700 flex items-center gap-1.5 transition"
              >
                <Printer size={12} />
                <span>Print Dossier</span>
              </button>
            </div>
          </div>

          {/* SUB-TAB 1: TAGGED COMPANIES INDICATOR & FUTURE PREDICTION CHART */}
          {activeSubTab === 'charts' && chartGeometry && (
            <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-4">
              {/* Tagged Companies Bar */}
              <div className="p-3.5 bg-slate-950/75 border border-slate-800 rounded-xl space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-xs font-bold text-white flex items-center gap-2">
                    <TrendingUp size={14} className="text-sky-400" />
                    <span>Tagged Companies on Chart ({activeSeriesList.length}/{TAG_COLORS.length}):</span>
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {/* Scale Switcher when 2+ companies tagged */}
                    {isMultiCompany && (
                      <div className="flex items-center bg-slate-900 border border-slate-700 rounded-lg p-0.5 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setMultiCompareScale('pct')}
                          className={`px-2 py-0.5 rounded font-semibold transition ${
                            multiCompareScale === 'pct' ? 'bg-sky-600 text-white' : 'text-slate-400'
                          }`}
                        >
                          % Return Scale
                        </button>
                        <button
                          type="button"
                          onClick={() => setMultiCompareScale('price')}
                          className={`px-2 py-0.5 rounded font-semibold transition ${
                            multiCompareScale === 'price' ? 'bg-sky-600 text-white' : 'text-slate-400'
                          }`}
                        >
                          Raw Price
                        </button>
                      </div>
                    )}

                    {/* Inline Future Prediction Horizon Switch */}
                    <div className="flex items-center gap-1.5 text-[11px]">
                      <button
                        type="button"
                        onClick={() => {
                          const nextVal = !includeForecast;
                          setIncludeForecast(nextVal);
                          if (nextVal && !analysisResult.forecast?.available) {
                            handleRunAnalysis({ includeForecast: true, forecastDays });
                          }
                        }}
                        className={`px-2.5 py-1 rounded-lg border font-semibold transition ${
                          includeForecast
                            ? 'bg-violet-950 text-violet-200 border-violet-700'
                            : 'bg-slate-900 text-slate-400 border-slate-700'
                        }`}
                      >
                        Future Prediction: {includeForecast ? `ON (${forecastDays}d)` : 'OFF'}
                      </button>
                      {includeForecast && (
                        <select
                          value={forecastDays}
                          onChange={(e) => {
                            const nextDays = Number(e.target.value);
                            setForecastDays(nextDays);
                            handleRunAnalysis({ includeForecast: true, forecastDays: nextDays });
                          }}
                          className="px-2 py-1 bg-slate-900 border border-slate-700 rounded-lg text-white text-[11px]"
                        >
                          {FORECAST_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.value}d Forecast
                            </option>
                          ))}
                        </select>
                      )}
                    </div>
                  </div>
                </div>

                {/* Active Tagged Pills + Tag Picker */}
                <div className="flex flex-wrap items-center gap-2">
                  {activeSeriesList.map((comp) => (
                    <div
                      key={`${comp.ticker}-${comp.market}`}
                      className="flex items-center gap-1.5 px-2.5 py-1 bg-slate-900 border border-slate-700 rounded-lg text-xs"
                    >
                      <span
                        className="w-2.5 h-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: comp.color }}
                      />
                      <span className="font-bold text-white font-mono">{comp.ticker}</span>
                      <span className="text-[10px] text-slate-400">({comp.market})</span>
                      {activeSeriesList.length > 1 && (
                        <button
                          type="button"
                          onClick={() => handleRemoveTaggedCompany(comp.ticker, comp.market)}
                          className="ml-0.5 text-slate-500 hover:text-rose-400 transition"
                          title={`Untag ${comp.ticker}`}
                        >
                          <X size={12} />
                        </button>
                      )}
                    </div>
                  ))}

                  {/* "+ Tag Company" Search Dropdown */}
                  <div className="relative" ref={tagBoxRef}>
                    <div className="flex items-center gap-1">
                      <select
                        value={tagExchange}
                        onChange={(e) => {
                          setTagExchange(e.target.value);
                          setTagQuery('');
                          setTagSuggestions([]);
                          setShowTagDropdown(false);
                        }}
                        className="px-2 py-1 bg-slate-900 border border-slate-700 rounded-lg text-[11px] text-slate-200 font-mono"
                      >
                        {EXCHANGES.map((ex) => (
                          <option key={ex.id} value={ex.id}>
                            {ex.id}
                          </option>
                        ))}
                      </select>
                      <div className="relative">
                        <input
                          type="text"
                          value={tagQuery}
                          onFocus={() => {
                            if (tagQuery.trim().length > 0) setShowTagDropdown(true);
                          }}
                          onChange={(e) => {
                            const val = e.target.value;
                            setTagQuery(val);
                            setTagSuggestions([]);
                            setShowTagDropdown(val.trim().length > 0);
                          }}
                          placeholder="+ Tag company to compare..."
                          className="w-48 pl-2.5 pr-6 py-1 bg-slate-900 border border-slate-700 rounded-lg text-[11px] text-white placeholder-slate-500 focus:outline-none focus:ring-1 focus:ring-sky-500"
                        />
                        {(addingTag || loadingTagSuggestions) && (
                          <RefreshCw size={11} className="animate-spin text-sky-400 absolute right-2 top-2" />
                        )}
                      </div>
                    </div>

                    {showTagDropdown && tagQuery.trim().length > 0 && (
                      <div className="absolute left-0 top-full mt-1 w-72 bg-slate-900 border border-slate-700 rounded-xl shadow-2xl z-30 max-h-56 overflow-y-auto divide-y divide-slate-800">
                        {loadingTagSuggestions ? (
                          <div className="p-3 text-center text-xs text-slate-400">Searching {tagExchange}...</div>
                        ) : tagSuggestions.length > 0 ? (
                          tagSuggestions.map((c, idx) => (
                            <button
                              key={idx}
                              type="button"
                              onClick={() => handleAddTaggedCompany(c)}
                              className="w-full px-3 py-2 text-left hover:bg-sky-950/40 flex items-center justify-between text-xs"
                            >
                              <div>
                                <span className="font-bold text-white block">{c.name}</span>
                                <span className="text-[10px] text-slate-400 font-mono">{c.ticker}</span>
                              </div>
                              <span className="text-[10px] px-1.5 py-0.5 bg-slate-800 text-sky-300 rounded font-mono">
                                + Tag ({c.market})
                              </span>
                            </button>
                          ))
                        ) : (
                          <div className="p-3 text-center text-xs text-slate-400">No matching companies found.</div>
                        )}
                      </div>
                    )}
                  </div>
                </div>

                {/* Quick 1-click Watchlist Tagging */}
                {(() => {
                  const norm = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
                  const quickCandidates = watchlist.filter(
                    (w, idx, arr) =>
                      arr.findIndex((x) => norm(x.ticker) === norm(w.ticker)) === idx &&
                      !activeSeriesList.some((a) => norm(a.ticker) === norm(w.ticker))
                  );
                  if (quickCandidates.length === 0) return null;
                  return (
                    <div className="flex flex-wrap items-center gap-1.5 pt-1 border-t border-slate-800/80 text-[11px]">
                      <span className="text-slate-400">Quick tag from Watchlist:</span>
                      {quickCandidates.slice(0, 6).map((w) => (
                        <button
                          key={`${w.ticker}-${w.market}`}
                          type="button"
                          disabled={addingTag}
                          onClick={() =>
                            handleAddTaggedCompany({
                              ticker: w.ticker,
                              name: w.company_name,
                              market: w.market || selectedExchange,
                            })
                          }
                          className="px-2 py-0.5 bg-slate-900 hover:bg-sky-950/60 text-sky-300 border border-slate-700 rounded-md flex items-center gap-1 transition"
                        >
                          <Plus size={10} />
                          <span className="font-mono">{w.ticker}</span>
                        </button>
                      ))}
                    </div>
                  );
                })()}
              </div>

              {/* Single-Company Indicator Overlay Toggles */}
              {!isMultiCompany && (
                <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
                  <span className="text-[11px] font-semibold text-slate-400 uppercase tracking-wider">
                    Technical Overlays ({analysisResult.ticker}):
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    {[
                      { key: 'sma20', label: 'SMA 20', color: 'bg-amber-400' },
                      { key: 'sma50', label: 'SMA 50', color: 'bg-emerald-400' },
                      { key: 'sma200', label: 'SMA 200', color: 'bg-rose-400' },
                      { key: 'ema12', label: 'EMA 12', color: 'bg-cyan-300' },
                      { key: 'ema26', label: 'EMA 26', color: 'bg-orange-400' },
                    ].map((item) => (
                      <button
                        key={item.key}
                        type="button"
                        onClick={() => setOverlays((prev) => ({ ...prev, [item.key]: !prev[item.key] }))}
                        className={`px-2 py-1 rounded-md border flex items-center gap-1.5 transition ${
                          overlays[item.key]
                            ? 'bg-slate-800 border-slate-600 text-white'
                            : 'bg-slate-950 border-slate-800 text-slate-500'
                        }`}
                      >
                        <span className={`w-2 h-2 rounded-full ${item.color}`} />
                        <span>{item.label}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Interactive Multi-Company Hover Readout Strip */}
              <div className="px-3 py-2 bg-slate-950/90 border border-slate-800 rounded-xl flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                {hoverIdx !== null && chartGeometry.allDates[hoverIdx] ? (
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="text-slate-400">
                      Date: <strong className="text-white">{chartGeometry.allDates[hoverIdx]}</strong>
                    </span>
                    {hoverIdx > chartGeometry.todayIdx && (
                      <span className="px-1.5 py-0.5 bg-violet-950 text-violet-300 border border-violet-800 rounded text-[10px]">
                        FUTURE PREDICTION
                      </span>
                    )}
                    {chartGeometry.companyPaths.map((comp) => {
                      const hPt = comp.histMap.get(hoverIdx);
                      const fPt = comp.futMap.get(hoverIdx);
                      const pt = hPt || fPt;
                      if (!pt) return null;
                      const sym = comp.currency === 'INR' ? '₹' : '$';
                      return (
                        <span key={`${comp.ticker}-${comp.market}`} className="flex items-center gap-1">
                          <span className="w-2 h-2 rounded-full" style={{ backgroundColor: comp.color }} />
                          <strong className="text-white">{comp.ticker}:</strong>
                          <span>
                            {sym}
                            {pt.rawPrice}
                          </span>
                          {chartGeometry.usePctScale && (
                            <span className={pt.yVal >= 0 ? 'text-emerald-400' : 'text-rose-400'}>
                              ({pt.yVal >= 0 ? '+' : ''}
                              {pt.yVal.toFixed(2)}%)
                            </span>
                          )}
                        </span>
                      );
                    })}
                  </div>
                ) : (
                  <span className="text-slate-400">
                    Hover across the chart to inspect tagged companies
                    {chartGeometry.showForecastLayer ? ' and dashed future predictions' : ''}.
                  </span>
                )}
              </div>

              {/* Main Unified Price + Tagged Companies + Future Forecast SVG */}
              <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl">
                <svg
                  viewBox={`0 0 ${chartGeometry.width} ${chartGeometry.height}`}
                  className="w-full h-64 select-none"
                  onMouseLeave={() => setHoverIdx(null)}
                  onMouseMove={(e) => {
                    const rect = e.currentTarget.getBoundingClientRect();
                    const relX = ((e.clientX - rect.left) / rect.width) * chartGeometry.width;
                    const idx = Math.round(
                      ((relX - chartGeometry.padL) / chartGeometry.usableW) *
                        (chartGeometry.allDates.length - 1)
                    );
                    if (idx >= 0 && idx < chartGeometry.allDates.length) {
                      setHoverIdx(idx);
                    }
                  }}
                >
                  {/* Gridlines */}
                  {chartGeometry.yTicks.map((t, i) => (
                    <g key={i}>
                      <line
                        x1={chartGeometry.padL}
                        y1={t.y}
                        x2={chartGeometry.width - chartGeometry.padR}
                        y2={t.y}
                        stroke="#1e293b"
                        strokeDasharray="3 3"
                      />
                      <text x={chartGeometry.padL - 6} y={t.y + 3} textAnchor="end" fill="#64748b" fontSize="9">
                        {t.label}
                      </text>
                    </g>
                  ))}

                  {/* Vertical "TODAY" Separator when forecast is active */}
                  {chartGeometry.showForecastLayer && chartGeometry.futDates.length > 0 && (
                    <g>
                      <line
                        x1={chartGeometry.todayX}
                        y1={chartGeometry.padTop}
                        x2={chartGeometry.todayX}
                        y2={chartGeometry.height - chartGeometry.padBottom}
                        stroke="#8b5cf6"
                        strokeDasharray="4 4"
                        strokeWidth="1.2"
                      />
                      <text
                        x={chartGeometry.todayX}
                        y={chartGeometry.padTop - 6}
                        textAnchor="middle"
                        fill="#a78bfa"
                        fontSize="9"
                        fontWeight="bold"
                      >
                        TODAY | {forecastDays}D FORECAST →
                      </text>
                    </g>
                  )}

                  {/* Single-Company Moving Average Overlays */}
                  {chartGeometry.sma200Path && (
                    <path d={chartGeometry.sma200Path} fill="none" stroke="#fb7185" strokeWidth="1.3" opacity="0.85" />
                  )}
                  {chartGeometry.sma50Path && (
                    <path d={chartGeometry.sma50Path} fill="none" stroke="#34d399" strokeWidth="1.4" opacity="0.9" />
                  )}
                  {chartGeometry.sma20Path && (
                    <path d={chartGeometry.sma20Path} fill="none" stroke="#fbbf24" strokeWidth="1.4" opacity="0.9" />
                  )}
                  {chartGeometry.ema26Path && (
                    <path d={chartGeometry.ema26Path} fill="none" stroke="#fb923c" strokeWidth="1.2" strokeDasharray="3 2" />
                  )}
                  {chartGeometry.ema12Path && (
                    <path d={chartGeometry.ema12Path} fill="none" stroke="#67e8f9" strokeWidth="1.2" strokeDasharray="3 2" />
                  )}

                  {/* Tagged Companies: Band, Historical Solid Line, Future Dashed Forecast */}
                  {chartGeometry.companyPaths.map((comp) => (
                    <g key={`${comp.ticker}-${comp.market}`}>
                      {comp.bandPolygon && (
                        <polygon points={comp.bandPolygon} fill={comp.color} opacity="0.14" />
                      )}
                      {comp.histPath && (
                        <path d={comp.histPath} fill="none" stroke={comp.color} strokeWidth="2" />
                      )}
                      {comp.forecastPath && (
                        <path
                          d={comp.forecastPath}
                          fill="none"
                          stroke={comp.color}
                          strokeWidth="2.1"
                          strokeDasharray="5 3"
                          opacity="0.95"
                        />
                      )}
                    </g>
                  ))}

                  {/* Hover Crosshair & Dots */}
                  {hoverIdx !== null && chartGeometry.allDates[hoverIdx] && (
                    <g>
                      <line
                        x1={chartGeometry.xAt(hoverIdx)}
                        y1={chartGeometry.padTop}
                        x2={chartGeometry.xAt(hoverIdx)}
                        y2={chartGeometry.height - chartGeometry.padBottom}
                        stroke="#94a3b8"
                        strokeWidth="1"
                        strokeDasharray="2 2"
                      />
                      {chartGeometry.companyPaths.map((comp) => {
                        const pt = comp.histMap.get(hoverIdx) || comp.futMap.get(hoverIdx);
                        if (!pt) return null;
                        return (
                          <circle
                            key={`dot-${comp.ticker}-${comp.market}`}
                            cx={chartGeometry.xAt(hoverIdx)}
                            cy={chartGeometry.yAt(pt.yVal)}
                            r="4"
                            fill={comp.color}
                            stroke="#0f172a"
                            strokeWidth="1.5"
                          />
                        );
                      })}
                    </g>
                  )}

                  {/* X-axis Dates */}
                  {chartGeometry.uniqueXTicks.map((t, i) => (
                    <text
                      key={i}
                      x={t.x}
                      y={chartGeometry.height - 8}
                      textAnchor="middle"
                      fill="#64748b"
                      fontSize="9"
                    >
                      {t.label}
                    </text>
                  ))}
                </svg>
              </div>

              {/* Sub-Charts: RSI(14) & MACD(12,26,9) for Primary Company */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-300">
                      RSI (14) Momentum Oscillator — {analysisResult.ticker}
                    </span>
                    <span className="font-mono text-indigo-300">
                      Latest: {analysisResult.indicators_snapshot?.rsi_14 ?? 'N/A'} ({analysisResult.rsi_zone})
                    </span>
                  </div>
                  <svg viewBox={`0 0 ${chartGeometry.width} ${chartGeometry.rsiH}`} className="w-full h-28">
                    {[70, 50, 30].map((lvl) => (
                      <g key={lvl}>
                        <line
                          x1={chartGeometry.padL}
                          y1={chartGeometry.yRsi(lvl)}
                          x2={chartGeometry.width - chartGeometry.padR}
                          y2={chartGeometry.yRsi(lvl)}
                          stroke={lvl === 70 ? '#fb7185' : lvl === 30 ? '#34d399' : '#334155'}
                          strokeDasharray="3 3"
                          opacity="0.6"
                        />
                        <text x={chartGeometry.padL - 6} y={chartGeometry.yRsi(lvl) + 3} textAnchor="end" fill="#64748b" fontSize="9">
                          {lvl}
                        </text>
                      </g>
                    ))}
                    {chartGeometry.rsiPath && (
                      <path d={chartGeometry.rsiPath} fill="none" stroke="#818cf8" strokeWidth="1.8" />
                    )}
                  </svg>
                </div>

                <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="font-bold text-slate-300">
                      MACD (12, 26, 9) & Histogram — {analysisResult.ticker}
                    </span>
                    <span className="font-mono text-cyan-300">
                      MACD: {analysisResult.indicators_snapshot?.macd ?? 'N/A'} | Sig:{' '}
                      {analysisResult.indicators_snapshot?.macd_signal ?? 'N/A'}
                    </span>
                  </div>
                  <svg viewBox={`0 0 ${chartGeometry.width} ${chartGeometry.macdH}`} className="w-full h-28">
                    <line
                      x1={chartGeometry.padL}
                      y1={chartGeometry.macdZeroY}
                      x2={chartGeometry.width - chartGeometry.padR}
                      y2={chartGeometry.macdZeroY}
                      stroke="#334155"
                    />
                    {chartGeometry.primaryHist.map((d, idx) => {
                      if (d.macd_hist == null) return null;
                      const x = chartGeometry.xAt(idx) - chartGeometry.barW / 2;
                      const yVal = chartGeometry.yMacd(d.macd_hist);
                      const yTop = Math.min(yVal, chartGeometry.macdZeroY);
                      const barH = Math.max(1, Math.abs(yVal - chartGeometry.macdZeroY));
                      return (
                        <rect
                          key={idx}
                          x={x}
                          y={yTop}
                          width={chartGeometry.barW}
                          height={barH}
                          fill={d.macd_hist >= 0 ? '#10b981' : '#f43f5e'}
                          opacity="0.65"
                        />
                      );
                    })}
                    {chartGeometry.macdLinePath && (
                      <path d={chartGeometry.macdLinePath} fill="none" stroke="#22d3ee" strokeWidth="1.6" />
                    )}
                    {chartGeometry.macdSignalPath && (
                      <path d={chartGeometry.macdSignalPath} fill="none" stroke="#f59e0b" strokeWidth="1.4" />
                    )}
                  </svg>
                </div>
              </div>

              {/* Bottom Alert Banner (Requested Explicitly) */}
              <div
                role="alert"
                className="p-3.5 bg-amber-950/50 border border-amber-700/70 rounded-xl text-xs text-amber-200 flex items-start gap-2.5 shadow-inner"
              >
                <AlertTriangle size={16} className="shrink-0 text-amber-400 mt-0.5" />
                <div>
                  <strong className="text-amber-300 uppercase tracking-wide text-[11px] block mb-0.5">
                    Forecast Alert & Disclaimer
                  </strong>
                  <span>
                    Disclaimer: This is not guaranteed data; future prediction is not guaranteed and it is AI-generated
                    analysis based on past predictions and observed historical trends. Treat indicator charts and
                    projected prices as analytical guidance only, not guaranteed outcomes.
                  </span>
                </div>
              </div>
            </div>
          )}

          {/* SUB-TAB 2: TECHNICAL SIGNALS & CONDITIONS */}
          {activeSubTab === 'signals' && (
            <div className="space-y-4">
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                <div className="flex items-center justify-between pb-2 border-b border-slate-800">
                  <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                    <Sparkles size={14} className="text-sky-400" /> Technical Trend Synthesis
                  </h4>
                  <span
                    className={`px-2.5 py-0.5 rounded text-xs font-bold border ${signalColorClass(
                      analysisResult.overall_signal
                    )}`}
                  >
                    {analysisResult.overall_signal}
                  </span>
                </div>
                <div className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                  {analysisResult.executive_summary}
                </div>
              </div>

              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5 pb-2 border-b border-slate-800">
                  <ShieldCheck size={14} className="text-sky-400" /> Predefined Technical Conditions Evaluated
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {(analysisResult.conditions_detected || []).map((cond, i) => (
                    <div key={i} className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">{cond.name}</span>
                        <span
                          className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase border ${
                            cond.status === 'bullish'
                              ? 'bg-emerald-950 text-emerald-300 border-emerald-800'
                              : cond.status === 'bearish'
                              ? 'bg-rose-950 text-rose-300 border-rose-800'
                              : 'bg-amber-950 text-amber-300 border-amber-800'
                          }`}
                        >
                          {cond.signal}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">{cond.detail}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* SUB-TAB 3: INDICATORS & VOLATILITY BREAKDOWN */}
          {activeSubTab === 'indicators' && (
            <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-5">
              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                  Moving Averages (SMA & EMA)
                </h4>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                  {[
                    {
                      label: 'SMA (20)',
                      val: analysisResult.indicators_snapshot?.sma_20,
                      diff: analysisResult.indicators_snapshot?.dist_sma_20_pct,
                    },
                    {
                      label: 'SMA (50)',
                      val: analysisResult.indicators_snapshot?.sma_50,
                      diff: analysisResult.indicators_snapshot?.dist_sma_50_pct,
                    },
                    {
                      label: 'SMA (200)',
                      val: analysisResult.indicators_snapshot?.sma_200,
                      diff: analysisResult.indicators_snapshot?.dist_sma_200_pct,
                    },
                    { label: 'EMA (12)', val: analysisResult.indicators_snapshot?.ema_12 },
                    { label: 'EMA (26)', val: analysisResult.indicators_snapshot?.ema_26 },
                    { label: 'EMA (50)', val: analysisResult.indicators_snapshot?.ema_50 },
                  ].map((m, idx) => (
                    <div key={idx} className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                      <span className="text-[11px] text-slate-400 uppercase font-medium">{m.label}</span>
                      <div className="text-base font-black text-white font-mono">
                        {m.val != null ? `${currencySym}${m.val}` : 'N/A'}
                      </div>
                      {m.diff != null && (
                        <span
                          className={`text-[10px] font-mono block ${
                            m.diff >= 0 ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          Price {m.diff >= 0 ? '+' : ''}
                          {m.diff}% vs MA
                        </span>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              <div className="space-y-2">
                <h4 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                  Momentum Oscillators & Historical Volatility
                </h4>
                <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">RSI (14)</span>
                    <div className="text-lg font-black text-indigo-400 font-mono">
                      {analysisResult.indicators_snapshot?.rsi_14 ?? 'N/A'}
                    </div>
                    <span className="text-[10px] text-slate-500 block">{analysisResult.rsi_zone}</span>
                  </div>

                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">MACD Line</span>
                    <div className="text-lg font-black text-cyan-300 font-mono">
                      {analysisResult.indicators_snapshot?.macd ?? 'N/A'}
                    </div>
                    <span className="text-[10px] text-slate-500 block">
                      Sig: {analysisResult.indicators_snapshot?.macd_signal ?? 'N/A'}
                    </span>
                  </div>

                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">20d Volatility (Ann.)</span>
                    <div className="text-lg font-black text-white font-mono">
                      {analysisResult.volatility_metrics?.annualized_volatility_20d_pct}%
                    </div>
                    <span className="text-[10px] text-slate-500 block">
                      Regime: {analysisResult.volatility_metrics?.volatility_regime}
                    </span>
                  </div>

                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">Period Volatility</span>
                    <div className="text-lg font-black text-white font-mono">
                      {analysisResult.volatility_metrics?.period_annualized_volatility_pct}%
                    </div>
                    <span className="text-[10px] text-slate-500 block">
                      Daily σ: {analysisResult.volatility_metrics?.daily_std_pct}%
                    </span>
                  </div>

                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">Max Drawdown</span>
                    <div className="text-lg font-black text-rose-400 font-mono">
                      {analysisResult.volatility_metrics?.max_drawdown_pct}%
                    </div>
                    <span className="text-[10px] text-slate-500 block">Peak-to-Trough</span>
                  </div>

                  <div className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl space-y-1">
                    <span className="text-[11px] text-slate-400 uppercase">Trend Slope (Ann.)</span>
                    <div className="text-lg font-black text-white font-mono">
                      {(analysisResult.trend_summary?.annualized_trend_slope_pct ?? 0) >= 0 ? '+' : ''}
                      {analysisResult.trend_summary?.annualized_trend_slope_pct}%
                    </div>
                    <span className="text-[10px] text-slate-500 block">{analysisResult.trend_summary?.trend_regime}</span>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* SUB-TAB 4: ML FORECAST & MULTI-MODEL BENCHMARK */}
          {activeSubTab === 'ml-model' && (
            <div className="space-y-4">
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                  <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                    <Cpu size={14} className="text-violet-400" />
                    Future Price Forecast — {analysisResult.forecast?.model_used || 'bestmodel.keras'}
                  </h4>
                  {analysisResult.forecast?.available && (
                    <span className="px-2.5 py-0.5 bg-violet-950 text-violet-300 border border-violet-800 rounded text-xs font-mono font-bold">
                      Artifact: bestmodel.keras
                    </span>
                  )}
                </div>

                {analysisResult.forecast?.available ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                      <div className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl">
                        <span className="text-[11px] text-slate-400 uppercase">Current Base Close</span>
                        <div className="text-lg font-black text-white font-mono mt-1">
                          {currencySym}
                          {analysisResult.forecast.base_close}
                        </div>
                      </div>
                      <div className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl">
                        <span className="text-[11px] text-slate-400 uppercase">
                          {analysisResult.forecast.forecast_days}-Day Projected Price
                        </span>
                        <div className="text-lg font-black text-violet-300 font-mono mt-1">
                          {currencySym}
                          {analysisResult.forecast.projected_end_close}
                        </div>
                      </div>
                      <div className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl">
                        <span className="text-[11px] text-slate-400 uppercase">Live Stock Holdout Acc.</span>
                        <div className="text-lg font-black text-emerald-400 font-mono mt-1">
                          {analysisResult.forecast.live_validation?.live_price_accuracy_pct ?? 'N/A'}%
                        </div>
                        <span className="text-[10px] text-slate-500">
                          MAPE: {analysisResult.forecast.live_validation?.live_mape_pct ?? 'N/A'}%
                        </span>
                      </div>
                      <div className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl">
                        <span className="text-[11px] text-slate-400 uppercase">Projected Horizon Move</span>
                        <div
                          className={`text-lg font-black font-mono mt-1 ${
                            analysisResult.forecast.projected_change_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                          }`}
                        >
                          {analysisResult.forecast.projected_change_pct >= 0 ? '+' : ''}
                          {analysisResult.forecast.projected_change_pct}%
                        </div>
                      </div>
                    </div>

                    <div className="overflow-x-auto rounded-lg border border-slate-800 max-h-64 overflow-y-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-slate-950 text-slate-400 text-[11px] uppercase sticky top-0 border-b border-slate-800">
                          <tr>
                            <th className="py-2 px-3">Step</th>
                            <th className="py-2 px-3">Trading Date</th>
                            <th className="py-2 px-3 text-right">Projected Price</th>
                            <th className="py-2 px-3 text-right">Daily Return</th>
                            <th className="py-2 px-3 text-right">Cumulative</th>
                            <th className="py-2 px-3 text-right">Lower (-1σ)</th>
                            <th className="py-2 px-3 text-right">Upper (+1σ)</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/60 font-mono text-slate-300">
                          {analysisResult.forecast.projections.map((p) => (
                            <tr key={p.day} className="hover:bg-slate-800/40">
                              <td className="py-1.5 px-3 text-slate-400">+{p.day}d</td>
                              <td className="py-1.5 px-3 font-bold text-white">{p.date}</td>
                              <td className="py-1.5 px-3 text-right text-violet-300 font-bold">
                                {currencySym}
                                {p.predicted_close}
                              </td>
                              <td className="py-1.5 px-3 text-right">
                                {p.predicted_daily_return_pct >= 0 ? '+' : ''}
                                {p.predicted_daily_return_pct}%
                              </td>
                              <td
                                className={`py-1.5 px-3 text-right ${
                                  p.cumulative_return_pct >= 0 ? 'text-emerald-400' : 'text-rose-400'
                                }`}
                              >
                                {p.cumulative_return_pct >= 0 ? '+' : ''}
                                {p.cumulative_return_pct}%
                              </td>
                              <td className="py-1.5 px-3 text-right text-slate-400">
                                {currencySym}
                                {p.lower_bound}
                              </td>
                              <td className="py-1.5 px-3 text-right text-slate-400">
                                {currencySym}
                                {p.upper_bound}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </>
                ) : (
                  <div className="p-4 bg-slate-950/70 border border-slate-800 rounded-xl text-xs text-amber-300">
                    {analysisResult.forecast?.reason || 'Forecast unavailable for this ticker.'}
                  </div>
                )}
              </div>

              {modelBenchmarkInfo?.models_compared?.length > 0 && (
                <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                    <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                      <Layers size={14} className="text-emerald-400" />
                      Multi-Model Benchmark & Normalization Pipeline
                    </h4>
                    <span className="text-[11px] text-slate-400 font-mono">
                      {modelBenchmarkInfo.dataset?.total_rows?.toLocaleString()} rows •{' '}
                      {modelBenchmarkInfo.preprocessing?.stocks_included} stocks •{' '}
                      {modelBenchmarkInfo.preprocessing?.normalization}
                    </span>
                  </div>

                  <div className="overflow-x-auto rounded-lg border border-slate-800">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-950 text-slate-400 text-[11px] uppercase border-b border-slate-800">
                        <tr>
                          <th className="py-2.5 px-3">Model Architecture</th>
                          <th className="py-2.5 px-3">Framework</th>
                          <th className="py-2.5 px-3">Input Shape</th>
                          <th className="py-2.5 px-3 text-right">Price Accuracy (100-MAPE)</th>
                          <th className="py-2.5 px-3 text-right">MAPE</th>
                          <th className="py-2.5 px-3 text-right">R² (Price)</th>
                          <th className="py-2.5 px-3 text-right">RMSE (Ret)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60 font-mono text-slate-300">
                        {modelBenchmarkInfo.models_compared.map((m, idx) => {
                          const isSelectedKeras =
                            m.model_name === modelBenchmarkInfo.selected_keras_model?.model_name;
                          return (
                            <tr
                              key={idx}
                              className={
                                isSelectedKeras ? 'bg-violet-950/30 border-l-4 border-violet-500 font-bold' : ''
                              }
                            >
                              <td className="py-2 px-3 text-white">
                                {m.model_name}
                                {isSelectedKeras && (
                                  <span className="ml-2 px-1.5 py-0.5 text-[10px] bg-violet-900 text-violet-200 rounded">
                                    bestmodel.keras
                                  </span>
                                )}
                              </td>
                              <td className="py-2 px-3 text-slate-400">{m.framework}</td>
                              <td className="py-2 px-3 text-slate-400">{m.input_type}</td>
                              <td className="py-2 px-3 text-right text-emerald-400 font-bold">
                                {m.price_accuracy_pct}%
                              </td>
                              <td className="py-2 px-3 text-right">{m.mape_pct}%</td>
                              <td className="py-2 px-3 text-right">{m.r2_price}</td>
                              <td className="py-2 px-3 text-right">{m.rmse_return_pct}%</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* 4. Persisted Technical Reports History */}
      <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-lg space-y-3">
        <div className="flex items-center justify-between border-b border-slate-800 pb-2">
          <div className="flex items-center gap-2">
            <Clock size={15} className="text-sky-400" />
            <h3 className="text-xs font-bold text-white uppercase tracking-wider">
              Persisted Technical Reports ({history.length})
            </h3>
          </div>
          <button
            type="button"
            onClick={loadHistory}
            disabled={loadingHistory}
            className="p-1 text-slate-400 hover:text-white rounded"
            title="Refresh history"
          >
            <RefreshCw size={13} className={loadingHistory ? 'animate-spin' : ''} />
          </button>
        </div>

        {history.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {history.map((h) => (
              <div
                key={h.analysis_id}
                onClick={() => handleLoadSavedAnalysis(h.analysis_id)}
                className="p-3 bg-slate-950/70 hover:bg-slate-800/60 border border-slate-800 rounded-xl cursor-pointer transition flex items-center justify-between group"
              >
                <div>
                  <div className="flex items-center gap-1.5">
                    <span className="font-bold text-white text-xs">{h.ticker}</span>
                    <span className="px-1.5 py-0.2 bg-sky-950 text-sky-300 border border-sky-900 rounded text-[10px] font-mono">
                      {h.market}
                    </span>
                    <span className="text-[10px] font-bold text-sky-400">{h.overall_signal}</span>
                  </div>
                  <span className="text-[11px] text-slate-400 block truncate max-w-[190px] mt-0.5">
                    {h.company_name} • {h.period} ({h.forecast_days > 0 ? `${h.forecast_days}d` : 'No Forecast'})
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono mt-0.5 block">
                    {new Date(h.retrieved_at).toLocaleString()}
                  </span>
                </div>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={(e) => handleDeleteSaved(h.analysis_id, e)}
                    className="p-1.5 text-slate-500 hover:text-rose-400 rounded-md transition"
                    title="Delete report"
                  >
                    <Trash2 size={13} />
                  </button>
                  <ChevronRight size={14} className="text-slate-600 group-hover:text-white transition" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-slate-500">
            No technical analyses saved yet. Select a stock above and click "Run Technical Analysis".
          </div>
        )}
      </div>

      {/* Toast Notification */}
      {toast.message && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-4 py-3 rounded-xl shadow-2xl text-xs font-medium flex items-center gap-2 border transition ${
            toast.type === 'error'
              ? 'bg-rose-950 text-rose-200 border-rose-800'
              : 'bg-emerald-950 text-emerald-200 border-emerald-800'
          }`}
        >
          {toast.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle size={16} />}
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
}
