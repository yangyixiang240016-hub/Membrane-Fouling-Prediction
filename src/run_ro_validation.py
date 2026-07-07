from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .data_utils import (
    build_minimal_dataset,
    clean_unit_dataframe,
    load_raw_unit,
    quality_report,
    representative_units,
    save_column_mapping,
    standardize_columns,
    summarize_units,
)
from .ekf import durbin_watson, run_ekf
from .ml_constrained import build_residual_features, evaluate_ml_gate
from .prediction import compare_multistep_models, monte_carlo_forecast, retrospective_cip_validation
from .ro_mechanistic import calibrate_mechanistic, regression_metrics


@dataclass(frozen=True)
class ExperimentContext:
    root: Path
    experiment_id: str
    experiment_dir: Path
    data_dir: Path
    figure_dir: Path
    table_dir: Path
    notebook_dir: Path
    legacy_data_dir: Path
    legacy_output_dir: Path
    legacy_notebook_dir: Path


def _create_experiment_context(
    root: Path | str,
    experiment_name: str | None = None,
    timestamp: datetime | None = None,
) -> ExperimentContext:
    root = Path(root)
    stamp = (timestamp or datetime.now()).strftime("%Y%m%d_%H%M%S")
    slug = _safe_experiment_name(experiment_name)
    base_id = f"{stamp}_{slug}" if slug else stamp
    experiments_dir = root / "output" / "experiments"
    experiments_dir.mkdir(parents=True, exist_ok=True)

    experiment_id = base_id
    experiment_dir = experiments_dir / experiment_id
    suffix = 2
    while experiment_dir.exists():
        experiment_id = f"{base_id}_{suffix:02d}"
        experiment_dir = experiments_dir / experiment_id
        suffix += 1
    experiment_dir.mkdir(parents=True, exist_ok=False)

    return ExperimentContext(
        root=root,
        experiment_id=experiment_id,
        experiment_dir=experiment_dir,
        data_dir=experiment_dir / "data",
        figure_dir=experiment_dir / "figures",
        table_dir=experiment_dir / "tables",
        notebook_dir=experiment_dir / "notebooks",
        legacy_data_dir=root / "data",
        legacy_output_dir=root / "output",
        legacy_notebook_dir=root / "notebooks",
    )


def _safe_experiment_name(experiment_name: str | None) -> str:
    if experiment_name is None:
        return ""
    value = str(experiment_name).strip()
    if not value:
        return ""
    value = re.sub(r'[<>:"/\\|?*\s]+', "-", value)
    value = re.sub(r"-+", "-", value).strip("-._")
    return value


def _mirror_legacy_outputs(context: ExperimentContext) -> None:
    context.legacy_output_dir.mkdir(parents=True, exist_ok=True)
    _copy_file_if_exists(context.experiment_dir / "metrics.json", context.legacy_output_dir / "metrics.json")
    _copy_file_if_exists(
        context.experiment_dir / "ro_validation_report.md",
        context.legacy_output_dir / "ro_validation_report.md",
    )
    _copy_dir_contents(context.data_dir, context.legacy_data_dir)
    _copy_dir_contents(context.figure_dir, context.legacy_output_dir / "figures")
    _copy_dir_contents(context.table_dir, context.legacy_output_dir / "tables")
    _copy_dir_contents(context.notebook_dir, context.legacy_notebook_dir)


def _copy_file_if_exists(source: Path, target: Path) -> None:
    if not source.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def _copy_dir_contents(source: Path, target: Path) -> None:
    if not source.exists():
        return
    shutil.copytree(source, target, dirs_exist_ok=True)


def run_pipeline(
    root: Path | str | None = None,
    units: tuple[str, ...] | None = None,
    all_units: bool = False,
    experiment_name: str | None = None,
) -> dict[str, Any]:
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    data_dir = root / "dataverse_files" / "CSV files"
    experiment = _create_experiment_context(root, experiment_name=experiment_name)
    data_out = experiment.data_dir
    output_dir = experiment.experiment_dir
    figure_dir = experiment.figure_dir
    table_dir = experiment.table_dir
    notebook_dir = experiment.notebook_dir
    for path in (data_out, figure_dir, table_dir, notebook_dir):
        path.mkdir(parents=True, exist_ok=True)

    unit_summary = summarize_units(data_dir)
    if all_units:
        selected_units = unit_summary["unit"].dropna().astype(str).tolist()
    elif units:
        selected_units = list(units)
    else:
        selected_units = representative_units(unit_summary, preferred=("A01", "G03"))
    if not units and not all_units and len(selected_units) < 2:
        raise RuntimeError("未找到满足 CIP 和完整率条件的 A/G 代表单元")
    if not selected_units:
        raise RuntimeError("未找到可用 RO 单元")
    available_units = set(unit_summary["unit"].astype(str))
    missing_units = [unit for unit in selected_units if unit not in available_units]
    if missing_units:
        raise RuntimeError(f"未找到指定 RO 单元: {', '.join(missing_units)}")

    save_column_mapping(data_out / "column_mapping.csv")
    unit_summary.to_csv(data_out / "unit_selection_summary.csv", index=False, encoding="utf-8")

    results: dict[str, Any] = {
        "experiment_id": experiment.experiment_id,
        "experiment_dir": str(experiment.experiment_dir.relative_to(root)),
        "selected_units": selected_units,
        "unit_summary": _df_records(unit_summary),
        "multistep_comparison": [],
        "units": {},
        "notes": [],
    }
    actual_end = pd.to_datetime(unit_summary["end_date"]).max().strftime("%Y-%m-%d")
    if actual_end != "2020-01-13":
        results["notes"].append(
            f"prompt 中写到数据结束于 2020-01-13；实际 CSV 结束日期为 {actual_end}。"
        )

    multistep_frames: list[pd.DataFrame] = []
    for unit in selected_units:
        raw = load_raw_unit(unit, data_dir)
        standardized_raw = standardize_columns(raw)
        cleaned = clean_unit_dataframe(raw, unit=unit)
        minimal = build_minimal_dataset(cleaned)
        minimal_path = data_out / f"minimal_dataset_{unit}.csv"
        minimal.to_csv(minimal_path, index=False, encoding="utf-8")
        model_df = minimal.copy()
        model_df["date"] = pd.to_datetime(model_df["date"])
        model_df = model_df.set_index("date").sort_index()

        quality = quality_report(standardized_raw, minimal)
        stage0_plot = _plot_stage0(model_df, unit, figure_dir)

        calibration = calibrate_mechanistic(model_df, train_fraction=0.7)
        ekf = run_ekf(model_df, calibration.params)
        split = int(len(model_df) * 0.7)
        validation = model_df.iloc[split:]
        ekf_metrics = regression_metrics(validation["s3sf"], ekf.predicted_s3sf.loc[validation.index])
        ekf_coverage = float(
            (
                (validation["s3sf"] - ekf.predicted_s3sf.loc[validation.index]).abs()
                <= 2.0 * np.sqrt(max(ekf.r_obs, 0.0))
            ).mean()
        )

        ml = evaluate_ml_gate(model_df, ekf.predicted_s3sf, model_df["s3sf"], train_fraction=0.7)
        features = build_residual_features(model_df)
        ml_correction = ml.model.predict(features)
        hybrid_pred = ekf.predicted_s3sf + ml_correction
        if not ml.passed_gate:
            hybrid_pred = ekf.predicted_s3sf.copy()
        hybrid_metrics = regression_metrics(validation["s3sf"], hybrid_pred.loc[validation.index])

        residuals = {
            "mechanistic_dw": durbin_watson(validation["s3sf"] - calibration.simulation.predicted_s3sf.loc[validation.index]),
            "ekf_dw": durbin_watson(validation["s3sf"] - ekf.predicted_s3sf.loc[validation.index]),
            "hybrid_dw": durbin_watson(validation["s3sf"] - hybrid_pred.loc[validation.index]),
        }
        rmse_improvement_ekf = _improvement(calibration.validation_metrics["rmse"], ekf_metrics["rmse"])
        rmse_improvement_hybrid = _improvement(ekf_metrics["rmse"], hybrid_metrics["rmse"])

        forecast = monte_carlo_forecast(model_df, calibration.params, ekf, ml.model, horizon=30, n_samples=100)
        retrospective = retrospective_cip_validation(model_df, calibration.params, ekf, ml.model, horizon=30)
        multistep_detail = compare_multistep_models(
            model_df,
            calibration.params,
            calibration.simulation.predicted_s3sf,
            calibration.simulation.R_f,
            calibration.simulation.R_rev,
            calibration.simulation.R_irrev,
            ekf,
            ml_model=ml.model,
            horizons=(1, 7, 14, 30),
            origin_step=7,
            use_known_future_inputs=True,
        )
        if not multistep_detail.empty:
            multistep_frames.append(multistep_detail.assign(unit=unit))
        unit_multistep_summary = _summarize_multistep(
            multistep_detail.assign(unit=unit),
            group_cols=("unit", "model", "horizon"),
        )

        plots = {
            "stage0": stage0_plot,
            "mechanistic": _plot_prediction(
                model_df,
                calibration.simulation.predicted_s3sf,
                unit,
                figure_dir,
                "mechanistic",
                "Mechanistic",
            ),
            "rf": _plot_resistance(model_df, calibration.simulation.R_f, ekf, unit, figure_dir),
            "ekf": _plot_prediction(model_df, ekf.predicted_s3sf, unit, figure_dir, "ekf", "Mechanistic+EKF"),
            "innovation": _plot_innovation(ekf, unit, figure_dir),
            "forecast": _plot_forecast(forecast, unit, figure_dir),
        }

        results["units"][unit] = {
            "minimal_dataset": str(minimal_path.relative_to(root)),
            "date_range": [model_df.index.min().strftime("%Y-%m-%d"), model_df.index.max().strftime("%Y-%m-%d")],
            "rows": int(len(model_df)),
            "quality": quality,
            "mechanistic": {
                "params": {
                    "R_m": calibration.params.R_m,
                    "alpha_rev": calibration.params.alpha_rev,
                    "alpha_irrev": calibration.params.alpha_irrev,
                    "gamma_rev": calibration.params.gamma_rev,
                    "k_cip_rev": calibration.params.k_cip_rev,
                    "k_cip_irrev": calibration.params.k_cip_irrev,
                    "beta": calibration.params.beta,
                    "k_cip": calibration.params.k_cip,
                    "weights": calibration.params.weights,
                    "pressure_weight": calibration.params.pressure_weight,
                    "age_weight": calibration.params.age_weight,
                    "initial_rev_fraction": calibration.params.initial_rev_fraction,
                },
                "train_metrics": calibration.train_metrics,
                "validation_metrics": calibration.validation_metrics,
                "optimizer_success": calibration.optimizer_success,
                "optimizer_message": calibration.optimizer_message,
                "physical_checks": calibration.physical_checks,
            },
            "ekf": {
                "q": ekf.q,
                "r_obs": ekf.r_obs,
                "validation_metrics": ekf_metrics,
                "rmse_improvement_vs_mechanistic": rmse_improvement_ekf,
                "innovation_2sigma_coverage": ekf_coverage,
                "rf_drop_after_cip": _cip_rf_drop(model_df, ekf.R_f),
            },
            "ml": {
                "passed_gate": ml.passed_gate,
                "reason": ml.reason,
                "residual_r2": ml.residual_r2,
                "ekf_rmse": ml.ekf_rmse,
                "hybrid_rmse": ml.hybrid_rmse,
                "rmse_improvement_vs_ekf": rmse_improvement_hybrid,
                "feature_importance": _df_records(ml.feature_importance),
            },
            "hybrid": {
                "validation_metrics": hybrid_metrics,
                "durbin_watson": residuals,
            },
            "prediction": {
                "warning_threshold": forecast.warning_threshold,
                "critical_threshold": forecast.critical_threshold,
                "ttt_summary": forecast.ttt_summary,
                "warning_level": forecast.warning_level,
                "retrospective": retrospective,
                "multistep_summary": _df_records(unit_multistep_summary),
            },
            "plots": {name: str(path.relative_to(root)) for name, path in plots.items()},
        }

    if multistep_frames:
        multistep_all = pd.concat(multistep_frames, ignore_index=True)
    else:
        multistep_all = pd.DataFrame()
    unit_multistep_path = table_dir / "unit_multistep_model_comparison.csv"
    all_multistep_path = table_dir / "all_units_multistep_model_comparison.csv"
    _summarize_multistep(multistep_all, group_cols=("unit", "model", "horizon")).to_csv(
        unit_multistep_path,
        index=False,
        encoding="utf-8",
    )
    all_multistep_summary = _summarize_multistep(multistep_all, group_cols=("model", "horizon"))
    all_multistep_summary.to_csv(all_multistep_path, index=False, encoding="utf-8")
    results["multistep_comparison"] = _df_records(all_multistep_summary)

    metrics_path = output_dir / "metrics.json"
    metrics_path.write_text(json.dumps(_jsonable(results), ensure_ascii=False, indent=2), encoding="utf-8")
    report_path = output_dir / "ro_validation_report.md"
    report_path.write_text(_render_report(results), encoding="utf-8")
    create_notebooks(root, notebook_dir=notebook_dir, metrics_path=metrics_path)
    _mirror_legacy_outputs(experiment)
    return results


def create_notebooks(
    root: Path | str | None = None,
    notebook_dir: Path | str | None = None,
    metrics_path: Path | str | None = None,
) -> None:
    import nbformat as nbf

    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    notebook_dir = Path(notebook_dir) if notebook_dir is not None else root / "notebooks"
    metrics_path = Path(metrics_path) if metrics_path is not None else root / "output" / "metrics.json"
    notebook_dir.mkdir(parents=True, exist_ok=True)
    notebooks = [
        (
            "00_data_exploration.ipynb",
            "第0阶段：数据预处理与最小数据集筛选",
            "显示单元筛选、最小数据集和原始数据质量统计。",
            "pd.DataFrame(metrics['unit_summary'])\n",
        ),
        (
            "01_mechanistic_model_ro.ipynb",
            "第1阶段：RO 机理模型",
            "查看纯机理模型参数、物理合理性检查和验证集指标。",
            "_unit_table(metrics, 'mechanistic', 'validation_metrics')\n",
        ),
        (
            "02_ekf_estimation.ipynb",
            "第2阶段：EKF 状态估计",
            "查看 EKF 噪声、验证集指标和相对纯机理模型的 RMSE 改善。",
            "_unit_table(metrics, 'ekf', 'validation_metrics')\n",
        ),
        (
            "03_ml_residual.ipynb",
            "第3阶段：机器学习残差修正",
            "查看 ML 门控结论、残差解释力和特征权重。",
            "_unit_table(metrics, 'ml')\n",
        ),
        (
            "04_prediction_report.ipynb",
            "第4阶段：预测与综合报告",
            "查看 TTT 预警、回顾验证和报告路径。",
            "_unit_table(metrics, 'prediction', 'ttt_summary')\n",
        ),
    ]
    setup_code = """
from pathlib import Path
import json
import sys
import pandas as pd

CURRENT = Path.cwd()
RUN_DIR = CURRENT.parent if CURRENT.name == "notebooks" else CURRENT
if RUN_DIR.parent.name == "experiments" and RUN_DIR.parent.parent.name == "output":
    ROOT = RUN_DIR.parent.parent.parent
else:
    ROOT = RUN_DIR
sys.path.insert(0, str(ROOT))
ARCHIVED_METRICS = Path(r"__ARCHIVED_METRICS__")
metrics_candidates = [ARCHIVED_METRICS, RUN_DIR / "metrics.json", ROOT / "output" / "metrics.json"]
metrics_path = next((path for path in metrics_candidates if path.exists()), metrics_candidates[-1])
if not metrics_path.exists():
    from src.run_ro_validation import run_pipeline
    generated = run_pipeline(ROOT)
    metrics_path = ROOT / generated["experiment_dir"] / "metrics.json"
metrics = json.loads(metrics_path.read_text(encoding="utf-8"))

def _unit_table(metrics, section, nested=None):
    rows = []
    for unit, data in metrics["units"].items():
        payload = data[section]
        if nested is not None:
            payload = payload[nested]
        row = {"unit": unit}
        if isinstance(payload, dict):
            row.update(payload)
        else:
            row[section] = payload
        rows.append(row)
    return pd.DataFrame(rows)
""".strip().replace("__ARCHIVED_METRICS__", str(metrics_path))
    for filename, title, description, code in notebooks:
        nb = nbf.v4.new_notebook()
        nb["cells"] = [
            nbf.v4.new_markdown_cell(f"# {title}\n\n{description}"),
            nbf.v4.new_code_cell(setup_code),
            nbf.v4.new_code_cell(code),
        ]
        nbf.write(nb, notebook_dir / filename)


def _plot_stage0(df: pd.DataFrame, unit: str, figure_dir: Path) -> Path:
    path = figure_dir / f"{unit}_00_s3sf_ndp_cip.png"
    fig, ax1 = plt.subplots(figsize=(11, 4.8))
    ax1.plot(df.index, df["s3sf"], color="#1f77b4", label="s3sf")
    cip = df["cip"] > 0
    ax1.scatter(df.index[cip], df.loc[cip, "s3sf"], color="#d62728", s=42, label="CIP")
    ax1.set_ylabel("s3sf")
    ax1.set_title(f"{unit} s3sf with NDP and CIP")
    ax2 = ax1.twinx()
    ax2.plot(df.index, df["stage_3_net_driving_press"], color="#2ca02c", alpha=0.55, label="NDP")
    ax2.set_ylabel("stage_3_net_driving_press")
    lines, labels = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines + lines2, labels + labels2, loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _plot_prediction(
    df: pd.DataFrame, prediction: pd.Series, unit: str, figure_dir: Path, suffix: str, title: str
) -> Path:
    path = figure_dir / f"{unit}_{suffix}_prediction.png"
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(df.index, df["s3sf"], label="Observed s3sf", color="#1f77b4")
    ax.plot(prediction.index, prediction, label=f"{title} prediction", color="#ff7f0e")
    split = df.index[int(len(df) * 0.7)]
    ax.axvline(split, color="#555555", linestyle="--", linewidth=1, label="Train/validation split")
    cip = df["cip"] > 0
    ax.scatter(df.index[cip], df.loc[cip, "s3sf"], color="#d62728", s=32, label="CIP")
    ax.set_title(f"{unit} {title}: predicted vs observed s3sf")
    ax.set_ylabel("s3sf")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _plot_resistance(df: pd.DataFrame, mech_rf: pd.Series, ekf, unit: str, figure_dir: Path) -> Path:
    path = figure_dir / f"{unit}_rf_state.png"
    fig, ax = plt.subplots(figsize=(11, 4.8))
    ax.plot(mech_rf.index, mech_rf, label="Mechanistic R_f", color="#9467bd")
    ax.plot(ekf.R_f.index, ekf.R_f, label="EKF R_f", color="#17becf")
    sigma = 2.0 * np.sqrt(np.maximum(ekf.P.to_numpy(dtype=float), 0.0))
    ax.fill_between(ekf.R_f.index, ekf.R_f - sigma, ekf.R_f + sigma, color="#17becf", alpha=0.18, label="EKF +/- 2 sigma")
    cip = df["cip"] > 0
    for x in df.index[cip]:
        ax.axvline(x, color="#d62728", alpha=0.35, linewidth=1)
    ax.set_title(f"{unit} fouling resistance state")
    ax.set_ylabel("R_f (relative)")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _plot_innovation(ekf, unit: str, figure_dir: Path) -> Path:
    path = figure_dir / f"{unit}_ekf_innovation.png"
    fig, ax = plt.subplots(figsize=(11, 3.6))
    ax.plot(ekf.innovation.index, ekf.innovation, color="#7f7f7f")
    ax.axhline(0, color="#333333", linewidth=1)
    ax.set_title(f"{unit} EKF innovation")
    ax.set_ylabel("obs - pred")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _plot_forecast(forecast, unit: str, figure_dir: Path) -> Path:
    path = figure_dir / f"{unit}_forecast_30d.png"
    fig, ax = plt.subplots(figsize=(8.5, 4.5))
    ax.plot(forecast.days, forecast.median, color="#1f77b4", label="Median")
    ax.fill_between(forecast.days, forecast.q10, forecast.q90, color="#1f77b4", alpha=0.18, label="10%-90%")
    ax.axhline(forecast.warning_threshold, color="#ffbf00", linestyle="--", label="Warning threshold")
    ax.axhline(forecast.critical_threshold, color="#d62728", linestyle="--", label="Critical threshold")
    ax.set_xlabel("Forecast day")
    ax.set_ylabel("s3sf")
    ax.set_title(f"{unit} 30-day forecast")
    ax.legend(loc="best")
    fig.tight_layout()
    fig.savefig(path, dpi=160)
    plt.close(fig)
    return path


def _render_report(results: dict[str, Any]) -> str:
    lines: list[str] = [
        "# RO 膜污染预测验证报告",
        "",
        "本报告按 prompt.md 的 5 个阶段生成，模型仅使用 RO 数据中已给出的 `stage_3_net_driving_press` 作为 NDP，不使用 TMP 代替。",
        "",
    ]
    if results["notes"]:
        lines.extend(["## 数据事实修正", ""])
        lines.extend([f"- {note}" for note in results["notes"]])
        lines.append("")

    lines.extend(["## 1. 数据摘要", ""])
    selected = "、".join(results["selected_units"])
    lines.append(f"代表单元：{selected}。选择依据为 A/G 两端列名差异、CIP 事件数和完整率。")
    lines.append("")
    lines.append("| 单元 | 时间范围 | 行数 | CIP 次数 | CIP 间隔(天) | 最小数据集 |")
    lines.append("| --- | --- | ---: | ---: | --- | --- |")
    for unit, data in results["units"].items():
        quality = data["quality"]
        intervals = quality["cip_intervals_days"]
        interval_text = ", ".join(str(x) for x in intervals) if intervals else "无"
        dataset_path = data["minimal_dataset"].replace("\\", "/")
        lines.append(
            f"| {unit} | {data['date_range'][0]} 至 {data['date_range'][1]} | {data['rows']} | "
            f"{quality['cip_count']} | {interval_text} | `{dataset_path}` |"
        )
    lines.append("")
    lines.append("| 单元 | 平均缺失率 | 最大缺失列 | 3σ异常值总数 | 异常值最多列 |")
    lines.append("| --- | ---: | --- | ---: | --- |")
    for unit, data in results["units"].items():
        quality = data["quality"]
        missing = quality["missing_rate"]
        outliers = quality["outlier_counts_3sigma"]
        max_missing_col = max(missing, key=lambda col: missing[col])
        max_outlier_col = max(outliers, key=lambda col: outliers[col])
        lines.append(
            f"| {unit} | {_pct(np.mean(list(missing.values())))} | "
            f"{max_missing_col} ({_pct(missing[max_missing_col])}) | "
            f"{sum(outliers.values())} | {max_outlier_col} ({outliers[max_outlier_col]}) |"
        )
    lines.append("")

    lines.extend(["## 2. 机理模型", ""])
    lines.append("| 单元 | R_m | alpha_rev | alpha_irrev | gamma_rev | k_cip_rev | k_cip_irrev | 权重(TOC,EC,浊度,pH) | 验证 RMSE | 验证 MAE | 验证 R² | 物理检查 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |")
    for unit, data in results["units"].items():
        mech = data["mechanistic"]
        params = mech["params"]
        metrics = mech["validation_metrics"]
        checks = mech["physical_checks"]
        check_text = (
            f"αrev>0={checks['alpha_rev_positive']}, αirrev≥0={checks['alpha_irrev_positive']}, "
            f"CIPrev≥CIPirrev={checks['cip_rev_ge_irrev']}, "
            f"日增≤5%Rm={checks['daily_growth_le_5pct_Rm']}"
        )
        weight_text = ", ".join(_fmt(x, 3) for x in params["weights"])
        lines.append(
            f"| {unit} | {_fmt(params['R_m'])} | {_fmt(params['alpha_rev'])} | "
            f"{_fmt(params['alpha_irrev'])} | {_fmt(params['gamma_rev'])} | "
            f"{_fmt(params['k_cip_rev'])} | {_fmt(params['k_cip_irrev'])} | "
            f"{weight_text} | {_fmt(metrics['rmse'])} | {_fmt(metrics['mae'])} | "
            f"{_fmt(metrics['r2'])} | {check_text} |"
        )
    lines.append("")
    lines.append("说明：`s3sf × tcf` 用于温度标准化，`R_rel=1/(s3sf×tcf)`，阻力分解为 `R_m + R_rev + R_irrev`；`R_rev` 表示可逆污染并允许自然恢复，`R_irrev` 表示慢速不可逆累积。")
    lines.append("")

    lines.extend(["## 3. EKF 性能", ""])
    lines.append("| 单元 | Q | R_obs | EKF RMSE | EKF R² | 相对纯机理 RMSE 改善 | 新息±2σ覆盖率 | CIP 后 R_f 是否下降 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |")
    for unit, data in results["units"].items():
        ekf = data["ekf"]
        metrics = ekf["validation_metrics"]
        lines.append(
            f"| {unit} | {_fmt(ekf['q'])} | {_fmt(ekf['r_obs'])} | {_fmt(metrics['rmse'])} | "
            f"{_fmt(metrics['r2'])} | {_pct(ekf['rmse_improvement_vs_mechanistic'])} | "
            f"{_pct(ekf['innovation_2sigma_coverage'])} | "
            f"{ekf['rf_drop_after_cip']} |"
        )
    lines.append("")

    lines.extend(["## 4. ML 项评估", ""])
    lines.append("| 单元 | 是否启用 | 门控原因 | 残差 R² | 相对 EKF RMSE 改善 | 主要特征 |")
    lines.append("| --- | --- | --- | ---: | ---: | --- |")
    for unit, data in results["units"].items():
        ml = data["ml"]
        top = ml["feature_importance"][:3]
        top_text = ", ".join(f"{r['feature']}={_fmt(r['coefficient'], 3)}" for r in top)
        lines.append(
            f"| {unit} | {ml['passed_gate']} | {ml['reason']} | {_fmt(ml['residual_r2'])} | "
            f"{_pct(ml['rmse_improvement_vs_ekf'])} | {top_text} |"
        )
    lines.append("")
    lines.append("门控未通过时，混合模型自动退回机理+EKF，避免在噪声上过拟合。")
    lines.append("")

    lines.extend(["## 4.1 三模型对比", ""])
    lines.append("| 单元 | 模型 | RMSE | MAE | R² | Durbin-Watson |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: |")
    for unit, data in results["units"].items():
        rows = [
            ("纯机理", data["mechanistic"]["validation_metrics"], data["hybrid"]["durbin_watson"]["mechanistic_dw"]),
            ("机理+EKF", data["ekf"]["validation_metrics"], data["hybrid"]["durbin_watson"]["ekf_dw"]),
            ("机理+EKF+ML", data["hybrid"]["validation_metrics"], data["hybrid"]["durbin_watson"]["hybrid_dw"]),
        ]
        for name, metrics, dw in rows:
            lines.append(
                f"| {unit} | {name} | {_fmt(metrics['rmse'])} | {_fmt(metrics['mae'])} | "
                f"{_fmt(metrics['r2'])} | {_fmt(dw)} |"
            )
    lines.append("")

    if results.get("multistep_comparison"):
        lines.extend(["## 4.2 长步长滚动预测", ""])
        lines.append("| 模型 | 步长 | RMSE | MAE | Bias | 样本数 |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for row in results["multistep_comparison"]:
            lines.append(
                f"| {row['model']} | {row['horizon']} | {_fmt(row['rmse'])} | "
                f"{_fmt(row['mae'])} | {_fmt(row['bias'])} | {row['n']} |"
            )
        lines.append("")

    lines.extend(["## 5. 预测能力", ""])
    lines.append("| 单元 | 当前预警 | 黄色阈值 | 红色阈值 | TTT 黄色中位数 | TTT 红色中位数 | CIP 命中率 | 误报率 | 提前量中位数 |")
    lines.append("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for unit, data in results["units"].items():
        pred = data["prediction"]
        ttt = pred["ttt_summary"]
        retro = pred["retrospective"]
        lines.append(
            f"| {unit} | {pred['warning_level']} | {_fmt(pred['warning_threshold'])} | {_fmt(pred['critical_threshold'])} | "
            f"{_fmt(ttt['warning_median_days'])} | {_fmt(ttt['critical_median_days'])} | "
            f"{_pct(retro['hit_rate'])} | {_pct(retro['false_alarm_rate'])} | {_fmt(retro['median_lead_time_days'])} |"
        )
    lines.append("")

    lines.extend(["## 6. RO→MBR 迁移分析", ""])
    lines.append("- 可迁移部分：达西定律/阻力状态框架、EKF 的预测-更新结构、残差 ML 的物理符号约束方法。")
    lines.append("- 需要修改部分：驱动力从 NDP 改为 TMP；污染源从 TOC/EC/浊度/pH 改为 SMP、EPS、MLSS 等；清洗模式从低频 CIP 改为维护清洗、反洗、松弛和空气冲刷；运行模式从连续 RO 改为 MBR 的间歇过滤。")
    lines.append("- 数据差距：MBR 迁移需要 MLSS、SMP/EPS、DO、ORP、曝气/冲刷空气流量、反洗和维护清洗日志等 RO 数据集中不存在的变量。")
    lines.append("")

    lines.extend(["## 7. 关键图表", ""])
    for unit, data in results["units"].items():
        lines.append(f"### {unit}")
        for name, rel_path in data["plots"].items():
            plot_path = rel_path.replace("\\", "/")
            lines.append(f"- {name}: ![]({plot_path})")
        lines.append("")
    return "\n".join(lines)


def _summarize_multistep(
    comparison: pd.DataFrame,
    group_cols: tuple[str, ...] = ("model", "horizon"),
) -> pd.DataFrame:
    columns = [*group_cols, "n", "rmse", "mae", "bias"]
    if comparison.empty:
        return pd.DataFrame(columns=columns)

    required = set(group_cols) | {"squared_error", "abs_error", "error"}
    if not required.issubset(comparison.columns):
        return pd.DataFrame(columns=columns)

    rows: list[dict[str, Any]] = []
    for keys, group in comparison.groupby(list(group_cols), dropna=False):
        if not isinstance(keys, tuple):
            keys = (keys,)
        squared = pd.to_numeric(group["squared_error"], errors="coerce")
        absolute = pd.to_numeric(group["abs_error"], errors="coerce")
        error = pd.to_numeric(group["error"], errors="coerce")
        valid = squared.notna() & absolute.notna() & error.notna()
        if not valid.any():
            continue
        row = {col: value for col, value in zip(group_cols, keys, strict=True)}
        row.update(
            {
                "n": int(valid.sum()),
                "rmse": float(np.sqrt(squared[valid].mean())),
                "mae": float(absolute[valid].mean()),
                "bias": float(error[valid].mean()),
            }
        )
        rows.append(row)
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns).sort_values(list(group_cols)).reset_index(drop=True)


def _df_records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [_jsonable(record) for record in df.to_dict(orient="records")]


def _jsonable(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, (np.bool_,)):
        return bool(value)
    if isinstance(value, (pd.Timestamp,)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def _improvement(before: float, after: float) -> float:
    if not np.isfinite(before) or before <= 0 or not np.isfinite(after):
        return float("nan")
    return float((before - after) / before)


def _cip_rf_drop(df: pd.DataFrame, rf: pd.Series) -> bool:
    cip_positions = np.flatnonzero(pd.to_numeric(df.get("cip", 0), errors="coerce").fillna(0).to_numpy() > 0)
    drops: list[bool] = []
    for idx in cip_positions:
        if idx + 3 < len(rf):
            drops.append(bool(rf.iloc[idx + 3] <= rf.iloc[idx]))
    return bool(drops and sum(drops) >= max(1, len(drops) // 2))


def _fmt(value: Any, digits: int = 4) -> str:
    if value is None:
        return "NA"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not np.isfinite(number):
        return "NA"
    return f"{number:.{digits}g}"


def _pct(value: Any) -> str:
    if value is None:
        return "NA"
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if not np.isfinite(number):
        return "NA"
    return f"{number:.1%}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="运行 RO 膜污染预测验证流程")
    parser.add_argument("root", nargs="?", help="项目根目录，默认使用当前包所在项目")
    parser.add_argument("--experiment-name", help="实验名称，会追加到本次输出子目录名")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--units", nargs="+", help="仅运行指定 RO 单元，例如 A01 G03")
    group.add_argument("--all-units", action="store_true", help="运行数据目录中的全部 RO 单元")
    args = parser.parse_args(argv)

    root = Path(args.root) if args.root else Path(__file__).resolve().parents[1]
    results = run_pipeline(
        root,
        units=tuple(args.units) if args.units else None,
        all_units=bool(args.all_units),
        experiment_name=args.experiment_name,
    )
    print(f"Generated report: {root / 'output' / 'ro_validation_report.md'}")
    print(f"Experiment: {results['experiment_id']}")
    print(f"Experiment dir: {root / results['experiment_dir']}")
    print(f"Selected units: {', '.join(results['selected_units'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
