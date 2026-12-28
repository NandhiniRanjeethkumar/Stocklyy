# Task 12.31 — Prediction Interval & Boundary Verification

## 1. Visual & Geometric Construction (`MainStockForecastChart.jsx`)

- **Forecast Boundary:** Vertical dashed line placed at exact last historical X coordinate (`cutoffX`), labeled `Historical` on the left (`#7DD3FC`) and `Forecast` on the right (`#C084FC`).
- **Cutoff Anchor Point:** Forecast line (`fcLine`), inner `80%` polygon (`poly80`), and outer `95%` polygon (`poly95`) all start directly at `(cutoffX, yAt(summary_projection.cutoff_close))`.
- **Distinct Color Specification (Dark Navy Theme):**
  - Historical line + fill: Solid light blue (`#7DD3FC`) with subtle vertical gradient area fill.
  - Central forecast trajectory: Dashed purple (`#C084FC`).
  - Inner `80%` interval: Translucent purple (`rgba(168, 85, 247, 0.30)`).
  - Outer `95%` interval: Translucent teal (`rgba(20, 184, 166, 0.22)`).
  - Shared single currency Y-axis scales cleanly across both historical closes and `95%` forecast bounds.

---

## 2. Live Mathematical Invariants Verified (`RELIANCE.NS`, `TCS.NS`, `INFY.NS`)

All assertions verified programmatically across both `1w` (5 sessions) and `1m` (21 sessions) live API payloads on port `8000`:
- `0 < lower_95 <= lower_80 <= point_estimate <= upper_80 <= upper_95` holds at every step `1..h`.
- `width_95(step h) > width_95(step 1)` holds strictly (bands widen cleanly across the forecast horizon).
- Live endpoint metrics observed (`2026-12-03`):
  - `RELIANCE.NS`: `1w` est `1334.79` (`-0.07%`), `95%` `[-7.34%, +7.77%]`, `MASE=1.0003`, `80%/95%` cov `80.0%/90.0%`; `1m` est `1331.88` (`-0.29%`), `95%` `[-16.41%, +18.94%]`.
  - `TCS.NS`: `1w` est `2497.78` (`-0.09%`), `95%` `[-10.24%, +11.21%]`, `MASE=0.9922`, `cov=77.5%/92.5%`; `1m` est `2490.69` (`-0.37%`), `95%` `[-19.48%, +23.28%]`.
  - `INFY.NS`: `1w` est `1150.43` (`-0.12%`), `95%` `[-9.77%, +10.56%]`, `MASE=1.0040`, `cov=77.5%/92.5%`; `1m` est `1146.05` (`-0.50%`), `95%` `[-16.45%, +18.50%]`.
