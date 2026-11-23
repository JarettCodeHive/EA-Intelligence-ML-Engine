"""
03_train_models.py
==================
Layer 3 - Machine Learning Training & Incremental Retraining.
Layer 4 - Pickle Model Repository (one .pkl per model).

Trains four models, each saved to its own .pkl:

  model_tcv.pkl        Bookings TCV            HistGradientBoostingRegressor
  model_discount.pkl   Effective Discount %    HistGradientBoostingRegressor
  model_renewal.pkl    Renewal / retention     HistGradientBoostingClassifier
  model_expansion.pkl  Customer expansion      HistGradientBoostingRegressor

Validation is strictly time-based:
    train  <= FY25-Q3 (20253)
    valid  FY25-Q4, FY26-Q1
    test   FY26-Q2, FY26-Q3
Random K-fold is deliberately not used; it would leak future quarters into the
training window and overstate performance.

Each pickle is a self-contained dict:
    {
      "pipeline":        fitted sklearn Pipeline (encoders included),
      "model_name":      str,
      "target":          str,
      "numeric_features": [...],
      "categorical_features": [...],
      "metrics":         {...},
      "trained_at_utc":  iso string,
      "version":         int,
      "sklearn_version": str,
      "config":          {hyperparameters},
      "notes":           str,
    }

Run:
    python 03_train_models.py
    python 03_train_models.py --incremental     # refit on refreshed data,
                                                # reuse settings, bump version
    python 03_train_models.py --only tcv discount
"""

from __future__ import annotations

import argparse
import json
import pickle
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import (
    HistGradientBoostingClassifier,
    HistGradientBoostingRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    mean_absolute_error,
    mean_squared_error,
    r2_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder

import config as C

# Feature definitions live in the feature-engineering module so the two
# layers cannot drift apart.
fe = __import__("02_feature_engineering")


# --------------------------------------------------------------------------
# HistGradientBoosting refuses a categorical feature with cardinality > 255.
# Real EA 3.0 data breaks that ceiling: SALES_ACCOUNT_GROUP_NAME carries
# ~8,100 distinct values. Rather than drop the column (it is predictive) or
# hand-roll a grouping transformer (which would not survive pickling cleanly),
# OrdinalEncoder's own infrequent-category grouping is used: the 254 most
# frequent levels keep their own code and the long tail collapses into a single
# "infrequent" code. Unseen levels at predict time map to -1, which
# HistGradientBoosting treats as missing.
#
# 254 + 1 infrequent bucket = 255 codes, exactly at the ceiling.
# --------------------------------------------------------------------------
MAX_CATEGORIES = 254


# --------------------------------------------------------------------------
# Shared plumbing
# --------------------------------------------------------------------------
def report_cardinality(df: pd.DataFrame, categorical, label: str) -> dict:
    """
    Print which categorical columns exceed the cardinality ceiling and are
    therefore being tail-grouped. Silence here would hide the fact that a
    column's long tail is no longer individually represented.
    """
    card = {c: int(df[c].nunique()) for c in categorical}
    over = {c: n for c, n in card.items() if n > MAX_CATEGORIES}
    if over:
        print("  high-cardinality categoricals (tail grouped into one code):")
        for c, n in sorted(over.items(), key=lambda kv: -kv[1]):
            print("    {:<32} {:>7,} levels -> top {} + 1 infrequent".format(
                c, n, MAX_CATEGORIES))
    return {"cardinality": card, "tail_grouped": sorted(over)}


def make_pipeline(numeric, categorical, estimator):
    """
    Ordinal-encode categoricals and hand them to HistGradientBoosting as
    declared categorical features. Ordinal + tree is correct here (no implied
    ordering is exploited) and avoids the dimensionality blow-up that one-hot
    would cause on high-cardinality fields such as SUITE_NAME.
    """
    pre = ColumnTransformer(
        transformers=[
            ("num", "passthrough", numeric),
            (
                "cat",
                OrdinalEncoder(
                    handle_unknown="use_encoded_value",
                    unknown_value=-1,
                    encoded_missing_value=-1,
                    max_categories=MAX_CATEGORIES,
                ),
                categorical,
            ),
        ],
        remainder="drop",
        verbose_feature_names_out=False,
    )
    # Column order out of the ColumnTransformer is numeric then categorical.
    cat_mask = [False] * len(numeric) + [True] * len(categorical)
    estimator.set_params(categorical_features=cat_mask)
    return Pipeline([("pre", pre), ("model", estimator)])


def time_split(df: pd.DataFrame, label: str = ""):
    """
    Split by FISCAL_QUARTER_ID into train / valid / test.

    The renewal and expansion targets are right-censored: the last
    RENEWAL_HORIZON_QUARTERS quarters are removed during feature engineering
    because their outcome has not been observed yet. On those datasets the
    configured test window can therefore be empty, which would leave the model
    unvalidated. When that happens the split slides back to the last quarters
    the dataset actually contains, and says so, rather than silently reporting
    train-only metrics.
    """
    q = df["FISCAL_QUARTER_ID"]
    train = df[q <= C.TRAIN_MAX_QUARTER_ID]
    valid = df[q.isin(C.VALID_QUARTER_IDS)]
    test = df[q.isin(C.TEST_QUARTER_IDS)]

    if len(test) and len(valid):
        return train, valid, test

    quarters = sorted(df["FISCAL_QUARTER_ID"].unique().tolist())
    if len(quarters) < 5:
        print("  WARNING: only {} quarters available; cannot build a held-out "
              "split for {}. Metrics will be train-only.".format(len(quarters), label))
        return train, valid, test

    test_q = quarters[-2:]
    valid_q = quarters[-4:-2]
    train_q = quarters[:-4]
    print(
        "  NOTE: configured split is empty for {} (right-censored target). "
        "Sliding back to train<= {} | valid {} | test {}.".format(
            label or "this dataset",
            C.quarter_label(train_q[-1]),
            " / ".join(C.quarter_label(x) for x in valid_q),
            " / ".join(C.quarter_label(x) for x in test_q),
        )
    )
    return (
        df[q.isin(train_q)],
        df[q.isin(valid_q)],
        df[q.isin(test_q)],
    )


def regression_metrics(y_true, y_pred, with_mape: bool = True) -> dict:
    """
    MAE / RMSE / R2, and MAPE only where MAPE means something.

    MAPE divides by the actual, so a target that legitimately sits near zero
    sends it to millions of percent and the figure stops carrying information.
    Two guards:

      * with_mape=False for log-space targets. log1p(small booking) is near
        zero by construction, so a percentage error against it is noise.
      * Where MAPE is reported, rows whose actual is below 1% of the median
        absolute actual are excluded, and the excluded count is reported so
        the omission is visible rather than silent.
    """
    y_true = np.asarray(y_true, dtype="float64")
    y_pred = np.asarray(y_pred, dtype="float64")

    out = {
        "n": int(len(y_true)),
        "mae": float(mean_absolute_error(y_true, y_pred)),
        "rmse": float(np.sqrt(mean_squared_error(y_true, y_pred))),
        "r2": float(r2_score(y_true, y_pred)) if len(y_true) > 1 else None,
    }

    if not with_mape:
        out["mape_pct"] = None
        out["mape_note"] = "not reported: log-space target"
        return out

    nonzero = np.abs(y_true[y_true != 0])
    floor = max(1e-9, 0.01 * float(np.median(nonzero))) if nonzero.size else 1e-9
    mask = np.abs(y_true) >= floor
    if mask.sum():
        out["mape_pct"] = float(
            np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0
        )
        out["mape_excluded_rows"] = int((~mask).sum())
    else:
        out["mape_pct"] = None
        out["mape_note"] = "not reported: every actual below the floor"
    return out


def classification_metrics(y_true, y_prob) -> dict:
    y_true = np.asarray(y_true, dtype="int8")
    y_prob = np.asarray(y_prob, dtype="float64")
    out = {
        "n": int(len(y_true)),
        "positive_rate": float(y_true.mean()) if len(y_true) else None,
        "brier": float(brier_score_loss(y_true, y_prob)) if len(y_true) else None,
    }
    # AUC is undefined when only one class is present in the window.
    if len(np.unique(y_true)) > 1:
        out["roc_auc"] = float(roc_auc_score(y_true, y_prob))
        out["average_precision"] = float(average_precision_score(y_true, y_prob))
        pred = (y_prob >= 0.5).astype("int8")
        tp = int(((pred == 1) & (y_true == 1)).sum())
        fp = int(((pred == 1) & (y_true == 0)).sum())
        fn = int(((pred == 0) & (y_true == 1)).sum())
        out["precision"] = tp / (tp + fp) if (tp + fp) else None
        out["recall"] = tp / (tp + fn) if (tp + fn) else None
        out["accuracy"] = float((pred == y_true).mean())
    else:
        out["roc_auc"] = None
        out["note"] = "single class in this window; AUC undefined"
    return out


def check_label_drift(split_metrics: dict, tolerance: float = 0.10) -> list:
    """
    Compare the positive rate across splits for a classifier.

    A renewal base rate that moves from 72% in train to 89% in validation to
    56% in test is a real change in the business, not a modelling error, but it
    caps achievable test AUC and must be stated rather than left for the reader
    to infer from a disappointing number.
    """
    rates = {
        k: m.get("positive_rate")
        for k, m in split_metrics.items()
        if m and m.get("positive_rate") is not None
    }
    if len(rates) < 2:
        return []
    spread = max(rates.values()) - min(rates.values())
    if spread < tolerance:
        return []
    return [
        "Positive-rate drift across splits: {}. Spread of {:.1f} pp means the "
        "renewal base rate itself shifts between periods, which limits how high "
        "test AUC can go regardless of model quality.".format(
            ", ".join("{} {:.1%}".format(k, v) for k, v in rates.items()),
            spread * 100,
        )
    ]


def top_importances(pipeline, X, y, numeric, categorical, n_repeats=3, sample=20000):
    """Permutation importance on a capped sample, so this stays laptop-friendly."""
    if len(X) == 0:
        return []
    if len(X) > sample:
        idx = np.random.RandomState(C.RANDOM_STATE).choice(len(X), sample, replace=False)
        X = X.iloc[idx]
        y = np.asarray(y)[idx]
    try:
        res = permutation_importance(
            pipeline, X, y, n_repeats=n_repeats,
            random_state=C.RANDOM_STATE, n_jobs=1,
        )
    except Exception as exc:  # pragma: no cover - diagnostics only
        return [{"error": "permutation importance failed: {}".format(exc)}]
    names = list(numeric) + list(categorical)
    order = np.argsort(res.importances_mean)[::-1][:15]
    return [
        {"feature": names[i], "importance_mean": float(res.importances_mean[i])}
        for i in order
    ]


def save_model(path, payload: dict, incremental: bool):
    """Write the pickle, carrying the version forward on an incremental run."""
    version = 1
    if incremental and path.exists():
        try:
            with open(path, "rb") as fh:
                version = int(pickle.load(fh).get("version", 1)) + 1
        except Exception:
            version = 1
    payload["version"] = version
    payload["sklearn_version"] = sklearn.__version__
    payload["trained_at_utc"] = datetime.now(timezone.utc).isoformat()
    payload["max_categories"] = MAX_CATEGORIES
    with open(path, "wb") as fh:
        pickle.dump(payload, fh, protocol=pickle.HIGHEST_PROTOCOL)
    print("  saved {}  (version {})".format(path, version))


def report(name, split_metrics):
    print("  {}".format(name))
    for split, m in split_metrics.items():
        if m is None:
            continue
        bits = ", ".join(
            "{}={:.4f}".format(k, v)
            for k, v in m.items()
            if isinstance(v, float) and k != "n"
        )
        print("    {:<6} n={:<8,} {}".format(split, m.get("n", 0), bits))
        if m.get("mape_excluded_rows"):
            print("           ({:,} rows excluded from MAPE: actual below "
                  "the near-zero floor)".format(m["mape_excluded_rows"]))
        if m.get("mape_note"):
            print("           (MAPE {})".format(m["mape_note"]))


# ==========================================================================
# Model 1 - Bookings TCV
# ==========================================================================
def train_tcv(incremental: bool) -> dict:
    print("\n=== Model 1/4: Bookings TCV ===")
    df = pd.read_parquet(C.F_FEAT_TCV)
    df = df[df["IS_MODEL_ROW"] == 1]
    print("  {:,} trainable rows".format(len(df)))

    num, cat, target = fe.TCV_NUMERICS, fe.TCV_CATEGORICALS, fe.TCV_TARGET
    train, valid, test = time_split(df, "bookings_tcv")
    print("  train {:,} | valid {:,} | test {:,}".format(len(train), len(valid), len(test)))
    card = report_cardinality(train, cat, "bookings_tcv")

    est = HistGradientBoostingRegressor(
        loss="squared_error",
        max_iter=400,
        learning_rate=0.06,
        max_depth=None,
        max_leaf_nodes=63,
        min_samples_leaf=40,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.12,
        n_iter_no_change=30,
        random_state=C.RANDOM_STATE,
    )
    pipe = make_pipeline(num, cat, est)
    pipe.fit(train[num + cat], train[target])

    metrics = {
        "target_space": "log1p(tcv)",
        "splits": {},
        "splits_usd": {},
        "categorical_cardinality": card,
    }
    for label, part in (("train", train), ("valid", valid), ("test", test)):
        if not len(part):
            continue
        pred = pipe.predict(part[num + cat])
        # Log space: MAPE suppressed, see regression_metrics docstring.
        metrics["splits"][label] = regression_metrics(
            part[target], pred, with_mape=False
        )
        # USD space is what the business reads.
        metrics["splits_usd"][label] = regression_metrics(
            part["TARGET_TCV"], np.expm1(pred), with_mape=True
        )

    # Aggregate accuracy matters more than row accuracy for a TCV baseline:
    # the dashboard reports a quarter total, not a per-row prediction.
    if len(test):
        pred_usd = np.expm1(pipe.predict(test[num + cat]))
        actual = float(test["TARGET_TCV"].sum())
        predicted = float(pred_usd.sum())
        metrics["test_aggregate"] = {
            "actual_tcv": actual,
            "predicted_tcv": predicted,
            "error_pct": (predicted - actual) / actual * 100.0 if actual else None,
        }

    metrics["top_features"] = top_importances(pipe, test[num + cat], test[target], num, cat)
    report("TCV (log space)", metrics["splits"])
    report("TCV (USD space)", metrics["splits_usd"])
    if "test_aggregate" in metrics:
        ta = metrics["test_aggregate"]
        print("    test aggregate TCV error: {:.2f}%  <- the figure that matters "
              "for the baseline".format(ta["error_pct"]))

    save_model(
        C.M_TCV,
        {
            "pipeline": pipe,
            "model_name": "bookings_tcv",
            "target": target,
            "target_transform": "log1p",
            "numeric_features": num,
            "categorical_features": cat,
            "metrics": metrics,
            "config": est.get_params(),
            "notes": (
                "Predicts log1p(BOOKINGS_NET_PRICE_USD_AMT) at customer x quarter x "
                "product-hierarchy grain for EA 3.0 software. DISCOUNT_RATE is a model "
                "feature, so the Discount % lever produces a learned volume response."
            ),
        },
        incremental,
    )
    return metrics


# ==========================================================================
# Model 2 - Effective Discount %
# ==========================================================================
def train_discount(incremental: bool) -> dict:
    print("\n=== Model 2/4: Effective Discount % ===")
    df = pd.read_parquet(C.F_FEAT_DISCOUNT)
    print("  {:,} rows".format(len(df)))

    num, cat, target = fe.DISCOUNT_NUMERICS, fe.DISCOUNT_CATEGORICALS, fe.DISCOUNT_TARGET
    train, valid, test = time_split(df, "effective_discount")
    print("  train {:,} | valid {:,} | test {:,}".format(len(train), len(valid), len(test)))
    card = report_cardinality(train, cat, "effective_discount")

    est = HistGradientBoostingRegressor(
        loss="squared_error",
        max_iter=350,
        learning_rate=0.05,
        max_leaf_nodes=31,
        min_samples_leaf=20,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=30,
        random_state=C.RANDOM_STATE,
    )
    pipe = make_pipeline(num, cat, est)
    pipe.fit(train[num + cat], train[target])

    metrics = {
        "target_space": "effective_discount_ratio",
        "splits": {},
        "categorical_cardinality": card,
    }
    for label, part in (("train", train), ("valid", valid), ("test", test)):
        if not len(part):
            continue
        metrics["splits"][label] = regression_metrics(
            part[target], pipe.predict(part[num + cat]), with_mape=True
        )

    # Value-weighted discount is the figure the dashboard reports, so check it.
    if len(test):
        w = test["ORIGINAL_EXTENDED_LIST_PRICE_USD_AMT"].to_numpy(dtype="float64")
        pred = pipe.predict(test[num + cat])
        act_w = float(np.average(test[target], weights=w)) if w.sum() else None
        pred_w = float(np.average(pred, weights=w)) if w.sum() else None
        metrics["test_weighted"] = {
            "actual_weighted_discount": act_w,
            "predicted_weighted_discount": pred_w,
            "error_pp": (pred_w - act_w) * 100.0 if act_w is not None else None,
        }

    metrics["top_features"] = top_importances(pipe, test[num + cat], test[target], num, cat)
    report("Effective discount", metrics["splits"])
    if "test_weighted" in metrics:
        print("    test list-weighted discount error: {:.3f} pp  <- the figure "
              "that matters for the baseline".format(
                  metrics["test_weighted"]["error_pp"]))

    save_model(
        C.M_DISCOUNT,
        {
            "pipeline": pipe,
            "model_name": "effective_discount",
            "target": target,
            "target_transform": None,
            "numeric_features": num,
            "categorical_features": cat,
            "metrics": metrics,
            "config": est.get_params(),
            "notes": (
                "Predicts ((LIST-NET)+EA_RESIDUAL_CREDIT)/LIST on the grain of the "
                "client-supplied query over MV_ALC_EA3_CREDIT_CATEGORIZATION_DASHBOARD. "
                "Used to translate segment-mix shifts into an effective discount."
            ),
        },
        incremental,
    )
    return metrics


# ==========================================================================
# Model 3 - Renewal / retention
# ==========================================================================
def train_renewal(incremental: bool) -> dict:
    print("\n=== Model 3/4: Renewal / retention ===")
    df = pd.read_parquet(C.F_FEAT_RENEWAL)
    print("  {:,} observations, base renewal rate {:.2%}".format(
        len(df), float(df[fe.RENEWAL_TARGET].mean())))

    num, cat, target = fe.RENEWAL_NUMERICS, fe.RENEWAL_CATEGORICALS, fe.RENEWAL_TARGET
    train, valid, test = time_split(df, "renewal")
    print("  train {:,} | valid {:,} | test {:,}".format(len(train), len(valid), len(test)))
    card = report_cardinality(train, cat, "renewal")

    if train[target].nunique() < 2:
        print("  SKIPPED: training window contains a single class.")
        return {"skipped": "single class in training window"}

    est = HistGradientBoostingClassifier(
        max_iter=350,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=30,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=30,
        random_state=C.RANDOM_STATE,
    )
    pipe = make_pipeline(num, cat, est)
    pipe.fit(train[num + cat], train[target])

    metrics = {"splits": {}, "categorical_cardinality": card}
    for label, part in (("train", train), ("valid", valid), ("test", test)):
        if not len(part):
            continue
        prob = pipe.predict_proba(part[num + cat])[:, 1]
        metrics["splits"][label] = classification_metrics(part[target], prob)

    metrics["warnings"] = check_label_drift(metrics["splits"])
    metrics["top_features"] = top_importances(pipe, test[num + cat], test[target], num, cat)
    report("Renewal", metrics["splits"])
    for w in metrics["warnings"]:
        print("    NOTE: {}".format(w))

    save_model(
        C.M_RENEWAL,
        {
            "pipeline": pipe,
            "model_name": "renewal",
            "target": target,
            "target_transform": None,
            "numeric_features": num,
            "categorical_features": cat,
            "metrics": metrics,
            "config": est.get_params(),
            "notes": (
                "P(subscription books again within {} quarters). Right-censored "
                "observations are excluded from training. Supplies the baseline "
                "renewal propensity and its segment mix to the Renewal Rate lever."
            ).format(C.RENEWAL_HORIZON_QUARTERS),
        },
        incremental,
    )
    return metrics


# ==========================================================================
# Model 4 - Customer expansion
# ==========================================================================
def train_expansion(incremental: bool) -> dict:
    print("\n=== Model 4/4: Customer expansion ===")
    df = pd.read_parquet(C.F_FEAT_EXPANSION)
    print("  {:,} observations".format(len(df)))

    num, cat = fe.EXPANSION_NUMERICS, fe.EXPANSION_CATEGORICALS
    target, secondary = fe.EXPANSION_TARGET, fe.EXPANSION_SECONDARY
    train, valid, test = time_split(df, "customer_expansion")
    print("  train {:,} | valid {:,} | test {:,}".format(len(train), len(valid), len(test)))
    # SALES_ACCOUNT_GROUP_NAME lands here with ~8,100 levels on real data.
    card = report_cardinality(train, cat, "customer_expansion")

    est = HistGradientBoostingRegressor(
        loss="squared_error",
        max_iter=300,
        learning_rate=0.06,
        max_leaf_nodes=31,
        min_samples_leaf=25,
        l2_regularization=1.0,
        early_stopping=True,
        validation_fraction=0.15,
        n_iter_no_change=30,
        random_state=C.RANDOM_STATE,
    )
    pipe = make_pipeline(num, cat, est)
    pipe.fit(train[num + cat], train[target])

    # Secondary head: breadth delta, i.e. the product-adoption signal.
    est2 = HistGradientBoostingRegressor(
        max_iter=250, learning_rate=0.06, max_leaf_nodes=31,
        min_samples_leaf=25, l2_regularization=1.0,
        early_stopping=True, validation_fraction=0.15,
        n_iter_no_change=25, random_state=C.RANDOM_STATE,
    )
    pipe2 = make_pipeline(num, cat, est2)
    pipe2.fit(train[num + cat], train[secondary])

    metrics = {
        "target_space": "forward_growth_ratio",
        "splits": {},
        "breadth_splits": {},
        "categorical_cardinality": card,
    }
    for label, part in (("train", train), ("valid", valid), ("test", test)):
        if not len(part):
            continue
        metrics["splits"][label] = regression_metrics(
            part[target], pipe.predict(part[num + cat]), with_mape=True
        )
        metrics["breadth_splits"][label] = regression_metrics(
            part[secondary], pipe2.predict(part[num + cat]), with_mape=True
        )

    metrics["top_features"] = top_importances(pipe, test[num + cat], test[target], num, cat)
    report("Expansion growth ratio", metrics["splits"])
    report("Breadth delta", metrics["breadth_splits"])

    save_model(
        C.M_EXPANSION,
        {
            "pipeline": pipe,
            "pipeline_breadth": pipe2,
            "model_name": "customer_expansion",
            "target": target,
            "secondary_target": secondary,
            "target_transform": None,
            "numeric_features": num,
            "categorical_features": cat,
            "metrics": metrics,
            "config": est.get_params(),
            "notes": (
                "Primary head predicts forward {}-quarter TCV / current TCV per "
                "customer. Secondary head predicts the change in distinct portfolios, "
                "feeding the Product Adoption and Attach Rate levers."
            ).format(C.RENEWAL_HORIZON_QUARTERS),
        },
        incremental,
    )
    return metrics


# ==========================================================================
# Main
# ==========================================================================
TRAINERS = {
    "tcv": train_tcv,
    "discount": train_discount,
    "renewal": train_renewal,
    "expansion": train_expansion,
}


def main() -> int:
    ap = argparse.ArgumentParser(description="Train EA 3.0 what-if models.")
    ap.add_argument(
        "--incremental",
        action="store_true",
        help=(
            "Refit on the refreshed feature tables, reusing the stored "
            "hyperparameters and bumping the pickle version. HistGradientBoosting "
            "has no partial_fit, so this is a full refit on the expanded history, "
            "not a warm start."
        ),
    )
    ap.add_argument("--only", nargs="+", choices=sorted(TRAINERS), default=None)
    args = ap.parse_args()

    selected = args.only or list(TRAINERS)
    print("scikit-learn {} | pandas {} | numpy {}".format(
        sklearn.__version__, pd.__version__, np.__version__))
    print("Training: {}".format(", ".join(selected)))
    print("Split: train<= {} | valid {} | test {}".format(
        C.TRAIN_MAX_QUARTER_ID, C.VALID_QUARTER_IDS, C.TEST_QUARTER_IDS))
    print("Categorical ceiling: top {} levels + 1 infrequent bucket".format(
        MAX_CATEGORIES))

    all_metrics = {}
    if C.M_METRICS.exists():
        try:
            with open(C.M_METRICS, "r", encoding="utf-8") as fh:
                all_metrics = json.load(fh)
        except Exception:
            all_metrics = {}

    for key in selected:
        all_metrics[key] = TRAINERS[key](args.incremental)

    all_metrics["_meta"] = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "incremental": bool(args.incremental),
        "sklearn_version": sklearn.__version__,
        "max_categories": MAX_CATEGORIES,
        "split": {
            "train_max_quarter_id": C.TRAIN_MAX_QUARTER_ID,
            "valid_quarter_ids": list(C.VALID_QUARTER_IDS),
            "test_quarter_ids": list(C.TEST_QUARTER_IDS),
        },
    }
    with open(C.M_METRICS, "w", encoding="utf-8") as fh:
        json.dump(all_metrics, fh, indent=2, default=str)

    print("\nTraining complete. Metrics -> {}".format(C.M_METRICS))
    print("Next: streamlit run app.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
