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


def _long_frame(periods=20):
    repeats = int(np.ceil(periods / len(_minimal_frame())))
    df = pd.concat([_minimal_frame()] * repeats, ignore_index=True).iloc[:periods].copy()
    df["date"] = pd.date_range("2020-01-01", periods=periods, freq="D")
    df["s3sf"] = np.linspace(2.0, 1.2, periods)
    df["stage_3_net_driving_press"] = np.linspace(100.0, 120.0, periods)
    df["stage_3_flux"] = np.linspace(200.0, 160.0, periods)
    df["stage_3_ndelta_p"] = np.linspace(1.0, 1.2, periods)
    df["days_since_replacement"] = np.arange(100, 100 + periods)
    return df


def _mechanistic_params(
    R_m=7.0,
    alpha_rev=0.07,
    alpha_irrev=0.03,
    gamma_rev=0.05,
    k_cip_rev=0.5,
    k_cip_irrev=0.15,
    initial_rev_fraction=0.7,
):
    from src.ro_mechanistic import MechanisticParams

    return MechanisticParams(
        R_m=R_m,
        alpha_rev=alpha_rev,
        alpha_irrev=alpha_irrev,
        gamma_rev=gamma_rev,
        k_cip_rev=k_cip_rev,
        k_cip_irrev=k_cip_irrev,
        weights=(0.25, 0.25, 0.25, 0.25),
        pressure_weight=(0.5, 0.5),
        age_weight=(0.5, 0.5),
        initial_rev_fraction=initial_rev_fraction,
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


def test_pressure_and_age_modifiers_are_bounded():
    from src.ro_mechanistic import compute_age_modifier, compute_pressure_modifier

    df = _long_frame(periods=20).set_index("date")
    pressure = compute_pressure_modifier(df, weights=(0.8, 0.2))
    age = compute_age_modifier(df, weights=(0.4, 0.6))

    assert len(pressure) == len(df)
    assert len(age) == len(df)
    assert np.isfinite(pressure).all()
    assert np.isfinite(age).all()
    assert pressure.between(0.5, 1.5).all()
    assert age.between(0.5, 1.5).all()


def test_two_layer_mechanistic_allows_reversible_recovery_without_cip():
    from src.ro_mechanistic import simulate_mechanistic

    df = _minimal_frame().set_index("date")
    df["cip"] = 0
    params = _mechanistic_params(
        R_m=0.4,
        alpha_rev=0.0,
        alpha_irrev=0.0,
        gamma_rev=0.4,
        k_cip_rev=0.0,
        k_cip_irrev=0.0,
        initial_rev_fraction=1.0,
    )

    result = simulate_mechanistic(df, params, R_f0=1.0)

    assert len(result.predicted_s3sf) == len(df)
    assert np.isfinite(result.predicted_s3sf).all()
    assert (result.R_rev >= 0).all()
    assert (result.R_irrev >= 0).all()
    assert result.R_rev.iloc[1] < result.R_rev.iloc[0]
    assert result.R_f.iloc[1] < result.R_f.iloc[0]


def test_two_layer_cip_removes_reversible_layer_more_strongly():
    from src.ro_mechanistic import simulate_mechanistic

    df = _minimal_frame().set_index("date")
    df["cip"] = [0, 0, 1, 0, 0]
    params = _mechanistic_params(
        R_m=0.4,
        alpha_rev=0.0,
        alpha_irrev=0.0,
        gamma_rev=0.0,
        k_cip_rev=1.0,
        k_cip_irrev=0.2,
        initial_rev_fraction=0.5,
    )

    result = simulate_mechanistic(df, params, R_f0=2.0)
    rev_drop = result.R_rev.iloc[2] - result.R_rev.iloc[3]
    irrev_drop = result.R_irrev.iloc[2] - result.R_irrev.iloc[3]

    assert rev_drop > 0
    assert irrev_drop > 0
    assert rev_drop > irrev_drop
    np.testing.assert_allclose(result.R_f, result.R_rev + result.R_irrev)


def test_mechanistic_simulation_uses_cip_to_reduce_resistance():
    from src.ro_mechanistic import simulate_mechanistic

    df = _minimal_frame().set_index("date")
    params = _mechanistic_params(R_m=0.4, alpha_rev=0.14, alpha_irrev=0.06, k_cip_rev=2.0)

    result = simulate_mechanistic(df, params)
    assert len(result.predicted_s3sf) == len(df)
    assert np.isfinite(result.predicted_s3sf).all()
    assert result.R_f.iloc[3] <= result.R_f.iloc[2]


def test_open_loop_forecast_uses_two_layer_state_updates():
    from src.prediction import open_loop_forecast

    df = _long_frame(periods=8).set_index("date")
    df["cip"] = 0
    params = _mechanistic_params(
        R_m=1.0,
        alpha_rev=0.0,
        alpha_irrev=0.0,
        gamma_rev=0.2,
        k_cip_rev=0.0,
        k_cip_irrev=0.0,
        initial_rev_fraction=0.5,
    )
    state_R_f = pd.Series(2.0, index=df.index)
    state_R_rev = pd.Series(2.0, index=df.index)
    state_R_irrev = pd.Series(0.0, index=df.index)

    forecast = open_loop_forecast(
        df,
        params,
        now_pos=2,
        horizon=1,
        state_R_f=state_R_f,
        state_P=None,
        state_R_rev=state_R_rev,
        state_R_irrev=state_R_irrev,
        n_samples=1,
    )

    expected = 1.0 / ((1.0 + 1.6) * 1.0)
    np.testing.assert_allclose(forecast.iloc[0], expected)


def test_open_loop_forecast_uses_layer_ratio_for_stochastic_samples():
    from src.prediction import open_loop_forecast

    df = _long_frame(periods=8).set_index("date")
    df["cip"] = 0
    params = _mechanistic_params(
        R_m=1.0,
        alpha_rev=0.0,
        alpha_irrev=0.0,
        gamma_rev=0.2,
        k_cip_rev=0.0,
        k_cip_irrev=0.0,
        initial_rev_fraction=0.5,
    )
    state_R_f = pd.Series(2.0, index=df.index)
    state_P = pd.Series(0.0, index=df.index)

    reversible = open_loop_forecast(
        df,
        params,
        now_pos=2,
        horizon=1,
        state_R_f=state_R_f,
        state_P=state_P,
        state_R_rev=pd.Series(2.0, index=df.index),
        state_R_irrev=pd.Series(0.0, index=df.index),
        n_samples=5,
        seed=7,
    )
    irreversible = open_loop_forecast(
        df,
        params,
        now_pos=2,
        horizon=1,
        state_R_f=state_R_f,
        state_P=state_P,
        state_R_rev=pd.Series(0.0, index=df.index),
        state_R_irrev=pd.Series(2.0, index=df.index),
        n_samples=5,
        seed=7,
    )

    assert reversible.iloc[0] > irreversible.iloc[0]


def test_open_loop_forecast_uses_full_series_known_future_modifiers():
    from src.prediction import open_loop_forecast

    df = _long_frame(periods=10).set_index("date")
    df["cip"] = 0
    df["tcf"] = 1.0
    df["rof_toc_avg"] = np.linspace(1.0, 10.0, len(df))
    df["ec"] = np.linspace(400.0, 900.0, len(df))
    df["turb"] = np.linspace(0.1, 1.0, len(df))
    df["ph"] = np.linspace(10.0, 6.0, len(df))
    state_R_f = pd.Series(0.0, index=df.index)
    state_R_rev = pd.Series(0.0, index=df.index)
    state_R_irrev = pd.Series(0.0, index=df.index)

    growth_params = _mechanistic_params(
        R_m=1.0,
        alpha_rev=0.5,
        alpha_irrev=0.0,
        gamma_rev=0.0,
        k_cip_rev=0.0,
        k_cip_irrev=0.0,
    )
    no_growth_params = _mechanistic_params(
        R_m=1.0,
        alpha_rev=0.0,
        alpha_irrev=0.0,
        gamma_rev=0.0,
        k_cip_rev=0.0,
        k_cip_irrev=0.0,
    )

    with_growth = open_loop_forecast(
        df,
        growth_params,
        now_pos=2,
        horizon=1,
        state_R_f=state_R_f,
        state_R_rev=state_R_rev,
        state_R_irrev=state_R_irrev,
        n_samples=1,
        use_known_future_inputs=True,
    )
    without_growth = open_loop_forecast(
        df,
        no_growth_params,
        now_pos=2,
        horizon=1,
        state_R_f=state_R_f,
        state_R_rev=state_R_rev,
        state_R_irrev=state_R_irrev,
        n_samples=1,
        use_known_future_inputs=True,
    )

    assert with_growth.iloc[0] < without_growth.iloc[0]


def test_compare_multistep_models_does_not_treat_residual_predict_as_growth_propensity():
    from src.ekf import run_ekf
    from src.prediction import compare_multistep_models
    from src.ro_mechanistic import simulate_mechanistic

    class PredictOnlyResidual:
        enabled = True

        def predict(self, features):
            return pd.Series(1.0, index=features.index)

    df = _long_frame(periods=10).set_index("date")
    df["cip"] = 0
    params = _mechanistic_params(R_m=1.0, alpha_rev=0.02, alpha_irrev=0.01, k_cip_rev=0.0)
    mechanistic = simulate_mechanistic(df, params)
    ekf = run_ekf(df, params)

    comparison = compare_multistep_models(
        df,
        params,
        mechanistic.predicted_s3sf,
        mechanistic.R_f,
        mechanistic.R_rev,
        mechanistic.R_irrev,
        ekf,
        ml_model=PredictOnlyResidual(),
        horizons=(1,),
        origin_step=3,
    )

    assert "hybrid" not in set(comparison["model"])


def test_ekf_returns_finite_predictions_and_positive_covariance():
    from src.ekf import run_ekf

    df = _minimal_frame().set_index("date")
    params = _mechanistic_params(R_m=0.4, alpha_rev=0.14, alpha_irrev=0.06, k_cip_rev=2.0)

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


def test_report_renders_two_layer_mechanistic_parameters():
    from src.run_ro_validation import _render_report

    results = {
        "selected_units": ["A01"],
        "notes": [],
        "units": {
            "A01": {
                "date_range": ["2020-01-01", "2020-01-10"],
                "rows": 10,
                "minimal_dataset": "data/minimal_dataset_A01.csv",
                "quality": {
                    "cip_count": 1,
                    "cip_intervals_days": [],
                    "missing_rate": {"s3sf": 0.0},
                    "outlier_counts_3sigma": {"s3sf": 0},
                },
                "mechanistic": {
                    "params": {
                        "R_m": 1.0,
                        "alpha_rev": 0.2,
                        "alpha_irrev": 0.05,
                        "gamma_rev": 0.1,
                        "k_cip_rev": 0.8,
                        "k_cip_irrev": 0.2,
                        "beta": 0.25,
                        "k_cip": 0.8,
                        "weights": [0.25, 0.25, 0.25, 0.25],
                        "pressure_weight": [0.5, 0.5],
                        "age_weight": [0.5, 0.5],
                        "initial_rev_fraction": 0.7,
                    },
                    "validation_metrics": {"rmse": 0.1, "mae": 0.08, "r2": 0.5},
                    "physical_checks": {
                        "beta_positive": True,
                        "k_cip_positive": True,
                        "alpha_rev_positive": True,
                        "alpha_irrev_positive": True,
                        "cip_rev_ge_irrev": True,
                        "daily_growth_le_5pct_Rm": True,
                    },
                },
                "ekf": {
                    "q": 1e-4,
                    "r_obs": 1e-3,
                    "validation_metrics": {"rmse": 0.08, "mae": 0.06, "r2": 0.6},
                    "rmse_improvement_vs_mechanistic": 0.2,
                    "innovation_2sigma_coverage": 0.9,
                    "rf_drop_after_cip": True,
                },
                "ml": {
                    "passed_gate": False,
                    "reason": "测试",
                    "residual_r2": 0.0,
                    "rmse_improvement_vs_ekf": 0.0,
                    "feature_importance": [],
                },
                "hybrid": {
                    "validation_metrics": {"rmse": 0.08, "mae": 0.06, "r2": 0.6},
                    "durbin_watson": {
                        "mechanistic_dw": 1.0,
                        "ekf_dw": 1.1,
                        "hybrid_dw": 1.1,
                    },
                },
                "prediction": {
                    "warning_level": "normal",
                    "warning_threshold": 1.0,
                    "critical_threshold": 0.8,
                    "ttt_summary": {
                        "warning_median_days": 30.0,
                        "critical_median_days": 30.0,
                    },
                    "retrospective": {
                        "hit_rate": 0.0,
                        "false_alarm_rate": 0.0,
                        "median_lead_time_days": np.nan,
                    },
                },
                "plots": {},
            }
        },
    }

    report = _render_report(results)

    assert "alpha_rev" in report
    assert "`R_m + R_rev + R_irrev`" in report


def test_experiment_context_creates_named_output_subfolder(tmp_path):
    from datetime import datetime

    from src.run_ro_validation import _create_experiment_context

    context = _create_experiment_context(
        tmp_path,
        experiment_name="two layer v1",
        timestamp=datetime(2026, 7, 7, 15, 30, 12),
    )

    assert context.experiment_id == "20260707_153012_two-layer-v1"
    assert context.experiment_dir == tmp_path / "output" / "experiments" / context.experiment_id
    assert context.data_dir == context.experiment_dir / "data"
    assert context.figure_dir == context.experiment_dir / "figures"
    assert context.table_dir == context.experiment_dir / "tables"
    assert context.notebook_dir == context.experiment_dir / "notebooks"
    assert context.experiment_dir.is_dir()


def test_legacy_mirror_copies_experiment_outputs(tmp_path):
    from datetime import datetime

    from src.run_ro_validation import _create_experiment_context, _mirror_legacy_outputs

    context = _create_experiment_context(
        tmp_path,
        experiment_name="archive",
        timestamp=datetime(2026, 7, 7, 15, 30, 12),
    )
    for path in (context.data_dir, context.figure_dir, context.table_dir, context.notebook_dir):
        path.mkdir(parents=True, exist_ok=True)
    (context.experiment_dir / "metrics.json").write_text("{}", encoding="utf-8")
    (context.experiment_dir / "ro_validation_report.md").write_text("# report", encoding="utf-8")
    (context.data_dir / "minimal_dataset_A01.csv").write_text("date,s3sf\n", encoding="utf-8")
    (context.figure_dir / "A01.png").write_text("figure", encoding="utf-8")
    (context.table_dir / "summary.csv").write_text("model,rmse\n", encoding="utf-8")
    (context.notebook_dir / "report.ipynb").write_text("{}", encoding="utf-8")

    _mirror_legacy_outputs(context)

    assert (tmp_path / "output" / "metrics.json").read_text(encoding="utf-8") == "{}"
    assert (tmp_path / "output" / "ro_validation_report.md").read_text(encoding="utf-8") == "# report"
    assert (tmp_path / "data" / "minimal_dataset_A01.csv").exists()
    assert (tmp_path / "output" / "figures" / "A01.png").exists()
    assert (tmp_path / "output" / "tables" / "summary.csv").exists()
    assert (tmp_path / "notebooks" / "report.ipynb").exists()
