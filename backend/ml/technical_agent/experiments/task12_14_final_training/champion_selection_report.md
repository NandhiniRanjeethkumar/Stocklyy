# Task 12.14 — Champion Selection & Merit-Gate Evaluation Report

**Decision Date:** 2026-12-01  
**Governing Rules:** [final_champion_selection_rules.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_champion_selection_rules.md)  
**Evaluation Window:** Strictly `WF-Fold 1..3 (Official VAL)` (`Date <= 2022-06-24`). Zero `TEST` metrics, labels, or predictions were accessed.

---

## 1. Track-Level Verdicts

| Target Track | Top Numerical Non-Degenerate Model | `WF Mean Macro F1` | `VAL Macro F1` | Qualifying Champions (`Step A + G1–G4`) | Final Declaration |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **`C3_Vol60D_k0.50` (Primary)** | `RF_d5_l50_bal` (`RandomForest`) | `0.3487` | `0.3618` | **0 / 14** | **`NO_USEFUL_ML_CHAMPION_DECLARED`** |
| **`C7_Fixed_1.5pct` (Secondary)** | `ET_d7_l25_bal` (`ExtraTrees`) | `0.3678` | `0.3569` | **0 / 14** | **`NO_USEFUL_ML_CHAMPION_DECLARED`** |

*(Because neither track produced a qualifying champion under pre-registered rules, Stage 2 holdout evaluation is automatically halted with zero `.joblib` champions serialized into `frozen_champion_artifacts/`.)*

---

## 2. Primary Track (`C3_Vol60D_k0.50`) — Gate-by-Gate Audit

**Baseline Floors:** `B_ClassFreq` (`WF Mean = 0.3403`, `VAL = 0.3417`); Best Applicable Baseline = `B_Prev1D_SignMatch` (`WF Mean = 0.3461`, `VAL = 0.3493`); `B_DetMomentum_VolScaled` (`WF Mean = 0.3371`, `VAL = 0.3336`).

| Model ID | Non-Degenerate (`Step A`: `min_share >= 10%`, `rec > 0`) | `WF Mean` / `VAL` Macro F1 | `G1` (`>= +0.020` vs `B_ClassFreq` on Both) | `G2` (`>` Best Base on Both) | `G3` (`>= 6/10` Stocks on `VAL`) | `G4` (`>= 2/3` Folds & `>= 0.300`) | Qualified? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `RF_d5_l50_bal` | **PASS** (`25.61%`) | `0.3487` / `0.3618` | **FAIL** (`+0.0084` / `+0.0201`) | PASS (`+0.0026` / `+0.0125`) | **FAIL** (`4/10`) | PASS (`2/3`) | **NO** |
| `RF_d7_l25_bal` | **PASS** (`27.57%`) | `0.3471` / `0.3612` | **FAIL** (`+0.0068` / `+0.0195`) | PASS (`+0.0010` / `+0.0119`) | **FAIL** (`4/10`) | PASS (`2/3`) | **NO** |
| `LGBM_lr05_d4_bal` | **PASS** (`31.13%`) | `0.3450` / `0.3594` | **FAIL** (`+0.0047` / `+0.0177`) | **FAIL** (`-0.0011` / `+0.0101`) | **FAIL** (`2/10`) | PASS (`2/3`) | **NO** |
| `LR_C1.0_bal` | **PASS** (`30.33%`) | `0.3403` / `0.3560` | **FAIL** (`-0.0001` / `+0.0143`) | **FAIL** (`-0.0059` / `+0.0067`) | **FAIL** (`5/10`) | **FAIL** (`1/3`) | **NO** |
| `LR_C0.1_bal` | **PASS** (`30.11%`) | `0.3398` / `0.3565` | **FAIL** (`-0.0005` / `+0.0148`) | **FAIL** (`-0.0063` / `+0.0072`) | **FAIL** (`5/10`) | **FAIL** (`1/3`) | **NO** |
| `ET_d7_l25_bal` | **PASS** (`24.70%`) | `0.3388` / `0.3540` | **FAIL** (`-0.0016` / `+0.0123`) | **FAIL** (`-0.0074` / `+0.0047`) | **FAIL** (`3/10`) | PASS (`2/3`) | **NO** |
| `ET_d5_l50_bal` | **PASS** (`21.24%`) | `0.3314` / `0.3346` | **FAIL** | **FAIL** | **FAIL** (`2/10`) | **FAIL** (`0/3`) | **NO** |
| All 7 unbalanced configs (`LR_C0.1`, `LR_C1.0`, `RF_d5_l50`, `RF_d7_l25`, `HGB_*`, `LGBM_lr03_d3`) | **FAIL** (`0.00%–6.19%`) | `0.2344–0.3172` | **FAIL** | **FAIL** | **FAIL** (`0/10`) | **FAIL** (`0–1/3`) | **DISQUALIFIED** |

**Key Finding (`C3`):** Once `C0`'s 20-day volatility self-coupling was replaced by `C3` (`Vol_60D`), **every single model failed Gate G1 (`WF Mean`) and every single model failed Gate G3 (`>= 6/10` stocks)**. Even the top numeric model (`RF_d5_l50_bal`) beat `B_Prev1D_SignMatch` by only `+0.0026` on `WF Mean` and won on only `4/10` stocks.

---

## 3. Secondary Track (`C7_Fixed_1.5pct`) — Gate-by-Gate Audit

**Baseline Floors:** `B_ClassFreq` (`WF Mean = 0.3412`, `VAL = 0.3421`); Best Applicable Baseline = `B_Prev1D_SignMatch` on `WF Mean` (`0.3465`), `B_ClassFreq` on `VAL` (`0.3421`); `B_DetMomentum_Fixed1.5pct` (`WF Mean = 0.3397`, `VAL = 0.3300`).

| Model ID | Non-Degenerate (`Step A`) | `WF Mean` / `VAL` Macro F1 | `G1` (`>= +0.020` vs `B_ClassFreq` on Both) | `G2` (`>` Best Base on Both) | `G3` (`>= 6/10` Stocks on `VAL`) | `G4` (`>= 2/3` Folds & `>= 0.300`) | Qualified? |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `ET_d7_l25_bal` | **PASS** (`17.49%`) | `0.3678` / `0.3569` | **FAIL** (`+0.0266` WF, **`+0.0148` VAL**) | PASS (`+0.0213` / `+0.0148`) | **FAIL** (`5/10`) | PASS (`3/3`) | **NO** |
| `RF_d5_l50_bal` | **PASS** (`23.04%`) | `0.3665` / `0.3667` | **PASS** (`+0.0252` / `+0.0246`) | PASS (`+0.0200` / `+0.0246`) | **FAIL** (`4/10`) | PASS (`3/3`) | **NO** |
| `RF_d7_l25_bal` | **PASS** (`23.09%`) | `0.3644` / `0.3643` | **PASS** (`+0.0231` / `+0.0222`) | PASS (`+0.0179` / `+0.0222`) | **FAIL** (`5/10`) | PASS (`3/3`) | **NO** |
| `ET_d5_l50_bal` | **PASS** (`16.13%`) | `0.3642` / `0.3502` | **FAIL** (`+0.0230` / `+0.0082`) | PASS (`+0.0177` / `+0.0082`) | **FAIL** (`4/10`) | PASS (`3/3`) | **NO** |
| `LGBM_lr05_d4_bal` | **PASS** (`25.14%`) | `0.3537` / `0.3564` | **FAIL** (`+0.0124` / `+0.0143`) | PASS (`+0.0072` / `+0.0143`) | **PASS** (`7/10`) | PASS (`2/3`) | **NO** |
| `LR_C1.0_bal` | **PASS** (`23.31%`) | `0.3499` / `0.3456` | **FAIL** (`+0.0086` / `+0.0035`) | PASS (`+0.0034` / `+0.0035`) | **FAIL** (`2/10`) | PASS (`2/3`) | **NO** |
| `LR_C0.1_bal` | **PASS** (`22.96%`) | `0.3491` / `0.3409` | **FAIL** | **FAIL** | **FAIL** (`2/10`) | **FAIL** (`1/3`) | **NO** |
| `HGB_lr05_ln31` | **PASS** (`12.27%`) | `0.3460` / `0.3478` | **FAIL** | **FAIL** | **FAIL** (`4/10`) | PASS (`2/3`) | **NO** |
| `LR_C0.1`, `LR_C1.0`, `RF_d5_l50`, `RF_d7_l25`, `HGB_lr03_ln15`, `LGBM_lr03_d3` | **FAIL** (`0.00%–4.20%`) | `0.3013–0.3419` | **FAIL** | **FAIL** | **FAIL** (`0/10`) | **FAIL** (`0–2/3`) | **DISQUALIFIED** |

**Key Finding (`C7`):** `RF_d5_l50_bal` and `RF_d7_l25_bal` cleared `G1`, `G2`, and `G4`, yet failed `G3` because gains were concentrated in a minority of volatile tickers (`MARUTI.NS`, `RELIANCE.NS`, `ITC.NS`, `HDFCBANK.NS` / `ICICIBANK.NS`), losing to baselines on `5–6 / 10` stocks (`TCS.NS`, `INFY.NS`, `SUNPHARMA.NS`, `HINDUNILVR.NS`, etc.). Conversely, `LGBM_lr05_d4_bal` achieved `7/10` stock coverage but only `+0.0124/+0.0143` Macro F1 margin (`< +0.020`). Per locked governance, no gate is relaxed, yielding `NO_USEFUL_ML_CHAMPION_DECLARED`.
