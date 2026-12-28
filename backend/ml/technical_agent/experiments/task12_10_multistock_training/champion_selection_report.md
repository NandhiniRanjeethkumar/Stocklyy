# Task 12.10 — Phase 5 Champion Selection & Freeze Report

**Feature Group:** Group A — Primary (`15` scale-normalised features)  
**Selection Framework:** 3-Fold Purged Expanding Walk-Forward (`WF-Fold 1`, `WF-Fold 2`, `WF-Fold 3 / VAL`)  
**Config Artifact:** `frozen_champion_configs.json`

---

## 1. Binary Target (`Target_5D`) Champion Selection

- **Primary Selection Metric:** Mean Purged Walk-Forward `Balanced Accuracy` (tie-break band `0.0025`).
- **Non-Degeneracy Gate:** Minority predicted class share on `VAL` (`WF-Fold 3`) $\ge 10.0\%$.

### Candidate Filtering & Ranking Summary
- `RF_d5_l50` (`0.5085` WF mean `Balanced Accuracy`) and `RF_d7_l25` (`0.5046`) were **disqualified** because their `VAL` minority predicted class (`DOWN`) share fell to `4.78%` and `7.82%` (`< 10%`), exhibiting near-majority collapse.
- `ET_d5_l50` (`0.5000`), `ET_d7_l25` (`0.4991`), `LR_C0.1` (`0.4962`), and `LR_C1.0` (`0.4960`) likewise failed the $\ge 10\%$ minority prediction gate (`0.00%`–`2.57%`).
- Among eligible non-degenerate models:
  1. **`LGBM_lr03_d3`** (`LightGBM`): WF Mean `Balanced Accuracy` = **`0.5068`** (`std = 0.0185`), WF Mean `ROC-AUC` = `0.5024`, `VAL` `Balanced Accuracy` = **`0.5115`**, `VAL` `ROC-AUC` = `0.5152`, `VAL` cross-stock mean = `0.5116`, minority class share = `11.80%`.
  2. `LGBM_lr05_d4`: WF Mean `Balanced Accuracy` = `0.5037`, `VAL` = `0.5108` (`> 0.0025` below `LGBM_lr03_d3`).
  3. `RF_d7_l25_bal`: WF Mean `Balanced Accuracy` = `0.5011`, `VAL` = `0.5137`.

- **Selected Binary Champion:** **`LGBM_lr03_d3`** (`LightGBM`)
  - **Hyperparameters:** `n_estimators=150, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=100, reg_lambda=5.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42`
  - **Preprocessing:** None (`LightGBM` operates directly on unscaled Group A features; no `StandardScaler` required).
  - **Artifact:** `champion_5d_group_a.joblib` (fitted strictly on `TRAIN`, `17,120` rows).

---

## 2. Three-Class Target (`Target_3Class`) Champion Selection

- **Primary Selection Metric:** Mean Purged Walk-Forward `Macro F1` (tie-break band `0.0025`).
- **Non-Degeneracy Gate:** Minimum predicted class share across `{DOWN, NEUTRAL, UP}` on `VAL` $\ge 5.0\%$.

### Candidate Filtering, Tie-Breaking & Selection Summary
- Unbalanced tree/linear configs (`ET_d5_l50`, `ET_d7_l25`, `RF_d5_l50`, `RF_d7_l25`, `LGBM_lr03_d3`, `LR_C0.1`, `LR_C1.0`, `HGB_lr03_ln15`) collapsed toward `NEUTRAL`, failing the $\ge 5.0\%$ minimum class share gate (`0.00%`–`4.64%`).
- Six `balanced` / boosted configurations passed the non-degeneracy gate. Three tied within `0.0025` of top WF Mean `Macro F1` (`0.3725`):
  1. `LR_C1.0_bal`: WF Mean `Macro F1` = `0.3725`, **Tie-Breaker 1 (`WF Mean Balanced Accuracy`) = `0.37646`**
  2. `LR_C0.1_bal`: WF Mean `Macro F1` = `0.3716`, **Tie-Breaker 1 (`WF Mean Balanced Accuracy`) = `0.37549`**
  3. **`RF_d7_l25_bal`**: WF Mean `Macro F1` = `0.3710`, **Tie-Breaker 1 (`WF Mean Balanced Accuracy`) = `0.37667`** (Highest), `VAL` `Macro F1` = **`0.3872`**, `VAL` `Balanced Accuracy` = **`0.3885`**, `VAL` cross-stock mean `Macro F1` = **`0.3816`**, min class share = `24.75%`.

- **Selected Three-Class Champion:** **`RF_d7_l25_bal`** (`RandomForestClassifier`)
  - **Hyperparameters:** `n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight="balanced", random_state=42`
  - **Preprocessing:** None (`RandomForestClassifier` operates directly on unscaled Group A features; no `StandardScaler` required).
  - **Artifact:** `champion_3c_group_a.joblib` (fitted strictly on `TRAIN`, `17,120` rows).
