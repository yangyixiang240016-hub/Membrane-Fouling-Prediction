from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

import numpy as np
import pandas as pd
from scipy.optimize import lsq_linear
from sklearn.metrics import mean_squared_error, r2_score

from .ro_mechanistic import normalize01


SCHEME_A_FEATURES = [
    "TOC_load_norm",
    "EC_norm",
    "turbidity_norm",
    "pH_deviation_norm",
    "dss_norm",
    "membrane_age_norm",
    "deltaSF_7d_norm",
]


@dataclass
class ResidualModel:
    feature_names: list[str]
    intercept: float
    coefficients: dict[str, float]
    enabled: bool = True
    reason: str = ""

    def predict(self, features: pd.DataFrame) -> pd.Series:
        if not self.enabled:
            return pd.Series(np.zeros(len(features)), index=features.index, name="ml_correction")
        x = features.reindex(columns=self.feature_names).fillna(0.0).to_numpy(dtype=float)
        coef = np.array([self.coefficients[name] for name in self.feature_names], dtype=float)
        penalty = self.intercept + x @ coef
        return pd.Series(-penalty, index=features.index, name="ml_correction")


@dataclass
class MLAssessment:
    model: ResidualModel
    residual_r2: float
    ekf_rmse: float
    hybrid_rmse: float
    improvement: float
    passed_gate: bool
    reason: str
    feature_importance: pd.DataFrame = field(default_factory=pd.DataFrame)


def build_residual_features(df: pd.DataFrame) -> pd.DataFrame:
    features = pd.DataFrame(index=df.index)
    toc_load = pd.to_numeric(df["rof_toc_avg"], errors="coerce") * pd.to_numeric(df["ff"], errors="coerce")
    features["TOC_load"] = toc_load
    features["EC"] = pd.to_numeric(df["ec"], errors="coerce")
    features["turbidity"] = pd.to_numeric(df["turb"], errors="coerce")
    features["pH_deviation"] = (pd.to_numeric(df["ph"], errors="coerce") - 7.0).abs()
    features["temp"] = pd.to_numeric(df["temp_c"], errors="coerce")
    features["dss"] = pd.to_numeric(df["dss"], errors="coerce")
    features["membrane_age"] = pd.to_numeric(df["days_since_replacement"], errors="coerce")
    features["deltaNDP_7d"] = pd.to_numeric(df["stage_3_net_driving_press"], errors="coerce").diff(7)
    features["deltaSF_7d"] = pd.to_numeric(df["s3sf"], errors="coerce").pct_change(7)
    features["TMP_ratio"] = pd.to_numeric(df["stage_3_ndelta_p"], errors="coerce")

    normalized = pd.DataFrame(index=df.index)
    normalized["TOC_load_norm"] = normalize01(features["TOC_load"]).to_numpy()
    normalized["EC_norm"] = normalize01(features["EC"]).to_numpy()
    normalized["turbidity_norm"] = normalize01(features["turbidity"]).to_numpy()
    normalized["pH_deviation_norm"] = normalize01(features["pH_deviation"]).to_numpy()
    normalized["temp_norm"] = normalize01(features["temp"]).to_numpy()
    normalized["dss_norm"] = normalize01(features["dss"]).to_numpy()
    normalized["membrane_age_norm"] = normalize01(features["membrane_age"]).to_numpy()
    normalized["deltaNDP_7d_norm"] = normalize01(features["deltaNDP_7d"].fillna(0.0)).to_numpy()
    normalized["deltaSF_7d_norm"] = normalize01(features["deltaSF_7d"].replace([np.inf, -np.inf], np.nan).fillna(0.0)).to_numpy()
    normalized["TMP_ratio_norm"] = normalize01(features["TMP_ratio"]).to_numpy()
    return pd.concat([features, normalized], axis=1).fillna(0.0)


def fit_constrained_residual_model(
    features: pd.DataFrame, residual: pd.Series, feature_names: Sequence[str] = SCHEME_A_FEATURES
) -> ResidualModel:
    names = list(feature_names)
    x = features.reindex(columns=names).fillna(0.0).to_numpy(dtype=float)
    target_penalty = -pd.to_numeric(residual, errors="coerce").fillna(0.0).to_numpy(dtype=float)
    design = np.column_stack([np.ones(len(x)), x])
    lower = np.array([-np.inf] + [0.0] * len(names), dtype=float)
    upper = np.array([np.inf] * (len(names) + 1), dtype=float)
    result = lsq_linear(design, target_penalty, bounds=(lower, upper), method="trf")
    values = result.x
    coefficients = {name: float(max(values[i + 1], 0.0)) for i, name in enumerate(names)}
    return ResidualModel(
        feature_names=names,
        intercept=float(values[0]),
        coefficients=coefficients,
        enabled=bool(result.success),
        reason="linear_nnls_success" if result.success else str(result.message),
    )


def evaluate_ml_gate(
    df: pd.DataFrame,
    ekf_pred: pd.Series,
    observed: pd.Series,
    train_fraction: float = 0.7,
    residual_r2_threshold: float = 0.2,
    rmse_improvement_threshold: float = 0.05,
) -> MLAssessment:
    features = build_residual_features(df)
    residual = pd.to_numeric(observed, errors="coerce") - pd.to_numeric(ekf_pred, errors="coerce")
    split = max(1, min(len(df) - 1, int(len(df) * train_fraction)))
    model = fit_constrained_residual_model(features.iloc[:split], residual.iloc[:split])
    correction = model.predict(features)

    valid_slice = slice(split, None)
    residual_valid = residual.iloc[valid_slice]
    correction_valid = correction.iloc[valid_slice]
    observed_valid = pd.to_numeric(observed, errors="coerce").iloc[valid_slice]
    ekf_valid = pd.to_numeric(ekf_pred, errors="coerce").iloc[valid_slice]
    hybrid_valid = ekf_valid + correction_valid

    valid_mask = observed_valid.notna() & ekf_valid.notna() & hybrid_valid.notna()
    if valid_mask.sum() < 2:
        return MLAssessment(
            model=_disabled_model(model, "验证集有效样本不足"),
            residual_r2=np.nan,
            ekf_rmse=np.nan,
            hybrid_rmse=np.nan,
            improvement=np.nan,
            passed_gate=False,
            reason="验证集有效样本不足",
            feature_importance=_importance(model),
        )

    residual_r2 = float(r2_score(residual_valid[valid_mask], correction_valid[valid_mask]))
    ekf_rmse = float(np.sqrt(mean_squared_error(observed_valid[valid_mask], ekf_valid[valid_mask])))
    hybrid_rmse = float(np.sqrt(mean_squared_error(observed_valid[valid_mask], hybrid_valid[valid_mask])))
    improvement = (ekf_rmse - hybrid_rmse) / ekf_rmse if ekf_rmse > 0 else 0.0

    reasons: list[str] = []
    if residual_r2 < residual_r2_threshold:
        reasons.append(f"残差解释力 {residual_r2:.3f} < {residual_r2_threshold:.2f}")
    if improvement < rmse_improvement_threshold:
        reasons.append(f"RMSE 改善 {improvement:.1%} < {rmse_improvement_threshold:.0%}")

    passed = len(reasons) == 0 and model.enabled
    if not passed:
        model = _disabled_model(model, "；".join(reasons) if reasons else model.reason)

    return MLAssessment(
        model=model,
        residual_r2=residual_r2,
        ekf_rmse=ekf_rmse,
        hybrid_rmse=hybrid_rmse if passed else ekf_rmse,
        improvement=improvement if passed else 0.0,
        passed_gate=passed,
        reason="通过两级门控" if passed else model.reason,
        feature_importance=_importance(model),
    )


def _disabled_model(model: ResidualModel, reason: str) -> ResidualModel:
    return ResidualModel(
        feature_names=model.feature_names,
        intercept=model.intercept,
        coefficients=model.coefficients,
        enabled=False,
        reason=reason,
    )


def _importance(model: ResidualModel) -> pd.DataFrame:
    data = [{"feature": name, "coefficient": model.coefficients.get(name, 0.0)} for name in model.feature_names]
    return pd.DataFrame(data).sort_values("coefficient", ascending=False).reset_index(drop=True)
