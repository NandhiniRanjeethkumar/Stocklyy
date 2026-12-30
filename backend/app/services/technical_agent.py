"""
Agent 4: Technical Analysis Agent Service
Analyzes historical stock prices and market trends using:
1. Historical Price Trend Analysis (return %, linear trend slope, high/low, regime)
2. Simple Moving Averages (SMA 20, SMA 50, SMA 200)
3. Exponential Moving Averages (EMA 12, EMA 26, EMA 50)
4. Relative Strength Index (RSI 14)
5. Moving Average Convergence Divergence (MACD 12, 26, 9)
6. Historical Volatility Calculation (20-day & period annualized volatility, max drawdown)
7. Identification of Predefined Technical Conditions (Golden/Death Cross, MACD crossover, RSI zones, SMA alignment)
8. Live Future Price Forecasting via Trained Global Deep Learning Model (bestmodel.keras) + Benchmark Reporting
"""

import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault(
    "KERAS_HOME",
    str(Path(__file__).resolve().parent.parent.parent / "ml" / ".keras_cache"),
)

import joblib
import numpy as np
import pandas as pd
import yfinance as yf

from app.services.market_data_collection import (
    format_ticker_for_market,
    validate_ohlcv_dataset,
)
from ml.features import (
    FEATURE_COLUMNS,
    SEQUENCE_LENGTH,
    build_sequences,
    compute_technical_indicators,
)

ARTIFACTS_DIR = Path(__file__).resolve().parent.parent.parent / "ml" / "artifacts"
BEST_KERAS_PATH = ARTIFACTS_DIR / "bestmodel.keras"
BEST_SKLEARN_PATH = ARTIFACTS_DIR / "best_sklearn_model.joblib"
SCALER_PATH = ARTIFACTS_DIR / "scaler.joblib"
COMPARISON_PATH = ARTIFACTS_DIR / "model_comparison.json"

PERIOD_TO_DAYS = {
    "3 Months": 63,
    "6 Months": 126,
    "1 Year": 252,
    "2 Years": 504,
}

DISCLAIMER_TEXT = (
    "Disclaimer: This is not guaranteed data; future prediction is not guaranteed and it is AI-generated analysis "
    "based on past predictions, observed historical price trends, and technical indicators. Use for informational research only, not financial advice."
)

_MODEL_LOCK = threading.Lock()
_CACHED_ARTIFACTS: Dict[str, Any] = {
    "loaded": False,
    "keras_model": None,
    "sklearn_model": None,
    "scaler": None,
    "comparison": None,
}


def _safe_float(val: Any, digits: int = 2) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if np.isnan(f) or np.isinf(f):
            return None
        return round(f, digits)
    except (TypeError, ValueError):
        return None


def get_model_artifacts() -> Dict[str, Any]:
    """Thread-safe lazy loader for bestmodel.keras, scaler.joblib, and model_comparison.json."""
    with _MODEL_LOCK:
        if _CACHED_ARTIFACTS["loaded"]:
            return _CACHED_ARTIFACTS

        if SCALER_PATH.exists():
            try:
                _CACHED_ARTIFACTS["scaler"] = joblib.load(SCALER_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load scaler.joblib: {exc}")

        if BEST_KERAS_PATH.exists():
            try:
                import tensorflow as tf  # lazy import

                _CACHED_ARTIFACTS["keras_model"] = tf.keras.models.load_model(BEST_KERAS_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load bestmodel.keras: {exc}")

        if BEST_SKLEARN_PATH.exists():
            try:
                _CACHED_ARTIFACTS["sklearn_model"] = joblib.load(BEST_SKLEARN_PATH)
            except Exception as exc:
                print(f"[WARN] Could not load best_sklearn_model.joblib: {exc}")

        if COMPARISON_PATH.exists():
            try:
                with open(COMPARISON_PATH, "r", encoding="utf-8") as f:
                    _CACHED_ARTIFACTS["comparison"] = json.load(f)
            except Exception as exc:
                print(f"[WARN] Could not load model_comparison.json: {exc}")

        _CACHED_ARTIFACTS["loaded"] = True
        return _CACHED_ARTIFACTS


def get_model_benchmark_summary() -> Dict[str, Any]:
    """Returns persisted model training & benchmark comparison metadata."""
    artifacts = get_model_artifacts()
    comp = artifacts.get("comparison")
    if comp:
        return comp
    return {
        "available": False,
        "message": "Trained model comparison artifacts not found. Run backend/ml/train_models.py.",
        "models_compared": [],
    }


def _fetch_ohlcv_history(ticker: str, market: str, display_days: int) -> Dict[str, Any]:
    """Fetches extended OHLCV history (~2.5y or 5y) so SMA-200 and ML windows warm up cleanly."""
    yf_symbol = format_ticker_for_market(ticker, market)
    fetch_period = "5y" if display_days > 260 else "2y"

    t = yf.Ticker(yf_symbol)
    hist = t.history(period=fetch_period, interval="1d", auto_adjust=True)
    if hist is None or hist.empty:
        raise ValueError(f"No historical price data returned from Yahoo Finance for {yf_symbol}.")

    info: Dict[str, Any] = {}
    try:
        info = t.info or {}
    except Exception:
        info = {}

    raw_records: List[Dict[str, Any]] = []
    for idx in range(len(hist)):
        row = hist.iloc[idx]
        dt_str = hist.index[idx].strftime("%Y-%m-%d")
        raw_records.append(
            {
                "date": dt_str,
                "open": _safe_float(row["Open"], 4),
                "high": _safe_float(row["High"], 4),
                "low": _safe_float(row["Low"], 4),
                "close": _safe_float(row["Close"], 4),
                "volume": int(row["Volume"]) if not pd.isna(row["Volume"]) else 0,
            }
        )

    validation = validate_ohlcv_dataset(raw_records)

    df = pd.DataFrame(
        [
            {
                "Date": r["date"],
                "Open": r["open"],
                "High": r["high"],
                "Low": r["low"],
                "Close": r["close"],
                "Volume": r["volume"],
            }
            for r in raw_records
        ]
    )

    currency = info.get("currency") or ("INR" if market.upper() in ["NSE", "BSE"] else "USD")
    resolved_name = info.get("longName") or info.get("shortName") or ticker

    return {
        "yf_symbol": yf_symbol,
        "company_name": resolved_name,
        "currency": currency,
        "sector": info.get("sector") or "N/A",
        "industry": info.get("industry") or "N/A",
        "df": df,
        "validation": validation,
    }


def _evaluate_predefined_conditions(df_ind: pd.DataFrame) -> Dict[str, Any]:
    """
    Evaluates deterministic predefined technical conditions on the latest indicators
    and classifies overall market stance as Upward Trend, Downward Trend, or Mixed Signals.
    """
    latest = df_ind.iloc[-1]
    prev = df_ind.iloc[-2] if len(df_ind) >= 2 else latest

    close = float(latest["Close"])
    sma20 = _safe_float(latest.get("SMA_20"))
    sma50 = _safe_float(latest.get("SMA_50"))
    sma200 = _safe_float(latest.get("SMA_200"))
    ema12 = _safe_float(latest.get("EMA_12"))
    ema26 = _safe_float(latest.get("EMA_26"))
    rsi = _safe_float(latest.get("RSI_14"))
    macd = _safe_float(latest.get("MACD"), 4)
    macd_sig = _safe_float(latest.get("MACD_Signal"), 4)
    macd_hist = _safe_float(latest.get("MACD_Hist"), 4)
    prev_macd = _safe_float(prev.get("MACD"), 4)
    prev_sig = _safe_float(prev.get("MACD_Signal"), 4)
    vol_ann = _safe_float(latest.get("Annualized_Volatility_20d"))

    conditions: List[Dict[str, Any]] = []
    score = 50.0

    # 1. Price vs Moving Averages Alignment
    if sma20 is not None and sma50 is not None:
        if close > sma20 and close > sma50 and sma20 > sma50:
            score += 14
            conditions.append(
                {
                    "name": "Moving Average Trend Alignment",
                    "status": "bullish",
                    "signal": "Bullish Alignment",
                    "detail": f"Close ({close:.2f}) trades above both SMA-20 ({sma20:.2f}) and SMA-50 ({sma50:.2f}), with SMA-20 > SMA-50.",
                }
            )
        elif close < sma20 and close < sma50 and sma20 < sma50:
            score -= 14
            conditions.append(
                {
                    "name": "Moving Average Trend Alignment",
                    "status": "bearish",
                    "signal": "Bearish Alignment",
                    "detail": f"Close ({close:.2f}) trades below both SMA-20 ({sma20:.2f}) and SMA-50 ({sma50:.2f}), indicating downward pressure.",
                }
            )
        else:
            conditions.append(
                {
                    "name": "Moving Average Trend Alignment",
                    "status": "neutral",
                    "signal": "Mixed / Transitioning",
                    "detail": f"Close ({close:.2f}) sits between short-term SMA-20 ({sma20:.2f}) and medium-term SMA-50 ({sma50:.2f}).",
                }
            )

    # 2. Golden Cross / Death Cross (SMA 50 vs SMA 200)
    if sma50 is not None and sma200 is not None:
        # Check if crossover happened in last 10 sessions
        recent_cross = None
        lookback = min(10, len(df_ind) - 1)
        for i in range(1, lookback + 1):
            cur_r = df_ind.iloc[-i]
            prv_r = df_ind.iloc[-i - 1]
            if pd.notna(cur_r["SMA_50"]) and pd.notna(cur_r["SMA_200"]) and pd.notna(prv_r["SMA_50"]) and pd.notna(prv_r["SMA_200"]):
                if prv_r["SMA_50"] <= prv_r["SMA_200"] and cur_r["SMA_50"] > cur_r["SMA_200"]:
                    recent_cross = "Golden Cross (Recent)"
                    break
                if prv_r["SMA_50"] >= prv_r["SMA_200"] and cur_r["SMA_50"] < cur_r["SMA_200"]:
                    recent_cross = "Death Cross (Recent)"
                    break

        if sma50 > sma200:
            score += 12
            conditions.append(
                {
                    "name": "Long-Term Regime (SMA 50 vs SMA 200)",
                    "status": "bullish",
                    "signal": recent_cross or "Golden Cross Zone (Bullish)",
                    "detail": f"50-day SMA ({sma50:.2f}) remains above 200-day SMA ({sma200:.2f}), confirming a constructive primary trend.",
                }
            )
        else:
            score -= 12
            conditions.append(
                {
                    "name": "Long-Term Regime (SMA 50 vs SMA 200)",
                    "status": "bearish",
                    "signal": recent_cross or "Death Cross Zone (Bearish)",
                    "detail": f"50-day SMA ({sma50:.2f}) is below 200-day SMA ({sma200:.2f}), reflecting structural weakness.",
                }
            )

    # 3. EMA Momentum Spread (EMA 12 vs EMA 26)
    if ema12 is not None and ema26 is not None:
        if ema12 > ema26:
            score += 7
            conditions.append(
                {
                    "name": "Exponential Moving Average Spread (EMA 12/26)",
                    "status": "bullish",
                    "signal": "Positive Fast Momentum",
                    "detail": f"EMA-12 ({ema12:.2f}) leads EMA-26 ({ema26:.2f}), showing short-term upward price momentum.",
                }
            )
        else:
            score -= 7
            conditions.append(
                {
                    "name": "Exponential Moving Average Spread (EMA 12/26)",
                    "status": "bearish",
                    "signal": "Negative Fast Momentum",
                    "detail": f"EMA-12 ({ema12:.2f}) trails EMA-26 ({ema26:.2f}), showing recent downward momentum.",
                }
            )

    # 4. MACD Line vs Signal Line & Crossovers
    if macd is not None and macd_sig is not None:
        crossed_up = prev_macd is not None and prev_sig is not None and prev_macd <= prev_sig and macd > macd_sig
        crossed_down = prev_macd is not None and prev_sig is not None and prev_macd >= prev_sig and macd < macd_sig

        if crossed_up or (macd > macd_sig and (macd_hist or 0) > 0):
            score += 10
            conditions.append(
                {
                    "name": "MACD (12, 26, 9) Momentum",
                    "status": "bullish",
                    "signal": "Bullish Crossover" if crossed_up else "Bullish Signal",
                    "detail": f"MACD ({macd:.3f}) is above Signal ({macd_sig:.3f}) with histogram {macd_hist:.3f}.",
                }
            )
        elif crossed_down or (macd < macd_sig and (macd_hist or 0) < 0):
            score -= 10
            conditions.append(
                {
                    "name": "MACD (12, 26, 9) Momentum",
                    "status": "bearish",
                    "signal": "Bearish Crossover" if crossed_down else "Bearish Signal",
                    "detail": f"MACD ({macd:.3f}) sits below Signal ({macd_sig:.3f}) with histogram {macd_hist:.3f}.",
                }
            )
        else:
            conditions.append(
                {
                    "name": "MACD (12, 26, 9) Momentum",
                    "status": "neutral",
                    "signal": "Consolidating",
                    "detail": f"MACD ({macd:.3f}) and Signal ({macd_sig:.3f}) are near equilibrium.",
                }
            )

    # 5. RSI (14) Condition
    rsi_zone = "Neutral"
    if rsi is not None:
        if rsi >= 70.0:
            rsi_zone = "Overbought (>= 70)"
            score += 2  # strong trend, though stretched
            conditions.append(
                {
                    "name": "RSI (14) Momentum Oscillator",
                    "status": "neutral",
                    "signal": "Overbought Warning",
                    "detail": f"RSI at {rsi:.1f} exceeds 70, reflecting strong upward momentum but heightened near-term pullback risk.",
                }
            )
        elif rsi >= 55.0:
            rsi_zone = "Bullish Momentum (55–70)"
            score += 8
            conditions.append(
                {
                    "name": "RSI (14) Momentum Oscillator",
                    "status": "bullish",
                    "signal": "Healthy Bullish Momentum",
                    "detail": f"RSI at {rsi:.1f} sits in the 55–70 bullish zone without overbought exhaustion.",
                }
            )
        elif rsi <= 30.0:
            rsi_zone = "Oversold (<= 30)"
            score -= 4
            conditions.append(
                {
                    "name": "RSI (14) Momentum Oscillator",
                    "status": "bearish",
                    "signal": "Oversold Zone",
                    "detail": f"RSI at {rsi:.1f} is at or below 30, indicating heavy selling pressure (historically an oversold extreme).",
                }
            )
        elif rsi <= 45.0:
            rsi_zone = "Bearish Momentum (30–45)"
            score -= 8
            conditions.append(
                {
                    "name": "RSI (14) Momentum Oscillator",
                    "status": "bearish",
                    "signal": "Weak Momentum",
                    "detail": f"RSI at {rsi:.1f} reflects weak demand and bearish momentum below 45.",
                }
            )
        else:
            rsi_zone = "Neutral (45–55)"
            conditions.append(
                {
                    "name": "RSI (14) Momentum Oscillator",
                    "status": "neutral",
                    "signal": "Neutral Range",
                    "detail": f"RSI at {rsi:.1f} indicates balanced buying and selling pressure.",
                }
            )

    # 6. Historical Volatility Check
    if vol_ann is not None:
        if vol_ann >= 35.0:
            conditions.append(
                {
                    "name": "Historical Volatility Regime",
                    "status": "neutral",
                    "signal": "Elevated Volatility",
                    "detail": f"20-day annualized volatility is elevated at {vol_ann:.1f}%, implying wider price swings.",
                }
            )
        elif vol_ann <= 18.0:
            conditions.append(
                {
                    "name": "Historical Volatility Regime",
                    "status": "bullish",
                    "signal": "Low / Controlled Volatility",
                    "detail": f"20-day annualized volatility is calm at {vol_ann:.1f}%, supporting orderly trend behavior.",
                }
            )
        else:
            conditions.append(
                {
                    "name": "Historical Volatility Regime",
                    "status": "neutral",
                    "signal": "Moderate Volatility",
                    "detail": f"20-day annualized volatility stands at {vol_ann:.1f}%, consistent with normal equity fluctuations.",
                }
            )

    clamped_score = round(max(5.0, min(95.0, score)), 1)
    bullish_count = sum(1 for c in conditions if c["status"] == "bullish")
    bearish_count = sum(1 for c in conditions if c["status"] == "bearish")

    if clamped_score >= 62 and bullish_count > bearish_count:
        overall_signal = "Upward Trend"
    elif clamped_score <= 38 and bearish_count > bullish_count:
        overall_signal = "Downward Trend"
    else:
        overall_signal = "Mixed Signals"

    return {
        "overall_signal": overall_signal,
        "technical_score": clamped_score,
        "rsi_zone": rsi_zone,
        "bullish_count": bullish_count,
        "bearish_count": bearish_count,
        "conditions": conditions,
    }


def _generate_ml_forecast(
    df_ind: pd.DataFrame,
    forecast_days: int = 14,
) -> Dict[str, Any]:
    """
    Runs live sequence inference using the trained global Keras model (bestmodel.keras)
    + fitted StandardScaler:
    1) Evaluates live holdout accuracy on the stock's recent known trading sessions
    2) Recursively predicts future daily returns & prices with +/- 1-sigma confidence bands
    """
    artifacts = get_model_artifacts()
    scaler = artifacts.get("scaler")
    keras_model = artifacts.get("keras_model")
    sklearn_model = artifacts.get("sklearn_model")
    comp = artifacts.get("comparison") or {}

    if scaler is None or (keras_model is None and sklearn_model is None):
        return {
            "available": False,
            "reason": "Trained ML model artifacts (bestmodel.keras / scaler.joblib) are not available yet.",
            "projections": [],
        }

    # Ensure enough clean feature rows exist
    clean_df = df_ind.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURE_COLUMNS).reset_index(drop=True)
    if len(clean_df) < SEQUENCE_LENGTH + 25:
        return {
            "available": False,
            "reason": f"Insufficient historical trading sessions ({len(clean_df)} clean rows; at least {SEQUENCE_LENGTH + 25} required) for sequence forecasting.",
            "projections": [],
        }

    # 1. Live holdout validation on this specific stock's last ~20 trading days
    live_metrics: Dict[str, Any] = {}
    try:
        val_window = clean_df.iloc[-(SEQUENCE_LENGTH + 25) :].copy()
        actual_next_close = val_window["Close"].shift(-1)
        actual_ret = (actual_next_close / val_window["Close"]) - 1.0
        valid_mask = actual_ret.notna().values

        X_val_scaled = scaler.transform(val_window[FEATURE_COLUMNS].values.astype(np.float32))
        if keras_model is not None and len(keras_model.input_shape) == 3:
            X_seq, y_seq = build_sequences(
                X_val_scaled, actual_ret.fillna(0.0).values.astype(np.float32), SEQUENCE_LENGTH
            )
            # Align with rows that have valid actual next day
            valid_seq_mask = valid_mask[SEQUENCE_LENGTH - 1 :]
            X_eval = X_seq[valid_seq_mask]
            cur_eval = val_window["Close"].values[SEQUENCE_LENGTH - 1 :][valid_seq_mask]
            act_eval = actual_next_close.values[SEQUENCE_LENGTH - 1 :][valid_seq_mask]
            y_eval = y_seq[valid_seq_mask]
            pred_r = keras_model.predict(X_eval, verbose=0).reshape(-1)
        elif keras_model is not None:
            X_eval = X_val_scaled[valid_mask]
            cur_eval = val_window["Close"].values[valid_mask]
            act_eval = actual_next_close.values[valid_mask]
            y_eval = actual_ret.values[valid_mask]
            pred_r = keras_model.predict(X_eval, verbose=0).reshape(-1)
        else:
            X_eval = X_val_scaled[valid_mask]
            cur_eval = val_window["Close"].values[valid_mask]
            act_eval = actual_next_close.values[valid_mask]
            y_eval = actual_ret.values[valid_mask]
            pred_r = sklearn_model.predict(X_eval)

        if len(pred_r) >= 5:
            pred_r = np.clip(pred_r, -0.10, 0.10)
            pred_c = cur_eval * (1.0 + pred_r)
            mape = float(np.mean(np.abs(act_eval - pred_c) / np.maximum(act_eval, 1e-6)) * 100.0)
            mae_price = float(np.mean(np.abs(act_eval - pred_c)))
            dir_acc = float(np.mean((pred_r >= 0) == (y_eval >= 0)) * 100.0)
            live_metrics = {
                "evaluated_sessions": int(len(pred_r)),
                "live_price_accuracy_pct": round(max(0.0, 100.0 - mape), 2),
                "live_mape_pct": round(mape, 2),
                "live_mae_price": round(mae_price, 2),
                "live_directional_accuracy_pct": round(dir_acc, 2),
            }
    except Exception as exc:
        live_metrics = {"evaluation_note": f"Could not compute live holdout window: {exc}"}

    # 2. Recursive multi-day forecast from latest live bar
    buffer_df = df_ind[["Date", "Open", "High", "Low", "Close", "Volume"]].tail(260).copy().reset_index(drop=True)
    last_close = float(buffer_df.iloc[-1]["Close"])
    last_date = pd.to_datetime(buffer_df.iloc[-1]["Date"])
    avg_vol = float(buffer_df["Volume"].tail(20).mean() or 0.0)

    # Stock's own recent daily volatility to keep predictions realistic and calibrate uncertainty cone
    recent_daily_std = float(df_ind["Daily_Return"].tail(30).std() or 0.015)
    recent_daily_std = max(0.005, min(0.06, recent_daily_std))

    future_dates = pd.bdate_range(start=last_date + pd.Timedelta(days=1), periods=forecast_days)
    projections: List[Dict[str, Any]] = []
    running_close = last_close

    for step_idx, fut_dt in enumerate(future_dates, start=1):
        ind_buf = compute_technical_indicators(buffer_df)
        feat_rows = ind_buf[FEATURE_COLUMNS].replace([np.inf, -np.inf], np.nan).fillna(0.0)

        X_buf_scaled = scaler.transform(feat_rows.values.astype(np.float32))
        if keras_model is not None and len(keras_model.input_shape) == 3:
            seq_in = X_buf_scaled[-SEQUENCE_LENGTH:].reshape(1, SEQUENCE_LENGTH, len(FEATURE_COLUMNS))
            raw_pred_ret = float(keras_model.predict(seq_in, verbose=0).reshape(-1)[0])
        elif keras_model is not None:
            tab_in = X_buf_scaled[-1:].astype(np.float32)
            raw_pred_ret = float(keras_model.predict(tab_in, verbose=0).reshape(-1)[0])
        else:
            tab_in = X_buf_scaled[-1:]
            raw_pred_ret = float(sklearn_model.predict(tab_in)[0])

        # Clamp daily predicted return within 1.5x typical daily std to avoid runaway recursive compounding
        max_step_ret = min(0.04, recent_daily_std * 1.5)
        step_ret = float(np.clip(raw_pred_ret, -max_step_ret, max_step_ret))
        next_close = running_close * (1.0 + step_ret)

        # Uncertainty widens with sqrt(step_idx)
        band_half = next_close * recent_daily_std * np.sqrt(step_idx)
        lower_bound = max(0.01, next_close - band_half)
        upper_bound = next_close + band_half

        dt_str = fut_dt.strftime("%Y-%m-%d")
        projections.append(
            {
                "day": step_idx,
                "date": dt_str,
                "predicted_close": round(next_close, 2),
                "predicted_daily_return_pct": round(step_ret * 100.0, 3),
                "cumulative_return_pct": round(((next_close / last_close) - 1.0) * 100.0, 2),
                "lower_bound": round(lower_bound, 2),
                "upper_bound": round(upper_bound, 2),
            }
        )

        # Append synthetic bar so SMA/EMA/RSI/MACD evolve naturally for the next forecast step
        new_row = pd.DataFrame(
            [
                {
                    "Date": dt_str,
                    "Open": running_close,
                    "High": max(running_close, next_close),
                    "Low": min(running_close, next_close),
                    "Close": next_close,
                    "Volume": avg_vol,
                }
            ]
        )
        buffer_df = pd.concat([buffer_df, new_row], ignore_index=True)
        running_close = next_close

    selected_info = comp.get("selected_keras_model", {}) if keras_model is not None else comp.get("selected_sklearn_model", {})
    end_proj = projections[-1]

    return {
        "available": True,
        "model_used": selected_info.get("model_name", "Keras Sequence Model (bestmodel.keras)"),
        "artifact_path": selected_info.get("artifact_path", "backend/ml/artifacts/bestmodel.keras"),
        "benchmark_price_accuracy_pct": selected_info.get("price_accuracy_pct"),
        "forecast_days": forecast_days,
        "base_close": round(last_close, 2),
        "projected_end_close": end_proj["predicted_close"],
        "projected_change_pct": end_proj["cumulative_return_pct"],
        "live_validation": live_metrics,
        "projections": projections,
        "disclaimer": DISCLAIMER_TEXT,
    }


def _build_executive_summary(
    company_name: str,
    ticker: str,
    market: str,
    currency: str,
    period: str,
    trend_summary: Dict[str, Any],
    indicators: Dict[str, Any],
    volatility: Dict[str, Any],
    signal_eval: Dict[str, Any],
    forecast: Dict[str, Any],
) -> str:
    sym = "₹" if currency == "INR" else "$"
    lines = [
        f"Technical Assessment for {company_name} ({ticker} • {market}) over the {period} lookback window:",
        "",
        f"1. Overall Technical Condition: {signal_eval['overall_signal']} (Strength Score: {signal_eval['technical_score']}/100). "
        f"Across {len(signal_eval['conditions'])} evaluated conditions, {signal_eval['bullish_count']} signal bullish alignment while "
        f"{signal_eval['bearish_count']} indicate bearish pressure.",
        "",
        f"2. Price Trend & Moving Averages: Latest close is {sym}{indicators['latest_close']:.2f} "
        f"({trend_summary['period_return_pct']:+.2f}% over {period}, range {sym}{trend_summary['period_low']:.2f}–{sym}{trend_summary['period_high']:.2f}). "
        f"SMA-20 stands at {sym}{indicators['sma_20']:.2f} and SMA-50 at {sym}{indicators['sma_50']:.2f}"
        + (f", while long-term SMA-200 is {sym}{indicators['sma_200']:.2f}." if indicators.get("sma_200") else "."),
        "",
        f"3. Momentum & Oscillators: 14-day RSI reads {indicators['rsi_14']:.1f} ({signal_eval['rsi_zone']}). "
        f"MACD ({indicators['macd']:.3f}) vs. Signal ({indicators['macd_signal']:.3f}) yields a histogram of {indicators['macd_hist']:+.3f}.",
        "",
        f"4. Historical Volatility & Drawdown: 20-day annualized volatility is {volatility['annualized_volatility_20d_pct']:.1f}% "
        f"({volatility['volatility_regime']} regime), with a {period} maximum drawdown of {volatility['max_drawdown_pct']:.2f}%.",
    ]

    if forecast.get("available"):
        lines.append("")
        lines.append(
            f"5. ML Model Projection ({forecast['model_used']}): Based on normalized historical indicator sequences, "
            f"the {forecast['forecast_days']}-trading-day statistical projection estimates {sym}{forecast['projected_end_close']:.2f} "
            f"({forecast['projected_change_pct']:+.2f}% from {sym}{forecast['base_close']:.2f})."
        )

    lines.append("")
    lines.append(f"Note: {DISCLAIMER_TEXT}")
    return "\n".join(lines)


def run_technical_agent_analysis(
    ticker: str,
    market: str,
    company_name: Optional[str] = None,
    period: str = "1 Year",
    include_forecast: bool = True,
    forecast_days: int = 14,
) -> Dict[str, Any]:
    """
    Executes the full Agent 4 Technical Analysis pipeline for a validated ticker & exchange.
    """
    clean_ticker = ticker.strip().upper()
    market_upper = market.strip().upper()
    display_days = PERIOD_TO_DAYS.get(period, 252)

    fetched = _fetch_ohlcv_history(clean_ticker, market_upper, display_days)
    resolved_name = company_name or fetched["company_name"]
    currency = fetched["currency"]

    df_ind = compute_technical_indicators(fetched["df"])
    if len(df_ind) < 25:
        raise ValueError(f"Insufficient valid trading history ({len(df_ind)} rows) to run technical analysis for {clean_ticker}.")

    # Slice visible chart window to user's selected period (while indicators used full warm-up)
    df_view = df_ind.tail(display_days).copy().reset_index(drop=True)
    latest = df_view.iloc[-1]

    # 1. Historical Trend Summary
    start_close = float(df_view.iloc[0]["Close"])
    end_close = float(latest["Close"])
    period_return_pct = ((end_close / start_close) - 1.0) * 100.0 if start_close > 0 else 0.0
    period_high = float(df_view["High"].max())
    period_low = float(df_view["Low"].min())

    # Linear regression slope on normalized price (%/day)
    x_idx = np.arange(len(df_view), dtype=float)
    y_norm = df_view["Close"].values / max(start_close, 1e-6)
    slope_daily = float(np.polyfit(x_idx, y_norm, 1)[0]) if len(df_view) >= 5 else 0.0
    annualized_trend_slope_pct = slope_daily * 252.0 * 100.0

    trend_regime = (
        "Uptrend" if period_return_pct > 5.0 and slope_daily > 0
        else "Downtrend" if period_return_pct < -5.0 and slope_daily < 0
        else "Sideways / Range-Bound"
    )

    trend_summary = {
        "period": period,
        "trading_sessions": int(len(df_view)),
        "start_date": str(df_view.iloc[0]["Date"]),
        "end_date": str(latest["Date"]),
        "start_close": round(start_close, 2),
        "latest_close": round(end_close, 2),
        "period_high": round(period_high, 2),
        "period_low": round(period_low, 2),
        "period_return_pct": round(period_return_pct, 2),
        "annualized_trend_slope_pct": round(annualized_trend_slope_pct, 2),
        "trend_regime": trend_regime,
    }

    # 2. Latest Indicator Snapshot
    sma20 = _safe_float(latest.get("SMA_20"))
    sma50 = _safe_float(latest.get("SMA_50"))
    sma200 = _safe_float(latest.get("SMA_200"))
    ema12 = _safe_float(latest.get("EMA_12"))
    ema26 = _safe_float(latest.get("EMA_26"))
    ema50 = _safe_float(latest.get("EMA_50"))

    indicators_snapshot = {
        "latest_close": round(end_close, 2),
        "sma_20": sma20,
        "sma_50": sma50,
        "sma_200": sma200,
        "ema_12": ema12,
        "ema_26": ema26,
        "ema_50": ema50,
        "dist_sma_20_pct": round(((end_close / sma20) - 1.0) * 100.0, 2) if sma20 else None,
        "dist_sma_50_pct": round(((end_close / sma50) - 1.0) * 100.0, 2) if sma50 else None,
        "dist_sma_200_pct": round(((end_close / sma200) - 1.0) * 100.0, 2) if sma200 else None,
        "rsi_14": _safe_float(latest.get("RSI_14")),
        "macd": _safe_float(latest.get("MACD"), 4),
        "macd_signal": _safe_float(latest.get("MACD_Signal"), 4),
        "macd_hist": _safe_float(latest.get("MACD_Hist"), 4),
    }

    # 3. Historical Volatility & Drawdown Metrics
    daily_rets = df_view["Daily_Return"].dropna()
    daily_std_pct = float(daily_rets.std() * 100.0) if len(daily_rets) > 1 else 0.0
    period_ann_vol_pct = float(daily_rets.std() * np.sqrt(252.0) * 100.0) if len(daily_rets) > 1 else 0.0
    vol_20d_ann = _safe_float(latest.get("Annualized_Volatility_20d")) or round(period_ann_vol_pct, 2)

    running_peak = df_view["Close"].cummax()
    drawdown = (df_view["Close"] / running_peak) - 1.0
    max_drawdown_pct = float(drawdown.min() * 100.0)

    vol_regime = "High" if vol_20d_ann >= 35.0 else "Low" if vol_20d_ann <= 18.0 else "Moderate"

    volatility_metrics = {
        "daily_std_pct": round(daily_std_pct, 3),
        "annualized_volatility_20d_pct": round(vol_20d_ann, 2),
        "period_annualized_volatility_pct": round(period_ann_vol_pct, 2),
        "max_drawdown_pct": round(max_drawdown_pct, 2),
        "volatility_regime": vol_regime,
    }

    # 4. Predefined Technical Conditions & Overall Signal
    signal_eval = _evaluate_predefined_conditions(df_ind)

    # 5. Live ML Price Forecast (bestmodel.keras) if requested
    if include_forecast and forecast_days > 0:
        forecast = _generate_ml_forecast(df_ind, forecast_days=forecast_days)
    else:
        forecast = {
            "available": False,
            "enabled": False,
            "forecast_days": 0,
            "reason": "Future prediction is disabled (enable 'Include Future Prediction' to project future rates).",
            "projections": [],
            "disclaimer": DISCLAIMER_TEXT,
        }

    # 6. Chart-ready series for UI
    chart_series = [
        {
            "date": str(row["Date"]),
            "open": _safe_float(row["Open"]),
            "high": _safe_float(row["High"]),
            "low": _safe_float(row["Low"]),
            "close": _safe_float(row["Close"]),
            "volume": int(row["Volume"]) if not pd.isna(row["Volume"]) else 0,
            "sma_20": _safe_float(row["SMA_20"]),
            "sma_50": _safe_float(row["SMA_50"]),
            "sma_200": _safe_float(row["SMA_200"]),
            "ema_12": _safe_float(row["EMA_12"]),
            "ema_26": _safe_float(row["EMA_26"]),
            "rsi_14": _safe_float(row["RSI_14"]),
            "macd": _safe_float(row["MACD"], 4),
            "macd_signal": _safe_float(row["MACD_Signal"], 4),
            "macd_hist": _safe_float(row["MACD_Hist"], 4),
            "volatility_20d_pct": _safe_float(row["Annualized_Volatility_20d"]),
        }
        for _, row in df_view.iterrows()
    ]

    executive_summary = _build_executive_summary(
        company_name=resolved_name,
        ticker=clean_ticker,
        market=market_upper,
        currency=currency,
        period=period,
        trend_summary=trend_summary,
        indicators=indicators_snapshot,
        volatility=volatility_metrics,
        signal_eval=signal_eval,
        forecast=forecast,
    )

    now_utc = datetime.now(timezone.utc)
    return {
        "ticker": clean_ticker,
        "yf_symbol": fetched["yf_symbol"],
        "company_name": resolved_name,
        "market": market_upper,
        "currency": currency,
        "sector": fetched["sector"],
        "industry": fetched["industry"],
        "period": period,
        "forecast_days": forecast_days,
        "data_source": "Yahoo Finance (yfinance API)",
        "retrieved_at_utc": now_utc.isoformat(),
        "retrieved_at_local": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "validation_summary": {
            "status": fetched["validation"]["status"],
            "total_records": fetched["validation"]["total_records"],
            "valid_records": fetched["validation"]["valid_records"],
        },
        "overall_signal": signal_eval["overall_signal"],
        "technical_score": signal_eval["technical_score"],
        "rsi_zone": signal_eval["rsi_zone"],
        "trend_summary": trend_summary,
        "indicators_snapshot": indicators_snapshot,
        "volatility_metrics": volatility_metrics,
        "conditions_detected": signal_eval["conditions"],
        "chart_series": chart_series,
        "forecast": forecast,
        "model_benchmark": get_model_benchmark_summary(),
        "executive_summary": executive_summary,
        "disclaimer": DISCLAIMER_TEXT,
    }


def fetch_tagged_company_series(
    ticker: str,
    market: str,
    company_name: Optional[str] = None,
    period: str = "1 Year",
    include_forecast: bool = True,
    forecast_days: int = 14,
) -> Dict[str, Any]:
    """
    Lightweight dataset builder for tagging additional companies onto the interactive chart.
    Returns historical close + indicator series sliced to `period` and optional ML forecast.
    """
    clean_ticker = ticker.strip().upper()
    market_upper = market.strip().upper()
    display_days = PERIOD_TO_DAYS.get(period, 252)

    fetched = _fetch_ohlcv_history(clean_ticker, market_upper, display_days)
    resolved_name = company_name or fetched["company_name"]
    currency = fetched["currency"]

    df_ind = compute_technical_indicators(fetched["df"])
    if len(df_ind) < 25:
        raise ValueError(f"Insufficient valid trading history ({len(df_ind)} rows) for {clean_ticker}.")

    df_view = df_ind.tail(display_days).copy().reset_index(drop=True)
    start_close = float(df_view.iloc[0]["Close"])
    end_close = float(df_view.iloc[-1]["Close"])
    period_return_pct = ((end_close / start_close) - 1.0) * 100.0 if start_close > 0 else 0.0

    if include_forecast and forecast_days > 0:
        forecast = _generate_ml_forecast(df_ind, forecast_days=forecast_days)
    else:
        forecast = {"available": False, "enabled": False, "forecast_days": 0, "projections": []}

    chart_series = [
        {
            "date": str(row["Date"]),
            "close": _safe_float(row["Close"]),
            "sma_20": _safe_float(row["SMA_20"]),
            "sma_50": _safe_float(row["SMA_50"]),
            "sma_200": _safe_float(row["SMA_200"]),
            "ema_12": _safe_float(row["EMA_12"]),
            "ema_26": _safe_float(row["EMA_26"]),
            "rsi_14": _safe_float(row["RSI_14"]),
            "macd": _safe_float(row["MACD"], 4),
            "macd_signal": _safe_float(row["MACD_Signal"], 4),
            "macd_hist": _safe_float(row["MACD_Hist"], 4),
        }
        for _, row in df_view.iterrows()
    ]

    return {
        "ticker": clean_ticker,
        "company_name": resolved_name,
        "market": market_upper,
        "currency": currency,
        "period": period,
        "latest_close": round(end_close, 2),
        "period_return_pct": round(period_return_pct, 2),
        "chart_series": chart_series,
        "forecast": forecast,
    }
