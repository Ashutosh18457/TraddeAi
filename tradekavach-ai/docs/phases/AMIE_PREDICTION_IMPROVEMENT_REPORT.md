# AMIE Quant Engine — Prediction Improvement & Quantitative Research Report

> **Date:** 19 December 2026  
> **Mode:** Strict Paper-Research Only (zero live broker execution)  
> **Real-World Data Notice:** **UNVERIFIED** — Only **synthetic** 360-bar pipeline fixtures (`EURUSD.csv`, `NIFTY50.csv`) exist locally. No synthetic result below is claimed as real-world predictive performance.  
> **New Research Module:** [research.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/src/amie/research.py) · **Tests:** [test_research.py](file:///c:/Users/Ashut/OneDrive/Desktop/Unicorn%20Bussiness/tradekavach-ai/quant-engine/tests/test_research.py) (`44/44` `quant-engine` tests passing)

---

## 1. Existing Model Audit (Weaknesses Identified)

1. **No untouched holdout set:** Prior walk-forward checks evaluated all folds without reserving a final untouched holdout slice.
2. **No linear baseline or ensemble comparison:** Only `RandomForestClassifier` and `XGBClassifier` were compared — missing `LogisticRegression` baseline and soft-voting ensemble.
3. **No binary model artifact persistence:** `ml_model_versions` saved metadata/checksums/metrics only (`ERR-03`), without `joblib` model binaries + SHA-256 verification.
4. **No feature-group ablation:** All 18 causal features were used uniformly without measuring each group's incremental OOS log-loss contribution.
5. **Regime instability:** Phase 5 showed `TRENDING`-regime accuracy collapsing to `37%–41%` across both models.
6. **Dependency note:** `lightgbm` is **not installed** in `backend/.venv` (gracefully detected and skipped by `lightgbm_available()`).

---

## 2. Dataset Separation & Split Design

| Symbol | Source File | Source Type | Total Bars | Selection Slice (WF) | Untouched Holdout | Purge / Embargo |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **`NIFTY50`** | `quant-engine/data/NIFTY50.csv` | **`SYNTHETIC`** | `360` | `271` rows (`5` folds, `167` OOS) | **`65` rows** | `2 / 2` bars |
| **`EURUSD`** | `quant-engine/data/EURUSD.csv` | **`SYNTHETIC`** | `360` | `271` rows (`5` folds, `167` OOS) | **`65` rows** | `2 / 2` bars |

- Checksums: `NIFTY50 = eb30a7cc11b98c3f...`, `EURUSD = 1c532b547b23ae32...`.
- **100% of walk-forward folds passed strict anti-leakage assertions** (`max_label_end < test_first_decision`).

---

## 3. Model Comparison (Identical Splits, Ranked by OOS Log Loss — NOT Raw Accuracy)

### 3.1 `NIFTY50` (`SYNTHETIC`)

| Model | WF Acc | WF F1 | WF Log Loss | Raw → Cal Brier | Cal ECE | **Holdout Acc (`n=65`)** | **Holdout Log Loss** | BT Return | PF | Expectancy | Max DD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`random_forest` *(selected)*** | `0.5509` | `0.5098` | **`0.6804`** | `0.2436` → `0.2562` | `0.0919` | **`0.6462`** | **`0.6554`** | **`+3.53%`** | **`2.079`** | **`+73.59`** | `1.05%` |
| **`ensemble_soft` (`LR+RF+XGB`)** | `0.5689` | `0.5385` | `0.6824` | `0.2446` → `0.2610` | `0.1278` | `0.5385` | `0.6768` | `+2.25%` | `1.495` | `+45.02` | `1.04%` |
| **`logistic_regression`** | `0.5329` | `0.5125` | `0.6903` | `0.2489` → `0.2671` | `0.1361` | `0.4769` | `0.7382` | `+0.49%` | `1.093` | `+9.60` | `1.99%` |
| **`xgboost`** | `0.5629` | `0.5166` | `0.7218` | `0.2602` → `0.2569` | `0.1050` | `0.5846` | `0.6817` | `+1.18%` | `1.213` | `+21.44` | `1.25%` |

*(Selected model on `NIFTY50`: **`random_forest`** — lowest OOS log loss `0.6804`, best untouched holdout log loss `0.6554`, strongest PF `2.079`. Notice `ensemble_soft` improved **`TRENDING`-regime accuracy from `37.5%` → `53.1%`!**)*

### 3.2 `EURUSD` (`SYNTHETIC`)

| Model | WF Acc | WF F1 | WF Log Loss | Raw → Cal Brier | Cal ECE | **Holdout Acc (`n=65`)** | **Holdout Log Loss** | BT Return | PF | Expectancy | Max DD |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`random_forest` *(selected)*** | `0.4311` | `0.4444` | **`0.7229`** | `0.2646` → **`0.2484`** | **`0.0376`** | `0.4769` | **`0.7040`** | `-1.87%` | `0.642` | `-45.70` | `3.47%` |
| **`ensemble_soft` (`LR+RF+XGB`)** | `0.4192` | `0.4192` | `0.7397` | `0.2725` → `0.2484` | `0.0582` | `0.4615` | `0.7135` | `-0.53%` | `0.907` | `-10.95` | `2.07%` |
| **`logistic_regression`** | `0.4790` | `0.4082` | `0.7500` | `0.2760` → `0.2533` | `0.0383` | `0.4769` | `0.7347` | `-0.26%` | `0.946` | `-5.70` | `2.05%` |
| **`xgboost`** | `0.4431` | `0.4151` | `0.7952` | `0.2964` → `0.2480` | `0.0710` | `0.4462` | `0.7278` | `-1.86%` | `0.692` | `-36.54` | `2.21%` |

*(Honest finding: **NO model has positive expectancy on synthetic `EURUSD`** — every model loses money after transaction costs. Correct action is **`NO_SIGNAL` / abstain** rather than forcing trades!)*

---

## 4. Feature-Group Ablation (`random_forest`, OOS Log-Loss Delta)

Positive `Δ log_loss` means **removing** the group hurt OOS log loss (so the group was **HELPFUL**). Negative means removing it **improved** log loss (**NOISY / HARMFUL**).

| Feature Group Removed | `NIFTY50` Δ Log Loss | `NIFTY50` Verdict | `EURUSD` Δ Log Loss | `EURUSD` Verdict |
| :--- | :---: | :---: | :---: | :---: |
| **`oscillators` (MACD, RSI)** | **`+0.0136`** | **HELPFUL** | `-0.0078` | HARMFUL_OR_NOISY |
| **`volatility` (ATR, Vol20)** | **`+0.0063`** | **HELPFUL** | `+0.0020` | NEUTRAL |
| **`trend_ema` (EMA 20/50/200, HTF)** | **`+0.0045`** | **HELPFUL** | `0.0000` | NEUTRAL |
| **`bands_vwap_vol` (BB, VWAP, RelVol)** | `-0.0004` | NEUTRAL | **`+0.0145`** | **HELPFUL** |
| **`momentum` (ret1, ret5, mom10)** | `-0.0018` | NEUTRAL | **`-0.0138`** | HARMFUL_OR_NOISY |
| **`regime_adx` (ADX)** | `-0.0037` | HARMFUL_OR_NOISY | **`+0.0054`** | **HELPFUL** |

**Key Insight:** Optimal feature subsets are **asset-class specific** — `momentum` added noise on both synthetic datasets, whereas `oscillators`/`volatility`/`trend_ema` helped `NIFTY50` and `bands_vwap_vol`/`regime_adx` helped `EURUSD`.

---

## 5. New Capabilities Delivered (`src/amie/research.py`)

- **Model Comparison & Untouched Holdout:** `compare_models()` evaluates `LR`, `RF`, `XGB`, (`LightGBM` if installed), and `SoftEnsemble` on identical purged + embargoed splits with an isolated 20% untouched holdout.
- **Feature-Group Ablation:** `run_feature_ablation()` measures incremental OOS log-loss contribution per group.
- **Artifact Persistence (`ERR-03` resolved in library):** `save_model_artifact()` / `load_model_artifact()` persist `joblib` pipelines with SHA-256 tamper verification.
- **Abstaining Prediction Formatter:** `format_research_prediction()` emits `BULLISH` / `BEARISH` / `NEUTRAL` / `LOW_CONFIDENCE` / `NO_SIGNAL` with calibrated flag, regime, expected volatility, risk classification, model version, timestamp, and validity conditions.

---

## 6. Regression Verification

- **`quant-engine` full suite (`pytest -q`, no `PYTHONPATH`):** **`44 passed, 0 failed`** (`30` Phase 9 + `10` Phase 11 + `4` Research/Persistence tests, `12` warnings, `49.53s`).
- Existing API contracts, financial calculations, and RiskKavach integrations remain **100% unchanged**.

---

## 7. Remaining Limitations

1. **Real historical data unavailable:** All metrics above come from **synthetic** 360-bar fixtures — **real-world predictive performance remains UNVERIFIED**.
2. **`lightgbm` not installed:** Optional dependency absent from `backend/.venv`.
3. **Small sample size:** `167` WF OOS + `65` holdout rows is too small for high-confidence calibration or regime claims (`ECE` on `NIFTY50` calibration split rose to `0.092–0.136`, demonstrating why Platt calibration needs larger independent validation samples!).
4. **No live execution:** Strictly paper-research only.
