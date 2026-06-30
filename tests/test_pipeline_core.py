import numpy as np
import pandas as pd


def _minimal_frame():
    dates = pd.date_range("2020-01-01", periods=5, freq="D")
    return pd.DataFrame(
        {
            "date": dates,
            "s3sf": [2.0, 1.9, 1.8, 1.7, 1.6],
            "stage_1_sf": [2.2] * 5,
            "stage_2_sf": [2.1] * 5,
            "stage_3_net_driving_press": [100.0, 101.0, 102.0, 103.0, 104.0],
            "stage_3_flux": [200.0, 191.9, 183.6, 175.1, 166.4],
            "stage_3_ndelta_p": [1.0, 1.01, 1.02, 1.03, 1.04],
            "stage_3_npc": [1.0] * 5,
            "pf": [10.0] * 5,
            "ff": [12.0] * 5,
            "conc_flow": [2.0] * 5,
            "temp_c": [20.0] * 5,
            "tcf": [1.0] * 5,
            "perm_ec": [20.0] * 5,
            "conc_ec": [1000.0] * 5,
            "ph": [6.0, 7.0, 8.0, 9.0, 10.0],
            "turb": [0.1, 0.2, 0.3, 0.4, 0.5],
            "rof_toc_avg": [1.0, 2.0, 3.0, 4.0, 5.0],
            "rop_toc_avg": [0.1] * 5,
            "ec": [400.0, 410.0, 420.0, 430.0, 440.0],
            "percent_toc_removal": [90.0] * 5,
            "percent_ec_removal": [95.0] * 5,
            "cip": [0, np.nan, 1, 0, 0],
            "dss": [1, 2, 0, 1, 2],
            "days_since_replacement": [100, 101, 102, 103, 104],
        }
    )


def test_standardize_columns_maps_fg_names_and_preserves_ndp():
    from src.data_utils import build_minimal_dataset, clean_unit_dataframe, standardize_columns

    raw = _minimal_frame()
    raw["feed_press_stage_1"] = 80.0
    raw["conc_press"] = 90.0
    raw["perm_press_unit"] = 5.0
    raw["perm_flow_stage_3"] = raw["stage_3_flux"]
    raw["stage_3_d_p"] = raw["stage_3_ndelta_p"]

    standardized = standardize_columns(raw)
    assert "stage_3_flow" in standardized.columns
    assert "x3rd_pass_dp" in standardized.columns
    assert standardized["stage_3_net_driving_press"].iloc[0] == 100.0

    cleaned = clean_unit_dataframe(standardized, unit="G03")
    assert cleaned.index.name == "date"
    assert cleaned["cip"].tolist() == [0, 0, 1, 0, 0]

    minimal = build_minimal_dataset(cleaned)
    assert minimal.shape[1] == 25
    assert minimal["stage_3_net_driving_press"].iloc[0] == 100.0


def test_foulant_index_and_resistance_follow_ro_formulas():
    from src.ro_mechanistic import compute_c_foulant, compute_resistance

    df = _minimal_frame()
    df["s3sf"] = [2.0, 1.0, 0.5, 1.5, 1.2]
    df["tcf"] = [1.0, 1.0, 2.0, 1.0, 1.0]

    c = compute_c_foulant(df, weights=(0.25, 0.25, 0.25, 0.25))
    assert np.all((0.0 <= c) & (c <= 1.0))
    assert c.iloc[-1] > c.iloc[0]

    resistance = compute_resistance(df)
    expected_r_rel = 1.0 / (df["s3sf"] * df["tcf"])
    np.testing.assert_allclose(resistance["R_rel"], expected_r_rel)
    assert resistance.attrs["R_m"] == expected_r_rel.min()
    np.testing.assert_allclose(resistance["R_f"], expected_r_rel - expected_r_rel.min())


def test_mechanistic_simulation_uses_cip_to_reduce_resistance():
    from src.ro_mechanistic import MechanisticParams, simulate_mechanistic

    df = _minimal_frame().set_index("date")
    params = MechanisticParams(R_m=0.4, beta=0.2, k_cip=2.0, weights=(0.25, 0.25, 0.25, 0.25))

    result = simulate_mechanistic(df, params)
    assert len(result.predicted_s3sf) == len(df)
    assert np.isfinite(result.predicted_s3sf).all()
    assert result.R_f.iloc[3] <= result.R_f.iloc[2]


def test_ekf_returns_finite_predictions_and_positive_covariance():
    from src.ekf import run_ekf
    from src.ro_mechanistic import MechanisticParams

    df = _minimal_frame().set_index("date")
    params = MechanisticParams(R_m=0.4, beta=0.05, k_cip=0.5, weights=(0.25, 0.25, 0.25, 0.25))

    result = run_ekf(df, params, q=1e-4, r_obs=1e-3)
    assert len(result.predicted_s3sf) == len(df)
    assert np.isfinite(result.innovation).all()
    assert (result.P >= 0).all()


def test_constrained_ml_learns_nonnegative_pollution_penalty():
    from src.ml_constrained import build_residual_features, fit_constrained_residual_model

    df = _minimal_frame()
    features = build_residual_features(df)
    residual = pd.Series(-0.1 * features["TOC_load_norm"].to_numpy(), index=features.index)

    model = fit_constrained_residual_model(features, residual)
    assert model.enabled
    assert model.coefficients["TOC_load_norm"] >= 0
    correction = model.predict(features)
    assert correction.iloc[-1] < correction.iloc[0]


def test_ttt_warning_rule_escalates_when_lower_quantile_is_close():
    from src.prediction import classify_warning_level, compute_ttt_summary

    trajectories = np.array(
        [
            [0.69, 0.62, 0.58, 0.55],
            [0.68, 0.61, 0.57, 0.54],
            [0.75, 0.72, 0.68, 0.64],
        ]
    )
    summary = compute_ttt_summary(trajectories, warning_threshold=0.7, critical_threshold=0.6)
    assert summary["warning_median_days"] == 1.0
    assert summary["warning_p10_days"] < 3.0
    assert classify_warning_level(summary) == "red"
