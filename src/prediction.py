from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd

from .ekf import EKFResult
from .ml_constrained import ResidualModel, build_residual_features
from .ro_mechanistic import EPS, MechanisticParams, compute_c_foulant, flux_lmh_to_m_per_day


@dataclass
class ForecastResult:
    trajectories: np.ndarray
    days: np.ndarray
    median: pd.Series
    q10: pd.Series
    q90: pd.Series
    ttt_summary: dict[str, float]
    warning_level: str
    warning_threshold: float
    critical_threshold: float


def clean_membrane_s3sf(df: pd.DataFrame) -> float:
    s3sf = pd.to_numeric(df["s3sf"], errors="coerce")
    cip = pd.to_numeric(df.get("cip", 0), errors="coerce").fillna(0)
    values: list[pd.Series] = []
    for idx in np.flatnonzero(cip.to_numpy() > 0):
        window = s3sf.iloc[idx : idx + 7]
        if len(window):
            values.append(window)
    if values:
        value = pd.concat(values).median()
        if np.isfinite(value):
            return float(value)
    return float(s3sf.quantile(0.9))


def monte_carlo_forecast(
    df: pd.DataFrame,
    params: MechanisticParams,
    ekf_result: EKFResult,
    ml_model: ResidualModel | None = None,
    t_now: pd.Timestamp | None = None,
    horizon: int = 30,
    n_samples: int = 100,
    seed: int = 42,
) -> ForecastResult:
    rng = np.random.default_rng(seed)
    if t_now is None:
        now_pos = len(df) - 1
    else:
        now_pos = int(df.index.get_indexer([pd.Timestamp(t_now)], method="nearest")[0])
    history = df.iloc[max(0, now_pos - 30) : now_pos + 1]
    latest = df.iloc[[now_pos]].copy()

    R_m = max(params.R_m, EPS)
    start_mean = float(ekf_result.R_f.iloc[now_pos])
    start_sd = float(np.sqrt(max(ekf_result.P.iloc[now_pos], 1e-12)))
    j_history = flux_lmh_to_m_per_day(history["stage_3_flux"]).dropna().to_numpy(dtype=float)
    c_history = compute_c_foulant(history, params.weights).dropna().to_numpy(dtype=float)
    tcf_history = pd.to_numeric(history["tcf"], errors="coerce").dropna().to_numpy(dtype=float)

    if len(j_history) == 0:
        j_history = np.array([float(flux_lmh_to_m_per_day(df["stage_3_flux"]).mean())])
    if len(c_history) == 0:
        c_history = np.array([float(compute_c_foulant(df, params.weights).mean())])
    if len(tcf_history) == 0:
        tcf_history = np.array([float(pd.to_numeric(df["tcf"], errors="coerce").mean())])

    trajectories = np.zeros((n_samples, horizon), dtype=float)
    for sample in range(n_samples):
        R_f = max(rng.normal(start_mean, start_sd), 0.0)
        for day in range(horizon):
            j_future = float(rng.choice(j_history))
            c_future = float(rng.choice(c_history))
            tcf_future = max(float(rng.choice(tcf_history)), EPS)
            R_f = max(R_f + params.beta * j_future * c_future, 0.0)
            pred = 1.0 / (max(R_m + R_f, EPS) * tcf_future)
            if ml_model is not None and ml_model.enabled:
                future_row = _future_feature_row(latest, day + 1)
                pred += float(ml_model.predict(build_residual_features(future_row)).iloc[0])
            trajectories[sample, day] = max(pred, 0.0)

    days = np.arange(1, horizon + 1)
    median = pd.Series(np.median(trajectories, axis=0), index=days, name="median")
    q10 = pd.Series(np.quantile(trajectories, 0.1, axis=0), index=days, name="q10")
    q90 = pd.Series(np.quantile(trajectories, 0.9, axis=0), index=days, name="q90")
    initial = clean_membrane_s3sf(df)
    warning_threshold = initial * 0.70
    critical_threshold = initial * 0.60
    ttt = compute_ttt_summary(trajectories, warning_threshold, critical_threshold)
    level = classify_warning_level(ttt)
    return ForecastResult(
        trajectories=trajectories,
        days=days,
        median=median,
        q10=q10,
        q90=q90,
        ttt_summary=ttt,
        warning_level=level,
        warning_threshold=warning_threshold,
        critical_threshold=critical_threshold,
    )


def compute_ttt_summary(
    trajectories: np.ndarray, warning_threshold: float, critical_threshold: float
) -> dict[str, float]:
    warning_days = _first_crossing_days(trajectories, warning_threshold)
    critical_days = _first_crossing_days(trajectories, critical_threshold)
    return {
        "warning_median_days": _finite_quantile(warning_days, 0.5),
        "warning_p10_days": _finite_quantile(warning_days, 0.1),
        "critical_median_days": _finite_quantile(critical_days, 0.5),
        "critical_p10_days": _finite_quantile(critical_days, 0.1),
    }


def classify_warning_level(summary: dict[str, float]) -> str:
    critical_median = summary.get("critical_median_days", float("inf"))
    warning_median = summary.get("warning_median_days", float("inf"))
    warning_p10 = summary.get("warning_p10_days", float("inf"))
    if critical_median < 7 or warning_p10 < 3:
        return "red"
    if warning_median < 14:
        return "yellow"
    return "normal"


def retrospective_cip_validation(
    df: pd.DataFrame,
    params: MechanisticParams,
    ekf_result: EKFResult,
    ml_model: ResidualModel | None = None,
    lead_days: int = 30,
    horizon: int = 30,
    seed: int = 42,
) -> dict[str, object]:
    cip = pd.to_numeric(df.get("cip", 0), errors="coerce").fillna(0)
    cip_positions = [idx for idx in np.flatnonzero(cip.to_numpy() > 0) if idx >= lead_days]
    events: list[dict[str, object]] = []
    for event_no, cip_pos in enumerate(cip_positions):
        start_pos = cip_pos - lead_days
        forecast = monte_carlo_forecast(
            df,
            params,
            ekf_result,
            ml_model=ml_model,
            t_now=df.index[start_pos],
            horizon=horizon,
            n_samples=100,
            seed=seed + event_no,
        )
        first_warning = forecast.ttt_summary["warning_median_days"]
        hit = np.isfinite(first_warning) and first_warning <= lead_days - 3
        events.append(
            {
                "cip_date": df.index[cip_pos].strftime("%Y-%m-%d"),
                "forecast_start": df.index[start_pos].strftime("%Y-%m-%d"),
                "warning_level": forecast.warning_level,
                "warning_median_days": first_warning,
                "lead_time_days": lead_days - first_warning if np.isfinite(first_warning) else np.nan,
                "hit": bool(hit),
            }
        )

    hits = sum(1 for event in events if event["hit"])
    hit_rate = hits / len(events) if events else np.nan
    false_alarm_rate = _false_alarm_rate(df, params, ekf_result, ml_model, cip_positions, horizon=horizon, seed=seed)
    lead_times = [float(event["lead_time_days"]) for event in events if np.isfinite(event["lead_time_days"])]
    return {
        "events": events,
        "hit_rate": float(hit_rate) if np.isfinite(hit_rate) else np.nan,
        "false_alarm_rate": false_alarm_rate,
        "median_lead_time_days": float(np.median(lead_times)) if lead_times else np.nan,
    }


def _first_crossing_days(trajectories: np.ndarray, threshold: float) -> np.ndarray:
    days = np.full(trajectories.shape[0], np.inf, dtype=float)
    below = trajectories < threshold
    for row in range(trajectories.shape[0]):
        indices = np.flatnonzero(below[row])
        if len(indices):
            days[row] = float(indices[0] + 1)
    return days


def _finite_quantile(values: np.ndarray, q: float) -> float:
    finite = values[np.isfinite(values)]
    if len(finite) == 0:
        return float("inf")
    return float(np.quantile(finite, q))


def _future_feature_row(latest: pd.DataFrame, day: int) -> pd.DataFrame:
    row = latest.copy()
    row.index = [latest.index[0] + pd.Timedelta(days=day)]
    row["dss"] = pd.to_numeric(row["dss"], errors="coerce") + day
    row["days_since_replacement"] = pd.to_numeric(row["days_since_replacement"], errors="coerce") + day
    return row


def _false_alarm_rate(
    df: pd.DataFrame,
    params: MechanisticParams,
    ekf_result: EKFResult,
    ml_model: ResidualModel | None,
    cip_positions: Sequence[int],
    horizon: int,
    seed: int,
) -> float:
    if len(df) < 120:
        return float("nan")
    cip_set = set(cip_positions)
    sample_positions = list(range(60, len(df) - horizon, max(1, len(df) // 12)))
    alarms = 0
    false_alarms = 0
    for no, pos in enumerate(sample_positions):
        forecast = monte_carlo_forecast(
            df,
            params,
            ekf_result,
            ml_model=ml_model,
            t_now=df.index[pos],
            horizon=horizon,
            n_samples=50,
            seed=seed + 100 + no,
        )
        if forecast.warning_level in {"yellow", "red"}:
            alarms += 1
            has_cip_soon = any(pos < cip_pos <= pos + 7 for cip_pos in cip_set)
            if not has_cip_soon:
                false_alarms += 1
    return float(false_alarms / alarms) if alarms else 0.0
