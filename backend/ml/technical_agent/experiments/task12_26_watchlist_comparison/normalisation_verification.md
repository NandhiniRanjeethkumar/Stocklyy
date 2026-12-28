# Base-100 Normalisation & Missing-Date Verification

**Source Function:** `_normalise_company_series` in [watchlist_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/watchlist_service.py)  
**Test Suite:** `test_multi_company_normalisation_missing_dates_and_technical_reuse` in [test_watchlist_comparison_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_watchlist_comparison_api.py)

---

## 1. Normalisation Formula Proof Across Different Price Scales

$$\text{normalised\_value}_{i,t} = \left(\frac{\text{current\_adjusted\_close}_{i,t}}{\text{first\_valid\_adjusted\_close}_{i}}\right) \times 100.0$$

Verified deterministically with two synthetic multi-market series (`240` sessions each) differing by **40×** in raw share price (`₹100` vs `$4,000`):

| Company | Starting Adjusted Close ($t_0$) | Ending Adjusted Close ($t_{239}$) | Start Normalised | End Normalised | Period Return |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `LOWPX.NS` (`NSE`) | `100.00` | `125.00` | **`100.000000`** | **`125.000000`** | **`+25.00000%`** |
| `HIGHPX` (`NASDAQ`) | `4,000.00` | `5,000.00` | **`100.000000`** | **`125.000000`** | **`+25.00000%`** |

Both series map onto the identical `[100.0, 125.0]` relative curve without mixing raw currency scales (`₹100` vs `$4,000`) on one axis, while each company's full un-normalised Technical Agent indicators (`SMA 20/50/200`, `EMA 12/26/50`, `RSI 14`, `MACD`, `Bollinger`, `ATR 14`, `Volatility 20/60 + Annualised`, `trend_analysis`, `technical_conditions`) remain isolated under `companies[i].technical_analysis`.

---

## 2. Missing-Date Preservation (Zero Fabricated Prices)

Simulated a single-exchange holiday by omitting `skip_iso` from `HIGHPX` (`NASDAQ`) while keeping it in `LOWPX.NS` (`NSE`):
- `HIGHPX` `normalised_series.points` omitted `skip_iso` cleanly (no interpolated/carried-forward price generated).
- `aligned_timeline` included `skip_iso` (because `LOWPX.NS` traded on that session), setting `values["LOWPX.NS"] = <computed_normalised_float>` and strictly **`values["HIGHPX"] = null`** (`None`).
- `missing_timeline_dates_count` accurately reported `1` on `HIGHPX` and `0` on `LOWPX.NS`.
