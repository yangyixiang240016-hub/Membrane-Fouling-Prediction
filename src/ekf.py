from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .ro_mechanistic import (
    EPS,
    MechanisticParams,
    cip_effect,
    compute_c_foulant,
    compute_resistance,
    flux_lmh_to_m_per_day,
)


@dataclass
class EKFResult:
    R_f: pd.Series
    P: pd.Series
    predicted_s3sf: pd.Series
    filtered_s3sf: pd.Series
    innovation: pd.Series
    K: pd.Series
    q: float
    r_obs: float


def observation_function(R_f: float, R_m: float, tcf: float) -> float:
    return 1.0 / (max(R_m + R_f, EPS) * max(tcf, EPS))


def observation_jacobian(R_f: float, R_m: float, tcf: float) -> float:
    h = observation_function(R_f, R_m, tcf)
    return -h / max(R_m + R_f, EPS)


def estimate_noise(df: pd.DataFrame) -> tuple[float, float]:
    resistance = compute_resistance(df)
    delta_r = resistance["R_f"].diff().dropna()
    q = float(max(delta_r.var(ddof=0) * 0.5, 1e-8))
    smoothed = pd.to_numeric(df["s3sf"], errors="coerce").rolling(3, min_periods=1, center=True).mean()
    residual = pd.to_numeric(df["s3sf"], errors="coerce") - smoothed
    r_obs = float(max(residual.var(ddof=0), 1e-8))
    return q, r_obs


def run_ekf(
    df: pd.DataFrame,
    params: MechanisticParams,
    q: float | None = None,
    r_obs: float | None = None,
    p0: float | None = None,
) -> EKFResult:
    if q is None or r_obs is None:
        q_est, r_est = estimate_noise(df)
        q = q_est if q is None else q
        r_obs = r_est if r_obs is None else r_obs
    q = float(max(q, 1e-12))
    r_obs = float(max(r_obs, 1e-12))

    y = pd.to_numeric(df["s3sf"], errors="coerce").ffill().bfill().to_numpy(dtype=float)
    tcf = pd.to_numeric(df["tcf"], errors="coerce").ffill().bfill().to_numpy(dtype=float)
    flux = flux_lmh_to_m_per_day(df["stage_3_flux"]).to_numpy(dtype=float)
    c_foulant = compute_c_foulant(df, params.weights).to_numpy(dtype=float)
    i_cip = cip_effect(df.get("cip", pd.Series(0.0, index=df.index))).to_numpy(dtype=float)

    R_m = max(float(params.R_m), EPS)
    R_f_prior = max(1.0 / max(y[0] * tcf[0], EPS) - R_m, 0.0)
    P_prior = float(p0 if p0 is not None else max((0.1 * R_m) ** 2, 1e-6))

    R_f_filt = np.zeros(len(df), dtype=float)
    P_filt = np.zeros(len(df), dtype=float)
    pred_obs = np.zeros(len(df), dtype=float)
    filt_obs = np.zeros(len(df), dtype=float)
    innovation = np.zeros(len(df), dtype=float)
    gain = np.zeros(len(df), dtype=float)

    for i in range(len(df)):
        pred_obs[i] = observation_function(R_f_prior, R_m, tcf[i])
        H = observation_jacobian(R_f_prior, R_m, tcf[i])
        innovation[i] = y[i] - pred_obs[i]
        S = H * P_prior * H + r_obs
        K = P_prior * H / max(S, EPS)
        R_f_post = max(R_f_prior + K * innovation[i], 0.0)
        P_post = max((1.0 - K * H) * P_prior, 0.0)

        R_f_filt[i] = R_f_post
        P_filt[i] = P_post
        filt_obs[i] = observation_function(R_f_post, R_m, tcf[i])
        gain[i] = K

        dR_f = params.beta * flux[i] * c_foulant[i] - params.k_cip * i_cip[i] * R_f_post
        R_f_prior = max(R_f_post + dR_f, 0.0)
        P_prior = P_post + q

    index = df.index
    return EKFResult(
        R_f=pd.Series(R_f_filt, index=index, name="R_f_ekf"),
        P=pd.Series(P_filt, index=index, name="P_ekf"),
        predicted_s3sf=pd.Series(pred_obs, index=index, name="s3sf_ekf_pred"),
        filtered_s3sf=pd.Series(filt_obs, index=index, name="s3sf_ekf_filtered"),
        innovation=pd.Series(innovation, index=index, name="innovation"),
        K=pd.Series(gain, index=index, name="kalman_gain"),
        q=q,
        r_obs=r_obs,
    )


def durbin_watson(residual: pd.Series) -> float:
    values = pd.to_numeric(residual, errors="coerce").dropna().to_numpy(dtype=float)
    if len(values) < 2:
        return float("nan")
    denominator = np.sum(values**2)
    if denominator <= EPS:
        return float("nan")
    return float(np.sum(np.diff(values) ** 2) / denominator)
