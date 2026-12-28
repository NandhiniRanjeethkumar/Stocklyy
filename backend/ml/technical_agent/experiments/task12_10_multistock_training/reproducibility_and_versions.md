# Task 12.10 — Reproducibility, Seed & Software Environment Report

**Source Metadata:** `reproducibility_environment.json`

## 1. Software Versions & Random Seed
- **Fixed Random Seed:** `42` (applied across `LogisticRegression`, `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier`, `LGBMClassifier`, and `B_3C_ClassFreq` RNG draws with deterministic slice offsets `41/42/43`).
- **Python:** `3.13.7`
- **OS Platform:** `macOS-15.6.1-arm64-arm-64bit-Mach-O`
- **pandas:** `3.1.1`
- **numpy:** `2.5.4`
- **scikit-learn:** `1.9.1`
- **lightgbm:** `4.7.0`
- **scipy:** `1.18.1`

## 2. Verified Input Artifact SHA-256 Checksums
- `model_features_X.csv`: `a02e069d049434da61c00f01ce1de9b079acbd3b3c49836fe1281a1a44f61f6a`
- `targets_y.csv`: `64dbbf2f411a00e1c07640fc71025cd1aac07cb79ca0f02afc49ff593289731e`
- `metadata.csv`: `3ff035350ceba765b84396106f3915d21aa86d2a8d0e253daec3c00acb1a7ea1`
- `multistock_panel_dataset.csv`: `5b119e93a004576a4c057445fd558ca1c315eda109d521679dccd4c3199e5d4e`
- `adjusted_stock_data.csv`: `34f4a16c89b305534d2bbf410c72499219117a8cd89b8d48c8a10cb64a55eb51`
- `raw_stock_data.csv`: `c8328b115c9a25577bf084c69c46a4fa8163651eb662cbe21d87913af4adf47a`
- `raw_macro_data.csv`: `355b2d541689a14ae9fae39c35b2f0dae18af1ffc09e19852c68687b1d493686`

## 3. Exact Reproducibility Commands
From repository root (`/Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research`):
```bash
./backend/venv/bin/python backend/ml/technical_agent/experiments/task12_10_multistock_training/phase1_preflight.py
./backend/venv/bin/python backend/ml/technical_agent/experiments/task12_10_multistock_training/run_tournament.py
```
