from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd

from .ekf import EKFResult
from .ml_constrained import ResidualModel, build_residual_features
from .ro_mechanistic import (
    EPS,
    MechanisticParams,
    compute_age_modifier,
    compute_c_foulant,
    compute_pressure_modifier,
    flux_lmh_to_m_per_day,
)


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


def open_loop_forecast(
    df: pd.DataFrame,
    params: MechanisticParams,
    now_pos: int | pd.Timestamp | None = None,
    horizon: int = 30,
    state_R_f: pd.Series | None = None,
    state_P: pd.Series | None = None,
    state_R_rev: pd.Series | None = None,
    state_R_irrev: pd.Series | None = None,
    propensity_model: object | None = None,
    alpha_blend: float = 0.5,
    ml_start_day: int = 1,
    n_samples: int = 1,
    seed: int = 42,
    use_known_future_inputs: bool = False,
    t_now: pd.Timestamp | None = None,
) -> pd.Series:
    rng = np.random.default_rng(seed)
    horizon = max(0, int(horizon))
    if horizon == 0:
        return pd.Series(dtype=float, name="open_loop_s3sf")

    now_pos = _resolve_now_pos(df, now_pos, t_now)
    history = df.iloc[max(0, now_pos - 30) : now_pos + 1]
    R_m = max(float(params.R_m), EPS)

    observed_start = _observed_resistance_state(df, now_pos, R_m)
    start_mean = _series_value(state_R_f, now_pos, observed_start)
    start_sd = float(np.sqrt(max(_series_value(state_P, now_pos, 0.0), 0.0)))

    j_history = _finite_array(flux_lmh_to_m_per_day(history["stage_3_flux"]), default=np.nan)
    c_history = _finite_array(compute_c_foulant(history, params.weights), default=np.nan)
    tcf_history = _finite_array(pd.to_numeric(history["tcf"], errors="coerce"), default=np.nan)
    cip_history = _finite_array(
        pd.to_numeric(history.get("cip", pd.Series(0.0, index=history.index)), errors="coerce").fillna(0.0),
        default=0.0,
    )
    pressure_history = compute_pressure_modifier(history, params.pressure_weight).dropna().to_numpy(dtype=float)
    age_history = compute_age_modifier(history, params.age_weight).dropna().to_numpy(dtype=float)

    if len(j_history) == 0:
        j_history = np.array([_finite_mean(flux_lmh_to_m_per_day(df["stage_3_flux"]), 0.0)])
    if len(c_history) == 0:
        c_history = np.array([_finite_mean(compute_c_foulant(df, params.weights), 0.0)])
    if len(tcf_history) == 0:
        tcf_history = np.array([_finite_mean(pd.to_numeric(df["tcf"], errors="coerce"), 1.0)])
    if len(cip_history) == 0:
        cip_history = np.array([0.0])
    if len(pressure_history) == 0:
        pressure_history = np.array([1.0])
    if len(age_history) == 0:
        age_history = np.array([1.0])
    known_future_inputs = _known_future_input_series(df, params) if use_known_future_inputs else None

    if state_R_rev is not None and state_R_irrev is not None:
        start_rev = _series_value(state_R_rev, now_pos, 0.0)
        start_irrev = _series_value(state_R_irrev, now_pos, 0.0)
    else:
        rev_fraction = float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
        start_rev = start_mean * rev_fraction
        start_irrev = start_mean - start_rev
    start_layer_total = max(start_rev + start_irrev, 0.0)
    start_rev_fraction = (
        float(np.clip(start_rev / start_layer_total, 0.0, 1.0))
        if start_layer_total > EPS
        else float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
    )

    latest = df.iloc[[now_pos]].copy()
    use_propensity_growth = _supports_propensity_growth(propensity_model)
    ml_growth_by_step = _ml_growth_by_step(latest, horizon, propensity_model)

    n_samples = max(1, int(n_samples))
    trajectories = np.zeros((n_samples, horizon), dtype=float)
    for sample in range(n_samples):
        if n_samples == 1:
            R_rev = max(start_rev, 0.0)
            R_irrev = max(start_irrev, 0.0)
        else:
            total_start = max(rng.normal(start_mean, start_sd), 0.0)
            R_rev = max(total_start * start_rev_fraction, 0.0)
            R_irrev = max(total_start - R_rev, 0.0)

        for day in range(horizon):
            step = day + 1
            j_future, c_future, tcf_future, cip_future, pressure_future, age_future = _future_inputs(
                df,
                now_pos,
                step,
                j_history,
                c_history,
                tcf_history,
                cip_history,
                pressure_history,
                age_history,
                rng,
                deterministic=n_samples == 1,
                use_known_future_inputs=use_known_future_inputs,
                known_future_inputs=known_future_inputs,
            )
            base_rev_growth = max(params.alpha_rev * j_future * c_future * pressure_future, 0.0)
            irrev_growth = max(params.alpha_irrev * j_future * c_future * age_future, 0.0)
            rev_growth = base_rev_growth
            if (
                use_propensity_growth
                and step >= max(1, ml_start_day)
            ):
                ml_growth = ml_growth_by_step.get(step, base_rev_growth + irrev_growth)
                blend = float(np.clip(alpha_blend, 0.0, 1.0))
                rev_growth = (1.0 - blend) * base_rev_growth + blend * max(ml_growth - irrev_growth, 0.0)

            R_rev = max(
                R_rev + rev_growth - params.gamma_rev * R_rev - params.k_cip_rev * cip_future * R_rev,
                0.0,
            )
            R_irrev = max(R_irrev + irrev_growth - params.k_cip_irrev * cip_future * R_irrev, 0.0)
            R_f = R_rev + R_irrev
            trajectories[sample, day] = 1.0 / (max(R_m + R_f, EPS) * max(tcf_future, EPS))

    days = np.arange(1, horizon + 1)
    return pd.Series(np.median(trajectories, axis=0), index=days, name="open_loop_s3sf")


def compare_multistep_models(
    df: pd.DataFrame,
    params: MechanisticParams,
    mechanistic_pred: pd.Series,
    mechanistic_R_f: pd.Series,
    mechanistic_R_rev: pd.Series | None,
    mechanistic_R_irrev: pd.Series | None,
    ekf_result: EKFResult,
    ml_model: ResidualModel | None = None,
    horizons: Sequence[int] = (1, 7, 14, 30),
    origin_step: int = 7,
    alpha_blend: float = 0.5,
    ml_start_day: int = 1,
    max_origins: int | None = None,
    use_known_future_inputs: bool = True,
) -> pd.DataFrame:
    horizons = tuple(sorted({int(h) for h in horizons if int(h) > 0}))
    columns = [
        "model",
        "origin",
        "target",
        "horizon",
        "lead_day",
        "actual",
        "forecast",
        "error",
        "abs_error",
        "squared_error",
    ]
    if not horizons:
        return pd.DataFrame(columns=columns)

    max_horizon = max(horizons)
    step = max(1, int(origin_step))
    origins = list(range(0, max(0, len(df) - max_horizon), step))
    if max_origins is not None:
        origins = origins[: max(0, int(max_origins))]

    observed = pd.to_numeric(df["s3sf"], errors="coerce")
    rows: list[dict[str, object]] = []
    for origin in origins:
        forecasts: dict[str, pd.Series] = {
            "mechanistic": open_loop_forecast(
                df,
                params,
                now_pos=origin,
                horizon=max_horizon,
                state_R_f=mechanistic_R_f,
                state_P=None,
                state_R_rev=mechanistic_R_rev,
                state_R_irrev=mechanistic_R_irrev,
                n_samples=1,
                use_known_future_inputs=use_known_future_inputs,
            ),
            "ekf": open_loop_forecast(
                df,
                params,
                now_pos=origin,
                horizon=max_horizon,
                state_R_f=ekf_result.R_f,
                state_P=ekf_result.P,
                n_samples=1,
                use_known_future_inputs=use_known_future_inputs,
            ),
        }
        if _supports_propensity_growth(ml_model):
            forecasts["hybrid"] = open_loop_forecast(
                df,
                params,
                now_pos=origin,
                horizon=max_horizon,
                state_R_f=ekf_result.R_f,
                state_P=ekf_result.P,
                propensity_model=ml_model,
                alpha_blend=alpha_blend,
                ml_start_day=ml_start_day,
                n_samples=1,
                use_known_future_inputs=use_known_future_inputs,
            )

        for model, forecast in forecasts.items():
            for horizon in horizons:
                for lead_day in range(1, horizon + 1):
                    target_pos = origin + lead_day
                    if target_pos >= len(df):
                        continue
                    actual = float(observed.iloc[target_pos])
                    predicted = float(forecast.iloc[lead_day - 1])
                    if not (np.isfinite(actual) and np.isfinite(predicted)):
                        continue
                    error = predicted - actual
                    rows.append(
                        {
                            "model": model,
                            "origin": df.index[origin],
                            "target": df.index[target_pos],
                            "horizon": horizon,
                            "lead_day": lead_day,
                            "actual": actual,
                            "forecast": predicted,
                            "error": error,
                            "abs_error": abs(error),
                            "squared_error": error**2,
                        }
                    )

    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns)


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


def _resolve_now_pos(df: pd.DataFrame, now_pos: int | pd.Timestamp | None, t_now: pd.Timestamp | None) -> int:
    if isinstance(now_pos, pd.Timestamp):
        t_now = now_pos
        now_pos = None
    if now_pos is None:
        if t_now is None:
            return len(df) - 1
        return int(df.index.get_indexer([pd.Timestamp(t_now)], method="nearest")[0])
    return max(0, min(int(now_pos), len(df) - 1))


def _series_value(series: pd.Series | None, pos: int, default: float) -> float:
    if series is None or len(series) == 0:
        return float(default)
    value = pd.to_numeric(series, errors="coerce").iloc[max(0, min(pos, len(series) - 1))]
    value = float(value)
    return value if np.isfinite(value) else float(default)


def _observed_resistance_state(df: pd.DataFrame, pos: int, R_m: float) -> float:
    s3sf = pd.to_numeric(df["s3sf"], errors="coerce").ffill().bfill()
    tcf = pd.to_numeric(df["tcf"], errors="coerce").ffill().bfill()
    if len(s3sf) == 0 or len(tcf) == 0:
        return 0.0
    value = 1.0 / max(float(s3sf.iloc[pos]) * float(tcf.iloc[pos]), EPS) - R_m
    return max(value, 0.0) if np.isfinite(value) else 0.0


def _finite_array(values: pd.Series | np.ndarray, default: float) -> np.ndarray:
    arr = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    arr = arr[np.isfinite(arr)]
    if len(arr) == 0 and np.isfinite(default):
        return np.array([float(default)])
    return arr


def _finite_mean(values: pd.Series | np.ndarray, default: float) -> float:
    arr = pd.to_numeric(pd.Series(values), errors="coerce").to_numpy(dtype=float)
    arr = arr[np.isfinite(arr)]
    return float(arr.mean()) if len(arr) else float(default)


def _finite_or_default(value: float, default: float) -> float:
    value = float(value)
    return value if np.isfinite(value) else float(default)


def _known_future_input_series(df: pd.DataFrame, params: MechanisticParams) -> dict[str, pd.Series]:
    index = df.index
    cip = df["cip"] if "cip" in df.columns else pd.Series(0.0, index=index)
    return {
        "j": flux_lmh_to_m_per_day(df["stage_3_flux"]).reindex(index),
        "c": compute_c_foulant(df, params.weights).reindex(index),
        "tcf": pd.to_numeric(df["tcf"], errors="coerce").reindex(index),
        "cip": pd.to_numeric(cip, errors="coerce").fillna(0.0).reindex(index),
        "pressure": compute_pressure_modifier(df, params.pressure_weight).reindex(index),
        "age": compute_age_modifier(df, params.age_weight).reindex(index),
    }


def _supports_propensity_growth(propensity_model: object | None) -> bool:
    return (
        propensity_model is not None
        and getattr(propensity_model, "enabled", True)
        and callable(getattr(propensity_model, "predict_alpha", None))
    )


def _ml_growth_by_step(
    latest: pd.DataFrame,
    horizon: int,
    propensity_model: object | None,
) -> dict[int, float]:
    if not _supports_propensity_growth(propensity_model):
        return {}
    growth_by_step: dict[int, float] = {}
    for step in range(1, horizon + 1):
        row = _future_feature_row(latest, step)
        growth_by_step[step] = _predict_propensity_growth(propensity_model, row)
    return growth_by_step


def _predict_propensity_growth(propensity_model: object, row: pd.DataFrame) -> float:
    features = build_residual_features(row)
    prediction = propensity_model.predict_alpha(features)
    if isinstance(prediction, pd.Series):
        value = float(prediction.iloc[0])
    else:
        value = float(np.asarray(prediction, dtype=float).ravel()[0])
    return max(value, 0.0) if np.isfinite(value) else 0.0


def _future_inputs(
    df: pd.DataFrame,
    now_pos: int,
    step: int,
    j_history: np.ndarray,
    c_history: np.ndarray,
    tcf_history: np.ndarray,
    cip_history: np.ndarray,
    pressure_history: np.ndarray,
    age_history: np.ndarray,
    rng: np.random.Generator,
    deterministic: bool,
    use_known_future_inputs: bool,
    known_future_inputs: dict[str, pd.Series] | None = None,
) -> tuple[float, float, float, float, float, float]:
    future_pos = now_pos + step
    if use_known_future_inputs and known_future_inputs is not None and future_pos < len(df):
        j_future = _series_value(known_future_inputs["j"], future_pos, float(j_history[-1]))
        c_future = _series_value(known_future_inputs["c"], future_pos, float(c_history[-1]))
        tcf_future = _series_value(known_future_inputs["tcf"], future_pos, float(tcf_history[-1]))
        cip_future = _series_value(known_future_inputs["cip"], future_pos, float(cip_history[-1]))
        pressure_future = _series_value(known_future_inputs["pressure"], future_pos, float(pressure_history[-1]))
        age_future = _series_value(known_future_inputs["age"], future_pos, float(age_history[-1]))
        return (
            _finite_or_default(j_future, float(j_history[-1])),
            _finite_or_default(c_future, float(c_history[-1])),
            max(_finite_or_default(tcf_future, float(tcf_history[-1])), EPS),
            max(_finite_or_default(cip_future, float(cip_history[-1])), 0.0),
            _finite_or_default(pressure_future, float(pressure_history[-1])),
            _finite_or_default(age_future, float(age_history[-1])),
        )

    if deterministic:
        return (
            float(j_history[-1]),
            float(c_history[-1]),
            max(float(tcf_history[-1]), EPS),
            max(float(cip_history[-1]), 0.0),
            max(float(pressure_history[-1]), 0.5),
            max(float(age_history[-1]), 0.5),
        )

    return (
        float(rng.choice(j_history)),
        float(rng.choice(c_history)),
        max(float(rng.choice(tcf_history)), EPS),
        max(float(rng.choice(cip_history)), 0.0),
        float(rng.choice(pressure_history)),
        float(rng.choice(age_history)),
    )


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
