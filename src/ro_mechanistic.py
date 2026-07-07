from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


EPS = 1e-12
FOULANT_COLUMNS = ("rof_toc_avg", "ec", "turb", "ph")


@dataclass(frozen=True)
class MechanisticParams:
    R_m: float
    alpha_rev: float
    alpha_irrev: float
    gamma_rev: float
    k_cip_rev: float
    k_cip_irrev: float
    weights: tuple[float, float, float, float]
    pressure_weight: tuple[float, float] = (0.5, 0.5)
    age_weight: tuple[float, float] = (0.5, 0.5)
    initial_rev_fraction: float = 0.7

    @property
    def beta(self) -> float:
        return float(max(self.alpha_rev, 0.0) + max(self.alpha_irrev, 0.0))

    @property
    def k_cip(self) -> float:
        return float(max(self.k_cip_rev, 0.0))


@dataclass
class SimulationResult:
    predicted_s3sf: pd.Series
    R_f: pd.Series
    R_rev: pd.Series
    R_irrev: pd.Series
    C_foulant: pd.Series
    I_cip: pd.Series
    pressure_modifier: pd.Series
    age_modifier: pd.Series


@dataclass
class CalibrationResult:
    params: MechanisticParams
    simulation: SimulationResult
    train_metrics: dict[str, float]
    validation_metrics: dict[str, float]
    train_end: pd.Timestamp
    optimizer_success: bool
    optimizer_message: str
    physical_checks: dict[str, object]


def normalize01(values: pd.Series | Sequence[float]) -> pd.Series:
    series = pd.Series(values).astype(float)
    finite = series.replace([np.inf, -np.inf], np.nan)
    minimum = finite.min()
    maximum = finite.max()
    if not np.isfinite(minimum) or not np.isfinite(maximum) or maximum <= minimum:
        return pd.Series(np.zeros(len(series)), index=series.index, dtype=float)
    return ((finite - minimum) / (maximum - minimum)).clip(0.0, 1.0).fillna(0.0)


def normalized_weights(weights: Sequence[float] | None = None) -> tuple[float, float, float, float]:
    if weights is None:
        return (0.25, 0.25, 0.25, 0.25)
    arr = np.asarray(weights, dtype=float)
    if arr.size != 4:
        raise ValueError("RO 污染指数需要 4 个权重: TOC、EC、浊度、pH")
    arr = np.clip(arr, 0.0, None)
    total = arr.sum()
    if total <= EPS:
        arr = np.repeat(0.25, 4)
    else:
        arr = arr / total
    return tuple(float(x) for x in arr)


def normalized_pair_weights(weights: Sequence[float] | None = None) -> tuple[float, float]:
    if weights is None:
        return (0.5, 0.5)
    arr = np.asarray(weights, dtype=float)
    if arr.size != 2:
        raise ValueError("二元修正项需要 2 个权重")
    arr = np.clip(arr, 0.0, None)
    total = arr.sum()
    if total <= EPS:
        arr = np.repeat(0.5, 2)
    else:
        arr = arr / total
    return (float(arr[0]), float(arr[1]))


def _bounded_modifier(first: pd.Series, second: pd.Series, weights: Sequence[float] | None) -> pd.Series:
    w = normalized_pair_weights(weights)
    components = pd.DataFrame(index=first.index)
    components["first"] = normalize01(pd.to_numeric(first, errors="coerce"))
    components["second"] = normalize01(pd.to_numeric(second, errors="coerce"))
    values = 0.5 + components.to_numpy(dtype=float) @ np.asarray(w, dtype=float)
    return pd.Series(values, index=first.index, dtype=float).clip(0.5, 1.5)


def compute_pressure_modifier(df: pd.DataFrame, weights: Sequence[float] | None = None) -> pd.Series:
    """运行压力修正项：NDP 和三段归一化压差组合后裁剪到 0.5-1.5。"""
    modifier = _bounded_modifier(df["stage_3_net_driving_press"], df["stage_3_ndelta_p"], weights)
    return modifier.rename("pressure_modifier")


def compute_age_modifier(df: pd.DataFrame, weights: Sequence[float] | None = None) -> pd.Series:
    """污染周期修正项：DSS 和膜龄组合后裁剪到 0.5-1.5。"""
    modifier = _bounded_modifier(df["dss"], df["days_since_replacement"], weights)
    return modifier.rename("age_modifier")


def compute_c_foulant(df: pd.DataFrame, weights: Sequence[float] | None = None) -> pd.Series:
    """RO 复合污染指数：TOC、EC、浊度、(14-pH) 归一化后加权。"""
    w = normalized_weights(weights)
    components = pd.DataFrame(index=df.index)
    components["toc_norm"] = normalize01(pd.to_numeric(df["rof_toc_avg"], errors="coerce"))
    components["ec_norm"] = normalize01(pd.to_numeric(df["ec"], errors="coerce"))
    components["turb_norm"] = normalize01(pd.to_numeric(df["turb"], errors="coerce"))
    components["ph_alkalinity_norm"] = normalize01(14.0 - pd.to_numeric(df["ph"], errors="coerce"))
    values = components.to_numpy(dtype=float) @ np.asarray(w)
    return pd.Series(values, index=df.index, name="C_foulant")


def cip_effect(cip: pd.Series, schedule: Sequence[float] = (1.0, 0.5, 0.25)) -> pd.Series:
    values = pd.to_numeric(cip, errors="coerce").fillna(0).to_numpy(dtype=float)
    effect = np.zeros(len(values), dtype=float)
    event_indices = np.flatnonzero(values > 0)
    for idx in event_indices:
        for offset, multiplier in enumerate(schedule):
            target = idx + offset
            if target < len(effect):
                effect[target] = max(effect[target], float(multiplier))
    return pd.Series(effect, index=cip.index, name="I_cip")


def compute_resistance(df: pd.DataFrame, method: str = "min") -> pd.DataFrame:
    sf_tc = pd.to_numeric(df["s3sf"], errors="coerce") * pd.to_numeric(df["tcf"], errors="coerce")
    r_rel = 1.0 / sf_tc.replace(0.0, np.nan)
    r_rel = r_rel.replace([np.inf, -np.inf], np.nan).ffill().bfill()
    r_m = estimate_clean_resistance(df, r_rel=r_rel, method=method)
    result = pd.DataFrame(
        {
            "SF_tc": sf_tc,
            "R_rel": r_rel,
            "R_f": (r_rel - r_m).clip(lower=0.0),
        },
        index=df.index,
    )
    result.attrs["R_m"] = float(r_m)
    return result


def estimate_clean_resistance(
    df: pd.DataFrame, r_rel: pd.Series | None = None, method: str = "post_cip"
) -> float:
    if r_rel is None:
        sf_tc = pd.to_numeric(df["s3sf"], errors="coerce") * pd.to_numeric(df["tcf"], errors="coerce")
        r_rel = (1.0 / sf_tc.replace(0.0, np.nan)).replace([np.inf, -np.inf], np.nan).ffill().bfill()

    if method == "min":
        return float(r_rel.min())

    candidates: list[pd.Series] = []
    cip_series = pd.to_numeric(df.get("cip", 0), errors="coerce").fillna(0)
    for idx in np.flatnonzero(cip_series.to_numpy() > 0):
        window = r_rel.iloc[idx : idx + 3]
        if len(window):
            candidates.append(window)
    if candidates:
        value = pd.concat(candidates).median()
        if np.isfinite(value):
            return float(value)
    return float(r_rel.min())


def flux_lmh_to_m_per_day(flux_lmh: pd.Series) -> pd.Series:
    return pd.to_numeric(flux_lmh, errors="coerce").ffill().bfill() * 24.0 / 1000.0


def _initial_layer_state(total_R_f: float, params: MechanisticParams) -> tuple[float, float]:
    total = max(float(total_R_f), 0.0)
    rev_fraction = float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
    R_rev = total * rev_fraction
    R_irrev = total - R_rev
    return float(R_rev), float(R_irrev)


def simulate_mechanistic(
    df: pd.DataFrame,
    params: MechanisticParams,
    R_f0: float | None = None,
    R_rev0: float | None = None,
    R_irrev0: float | None = None,
) -> SimulationResult:
    r_m = max(float(params.R_m), EPS)
    alpha_rev = max(float(params.alpha_rev), 0.0)
    alpha_irrev = max(float(params.alpha_irrev), 0.0)
    gamma_rev = max(float(params.gamma_rev), 0.0)
    k_cip_rev = max(float(params.k_cip_rev), 0.0)
    k_cip_irrev = max(float(params.k_cip_irrev), 0.0)

    c_foulant = compute_c_foulant(df, params.weights)
    i_cip = cip_effect(df.get("cip", pd.Series(0.0, index=df.index)))
    pressure_modifier = compute_pressure_modifier(df, params.pressure_weight)
    age_modifier = compute_age_modifier(df, params.age_weight)
    flux = flux_lmh_to_m_per_day(df["stage_3_flux"]).reindex(df.index)
    tcf = pd.to_numeric(df["tcf"], errors="coerce").ffill().bfill().to_numpy(dtype=float)

    if R_rev0 is not None or R_irrev0 is not None:
        R_rev = max(float(R_rev0 or 0.0), 0.0)
        R_irrev = max(float(R_irrev0 or 0.0), 0.0)
    else:
        if R_f0 is None:
            first_sf = float(pd.to_numeric(df["s3sf"], errors="coerce").ffill().bfill().iloc[0])
            first_tcf = float(pd.to_numeric(df["tcf"], errors="coerce").ffill().bfill().iloc[0])
            R_f0 = max(1.0 / max(first_sf * first_tcf, EPS) - r_m, 0.0)
        R_rev, R_irrev = _initial_layer_state(float(R_f0), params)

    predicted = np.zeros(len(df), dtype=float)
    r_total_values = np.zeros(len(df), dtype=float)
    r_rev_values = np.zeros(len(df), dtype=float)
    r_irrev_values = np.zeros(len(df), dtype=float)
    c_values = c_foulant.to_numpy(dtype=float)
    cip_values = i_cip.to_numpy(dtype=float)
    flux_values = flux.to_numpy(dtype=float)
    pressure_values = pressure_modifier.to_numpy(dtype=float)
    age_values = age_modifier.to_numpy(dtype=float)

    for i in range(len(df)):
        R_total = R_rev + R_irrev
        r_total_values[i] = R_total
        r_rev_values[i] = R_rev
        r_irrev_values[i] = R_irrev
        predicted[i] = 1.0 / (max(r_m + R_total, EPS) * max(tcf[i], EPS))

        rev_growth = alpha_rev * flux_values[i] * c_values[i] * pressure_values[i]
        irrev_growth = alpha_irrev * flux_values[i] * c_values[i] * age_values[i]
        rev_loss = gamma_rev * R_rev + k_cip_rev * cip_values[i] * R_rev
        irrev_loss = k_cip_irrev * cip_values[i] * R_irrev
        R_rev = max(R_rev + rev_growth - rev_loss, 0.0)
        R_irrev = max(R_irrev + irrev_growth - irrev_loss, 0.0)

    return SimulationResult(
        predicted_s3sf=pd.Series(predicted, index=df.index, name="s3sf_mech_pred"),
        R_f=pd.Series(r_total_values, index=df.index, name="R_f_mech"),
        R_rev=pd.Series(r_rev_values, index=df.index, name="R_rev_mech"),
        R_irrev=pd.Series(r_irrev_values, index=df.index, name="R_irrev_mech"),
        C_foulant=c_foulant,
        I_cip=i_cip,
        pressure_modifier=pressure_modifier,
        age_modifier=age_modifier,
    )


def train_validation_split(df: pd.DataFrame, train_fraction: float = 0.7) -> tuple[pd.DataFrame, pd.DataFrame]:
    split = max(1, min(len(df) - 1, int(len(df) * train_fraction)))
    return df.iloc[:split].copy(), df.iloc[split:].copy()


def _params_from_vector(x: np.ndarray) -> MechanisticParams:
    x = np.nan_to_num(np.asarray(x, dtype=float), nan=0.0, posinf=0.0, neginf=0.0)
    alpha_rev = max(float(x[1]), 0.0)
    alpha_irrev = alpha_rev * float(np.clip(x[2], 0.0, 1.0))
    k_cip_rev = max(float(x[4]), 0.0)
    k_cip_irrev = k_cip_rev * float(np.clip(x[5], 0.0, 1.0))
    return MechanisticParams(
        R_m=float(x[0]),
        alpha_rev=alpha_rev,
        alpha_irrev=alpha_irrev,
        gamma_rev=float(np.clip(x[3], 0.0, 1.0)),
        k_cip_rev=k_cip_rev,
        k_cip_irrev=k_cip_irrev,
        weights=normalized_weights(x[6:10]),
        pressure_weight=normalized_pair_weights(x[10:12]),
        age_weight=normalized_pair_weights(x[12:14]),
        initial_rev_fraction=float(np.clip(x[14], 0.0, 1.0)),
    )


def _training_multistep_loss(
    y_true: pd.Series,
    y_pred: pd.Series,
    cip: pd.Series,
    horizons: Sequence[int] = (14, 30),
    origin_step: int = 7,
) -> float:
    losses: list[float] = []
    y = pd.to_numeric(y_true, errors="coerce")
    pred = pd.to_numeric(y_pred, errors="coerce")
    cip_values = pd.to_numeric(cip, errors="coerce").fillna(0).to_numpy(dtype=float)
    step = max(1, int(origin_step))
    for horizon in horizons:
        if len(y) <= horizon:
            continue
        for origin in range(0, len(y) - horizon, step):
            if np.any(cip_values[origin + 1 : origin + horizon + 1] > 0):
                continue
            actual = float(y.iloc[origin + horizon])
            forecast = float(pred.iloc[origin + horizon])
            if np.isfinite(actual) and np.isfinite(forecast):
                losses.append((actual - forecast) ** 2)
    return float(np.mean(losses)) if losses else 0.0


def calibrate_mechanistic(df: pd.DataFrame, train_fraction: float = 0.7) -> CalibrationResult:
    train, validation = train_validation_split(df, train_fraction)
    r_m_init = estimate_clean_resistance(train, method="post_cip")
    r_m_init = max(r_m_init, EPS)
    c_init = compute_c_foulant(train)
    j_init = flux_lmh_to_m_per_day(train["stage_3_flux"])
    denom = max(float((j_init * c_init).mean()), EPS)
    beta_init = max(0.001 * r_m_init / denom, 1e-6)

    x0 = np.array(
        [
            r_m_init,
            beta_init,
            0.35,
            0.03,
            0.8,
            0.25,
            0.25,
            0.25,
            0.25,
            0.25,
            0.5,
            0.5,
            0.5,
            0.5,
            0.7,
        ],
        dtype=float,
    )
    bounds = [
        (max(r_m_init * 0.1, EPS), max(r_m_init * 10.0, r_m_init + EPS)),
        (0.0, max(r_m_init * 50.0, 1.0)),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 5.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
        (0.0, 1.0),
    ]

    y_train = pd.to_numeric(train["s3sf"], errors="coerce").ffill().bfill()
    cip_train = pd.to_numeric(train.get("cip", 0), errors="coerce").fillna(0)

    def objective(x: np.ndarray) -> float:
        params = _params_from_vector(x)
        sim = simulate_mechanistic(train, params)
        residual = y_train - sim.predicted_s3sf
        one_step = float(np.mean(np.square(residual)))
        long_step = _training_multistep_loss(
            y_train,
            sim.predicted_s3sf,
            cip_train,
            horizons=(14, 30),
            origin_step=7,
        )
        regularization = 1e-4 * (
            params.gamma_rev**2
            + params.alpha_rev**2
            + params.alpha_irrev**2
            + params.k_cip_rev**2
            + params.k_cip_irrev**2
        )
        return float(one_step + 0.5 * long_step + regularization)

    opt = minimize(objective, x0=x0, bounds=bounds, method="L-BFGS-B", options={"maxiter": 500})
    best = opt.x if opt.success or np.isfinite(opt.fun) else x0
    params = _params_from_vector(best)
    simulation = simulate_mechanistic(df, params)
    train_metrics = regression_metrics(train["s3sf"], simulation.predicted_s3sf.loc[train.index])
    validation_metrics = regression_metrics(validation["s3sf"], simulation.predicted_s3sf.loc[validation.index])
    physical_checks = physical_reasonableness(df, params, simulation)
    return CalibrationResult(
        params=params,
        simulation=simulation,
        train_metrics=train_metrics,
        validation_metrics=validation_metrics,
        train_end=train.index[-1],
        optimizer_success=bool(opt.success),
        optimizer_message=str(opt.message),
        physical_checks=physical_checks,
    )


def regression_metrics(y_true: pd.Series, y_pred: pd.Series) -> dict[str, float]:
    y_true = pd.to_numeric(y_true, errors="coerce").astype(float)
    y_pred = pd.to_numeric(y_pred, errors="coerce").astype(float)
    valid = y_true.notna() & y_pred.notna()
    if valid.sum() == 0:
        return {"rmse": np.nan, "mae": np.nan, "r2": np.nan}
    return {
        "rmse": float(np.sqrt(mean_squared_error(y_true[valid], y_pred[valid]))),
        "mae": float(mean_absolute_error(y_true[valid], y_pred[valid])),
        "r2": float(r2_score(y_true[valid], y_pred[valid])) if valid.sum() > 1 else np.nan,
    }


def physical_reasonableness(
    df: pd.DataFrame, params: MechanisticParams, simulation: SimulationResult
) -> dict[str, object]:
    j_avg = float(flux_lmh_to_m_per_day(df["stage_3_flux"]).mean())
    c_avg = float(simulation.C_foulant.mean())
    pressure_avg = float(simulation.pressure_modifier.mean())
    age_avg = float(simulation.age_modifier.mean())
    daily_growth = (
        params.alpha_rev * j_avg * c_avg * pressure_avg
        + params.alpha_irrev * j_avg * c_avg * age_avg
    )
    max_allowed = 0.05 * params.R_m
    post_cip_r_m = estimate_clean_resistance(df, method="post_cip")
    rf_delta = simulation.R_f.diff()
    cip_now = simulation.I_cip.reindex(rf_delta.index).fillna(0.0)
    cip_prev = simulation.I_cip.shift(1).reindex(rf_delta.index).fillna(0.0)
    non_cip_mask = cip_now.le(0.0) & cip_prev.le(0.0)
    non_cip_delta = rf_delta[non_cip_mask].dropna()
    non_cip_recovery_rate = float((non_cip_delta < 0).mean()) if len(non_cip_delta) else 0.0
    return {
        "beta_positive": params.beta > 0,
        "k_cip_positive": params.k_cip > 0,
        "alpha_rev_positive": params.alpha_rev > 0,
        "alpha_irrev_positive": params.alpha_irrev >= 0,
        "gamma_rev_nonnegative": params.gamma_rev >= 0,
        "k_cip_rev_positive": params.k_cip_rev > 0,
        "k_cip_irrev_nonnegative": params.k_cip_irrev >= 0,
        "cip_rev_ge_irrev": params.k_cip_rev >= params.k_cip_irrev,
        "irrev_growth_le_rev": params.alpha_irrev <= params.alpha_rev,
        "R_m": params.R_m,
        "post_cip_R_rel_median": post_cip_r_m,
        "R_m_close_to_post_cip": bool(abs(params.R_m - post_cip_r_m) <= max(0.2 * post_cip_r_m, EPS)),
        "daily_growth": daily_growth,
        "daily_growth_le_5pct_Rm": bool(daily_growth <= max_allowed),
        "weights": params.weights,
        "pressure_weight": params.pressure_weight,
        "age_weight": params.age_weight,
        "initial_rev_fraction": params.initial_rev_fraction,
        "non_cip_recovery_rate": non_cip_recovery_rate,
    }
