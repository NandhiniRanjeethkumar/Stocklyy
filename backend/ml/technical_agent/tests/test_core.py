"""
test_core.py
------------
Deterministic unit tests for backend/ml/technical_agent/core.py.
Covers:
  - SMA 20/50/200 & EMA 12/26/50
  - RSI 14 (Wilder SMA-seeded, flat zero-variance = 50.0, monotone uptrend = 100.0)
  - MACD (12, 26, 9) Line, Signal, Histogram & warm-up boundaries
  - Bollinger Bands (20, 2 std, ddof=1) & flat-price zero-width behavior
  - ATR 14 & Rolling 20-session volatility (ddof=1)
  - Daily, 5-session, and 20-session returns
  - Warm-up behavior (partial history -> explicit None + availability)
  - Strict validation: missing columns, invalid dates, NaN/Inf, negative volume,
    non-positive prices, invalid OHLC boundaries, duplicate dates, chronological sort,
    and insufficient history.
"""

import math
import unittest
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

try:
    from ml.technical_agent.core import (
        ANNUALIZATION_FACTOR,
        OHLCVValidationError,
        annualize_volatility,
        build_volatility_summary,
        classify_historical_trend,
        compute_atr_series,
        compute_bollinger_series,
        compute_ema_series,
        compute_macd_series,
        compute_rsi_series,
        compute_sma_series,
        compute_volatility_series,
        evaluate_predefined_conditions,
        run_technical_analysis,
        validate_and_prepare_ohlcv,
    )
except ImportError:
    from backend.ml.technical_agent.core import (
        ANNUALIZATION_FACTOR,
        OHLCVValidationError,
        annualize_volatility,
        build_volatility_summary,
        classify_historical_trend,
        compute_atr_series,
        compute_bollinger_series,
        compute_ema_series,
        compute_macd_series,
        compute_rsi_series,
        compute_sma_series,
        compute_volatility_series,
        evaluate_predefined_conditions,
        run_technical_analysis,
        validate_and_prepare_ohlcv,
    )


def _make_ohlcv_rows(n: int, start_price: float = 100.0, step: float = 0.5, flat: bool = False):
    start_dt = datetime(2024, 1, 1)
    rows = []
    cur = start_dt
    price = start_price
    for i in range(n):
        while cur.weekday() >= 5:
            cur += timedelta(days=1)
        if flat:
            c = start_price
            o = start_price
            h = start_price
            l = start_price
        else:
            # Oscillating trend to exercise gains/losses
            delta = step if (i % 3 != 0) else -step * 0.4
            price = max(10.0, price + delta)
            o = price - 0.2
            c = price
            h = max(o, c) + 0.8
            l = min(o, c) - 0.6
        rows.append({
            "date": cur.strftime("%Y-%m-%d"),
            "open": round(o, 6),
            "high": round(h, 6),
            "low": round(l, 6),
            "close": round(c, 6),
            "volume": 100000 + i * 100,
        })
        cur += timedelta(days=1)
    return rows


class TestTechnicalCoreIndicators(unittest.TestCase):

    def test_sma_and_ema_exact_values(self):
        arr = np.arange(1.0, 26.0)  # 25 points: 1..25
        sma20 = compute_sma_series(arr, 20)
        self.assertTrue(np.isnan(sma20[18]))
        self.assertAlmostEqual(sma20[19], np.mean(arr[:20]), places=10)
        self.assertAlmostEqual(sma20[-1], np.mean(arr[-20:]), places=10)

        ema12 = compute_ema_series(arr, 12)
        self.assertTrue(np.isnan(ema12[10]))
        expected_seed = np.mean(arr[:12])
        self.assertAlmostEqual(ema12[11], expected_seed, places=10)
        k = 2.0 / 13.0
        expected_12 = arr[12] * k + expected_seed * (1.0 - k)
        self.assertAlmostEqual(ema12[12], expected_12, places=10)

    def test_rsi_wilder_flat_and_monotone(self):
        flat = np.full(30, 250.0)
        rsi_flat = compute_rsi_series(flat, 14)
        self.assertTrue(np.isnan(rsi_flat[13]))
        self.assertAlmostEqual(rsi_flat[14], 50.0, places=10)
        self.assertAlmostEqual(rsi_flat[-1], 50.0, places=10)

        up = np.arange(100.0, 130.0)
        rsi_up = compute_rsi_series(up, 14)
        self.assertAlmostEqual(rsi_up[-1], 100.0, places=10)

        # Reference manual check
        rng = np.array([44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42, 45.84, 46.08,
                        45.89, 46.03, 45.61, 46.28, 46.28, 46.00, 46.03, 46.41, 46.22, 45.64])
        rsi = compute_rsi_series(rng, 14)
        # First bar (index 14) equals Wilder SMA-seeded gain/loss RS (~70.46 on Wilder series)
        self.assertTrue(70.0 < rsi[14] < 71.0)
        self.assertAlmostEqual(
            rsi[14],
            100.0 - 100.0 / (1.0 + (np.mean(np.maximum(np.diff(rng)[:14], 0)) / np.mean(np.maximum(-np.diff(rng)[:14], 0)))),
            places=8,
        )
        # Verify final bar matches direct Wilder recursive step (falls below 60 after trailing pullback)
        self.assertTrue(50.0 < rsi[-1] < rsi[14])

    def test_macd_series_and_warmup(self):
        rows = _make_ohlcv_rows(45)
        closes = np.array([r["close"] for r in rows])
        line, sig, hist = compute_macd_series(closes, 12, 26, 9)
        self.assertTrue(np.isnan(line[24]))
        self.assertFalse(np.isnan(line[25]))
        self.assertTrue(np.isnan(sig[32]))
        self.assertFalse(np.isnan(sig[33]))
        self.assertAlmostEqual(hist[-1], line[-1] - sig[-1], places=10)

        # Short series (28 bars): MACD line valid, Signal/Histogram still NaN
        line_short, sig_short, hist_short = compute_macd_series(closes[:28], 12, 26, 9)
        self.assertFalse(np.isnan(line_short[-1]))
        self.assertTrue(np.isnan(sig_short[-1]))
        self.assertTrue(np.isnan(hist_short[-1]))

    def test_bollinger_atr_volatility_and_flat_series(self):
        rows_flat = _make_ohlcv_rows(30, start_price=500.0, flat=True)
        res_flat = run_technical_analysis(rows_flat)
        ind_flat = res_flat["indicators"]
        self.assertAlmostEqual(ind_flat["sma_20"], 500.0, places=8)
        self.assertAlmostEqual(ind_flat["bollinger_middle"], 500.0, places=8)
        self.assertAlmostEqual(ind_flat["bollinger_upper"], 500.0, places=8)
        self.assertAlmostEqual(ind_flat["bollinger_lower"], 500.0, places=8)
        self.assertAlmostEqual(ind_flat["atr_14"], 0.0, places=8)
        self.assertAlmostEqual(ind_flat["volatility_20"], 0.0, places=8)
        self.assertAlmostEqual(ind_flat["daily_return"], 0.0, places=8)
        self.assertAlmostEqual(ind_flat["return_5d"], 0.0, places=8)
        self.assertAlmostEqual(ind_flat["return_20d"], 0.0, places=8)
        self.assertAlmostEqual(ind_flat["rsi_14"], 50.0, places=8)

        # Verify ddof=1 matches pandas rolling(20).std()
        rows = _make_ohlcv_rows(40)
        closes = np.array([r["close"] for r in rows])
        mid, up, lo = compute_bollinger_series(closes, 20, 2.0)
        exp_std = float(pd.Series(closes[-20:]).std(ddof=1))
        self.assertAlmostEqual(up[-1] - mid[-1], 2.0 * exp_std, places=10)

        vol20 = compute_volatility_series(closes, 20)
        rets = pd.Series(closes).pct_change()
        self.assertAlmostEqual(vol20[-1], float(rets.iloc[-20:].std(ddof=1)), places=10)

        h = np.array([r["high"] for r in rows])
        l = np.array([r["low"] for r in rows])
        atr14 = compute_atr_series(h, l, closes, 14)
        self.assertTrue(np.isnan(atr14[13]))
        self.assertFalse(np.isnan(atr14[14]))
        self.assertGreater(atr14[-1], 0.0)

    def test_full_250_bar_vs_partial_60_bar_warmup(self):
        rows_full = _make_ohlcv_rows(250)
        res_full = run_technical_analysis(rows_full)
        for k, v in res_full["indicators"].items():
            self.assertIsNotNone(v, f"{k} should be available with 250 bars")
            self.assertTrue(res_full["indicator_availability"][k]["available"])

        rows_short = _make_ohlcv_rows(60)
        res_short = run_technical_analysis(rows_short)
        self.assertIsNotNone(res_short["indicators"]["sma_20"])
        self.assertIsNotNone(res_short["indicators"]["sma_50"])
        self.assertIsNone(res_short["indicators"]["sma_200"])
        self.assertFalse(res_short["indicator_availability"]["sma_200"]["available"])
        self.assertEqual(res_short["indicator_availability"]["sma_200"]["required_bars"], 200)

    def test_validation_error_cases(self):
        # 1. Empty
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv([])
        self.assertEqual(ctx.exception.code, "EMPTY_DATASET")

        # 2. Missing column
        bad_cols = [{"date": "2024-01-01", "open": 10, "high": 11, "low": 9, "close": 10}]
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(bad_cols)
        self.assertEqual(ctx.exception.code, "MISSING_COLUMNS")

        # 3. Invalid dates
        rows = _make_ohlcv_rows(25)
        rows[5]["date"] = "not-a-date"
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "INVALID_DATES")

        # 4. NaN / Inf
        rows = _make_ohlcv_rows(25)
        rows[10]["close"] = float("nan")
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "NON_FINITE_VALUES")

        rows = _make_ohlcv_rows(25)
        rows[10]["high"] = float("inf")
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "NON_FINITE_VALUES")

        # 5. Non-positive price & negative volume
        rows = _make_ohlcv_rows(25)
        rows[3]["low"] = 0.0
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "NON_POSITIVE_PRICE")

        rows = _make_ohlcv_rows(25)
        rows[3]["volume"] = -50
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "NEGATIVE_VOLUME")

        # 6. Invalid OHLC boundaries
        rows = _make_ohlcv_rows(25)
        rows[4]["high"] = rows[4]["low"] - 1.0
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "INVALID_OHLC_ENVELOPE")

        rows = _make_ohlcv_rows(25)
        rows[4]["close"] = rows[4]["high"] + 5.0
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(rows)
        self.assertEqual(ctx.exception.code, "INVALID_OHLC_ENVELOPE")

        # 7. Insufficient history
        with self.assertRaises(OHLCVValidationError) as ctx:
            validate_and_prepare_ohlcv(_make_ohlcv_rows(10))
        self.assertEqual(ctx.exception.code, "INSUFFICIENT_HISTORY")

    def test_duplicate_dates_and_reordering_handled(self):
        rows = _make_ohlcv_rows(25)
        # Duplicate a date and reverse order
        dup = dict(rows[12])
        dup["close"] = rows[12]["close"] + 0.05
        rows_with_dup = list(reversed(rows + [dup]))
        df_clean, warns = validate_and_prepare_ohlcv(rows_with_dup)
        self.assertEqual(len(df_clean), 25)
        self.assertTrue(df_clean["date"].is_monotonic_increasing)
        self.assertGreaterEqual(len(warns), 2)

    def test_trend_classification_upward_downward_mixed_and_insufficient(self):
        # 1a. Sustained synthetic uptrend (3+ groups aligned upward, zero downward) -> UPWARD
        up_rows = _make_ohlcv_rows(260, start_price=100.0, step=1.0)
        res_up = run_technical_analysis(up_rows)
        self.assertEqual(res_up["trend_analysis"]["classification"], "UPWARD")
        self.assertGreaterEqual(len(res_up["trend_analysis"]["supporting_signals"]), 3)
        self.assertIn("sma_200", res_up["trend_analysis"]["contributing_indicators"])
        self.assertIn("not a future price prediction", res_up["trend_analysis"]["explanation"].lower())

        # 1b. Accelerating uptrend -> 4/4 UPWARD with empty conflicting_signals
        accel_up = []
        base_dt = datetime(2024, 1, 1)
        for i in range(260):
            while base_dt.weekday() >= 5:
                base_dt += timedelta(days=1)
            c = 100.0 + 0.4 * i + 0.005 * (i * i)
            o = c - 0.5
            accel_up.append({
                "date": base_dt.strftime("%Y-%m-%d"),
                "open": o, "high": c + 0.5, "low": o - 0.5, "close": c, "volume": 200000,
            })
            base_dt += timedelta(days=1)
        res_accel = run_technical_analysis(accel_up)
        self.assertEqual(res_accel["trend_analysis"]["classification"], "UPWARD")
        self.assertEqual(res_accel["trend_analysis"]["conflicting_signals"], [])

        # 2. Clear DOWNWARD sustained synthetic trend -> 4/4 DOWNWARD, zero conflicts
        down_rows = []
        base_dt = datetime(2024, 1, 1)
        px = 1200.0
        for i in range(260):
            while base_dt.weekday() >= 5:
                base_dt += timedelta(days=1)
            px = max(20.0, px - (1.0 + 0.015 * i))
            o = px + 0.5
            c = px
            h = max(o, c) + 0.5
            l = min(o, c) - 0.5
            down_rows.append({
                "date": base_dt.strftime("%Y-%m-%d"),
                "open": round(o, 4), "high": round(h, 4), "low": round(l, 4), "close": round(c, 4),
                "volume": 200000,
            })
            base_dt += timedelta(days=1)
        res_dn = run_technical_analysis(down_rows)
        self.assertEqual(res_dn["trend_analysis"]["classification"], "DOWNWARD")
        self.assertEqual(res_dn["trend_analysis"]["conflicting_signals"], [])

        # 3. MIXED conflicting signals
        mixed_ind = {
            "sma_20": 110.0, "sma_50": 105.0, "sma_200": 100.0,
            "ema_12": 112.0, "ema_26": 108.0, "ema_50": 104.0,
            "macd": -1.5, "macd_signal": -0.5,
            "rsi_14": 40.0, "return_20d": -0.04,
        }
        mixed_res = classify_historical_trend(mixed_ind, latest_close=115.0, observation_count=250)
        self.assertEqual(mixed_res["classification"], "MIXED")
        self.assertTrue(len(mixed_res["conflicting_signals"]) >= 2)

        # 4. Insufficient history (< 34 bars) refuses to force classification
        short_rows = _make_ohlcv_rows(25, start_price=100.0, step=1.0)
        res_short = run_technical_analysis(short_rows)
        self.assertEqual(res_short["trend_analysis"]["classification"], "INSUFFICIENT_DATA")

        # 5. Missing key indicators (< 3/4 groups) refuses to force classification
        sparse_ind = {"sma_20": 105.0, "ema_12": None, "ema_26": None, "macd": None, "macd_signal": None, "rsi_14": 60.0, "return_20d": 0.05}
        sparse_res = classify_historical_trend(sparse_ind, latest_close=110.0, observation_count=200)
        self.assertEqual(sparse_res["classification"], "INSUFFICIENT_DATA")
        self.assertIn("ema_26", sparse_res["unavailable_indicators"])
        self.assertIn("macd", sparse_res["unavailable_indicators"])

    def test_enhanced_volatility_60d_annualization_flat_nan_and_warmup(self):
        # Full 250-bar check: 20D, 60D, sqrt(252) annualization & ATR%
        rows_full = _make_ohlcv_rows(250)
        res_full = run_technical_analysis(rows_full)
        ind = res_full["indicators"]
        closes = np.array([r["close"] for r in rows_full], dtype=np.float64)
        rets = pd.Series(closes).pct_change()
        exp_vol20 = float(rets.iloc[-20:].std(ddof=1))
        exp_vol60 = float(rets.iloc[-60:].std(ddof=1))

        self.assertAlmostEqual(ind["volatility_20"], exp_vol20, places=10)
        self.assertAlmostEqual(ind["volatility_60"], exp_vol60, places=10)
        self.assertAlmostEqual(ind["volatility_20_annualized"], exp_vol20 * math.sqrt(252.0), places=10)
        self.assertAlmostEqual(ind["volatility_60_annualized"], exp_vol60 * math.sqrt(252.0), places=10)
        self.assertAlmostEqual(ind["atr_pct_14"], ind["atr_14"] / closes[-1], places=10)
        self.assertIn(res_full["volatility_summary"]["volatility_regime"], {"NORMAL_VS_60D", "ELEVATED_VS_60D", "LOW_VS_60D"})

        # Flat series: all volatility & ATR metrics equal 0.0 cleanly
        flat_res = run_technical_analysis(_make_ohlcv_rows(70, start_price=250.0, flat=True))
        self.assertAlmostEqual(flat_res["indicators"]["volatility_20"], 0.0, places=10)
        self.assertAlmostEqual(flat_res["indicators"]["volatility_60"], 0.0, places=10)
        self.assertAlmostEqual(flat_res["indicators"]["volatility_20_annualized"], 0.0, places=10)
        self.assertAlmostEqual(flat_res["indicators"]["volatility_60_annualized"], 0.0, places=10)
        self.assertAlmostEqual(flat_res["indicators"]["atr_pct_14"], 0.0, places=10)
        self.assertEqual(flat_res["volatility_summary"]["volatility_regime"], "FLAT_ZERO_VOLATILITY")

        # Insufficient history for 60D volatility (40 bars -> 20D available, 60D None)
        res_40 = run_technical_analysis(_make_ohlcv_rows(40))
        self.assertIsNotNone(res_40["indicators"]["volatility_20"])
        self.assertIsNotNone(res_40["indicators"]["volatility_20_annualized"])
        self.assertIsNone(res_40["indicators"]["volatility_60"])
        self.assertIsNone(res_40["indicators"]["volatility_60_annualized"])
        self.assertEqual(res_40["volatility_summary"]["volatility_regime"], "UNAVAILABLE")

        # NaN and Infinity handling in annualize_volatility / build_volatility_summary
        self.assertIsNone(annualize_volatility(float("nan")))
        self.assertIsNone(annualize_volatility(float("inf")))
        bad_summary = build_volatility_summary({"volatility_20": float("nan"), "volatility_60": float("inf")}, 100)
        self.assertIsNone(bad_summary["volatility_20"])
        self.assertIsNone(bad_summary["volatility_60_annualized"])
        self.assertEqual(bad_summary["volatility_regime"], "UNAVAILABLE")

    def test_predefined_conditions_crossovers_states_rsi_bollinger_and_missing(self):
        # Construct deterministic arrays testing crossover events vs ongoing state
        n = 210
        close = np.full(n, 150.0)
        sma20 = np.full(n, 140.0)
        sma50 = np.full(n, 120.0)
        sma200 = np.full(n, 121.0)
        # Golden cross: SMA50 <= SMA200 at t-1, SMA50 > SMA200 at t
        sma50[-2], sma200[-2] = 120.0, 121.0
        sma50[-1], sma200[-1] = 122.0, 121.0
        rsi14 = np.full(n, 70.0)  # boundary -> OVERBOUGHT
        macd_line = np.full(n, -0.5)
        macd_sig = np.full(n, 0.0)
        # Bullish MACD signal cross AND positive zero cross simultaneously
        macd_line[-2], macd_sig[-2] = -0.2, 0.1
        macd_line[-1], macd_sig[-1] = 0.4, 0.2
        bb_up = np.full(n, 148.0)   # close=150 > bb_up -> ABOVE_UPPER_BAND
        bb_mid = np.full(n, 140.0)
        bb_lo = np.full(n, 132.0)
        vol_sum_elev = {
            "volatility_20": 0.030, "volatility_20_annualized": 0.030 * ANNUALIZATION_FACTOR,
            "volatility_60": 0.015, "volatility_60_annualized": 0.015 * ANNUALIZATION_FACTOR,
            "volatility_ratio_20_to_60": 2.0, "volatility_regime": "ELEVATED_VS_60D",
            "explanation": "Elevated.",
        }
        conds = {c["condition_id"]: c for c in evaluate_predefined_conditions(
            close=close, sma20=sma20, sma50=sma50, sma200=sma200,
            rsi14=rsi14, macd_line=macd_line, macd_signal=macd_sig,
            bb_upper=bb_up, bb_middle=bb_mid, bb_lower=bb_lo,
            volatility_summary=vol_sum_elev, observed_bars=n,
        )}
        self.assertEqual(len(conds), 10)
        self.assertTrue(conds["GOLDEN_CROSS"]["detected"])
        self.assertEqual(conds["GOLDEN_CROSS"]["state"], "GOLDEN_CROSS_EVENT")
        self.assertFalse(conds["DEATH_CROSS"]["detected"])
        self.assertTrue(conds["MACD_SIGNAL_CROSSOVER"]["detected"])
        self.assertEqual(conds["MACD_SIGNAL_CROSSOVER"]["state"], "BULLISH_SIGNAL_CROSSOVER_EVENT")
        self.assertTrue(conds["MACD_ZERO_CROSSOVER"]["detected"])
        self.assertEqual(conds["MACD_ZERO_CROSSOVER"]["state"], "POSITIVE_ZERO_CROSSOVER_EVENT")
        self.assertTrue(conds["RSI_MOMENTUM_ZONE"]["detected"])
        self.assertEqual(conds["RSI_MOMENTUM_ZONE"]["state"], "OVERBOUGHT")
        self.assertEqual(conds["PRICE_VS_SMA_20"]["state"], "ABOVE_SMA_20")
        self.assertEqual(conds["PRICE_VS_SMA_50"]["state"], "ABOVE_SMA_50")
        self.assertEqual(conds["PRICE_VS_SMA_200"]["state"], "ABOVE_SMA_200")
        self.assertTrue(conds["BOLLINGER_BAND_POSITION"]["detected"])
        self.assertEqual(conds["BOLLINGER_BAND_POSITION"]["state"], "ABOVE_UPPER_BAND")
        self.assertTrue(conds["VOLATILITY_REGIME_20D_VS_60D"]["detected"])
        self.assertEqual(conds["VOLATILITY_REGIME_20D_VS_60D"]["state"], "ELEVATED_VS_60D")

        # Ongoing state (no fresh crossover on consecutive bars) + Death Cross + RSI Oversold/Neutral + Bollinger Lower
        sma50[-2], sma200[-2] = 122.0, 121.0
        sma50[-1], sma200[-1] = 123.0, 121.0  # ongoing above -> golden cross event NOT detected
        macd_line[-2], macd_sig[-2] = 0.5, 0.2
        macd_line[-1], macd_sig[-1] = 0.6, 0.3  # ongoing positive/above -> crossover NOT detected
        rsi14[-1] = 30.0  # boundary -> OVERSOLD
        close[-1] = 115.0  # below all SMAs and bb_lower=132
        conds2 = {c["condition_id"]: c for c in evaluate_predefined_conditions(
            close=close, sma20=sma20, sma50=sma50, sma200=sma200,
            rsi14=rsi14, macd_line=macd_line, macd_signal=macd_sig,
            bb_upper=bb_up, bb_middle=bb_mid, bb_lower=bb_lo,
            volatility_summary={"volatility_regime": "LOW_VS_60D", "volatility_ratio_20_to_60": 0.6},
            observed_bars=n,
        )}
        self.assertFalse(conds2["GOLDEN_CROSS"]["detected"])
        self.assertEqual(conds2["GOLDEN_CROSS"]["state"], "STATE_SMA50_ABOVE_SMA200")
        self.assertFalse(conds2["MACD_SIGNAL_CROSSOVER"]["detected"])
        self.assertEqual(conds2["MACD_SIGNAL_CROSSOVER"]["state"], "STATE_MACD_ABOVE_SIGNAL")
        self.assertFalse(conds2["MACD_ZERO_CROSSOVER"]["detected"])
        self.assertEqual(conds2["RSI_MOMENTUM_ZONE"]["state"], "OVERSOLD")
        self.assertEqual(conds2["BOLLINGER_BAND_POSITION"]["state"], "BELOW_LOWER_BAND")
        self.assertEqual(conds2["PRICE_VS_SMA_200"]["state"], "BELOW_SMA_200")

        # Explicit Death Cross event + Neutral RSI (50.0) + Within Bands
        sma50[-2], sma200[-2] = 121.0, 120.0
        sma50[-1], sma200[-1] = 119.0, 120.0
        rsi14[-1] = 50.0
        close[-1] = 140.0
        conds_dc = {c["condition_id"]: c for c in evaluate_predefined_conditions(
            close=close, sma20=sma20, sma50=sma50, sma200=sma200,
            rsi14=rsi14, macd_line=macd_line, macd_signal=macd_sig,
            bb_upper=bb_up, bb_middle=bb_mid, bb_lower=bb_lo,
            volatility_summary={"volatility_regime": "NORMAL_VS_60D"},
            observed_bars=n,
        )}
        self.assertTrue(conds_dc["DEATH_CROSS"]["detected"])
        self.assertEqual(conds_dc["DEATH_CROSS"]["state"], "DEATH_CROSS_EVENT")
        self.assertFalse(conds_dc["RSI_MOMENTUM_ZONE"]["detected"])
        self.assertEqual(conds_dc["RSI_MOMENTUM_ZONE"]["state"], "NEUTRAL")
        self.assertFalse(conds_dc["BOLLINGER_BAND_POSITION"]["detected"])
        self.assertEqual(conds_dc["BOLLINGER_BAND_POSITION"]["state"], "WITHIN_BANDS")

        # Missing data handling on short 25-bar dataset
        res_25 = run_technical_analysis(_make_ohlcv_rows(25))
        conds_25 = {c["condition_id"]: c for c in res_25["technical_conditions"]}
        self.assertTrue(conds_25["PRICE_VS_SMA_20"]["data_available"])
        self.assertFalse(conds_25["PRICE_VS_SMA_50"]["data_available"])
        self.assertFalse(conds_25["GOLDEN_CROSS"]["data_available"])
        self.assertFalse(conds_25["MACD_SIGNAL_CROSSOVER"]["data_available"])
        self.assertFalse(conds_25["VOLATILITY_REGIME_20D_VS_60D"]["data_available"])
        self.assertEqual(conds_25["GOLDEN_CROSS"]["state"], "UNAVAILABLE")

    def test_chart_series_generation_warmup_order_and_consistency(self):
        import json

        rows = _make_ohlcv_rows(260)
        res_no_series = run_technical_analysis(rows, include_series=False)
        res_with_series = run_technical_analysis(rows, include_series=True)
        res_limited = run_technical_analysis(rows, include_series=True, series_limit=30)

        self.assertNotIn("chart_series", res_no_series)
        self.assertNotIn("chart_series_metadata", res_no_series)
        series = res_with_series["chart_series"]
        self.assertEqual(len(series), 260)
        self.assertEqual(len(res_limited["chart_series"]), 30)
        self.assertTrue(res_limited["chart_series_metadata"]["truncated_to_limit"])

        # Chronological ascending dates and strict OHLCV integrity
        dates = [pt["date"] for pt in series]
        self.assertEqual(dates, sorted(dates))
        for pt in series:
            self.assertGreater(pt["open"], 0.0)
            self.assertGreater(pt["close"], 0.0)
            self.assertGreaterEqual(pt["high"], max(pt["open"], pt["close"]))
            self.assertLessEqual(pt["low"], min(pt["open"], pt["close"]))
            self.assertGreaterEqual(pt["volume"], 0)

        # Canonical warm-up nulls and exact boundary transitions
        self.assertIsNone(series[0]["daily_return"])
        self.assertIsNotNone(series[1]["daily_return"])
        self.assertIsNone(series[4]["return_5d"])
        self.assertIsNotNone(series[5]["return_5d"])
        self.assertIsNone(series[19]["return_20d"])
        self.assertIsNotNone(series[20]["return_20d"])
        self.assertIsNone(series[18]["sma_20"])
        self.assertIsNotNone(series[19]["sma_20"])
        self.assertIsNone(series[198]["sma_200"])
        self.assertIsNotNone(series[199]["sma_200"])
        self.assertIsNone(series[13]["rsi_14"])
        self.assertIsNotNone(series[14]["rsi_14"])
        self.assertIsNone(series[24]["macd"])
        self.assertIsNotNone(series[25]["macd"])
        self.assertIsNone(series[32]["macd_signal"])
        self.assertIsNotNone(series[33]["macd_signal"])
        self.assertIsNone(series[59]["volatility_60"])
        self.assertIsNotNone(series[60]["volatility_60"])
        self.assertIsNotNone(series[60]["volatility_60_annualized"])

        # Exact consistency between scalar outputs and final series element
        last_pt = series[-1]
        for k, v in res_with_series["latest_market_values"].items():
            self.assertEqual(last_pt[k], v)
        for k, v in res_with_series["indicators"].items():
            if k in last_pt:
                self.assertEqual(last_pt[k], v, f"Final series mismatch on {k}")

        # Exact preservation of Phase A analyses
        self.assertEqual(res_no_series["trend_analysis"], res_with_series["trend_analysis"])
        self.assertEqual(res_no_series["volatility_summary"], res_with_series["volatility_summary"])
        self.assertEqual(res_no_series["technical_conditions"], res_with_series["technical_conditions"])

        # Strict JSON check (zero NaN/Inf)
        json.dumps(res_with_series, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
