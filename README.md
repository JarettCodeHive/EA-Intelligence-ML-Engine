# EA 3.0 What-If Scenario Modeling

End-to-end framework for EA 3.0 what-if scenario analysis on Snowflake data:
baseline measurement, four ML models, a scenario processing engine, and a
Streamlit dashboard with dynamic lever generation.

Built and verified for **Python 3.10.11 on Windows**.

---

## Scope

* **EA 3.0 only.** `EA_CATEGORY = 'Enterprise Agreement 3.0'`, `SERVICE_FLG = 'N'`.
  No ALC or other programme data reaches any baseline, model or scenario.
* The discount source is pulled for both EA 3.0 and A la Carte because that is
  the grain of the agreed discount query, but `EA_CATEGORY` is kept as a column
  and **every** consumer filters to EA 3.0 before computing anything.
* The discount source additionally excludes `BUYING_PROGRAM_NAME = 'EA3-Services'`.

## Two scope decisions worth knowing

1. **`DIM_EA_SUBSCRIPTION` is not used.** It exposes a single column
   (`SUBSCRIPTION_REF_ID`) and therefore contributes no model features. Confirmed
   with the business owner.
2. **Operating Cost is not reported.** No source table carries a cost, COGS or
   expense measure. The metric was removed rather than fabricated from an
   assumed percentage. Reported metrics are **Bookings TCV**, **Profitability
   (Effective Discount %)** and **Customer Value**, plus customer count.

## Metric definitions

| Metric | Definition |
| --- | --- |
| Bookings TCV | `SUM(BOOKINGS_NET_PRICE_USD_AMT)` on EA 3.0 software |
| Profitability (Effective Discount %) | `((ΣLIST − ΣNET) + ΣEA_RESIDUAL_CREDIT) / ΣLIST` from `MV_ALC_EA3_CREDIT_CATEGORIZATION_DASHBOARD`, aggregated before dividing |
| Customer Value | TCV ÷ distinct `CAV_END_CUSTOMER_BU_ID` |

Validated against the business-supplied figures:

| Quarter | EA3 software TCV |
| --- | --- |
| FY26-Q1 | 588,542,080.35 |
| FY26-Q2 | 1,198,307,503.82 |
| FY26-Q3 | 1,041,881,669.61 |

`01_extract_data.py` re-checks these on every run and reports a mismatch.

---

## Install

```powershell
cd "C:\Clienet\Scope\EA Modeling\Local_ML"
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## Configure the connection

Nothing secret is stored in the repository. Set environment variables:

```powershell
$env:SNOWFLAKE_ACCOUNT   = "your_account"
$env:SNOWFLAKE_USER      = "your_user"
$env:SNOWFLAKE_PASSWORD  = "..."                    # omit to use browser SSO
$env:SNOWFLAKE_ROLE      = "YOUR_ROLE"
$env:SNOWFLAKE_WAREHOUSE = "CPS_CPSBIAPOC_ETL_WH"
```

With `SNOWFLAKE_PASSWORD` unset, the connector falls back to
`externalbrowser` (SSO).

## Run the pipeline

```powershell
python 01_extract_data.py          # Snowflake -> data\*.parquet
python 02_feature_engineering.py   # -> features + baseline_cache.json
python 03_train_models.py          # -> models\*.pkl
streamlit run app.py
```

Useful flags:

```powershell
python 01_extract_data.py --dry-run             # print SQL, do not connect
python 03_train_models.py --only tcv discount   # retrain a subset
python 03_train_models.py --incremental         # refit on refreshed data, bump version
python scenario_engine.py "reduce discount by 2% and lift renewal 3 points"
```

### Smoke-test without Snowflake

```powershell
python tools_make_synthetic_extracts.py
python 02_feature_engineering.py
python 03_train_models.py
streamlit run app.py
```

The synthetic numbers are random. Never read them as business figures.

---

## Architecture

| Layer | File |
| --- | --- |
| 1. Snowflake extraction | `01_extract_data.py` |
| 2. Feature engineering & preparation | `02_feature_engineering.py` |
| 3. Training & incremental retraining | `03_train_models.py` |
| 4. Pickle model repository | `models\model_*.pkl` |
| 5. Scenario processing engine | `scenario_engine.py` |
| 6. Streamlit UI | `app.py` |
| 7. Dynamic lever generation | `scenario_engine.py` + `app.py` |
| 8. Baseline vs scenario dashboard | `app.py` |
| 9. CIRCUIT grounded explanation | `circuit_client.py` + `app.py` |

Aggregation is pushed into Snowflake, so the four extracts are roughly
530k / 16k / 53k / 54k rows rather than millions of line-level rows. The whole
pipeline runs on a laptop.

### Optional CIRCUIT explanation

After scenario calculation, the dashboard can send aggregate metrics and
attribution to a configured CIRCUIT endpoint and display its grounded response
under the four business lenses. CIRCUIT failure never changes or hides the
local numerical result. See `docs/09_CIRCUIT_API_INTEGRATION.md`. A standalone
connection probe is available after its endpoint and token constants are set:

```powershell
python scripts/test_circuit_connection.py
```

## Models — one `.pkl` each

| File | Target | Algorithm |
| --- | --- | --- |
| `model_tcv.pkl` | `log1p(net TCV)` at customer × quarter × product hierarchy | HistGradientBoostingRegressor |
| `model_discount.pkl` | Effective discount ratio at the agreed MV grain | HistGradientBoostingRegressor |
| `model_renewal.pkl` | P(subscription books again within 4 quarters) | HistGradientBoostingClassifier |
| `model_expansion.pkl` | Forward 4-quarter TCV growth ratio (+ breadth-delta head) | HistGradientBoostingRegressor |

Each pickle is self-contained: the fitted `Pipeline` including encoders, the
feature lists, the metrics, the hyperparameters, a version number and a
timestamp.

**Validation is time-based**: train ≤ FY25-Q3, validate FY25-Q4/FY26-Q1, test
FY26-Q2/FY26-Q3. Random K-fold is not used; it would leak future quarters into
the training window and overstate performance.

The renewal and expansion targets are right-censored — the last four quarters
have no observed outcome and are dropped. If that empties the configured test
window, the split slides back to the last quarters the dataset actually
contains and prints a note, rather than silently reporting train-only metrics.

### Incremental retraining

`--incremental` refits on the refreshed feature tables, reuses the stored
hyperparameters, and bumps the pickle version. HistGradientBoosting has no
`partial_fit`, so this is a **full refit on the expanded history, not a warm
start**. The naming reflects the operational workflow, not an online-learning
algorithm.

---

## How each lever is resolved

| Lever | Resolution |
| --- | --- |
| Discount % | **Model-driven.** `DISCOUNT_RATE` is a trained feature of `model_tcv`, so shifting it produces a learned price–volume response. `model_discount` supplies the effective-discount mix drift. |
| Renewal Rate | Scales the measured renewed-TCV component of the baseline quarter. |
| Cross-Sell Rate | Measured slope of customer TCV against distinct business entities. |
| Attach Rate | Measured slope of customer TCV against distinct portfolios. |
| Product Adoption | Same slope applied to depth (portfolios per customer) rather than incidence. |
| Customer Expansion | Adds customers at the measured average new-customer TCV; also moves the Customer Value denominator. |
| Growth Rate | Direct multiplier applied after the other levers compose. |

Composition:

```
TCV_scenario = ( TCV_base × discount_volume_multiplier
                 + Δrenewal + Δcross_sell + Δattach
                 + Δadoption + Δexpansion ) × (1 + growth)
```

Every lever's contribution is itemised in the dashboard's attribution table and
waterfall, with the calculation shown.

### The limitation, stated plainly

The EA 3.0 bookings history contains **no price experiment and no
counterfactual**. Only the discount lever can carry a learned elasticity. The
other six are auditable arithmetic on measured, model-informed baselines.
Fitting elasticities for them from this data would produce confident numbers
with no evidence behind them, so the engine does not pretend to. Each lever is
labelled in the UI with how it was resolved — `model-driven`, `measured-base`
or `direct`.

### Other behaviours worth knowing

* **Effective discount headline = baseline + the lever you set.** The model's
  mix/scale drift is reported separately, so the headline never disagrees with
  the control you just moved.
* **Attach Rate and Product Adoption Rate overlap** — both move portfolio
  breadth. Set both and the app warns that part of the uplift is double-counted.
* **Forward quarters.** FY26-Q4 onward hold forward/partial bookings and are
  excluded from the baseline picker by default; a sidebar checkbox exposes them
  with a warning.
* **Negative bookings** (credits, cancellations) cannot go through `log1p`, so
  the TCV model trains on positive-booking rows. The negative tail is still
  carried in the baseline as an actual.

---

## Files

```
Local_ML/
  requirements.txt
  config.py                         scope, paths, split, connection
  01_extract_data.py                Snowflake -> parquet
  02_feature_engineering.py         features + baseline cache
  03_train_models.py                training + incremental retrain
  scenario_engine.py                prompt parser + lever maths (CLI testable)
  app.py                            Streamlit dashboard
  tools_make_synthetic_extracts.py  optional offline smoke test
  data/                             parquet + baseline_cache.json
  models/                           model_*.pkl + training_metrics.json
```
