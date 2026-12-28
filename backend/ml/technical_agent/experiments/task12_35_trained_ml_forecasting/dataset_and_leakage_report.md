# Task 12.35 — Approved Dataset & Leakage Safety Report

**Experiment Script:** [run_ml_forecasting_experiment.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_35_trained_ml_forecasting/run_ml_forecasting_experiment.py)  
**Source Dataset:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/adjusted_stock_data.csv`

---

## 1. Strict Approved Date Boundaries (Zero TEST Access)

| Partition | Date Span | Status in Task 12.35 | Notes |
| --- | --- | --- | --- |
| Warmup + `TRAIN` | `2013-01-01` .. `2020-12-31` | **APPROVED** (`2,000`+ bars/symbol) | Corporate-action adjusted OHLCV (`Adj_Open`, `Adj_High`, `Adj_Low`, `Adj_Close`, `Adj_Volume`) across 10 NSE stocks (`23,390` total dev rows `<= 2022-06-24`). |
| `PURGE_1` | `2021-01-01` .. `2021-01-07` | Excluded embargo | Prevents `t+5` overlap into Official VAL (`WF-Fold 3`). |
| `VAL` (`WF-Fold 3`) | `2021-01-08` .. `2022-06-24` | **APPROVED** (`MAX_ALLOWED_DEV_DATE = "2022-06-24"`) | Enforced by hard assertion `assert dev["Date"].max() <= MAX_ALLOWED_DEV_DATE`. |
| `PURGE_2` & Closed `TEST` | `2022-06-27` .. `2023-12-29` | **PERMANENTLY SEALED — ZERO ACCESS** | Filtered out immediately on load; never read, tuned against, or evaluated. |

### Exact Walk-Forward Fold Schedule (`final_walk_forward_protocol.csv`)

1. **`WF-Fold 1`:** Train `2014-01-02` .. `2017-07-07` → Val `2017-07-17` .. `2019-04-08`
2. **`WF-Fold 2`:** Train `2014-01-02` .. `2019-04-08` → Val `2019-04-16` .. `2020-12-31` (includes COVID shock)
3. **`WF-Fold 3 (Official VAL)`:** Train `2014-01-02` .. `2020-12-31` → Val `2021-01-08` .. `2022-06-24`

---

## 2. Leakage-Prevention Guarantees Verified

1. **Causal Features (`22` dimensionless features via [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) formulas):**
   - `ret_1d`, `ret_5d`, `ret_10d`, `ret_20d`, `ret_60d`, `vol_5d`, `vol_20d`, `vol_60d`, `vol_ratio_20_60`, `atr_pct_14`, `close_to_sma20`, `close_to_sma50`, `close_to_sma200`, `ema12_to_ema26`, `ema26_to_ema50`, `bb_pct_b`, `bb_width`, `rsi_14_norm`, `macd_hist_pct`, `vol_rel_20d`, `intraday_range_pct`, `close_loc_in_range`.
   - Automated unit test `test_model_transparency_reproducibility_and_causal_leakage_safety` ([test_forecast_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_forecast_api.py)) verified that multiplying future OHLCV rows (`t > 260`) by `3.5x`/`10x` produces **zero (`0.0`) bit-level change** in any feature at `rows <= 260`.
2. **Horizon-Aware Label Purging:** Every fold enforces `(Date <= train_end) & (target_date < val_start)` for both `horizon=5` (`1w`) and `horizon=21` (`1m`), guaranteeing zero future label overlap into validation origins.
3. **In-Fold Preprocessing & Conformal Calibration:** `StandardScaler`, all ML weights (`random_state=42`), and causal residual conformal scales (`q80`, `q95`) are fit strictly on training data before touching any validation sample.
