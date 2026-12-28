import {
  formatDecimalAsPct,
  formatNum,
  formatPrice,
  getCurrencySymbol,
} from "../components/technical/formatters.js";

export function buildConditionMap(conditions) {
  const map = {};
  for (const c of Array.isArray(conditions) ? conditions : []) {
    if (c?.condition_id) map[c.condition_id] = c;
  }
  return map;
}

function fmtCurrencyVal(val, market, curr) {
  if (val === null || val === undefined || Number.isNaN(Number(val))) return null;
  return `${curr}${formatPrice(val, market)}`;
}

export function deriveTrendInsight(trend, ind, meta) {
  const cls = (trend?.classification || "").toUpperCase();
  const obs = meta?.observation_count;
  const ret20 = ind?.return_20d;
  const parts = [];
  if (obs != null) parts.push(`${obs} sessions`);
  if (ret20 !== null && ret20 !== undefined) {
    parts.push(`20D Return: ${formatDecimalAsPct(ret20, true)}`);
  }
  const valuesLine = parts.length ? parts.join(" · ") : null;

  if (cls === "UPWARD") {
    return {
      status: "Upward Trend",
      headline: "Overall historical trend is upward.",
      valuesLine,
      tone: "positive",
      detail: trend.explanation,
      available: true,
    };
  }
  if (cls === "DOWNWARD") {
    return {
      status: "Downward Trend",
      headline: "Overall historical trend is downward.",
      valuesLine,
      tone: "negative",
      detail: trend.explanation,
      available: true,
    };
  }
  if (cls === "MIXED") {
    return {
      status: "Mixed Signals",
      headline: "Historical trend shows mixed signals.",
      valuesLine,
      tone: "neutral",
      detail: trend.explanation,
      available: true,
    };
  }
  return {
    status: "Unavailable",
    headline: "Historical trend unavailable.",
    valuesLine: obs != null ? `${obs} sessions observed` : null,
    tone: "muted",
    detail:
      trend?.explanation ||
      "Historical trend classification requires >= 34 valid trading sessions.",
    available: false,
  };
}

export function deriveMomentumInsight(ind, avail, condMap) {
  const rsi = ind?.rsi_14;
  const rsiAvail = avail?.rsi_14;
  const rsiCond = condMap.RSI_MOMENTUM_ZONE;
  const isAvailable =
    rsi !== null &&
    rsi !== undefined &&
    !Number.isNaN(Number(rsi)) &&
    (rsiAvail ? Boolean(rsiAvail.available) : true);

  if (!isAvailable) {
    return {
      status: "Unavailable",
      headline: "RSI(14) momentum reading unavailable.",
      valuesLine: null,
      tone: "muted",
      detail:
        rsiAvail?.reason ||
        rsiCond?.availability_reason ||
        rsiCond?.explanation ||
        "RSI(14) requires at least 15 valid trading sessions.",
      available: false,
    };
  }

  const valParts = [`RSI(14): ${formatNum(rsi, 2)}`];
  if (ind?.return_5d !== null && ind?.return_5d !== undefined) {
    valParts.push(`5D: ${formatDecimalAsPct(ind.return_5d, true)}`);
  }
  if (ind?.return_20d !== null && ind?.return_20d !== undefined) {
    valParts.push(`20D: ${formatDecimalAsPct(ind.return_20d, true)}`);
  }
  const valuesLine = valParts.join(" · ");

  const st = (rsiCond?.state || "").toUpperCase();
  if (st === "OVERBOUGHT" || rsi >= 70) {
    return {
      status: "Overbought",
      headline: "Momentum is strong (overbought levels).",
      valuesLine,
      tone: "positive",
      detail: rsiCond?.explanation || `RSI(14) stands at ${formatNum(rsi, 2)} (>= 70.0).`,
      available: true,
    };
  }
  if (st === "OVERSOLD" || rsi <= 30) {
    return {
      status: "Oversold",
      headline: "Momentum is weakening (oversold levels).",
      valuesLine,
      tone: "negative",
      detail: rsiCond?.explanation || `RSI(14) stands at ${formatNum(rsi, 2)} (<= 30.0).`,
      available: true,
    };
  }
  if (rsi >= 55) {
    return {
      status: "Bullish",
      headline: "Momentum is positive.",
      valuesLine,
      tone: "positive",
      detail: rsiCond?.explanation || `RSI(14) stands at ${formatNum(rsi, 2)}.`,
      available: true,
    };
  }
  if (rsi <= 45) {
    return {
      status: "Softening",
      headline: "Momentum is weakening.",
      valuesLine,
      tone: "negative",
      detail: rsiCond?.explanation || `RSI(14) stands at ${formatNum(rsi, 2)}.`,
      available: true,
    };
  }
  return {
    status: "Neutral",
    headline: "Momentum is neutral.",
    valuesLine,
    tone: "neutral",
    detail:
      rsiCond?.explanation ||
      `RSI(14) sits in neutral territory at ${formatNum(rsi, 2)}.`,
    available: true,
  };
}

export function deriveVolatilityInsight(vol, ind, avail) {
  const vol20 = vol?.volatility_20 ?? ind?.volatility_20 ?? null;
  const vol20Ann = vol?.volatility_20_annualized ?? ind?.volatility_20_annualized ?? null;
  const vol60 = vol?.volatility_60 ?? ind?.volatility_60 ?? null;
  const vol60Ann = vol?.volatility_60_annualized ?? ind?.volatility_60_annualized ?? null;
  const ratio = vol?.volatility_ratio_20_to_60 ?? null;
  const regime = (vol?.volatility_regime || "").toUpperCase();

  const hasVol20 = vol20 !== null && vol20 !== undefined && !Number.isNaN(Number(vol20));
  const hasVol60 = vol60 !== null && vol60 !== undefined && !Number.isNaN(Number(vol60));

  if (hasVol20 && hasVol60) {
    const valParts = [
      `20D: ${formatDecimalAsPct(vol20)} daily (${formatDecimalAsPct(vol20Ann)} ann.)`,
      `60D: ${formatDecimalAsPct(vol60)} daily (${formatDecimalAsPct(vol60Ann)} ann.)`,
    ];
    if (ratio !== null && ratio !== undefined && !Number.isNaN(Number(ratio))) {
      valParts.push(`Ratio: ${formatNum(ratio, 2)}x`);
    }
    const valuesLine = valParts.join(" · ");

    if (regime === "LOW_VS_60D" || regime === "LOW") {
      return {
        status: "Low vs 60D",
        headline: "Realized volatility is subdued.",
        valuesLine,
        tone: "positive",
        detail: vol.explanation,
        available: true,
      };
    }
    if (regime === "ELEVATED_VS_60D" || regime === "ELEVATED" || regime === "HIGH") {
      return {
        status: "Elevated vs 60D",
        headline: "Realized volatility is elevated.",
        valuesLine,
        tone: "negative",
        detail: vol.explanation,
        available: true,
      };
    }
    if (regime === "FLAT_ZERO_VOLATILITY") {
      return {
        status: "Flat (0.00%)",
        headline: "Historical prices show zero volatility.",
        valuesLine,
        tone: "neutral",
        detail: vol.explanation,
        available: true,
      };
    }
    return {
      status: "Normal vs 60D",
      headline: "Realized volatility is normal.",
      valuesLine,
      tone: "neutral",
      detail:
        vol.explanation ||
        `20-session daily volatility is ${formatDecimalAsPct(vol20)} vs 60-session ${formatDecimalAsPct(vol60)}.`,
      available: true,
    };
  }

  if (hasVol20) {
    return {
      status: "20D Only",
      headline: "Short-term volatility available; 60D baseline unavailable.",
      valuesLine: `20D: ${formatDecimalAsPct(vol20)} daily (${formatDecimalAsPct(vol20Ann)} ann.) · 60D: Requires >= 61 sessions`,
      tone: "neutral",
      detail:
        vol?.explanation ||
        avail?.volatility_60?.reason ||
        "60-session volatility baseline requires at least 61 valid trading sessions.",
      available: true,
    };
  }

  return {
    status: "Unavailable",
    headline: "Volatility history unavailable.",
    valuesLine: null,
    tone: "muted",
    detail:
      vol?.explanation ||
      avail?.volatility_20?.reason ||
      "Volatility(20) requires at least 21 valid trading sessions; 60-session comparison requires 61.",
    available: false,
  };
}

export function deriveMovingAverageInsight(ind, avail, condMap, market, latestClose) {
  const curr = getCurrencySymbol(market);
  const vs20 = condMap.PRICE_VS_SMA_20;
  const vs50 = condMap.PRICE_VS_SMA_50;
  const vs200 = condMap.PRICE_VS_SMA_200;

  const avail20 = Boolean(avail?.sma_20?.available ?? (ind?.sma_20 != null && vs20?.data_available));
  const avail50 = Boolean(avail?.sma_50?.available ?? (ind?.sma_50 != null && vs50?.data_available));
  const avail200 = Boolean(avail?.sma_200?.available ?? (ind?.sma_200 != null && vs200?.data_available));

  const maParts = [];
  if (avail20 && ind?.sma_20 != null) maParts.push(`SMA20: ${fmtCurrencyVal(ind.sma_20, market, curr)}`);
  if (avail50 && ind?.sma_50 != null) maParts.push(`SMA50: ${fmtCurrencyVal(ind.sma_50, market, curr)}`);
  if (avail200 && ind?.sma_200 != null) {
    maParts.push(`SMA200: ${fmtCurrencyVal(ind.sma_200, market, curr)}`);
  } else {
    maParts.push("SMA200: Unavailable (<200 sessions)");
  }

  const emaParts = [];
  if (ind?.ema_12 != null) emaParts.push(`EMA12: ${fmtCurrencyVal(ind.ema_12, market, curr)}`);
  if (ind?.ema_26 != null) emaParts.push(`EMA26: ${fmtCurrencyVal(ind.ema_26, market, curr)}`);
  if (ind?.ema_50 != null) emaParts.push(`EMA50: ${fmtCurrencyVal(ind.ema_50, market, curr)}`);

  const valuesLine =
    maParts.length || emaParts.length
      ? `${maParts.join(" · ")}${emaParts.length ? ` | ${emaParts.join(" · ")}` : ""}`
      : null;

  const getRel = (cond, maVal) => {
    const st = (cond?.state || "").toUpperCase();
    if (st.includes("ABOVE")) return "ABOVE";
    if (st.includes("BELOW")) return "BELOW";
    if (st.includes("AT_")) return "AT";
    if (latestClose != null && maVal != null) {
      return latestClose > maVal ? "ABOVE" : latestClose < maVal ? "BELOW" : "AT";
    }
    return "UNAVAILABLE";
  };

  const rel20 = avail20 ? getRel(vs20, ind?.sma_20) : "UNAVAILABLE";
  const rel50 = avail50 ? getRel(vs50, ind?.sma_50) : "UNAVAILABLE";
  const rel200 = avail200 ? getRel(vs200, ind?.sma_200) : "UNAVAILABLE";

  if (avail50 && avail200) {
    if (rel50 === "ABOVE" && rel200 === "ABOVE") {
      return {
        status: "Above SMA 50 & 200",
        headline: "Price is above both 50D and 200D moving averages.",
        valuesLine,
        tone: "positive",
        detail: `${vs50?.explanation || ""} ${vs200?.explanation || ""}`.trim(),
        available: true,
      };
    }
    if (rel50 === "BELOW" && rel200 === "BELOW") {
      return {
        status: "Below SMA 50 & 200",
        headline: "Price is below both 50D and 200D moving averages.",
        valuesLine,
        tone: "negative",
        detail: `${vs50?.explanation || ""} ${vs200?.explanation || ""}`.trim(),
        available: true,
      };
    }
    return {
      status: "Mixed MA Alignment",
      headline: "Moving-average position is mixed.",
      valuesLine,
      tone: "neutral",
      detail: `${vs50?.explanation || ""} ${vs200?.explanation || ""}`.trim(),
      available: true,
    };
  }

  if (avail50) {
    const isAbove = rel50 === "ABOVE";
    return {
      status: isAbove ? "Above SMA 50" : "Below SMA 50",
      headline: isAbove
        ? "Current price is above its 50-day moving average."
        : "Current price is below its 50-day moving average.",
      valuesLine,
      tone: isAbove ? "positive" : "negative",
      detail: `${vs50?.explanation || ""} ${avail?.sma_200?.reason || vs200?.availability_reason || "SMA 200 requires 200 valid trading sessions."}`.trim(),
      available: true,
    };
  }

  if (avail20) {
    const isAbove = rel20 === "ABOVE";
    return {
      status: isAbove ? "Above SMA 20" : "Below SMA 20",
      headline: isAbove
        ? "Current price is above its 20-day moving average."
        : "Current price is below its 20-day moving average.",
      valuesLine,
      tone: isAbove ? "positive" : "negative",
      detail: `${vs20?.explanation || ""} ${avail?.sma_50?.reason || "SMA 50 requires 50 sessions and SMA 200 requires 200 sessions."}`.trim(),
      available: true,
    };
  }

  return {
    status: "Unavailable",
    headline: "Moving averages unavailable.",
    valuesLine: emaParts.length ? emaParts.join(" · ") : null,
    tone: "muted",
    detail:
      avail?.sma_20?.reason ||
      vs20?.availability_reason ||
      "SMA 20 / 50 / 200 require at least 20 / 50 / 200 valid trading sessions respectively.",
    available: false,
  };
}

export function deriveMacdInsight(ind, avail, condMap) {
  const macdCond = condMap.MACD_SIGNAL_CROSSOVER;
  const zeroCond = condMap.MACD_ZERO_CROSSOVER;

  const hasMacdLine = ind?.macd !== null && ind?.macd !== undefined;
  const hasSignal = ind?.macd_signal !== null && ind?.macd_signal !== undefined;
  const hasHist = ind?.macd_histogram !== null && ind?.macd_histogram !== undefined;
  const sigAvail = avail?.macd_signal ? Boolean(avail.macd_signal.available) : hasSignal;

  if (!hasMacdLine || !hasSignal || !sigAvail) {
    const partialLine = hasMacdLine ? `MACD Line: ${formatNum(ind.macd, 3)} · Signal/Hist: Requires 34 sessions` : null;
    return {
      status: "Unavailable",
      headline: "MACD signal unavailable.",
      valuesLine: partialLine,
      tone: "muted",
      detail:
        avail?.macd_signal?.reason ||
        macdCond?.availability_reason ||
        "MACD(12, 26, 9) signal and histogram require at least 34 valid trading sessions (35 for consecutive crossover check).",
      available: false,
    };
  }

  const valuesLine = `MACD: ${formatNum(ind.macd, 3)} · Signal: ${formatNum(ind.macd_signal, 3)} · Hist: ${hasHist ? formatNum(ind.macd_histogram, 3) : "—"}`;
  const sigState = (macdCond?.state || "").toUpperCase();
  const zeroState = (zeroCond?.state || "").toUpperCase();

  if (sigState === "BULLISH_SIGNAL_CROSSOVER_EVENT") {
    return {
      status: "Bullish Crossover",
      headline: "Bullish MACD signal-line crossover detected.",
      valuesLine,
      tone: "positive",
      detail: macdCond?.explanation || zeroCond?.explanation || valuesLine,
      available: true,
    };
  }
  if (sigState === "BEARISH_SIGNAL_CROSSOVER_EVENT") {
    return {
      status: "Bearish Crossover",
      headline: "Bearish MACD signal-line crossover detected.",
      valuesLine,
      tone: "negative",
      detail: macdCond?.explanation || zeroCond?.explanation || valuesLine,
      available: true,
    };
  }
  if (sigState === "STATE_MACD_ABOVE_SIGNAL" || (!sigState && ind.macd > ind.macd_signal)) {
    const isAboveZero = zeroState.includes("POSITIVE") || ind.macd > 0;
    return {
      status: isAboveZero ? "Bullish (Above Signal)" : "Recovering (Above Signal)",
      headline: isAboveZero
        ? "MACD is positive and above its signal line."
        : "MACD sits above its signal line (below zero).",
      valuesLine,
      tone: isAboveZero ? "positive" : "neutral",
      detail: macdCond?.explanation || zeroCond?.explanation || valuesLine,
      available: true,
    };
  }
  if (sigState === "STATE_MACD_BELOW_SIGNAL" || (!sigState && ind.macd < ind.macd_signal)) {
    const isBelowZero = zeroState.includes("NEGATIVE") || ind.macd < 0;
    return {
      status: isBelowZero ? "Bearish (Below Signal)" : "Softening (Below Signal)",
      headline: isBelowZero
        ? "MACD is negative and below its signal line."
        : "MACD sits below its signal line (above zero).",
      valuesLine,
      tone: isBelowZero ? "negative" : "neutral",
      detail: macdCond?.explanation || zeroCond?.explanation || valuesLine,
      available: true,
    };
  }

  return {
    status: "Balanced",
    headline: "MACD matches its signal line.",
    valuesLine,
    tone: "neutral",
    detail: macdCond?.explanation || zeroCond?.explanation || valuesLine,
    available: true,
  };
}

export function deriveTechnicalInsightCards(analysis) {
  if (!analysis) return [];
  const meta = analysis.metadata || {};
  const market = meta.market || "NSE";
  const ind = analysis.indicators || {};
  const avail = analysis.indicator_availability || {};
  const vol = analysis.volatility_summary || {};
  const trend = analysis.trend_analysis || {};
  const latestClose = analysis.latest_market_values?.close ?? null;
  const condMap = buildConditionMap(analysis.technical_conditions);

  return [
    { label: "TREND", ...deriveTrendInsight(trend, ind, meta) },
    { label: "MOMENTUM", ...deriveMomentumInsight(ind, avail, condMap) },
    { label: "VOLATILITY", ...deriveVolatilityInsight(vol, ind, avail) },
    {
      label: "MOVING AVERAGES",
      ...deriveMovingAverageInsight(ind, avail, condMap, market, latestClose),
    },
    { label: "MACD", ...deriveMacdInsight(ind, avail, condMap) },
  ];
}
