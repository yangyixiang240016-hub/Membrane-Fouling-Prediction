# RO 膜污染预测验证报告

本报告按 prompt.md 的 5 个阶段生成，模型仅使用 RO 数据中已给出的 `stage_3_net_driving_press` 作为 NDP，不使用 TMP 代替。

## 数据事实修正

- prompt 中写到数据结束于 2020-01-13；实际 CSV 结束日期为 2021-01-13。

## 1. 数据摘要

代表单元：A01、G03。选择依据为 A/G 两端列名差异、CIP 事件数和完整率。

| 单元 | 时间范围 | 行数 | CIP 次数 | CIP 间隔(天) | 最小数据集 |
| --- | --- | ---: | ---: | --- | --- |
| A01 | 2019-01-01 至 2021-01-13 | 744 | 3 | 203, 107 | `data/minimal_dataset_A01.csv` |
| G03 | 2019-01-01 至 2021-01-13 | 744 | 3 | 270, 208 | `data/minimal_dataset_G03.csv` |

| 单元 | 平均缺失率 | 最大缺失列 | 3σ异常值总数 | 异常值最多列 |
| --- | ---: | --- | ---: | --- |
| A01 | 2.4% | s3sf (3.4%) | 130 | ph (19) |
| G03 | 3.0% | s3sf (4.4%) | 127 | pf (23) |

## 2. 机理模型

| 单元 | R_m | beta | k_cip | 权重(TOC,EC,浊度,pH) | 验证 RMSE | 验证 MAE | 验证 R² | 物理检查 |
| --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| A01 | 9.439 | 0.2389 | 0.3952 | 0.558, 0, 0.162, 0.279 | 0.02277 | 0.01954 | -0.389 | β>0=True, k_cip>0=True, 日增≤5%Rm=True |
| G03 | 7.392 | 1.011 | 0.9615 | 0, 0, 0.53, 0.47 | 0.04249 | 0.03541 | -1.781 | β>0=True, k_cip>0=True, 日增≤5%Rm=True |

说明：`s3sf × tcf` 用于温度标准化，`R_rel=1/(s3sf×tcf)`，阻力分解为 `R_m + R_f`，未引入 MBR 的可逆滤饼层。

## 3. EKF 性能

| 单元 | Q | R_obs | EKF RMSE | EKF R² | 相对纯机理 RMSE 改善 | 新息±2σ覆盖率 | CIP 后 R_f 是否下降 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A01 | 0.9441 | 4.891e-06 | 0.006098 | 0.9003 | 73.2% | 90.2% | True |
| G03 | 0.6899 | 8.515e-06 | 0.006772 | 0.9294 | 84.1% | 98.2% | True |

## 4. ML 项评估

| 单元 | 是否启用 | 门控原因 | 残差 R² | 相对 EKF RMSE 改善 | 主要特征 |
| --- | --- | --- | ---: | ---: | --- |
| A01 | False | 残差解释力 0.000 < 0.20；RMSE 改善 0.2% < 5% | 3.965e-06 | 0.0% | pH_deviation_norm=0.000485, membrane_age_norm=0.00046, dss_norm=0.000137 |
| G03 | False | 残差解释力 -0.098 < 0.20；RMSE 改善 -3.8% < 5% | -0.0982 | 0.0% | EC_norm=0.00496, dss_norm=0.00358, turbidity_norm=0.00208 |

门控未通过时，混合模型自动退回机理+EKF，避免在噪声上过拟合。

## 4.1 三模型对比

| 单元 | 模型 | RMSE | MAE | R² | Durbin-Watson |
| --- | --- | ---: | ---: | ---: | ---: |
| A01 | 纯机理 | 0.02277 | 0.01954 | -0.389 | 0.05963 |
| A01 | 机理+EKF | 0.006098 | 0.002199 | 0.9003 | 1.753 |
| A01 | 机理+EKF+ML | 0.006098 | 0.002199 | 0.9003 | 1.753 |
| G03 | 纯机理 | 0.04249 | 0.03541 | -1.781 | 0.04058 |
| G03 | 机理+EKF | 0.006772 | 0.002317 | 0.9294 | 2.269 |
| G03 | 机理+EKF+ML | 0.006772 | 0.002317 | 0.9294 | 2.269 |

## 5. 预测能力

| 单元 | 当前预警 | 黄色阈值 | 红色阈值 | TTT 黄色中位数 | TTT 红色中位数 | CIP 命中率 | 误报率 | 提前量中位数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A01 | red | 0.0695 | 0.05957 | 1 | 1 | 100.0% | 100.0% | 29 |
| G03 | red | 0.08679 | 0.0744 | 1 | 1 | 100.0% | 100.0% | 29 |

## 6. RO→MBR 迁移分析

- 可迁移部分：达西定律/阻力状态框架、EKF 的预测-更新结构、残差 ML 的物理符号约束方法。
- 需要修改部分：驱动力从 NDP 改为 TMP；污染源从 TOC/EC/浊度/pH 改为 SMP、EPS、MLSS 等；清洗模式从低频 CIP 改为维护清洗、反洗、松弛和空气冲刷；运行模式从连续 RO 改为 MBR 的间歇过滤。
- 数据差距：MBR 迁移需要 MLSS、SMP/EPS、DO、ORP、曝气/冲刷空气流量、反洗和维护清洗日志等 RO 数据集中不存在的变量。

## 7. 关键图表

### A01
- stage0: ![](output/figures/A01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/figures/A01_mechanistic_prediction.png)
- rf: ![](output/figures/A01_rf_state.png)
- ekf: ![](output/figures/A01_ekf_prediction.png)
- innovation: ![](output/figures/A01_ekf_innovation.png)
- forecast: ![](output/figures/A01_forecast_30d.png)

### G03
- stage0: ![](output/figures/G03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/figures/G03_mechanistic_prediction.png)
- rf: ![](output/figures/G03_rf_state.png)
- ekf: ![](output/figures/G03_ekf_prediction.png)
- innovation: ![](output/figures/G03_ekf_innovation.png)
- forecast: ![](output/figures/G03_forecast_30d.png)
