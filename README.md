# RO 膜污染预测验证项目

## 运行环境

- Python 3.10 或更高版本
- PowerShell 中建议先切换到 UTF-8，避免中文路径显示乱码

## 安装依赖

```powershell
cd "C:\Users\59790\Desktop\膜污染预测（机理+数据驱动）\Membrane Fouling Prediction"
chcp 65001
python -m pip install -r requirements.txt
```

如果当前环境没有 `xgboost`，项目仍可运行；残差 ML 的主路径使用 `scipy.optimize.lsq_linear`，XGBoost 只作为可选复杂模型。

## 一键生成结果

```powershell
cd "C:\Users\59790\Desktop\膜污染预测（机理+数据驱动）\Membrane Fouling Prediction"
chcp 65001
$env:PYTHONIOENCODING="utf-8"
python -m src.run_ro_validation
```

运行完成后会刷新：

- `data/minimal_dataset_A01.csv`
- `data/minimal_dataset_G03.csv`
- `data/column_mapping.csv`
- `output/metrics.json`
- `output/ro_validation_report.md`
- `output/figures/*.png`
- `notebooks/*.ipynb`

## 运行测试

```powershell
cd "C:\Users\59790\Desktop\膜污染预测（机理+数据驱动）\Membrane Fouling Prediction"
chcp 65001
pytest -q
```

## 查看效果

1. 打开 `output/ro_validation_report.md` 查看综合报告。
2. 打开 `output/figures/` 查看各阶段关键图表。
3. 用 Jupyter / VS Code 打开 `notebooks/00_data_exploration.ipynb` 到 `04_prediction_report.ipynb`，按顺序运行查看阶段结果。

