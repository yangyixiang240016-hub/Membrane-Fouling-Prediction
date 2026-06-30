from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


COLUMN_MAPPING: dict[str, str] = {
    "feed_press_stage_1": "feed_psi",
    "conc_press": "conc_psi",
    "perm_press_unit": "perm_psi",
    "perm_flow_stage_2": "stage_2_flow",
    "perm_flow_stage_3": "stage_3_flow",
    "stage_3_d_p": "x3rd_pass_dp",
}

MINIMAL_COLUMNS: list[str] = [
    "date",
    "s3sf",
    "stage_1_sf",
    "stage_2_sf",
    "stage_3_net_driving_press",
    "stage_3_flux",
    "stage_3_ndelta_p",
    "stage_3_npc",
    "pf",
    "ff",
    "conc_flow",
    "temp_c",
    "tcf",
    "perm_ec",
    "conc_ec",
    "ph",
    "turb",
    "rof_toc_avg",
    "rop_toc_avg",
    "ec",
    "percent_toc_removal",
    "percent_ec_removal",
    "cip",
    "dss",
    "days_since_replacement",
]


@dataclass(frozen=True)
class UnitSummary:
    unit: str
    rows: int
    columns: int
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    completeness: float
    cip_count: int
    path: Path


def standardize_columns(df: pd.DataFrame) -> pd.DataFrame:
    """统一 F-G 系列与 A-E 系列之间的列名差异。"""
    renamed = df.copy()
    active_mapping = {src: dst for src, dst in COLUMN_MAPPING.items() if src in renamed.columns}
    renamed = renamed.rename(columns=active_mapping)
    duplicated = renamed.columns[renamed.columns.duplicated()].unique()
    for col in duplicated:
        same_name = renamed.loc[:, renamed.columns == col]
        renamed[col] = same_name.bfill(axis=1).iloc[:, 0]
    return renamed.loc[:, ~renamed.columns.duplicated()]


def load_raw_unit(unit: str, data_dir: Path | str) -> pd.DataFrame:
    path = Path(data_dir) / f"orange_county_ro_{unit}.csv"
    return pd.read_csv(path, encoding="utf-8")


def clean_unit_dataframe(df: pd.DataFrame, unit: str | None = None) -> pd.DataFrame:
    """清洗单个 RO 单元数据：日期索引、CIP 填 0，其余列前向填充。"""
    cleaned = standardize_columns(df)
    if "Unnamed: 0" in cleaned.columns:
        cleaned = cleaned.drop(columns=["Unnamed: 0"])
    if "date" not in cleaned.columns:
        raise ValueError("输入数据缺少 date 列")

    cleaned = cleaned.copy()
    cleaned["date"] = pd.to_datetime(cleaned["date"], errors="coerce")
    cleaned = cleaned.dropna(subset=["date"]).sort_values("date")
    cleaned = cleaned.set_index("date")
    cleaned.index.name = "date"

    for col in cleaned.columns:
        if col == "unit":
            continue
        if cleaned[col].dtype == object:
            try:
                cleaned[col] = pd.to_numeric(cleaned[col], errors="raise")
            except (TypeError, ValueError):
                pass

    if "cip" in cleaned.columns:
        cleaned["cip"] = pd.to_numeric(cleaned["cip"], errors="coerce").fillna(0).astype(int)

    non_cip_columns = [col for col in cleaned.columns if col != "cip"]
    cleaned[non_cip_columns] = cleaned[non_cip_columns].ffill().bfill()
    if unit is not None:
        cleaned.attrs["unit"] = unit
    return cleaned


def load_unit(unit: str, data_dir: Path | str) -> pd.DataFrame:
    return clean_unit_dataframe(load_raw_unit(unit, data_dir), unit=unit)


def build_minimal_dataset(df: pd.DataFrame) -> pd.DataFrame:
    """输出 prompt 指定的 25 列最小数据集，保留 date 为普通列。"""
    if isinstance(df.index, pd.DatetimeIndex):
        with_date = df.reset_index()
    else:
        with_date = df.copy()
    missing = [col for col in MINIMAL_COLUMNS if col not in with_date.columns]
    if missing:
        raise ValueError(f"最小数据集缺少必要列: {missing}")
    return with_date.loc[:, MINIMAL_COLUMNS].copy()


def save_column_mapping(path: Path | str) -> pd.DataFrame:
    rows = [
        {
            "concept": "进水压力",
            "ae_column": "feed_psi",
            "fg_column": "feed_press_stage_1",
            "standard_column": "feed_psi",
        },
        {
            "concept": "浓缩液压力",
            "ae_column": "conc_psi",
            "fg_column": "conc_press",
            "standard_column": "conc_psi",
        },
        {
            "concept": "渗透液压力",
            "ae_column": "perm_psi",
            "fg_column": "perm_press_unit",
            "standard_column": "perm_psi",
        },
        {
            "concept": "第二段流量",
            "ae_column": "stage_2_flow",
            "fg_column": "perm_flow_stage_2",
            "standard_column": "stage_2_flow",
        },
        {
            "concept": "第三段流量",
            "ae_column": "stage_3_flow",
            "fg_column": "perm_flow_stage_3",
            "standard_column": "stage_3_flow",
        },
        {
            "concept": "第三段差压",
            "ae_column": "x3rd_pass_dp",
            "fg_column": "stage_3_d_p",
            "standard_column": "x3rd_pass_dp",
        },
        {
            "concept": "第一段比通量",
            "ae_column": "stage_1_sf",
            "fg_column": "stage_1_sf",
            "standard_column": "stage_1_sf",
        },
        {
            "concept": "第三段比通量",
            "ae_column": "s3sf",
            "fg_column": "s3sf",
            "standard_column": "s3sf",
        },
        {
            "concept": "净驱动压力",
            "ae_column": "stage_3_net_driving_press",
            "fg_column": "stage_3_net_driving_press",
            "standard_column": "stage_3_net_driving_press",
        },
        {
            "concept": "CIP 标记",
            "ae_column": "cip",
            "fg_column": "cip",
            "standard_column": "cip",
        },
    ]
    mapping = pd.DataFrame(rows)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    mapping.to_csv(out, index=False, encoding="utf-8")
    return mapping


def summarize_units(data_dir: Path | str) -> pd.DataFrame:
    records: list[UnitSummary] = []
    for path in sorted(Path(data_dir).glob("orange_county_ro_*.csv")):
        unit = path.stem.replace("orange_county_ro_", "")
        raw = pd.read_csv(path, encoding="utf-8")
        date = pd.to_datetime(raw["date"], errors="coerce")
        cip = pd.to_numeric(raw.get("cip", 0), errors="coerce").fillna(0)
        records.append(
            UnitSummary(
                unit=unit,
                rows=len(raw),
                columns=len(raw.columns),
                start_date=date.min(),
                end_date=date.max(),
                completeness=float(1.0 - raw.isna().mean().mean()),
                cip_count=int(cip.sum()),
                path=path,
            )
        )
    return pd.DataFrame([r.__dict__ for r in records])


def representative_units(summary: pd.DataFrame, preferred: Iterable[str] = ("A01", "G03")) -> list[str]:
    chosen: list[str] = []
    for unit in preferred:
        row = summary.loc[summary["unit"] == unit]
        if not row.empty and row["cip_count"].iloc[0] >= 1 and row["completeness"].iloc[0] > 0.9:
            chosen.append(unit)
    if len(chosen) == 2:
        return chosen

    eligible = summary[(summary["cip_count"] >= 1) & (summary["completeness"] > 0.9)].copy()
    for prefix in ("A", "G"):
        candidates = eligible[eligible["unit"].str.startswith(prefix)].sort_values(
            ["completeness", "cip_count"], ascending=False
        )
        if not candidates.empty:
            unit = candidates["unit"].iloc[0]
            if unit not in chosen:
                chosen.append(unit)
    return chosen[:2]


def quality_report(raw_df: pd.DataFrame, cleaned_minimal: pd.DataFrame) -> dict[str, object]:
    minimal_columns = [col for col in MINIMAL_COLUMNS if col in raw_df.columns or col == "date"]
    raw_for_missing = raw_df.copy()
    if "date" in raw_for_missing.columns:
        raw_for_missing["date"] = pd.to_datetime(raw_for_missing["date"], errors="coerce")

    missing_rate = raw_for_missing.reindex(columns=minimal_columns).isna().mean().to_dict()
    numeric = cleaned_minimal.drop(columns=["date"], errors="ignore").apply(pd.to_numeric, errors="coerce")
    zscores = numeric.apply(_zscore, axis=0)
    outlier_counts = (zscores.abs() > 3.0).sum().astype(int).to_dict()

    cip_dates = pd.to_datetime(cleaned_minimal.loc[cleaned_minimal["cip"] > 0, "date"])
    intervals = cip_dates.diff().dt.days.dropna().astype(int).tolist()
    return {
        "missing_rate": missing_rate,
        "outlier_counts_3sigma": outlier_counts,
        "cip_count": int((cleaned_minimal["cip"] > 0).sum()),
        "cip_dates": [d.strftime("%Y-%m-%d") for d in cip_dates],
        "cip_intervals_days": intervals,
    }


def _zscore(series: pd.Series) -> pd.Series:
    std = series.std(ddof=0)
    if not np.isfinite(std) or std == 0:
        return pd.Series(np.zeros(len(series)), index=series.index)
    return (series - series.mean()) / std
