# Stockly Risk Analysis Agent — Task 15.3 Model Cards & Promotion Decisions

- **Generated At (UTC):** 2026-12-13T15:52:03.533505+00:00
- **Development Data Cutoff:** `<= 2022-06-24` (zero access to `TEST` or `PURGE_2`)
- **Random Seed:** `42`

## 1. Selected Models by Workstream

| Workstream | Target | Selected Winner | Promotion Status |
| --- | --- | --- | --- |
| Volatility | `h5` Realised Ann Vol | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Volatility | `h21` Realised Ann Vol | `M3_GJR_LGBM_Ensemble` | PROMOTED |
| Downside Probability | `loss_ge_5pct_h5` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Downside Probability | `loss_ge_5pct_h21` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Downside Probability | `loss_ge_10pct_h21` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Downside Probability | `dd_ge_10pct_h21` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Tail VaR / CVaR | `h5_alpha5` | `M1_GJR_GARCH_t_EVT` | PROMOTED |
| Tail VaR / CVaR | `h5_alpha10` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Tail VaR / CVaR | `h21_alpha5` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Tail VaR / CVaR | `h21_alpha10` | `NO USEFUL ML CHAMPION` | UNPROMOTED |
| Max Drawdown | `h21` Forward Max Drawdown | `NO USEFUL ML CHAMPION` | UNPROMOTED |

## 2. Structural Limitations & Caveats
- Trained on Task 12.38 NSE expanded panel (`<= 2022-06-24`, `79` symbols); not survivorship-bias-free (`7` delisted/merged symbols missing pre-cutoff Yahoo bars).
- Research-only historical price inputs (`yfinance`); production commercialization requires licensed NSE vendor data.
- US equity historical calibration dataset (`^GSPC`/`^VIX`) was `NOT_AVAILABLE` during Task 15.2 acquisition; non-NSE symbols at inference time must fall back to deterministic single-stock rolling volatility/EWMA/Historical Simulation estimators.
- Standalone Devil's Advocate design (`devils_advocate_design.py`) is documented and unit-tested only; live orchestrator integration is deferred to Task 15.4.