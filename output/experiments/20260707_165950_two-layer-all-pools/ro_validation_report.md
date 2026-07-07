# RO 膜污染预测验证报告

本报告按 prompt.md 的 5 个阶段生成，模型仅使用 RO 数据中已给出的 `stage_3_net_driving_press` 作为 NDP，不使用 TMP 代替。

## 数据事实修正

- prompt 中写到数据结束于 2020-01-13；实际 CSV 结束日期为 2021-01-13。

## 1. 数据摘要

代表单元：A01、A02、A03、B01、B02、B03、C01、C02、C03、D01、D02、D03、E01、E02、E03、F01、F02、F03、G01、G02、G03。选择依据为 A/G 两端列名差异、CIP 事件数和完整率。

| 单元 | 时间范围 | 行数 | CIP 次数 | CIP 间隔(天) | 最小数据集 |
| --- | --- | ---: | ---: | --- | --- |
| A01 | 2019-01-01 至 2021-01-13 | 744 | 3 | 203, 107 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_A01.csv` |
| A02 | 2019-01-01 至 2021-01-13 | 744 | 3 | 210, 151 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_A02.csv` |
| A03 | 2019-01-01 至 2021-01-13 | 744 | 3 | 225, 147 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_A03.csv` |
| B01 | 2019-01-01 至 2021-01-13 | 744 | 4 | 194, 179, 85 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_B01.csv` |
| B02 | 2019-01-01 至 2021-01-13 | 744 | 2 | 196 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_B02.csv` |
| B03 | 2019-01-01 至 2021-01-13 | 744 | 3 | 104, 190 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_B03.csv` |
| C01 | 2019-01-01 至 2021-01-13 | 744 | 4 | 162, 188, 123 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_C01.csv` |
| C02 | 2019-01-01 至 2021-01-13 | 744 | 3 | 185, 135 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_C02.csv` |
| C03 | 2019-01-01 至 2021-01-13 | 744 | 4 | 106, 139, 119 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_C03.csv` |
| D01 | 2019-01-01 至 2021-01-13 | 744 | 4 | 127, 129, 135 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_D01.csv` |
| D02 | 2019-01-01 至 2021-01-13 | 744 | 4 | 170, 133, 124 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_D02.csv` |
| D03 | 2019-01-01 至 2021-01-13 | 744 | 4 | 244, 90, 146 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_D03.csv` |
| E01 | 2019-01-01 至 2021-01-13 | 744 | 3 | 152, 95 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_E01.csv` |
| E02 | 2019-01-01 至 2021-01-13 | 744 | 3 | 118, 194 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_E02.csv` |
| E03 | 2019-01-01 至 2021-01-13 | 744 | 4 | 131, 132, 98 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_E03.csv` |
| F01 | 2019-01-01 至 2021-01-13 | 744 | 3 | 195, 186 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_F01.csv` |
| F02 | 2019-01-01 至 2021-01-13 | 744 | 4 | 277, 207, 60 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_F02.csv` |
| F03 | 2019-01-01 至 2021-01-13 | 744 | 3 | 280, 207 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_F03.csv` |
| G01 | 2019-01-01 至 2021-01-13 | 744 | 3 | 264, 208 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_G01.csv` |
| G02 | 2019-01-01 至 2021-01-13 | 744 | 4 | 177, 189, 180 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_G02.csv` |
| G03 | 2019-01-01 至 2021-01-13 | 744 | 3 | 270, 208 | `output/experiments/20260707_165950_two-layer-all-pools/data/minimal_dataset_G03.csv` |

| 单元 | 平均缺失率 | 最大缺失列 | 3σ异常值总数 | 异常值最多列 |
| --- | ---: | --- | ---: | --- |
| A01 | 2.4% | s3sf (3.4%) | 130 | ph (19) |
| A02 | 3.0% | s3sf (4.4%) | 167 | stage_3_npc (31) |
| A03 | 6.5% | s3sf (11.3%) | 100 | ph (19) |
| B01 | 3.1% | s3sf (4.7%) | 114 | ph (19) |
| B02 | 8.9% | s3sf (15.9%) | 105 | ph (19) |
| B03 | 10.4% | s3sf (18.7%) | 102 | ph (19) |
| C01 | 4.3% | s3sf (6.9%) | 133 | ph (19) |
| C02 | 3.3% | s3sf (5.1%) | 125 | ph (19) |
| C03 | 6.1% | s3sf (10.3%) | 102 | ph (19) |
| D01 | 3.1% | s3sf (4.7%) | 129 | stage_3_npc (20) |
| D02 | 2.6% | s3sf (3.8%) | 126 | ph (19) |
| D03 | 6.6% | s3sf (11.3%) | 140 | pf (20) |
| E01 | 5.6% | s3sf (9.4%) | 117 | ph (19) |
| E02 | 4.3% | s3sf (7.0%) | 149 | pf (24) |
| E03 | 8.0% | s3sf (14.0%) | 172 | pf (26) |
| F01 | 2.8% | s3sf (4.0%) | 73 | ph (19) |
| F02 | 2.4% | s3sf (3.4%) | 94 | ph (19) |
| F03 | 2.4% | s3sf (3.4%) | 134 | pf (22) |
| G01 | 2.2% | s3sf (2.8%) | 94 | ph (19) |
| G02 | 8.4% | s3sf (14.9%) | 75 | ph (19) |
| G03 | 3.0% | s3sf (4.4%) | 127 | pf (23) |

## 2. 机理模型

| 单元 | R_m | alpha_rev | alpha_irrev | gamma_rev | k_cip_rev | k_cip_irrev | 权重(TOC,EC,浊度,pH) | 验证 RMSE | 验证 MAE | 验证 R² | 物理检查 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |
| A01 | 9.254 | 0.1749 | 0.03978 | 0 | 0.3034 | 0.1992 | 0.695, 0, 0.0342, 0.271 | 0.01886 | 0.01568 | 0.04644 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| A02 | 9.708 | 0.1732 | 0 | 0.0003135 | 0.4891 | 0.2041 | 0.119, 0.361, 0.289, 0.232 | 0.0109 | 0.008614 | 0.07041 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| A03 | 9.105 | 0.1377 | 0.05791 | 0 | 0.4004 | 0.05526 | 0.258, 0.243, 0.245, 0.254 | 0.009245 | 0.007679 | 0.1687 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| B01 | 7.977 | 0.6799 | 0.1135 | 0 | 0.5683 | 0.3451 | 0, 1, 0, 0 | 0.02454 | 0.01939 | 0.4087 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| B02 | 7.778 | 0.01922 | 0.002413 | 0 | 0.5011 | 0.3662 | 0.164, 0.232, 0.348, 0.256 | 0.01611 | 0.01495 | -1.402 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| B03 | 0.9825 | 0.3686 | 0.05855 | 0 | 0.3645 | 0.02874 | 0, 0.999, 0.000988, 0 | 0.01416 | 0.01137 | -0.754 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| C01 | 12.46 | 0.1187 | 0.03623 | 0 | 0.01994 | 0.005529 | 0.338, 0.309, 0.111, 0.242 | 0.05513 | 0.04323 | -1.16 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| C02 | 9.838 | 0.7431 | 0.3972 | 0 | 0.761 | 0.1747 | 0.415, 0.321, 0.0373, 0.227 | 0.03083 | 0.02501 | -2.946 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| C03 | 9.785 | 0.2369 | 0 | 0 | 0.5855 | 0 | 0, 1, 0, 0 | 0.01068 | 0.009298 | -1.028 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| D01 | 9.44 | 0.5912 | 0.4841 | 0 | 0.3786 | 0.2501 | 1, 0, 0, 0 | 0.03319 | 0.02965 | -0.2751 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| D02 | 10.98 | 0.3329 | 0.1385 | 0 | 0.2248 | 0.06732 | 0.387, 0.343, 0.0383, 0.231 | 0.03192 | 0.02848 | -0.4355 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| D03 | 10.95 | 0.2849 | 0.02902 | 0 | 0.4979 | 0.1764 | 0, 0.942, 0.0575, 0 | 0.02537 | 0.02172 | -5.541 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| E01 | 10.69 | 0.5308 | 0.2624 | 0 | 0.2632 | 0.01424 | 0.388, 0.345, 0.0337, 0.233 | 0.04835 | 0.048 | -63.57 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| E02 | 9.997 | 0.3828 | 0.03116 | 0 | 0.4534 | 0.422 | 0, 0.562, 0.203, 0.235 | 0.01847 | 0.01502 | -0.4748 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| E03 | 1.087 | 0.1786 | 2.256e-05 | 0 | 0.233 | 3.018e-07 | 0, 1, 0, 0 | 0.02953 | 0.02683 | -12.91 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| F01 | 0.7728 | 0.7102 | 0.6073 | 0 | 0.5881 | 0.2578 | 0.00534, 0.995, 0, 0 | 0.04976 | 0.04671 | -2.155 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=False |
| F02 | 1.373 | 0.3182 | 0.1721 | 0 | 0.5098 | 0.2047 | 0, 0.534, 0, 0.466 | 0.03819 | 0.03016 | -0.8233 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| F03 | 6.33 | 0.219 | 0 | 0.002729 | 0.5266 | 0.1628 | 0, 0.642, 0.358, 0 | 0.02077 | 0.01799 | -1.622 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |
| G01 | 0.7318 | 0.5192 | 0 | 0 | 0.6524 | 0.3577 | 0, 1, 0, 0 | 0.06857 | 0.055 | -5.997 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=False |
| G02 | 0.7762 | 0.4291 | 0.4206 | 0 | 0.4042 | 0.3454 | 0.499, 0.501, 0, 0 | 0.04643 | 0.04505 | -5.579 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=False |
| G03 | 1.283 | 0.3414 | 0.3414 | 0 | 0.3456 | 0.3456 | 0, 0.51, 0.49, 0 | 0.0313 | 0.02559 | -0.5089 | αrev>0=True, αirrev≥0=True, CIPrev≥CIPirrev=True, 日增≤5%Rm=True |

说明：`s3sf × tcf` 用于温度标准化，`R_rel=1/(s3sf×tcf)`，阻力分解为 `R_m + R_rev + R_irrev`；`R_rev` 表示可逆污染并允许自然恢复，`R_irrev` 表示慢速不可逆累积。

## 3. EKF 性能

| 单元 | Q | R_obs | EKF RMSE | EKF R² | 相对纯机理 RMSE 改善 | 新息±2σ覆盖率 | CIP 后 R_f 是否下降 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A01 | 0.9441 | 4.891e-06 | 0.006135 | 0.8991 | 67.5% | 90.6% | True |
| A02 | 0.1581 | 6.168e-06 | 0.006508 | 0.6683 | 40.3% | 95.1% | True |
| A03 | 0.1428 | 3.715e-06 | 0.003979 | 0.846 | 57.0% | 91.1% | True |
| B01 | 3.341 | 1.062e-05 | 0.00916 | 0.9176 | 62.7% | 92.0% | False |
| B02 | 0.08338 | 2.471e-06 | 0.003397 | 0.8932 | 78.9% | 89.3% | True |
| B03 | 0.4502 | 2.039e-06 | 0.004842 | 0.7949 | 65.8% | 89.3% | False |
| C01 | 86.92 | 8.272e-06 | 0.0134 | 0.8723 | 75.7% | 57.1% | True |
| C02 | 4.426 | 3.17e-06 | 0.003402 | 0.9519 | 89.0% | 93.8% | True |
| C03 | 0.4276 | 2.178e-06 | 0.003605 | 0.7691 | 66.3% | 90.6% | True |
| D01 | 7.03 | 4.019e-06 | 0.004759 | 0.9738 | 85.7% | 91.1% | True |
| D02 | 11.83 | 3.932e-06 | 0.005303 | 0.9604 | 83.4% | 90.2% | False |
| D03 | 0.3721 | 2.885e-06 | 0.003826 | 0.8513 | 84.9% | 92.4% | True |
| E01 | 1.739 | 2.975e-06 | 0.00176 | 0.9144 | 96.4% | 94.2% | True |
| E02 | 0.6802 | 2.843e-06 | 0.003866 | 0.9354 | 79.1% | 91.1% | True |
| E03 | 0.1606 | 1.843e-06 | 0.003756 | 0.775 | 87.3% | 91.5% | True |
| F01 | 2.271 | 1.128e-05 | 0.007014 | 0.9373 | 85.9% | 98.7% | False |
| F02 | 1.635 | 1.261e-05 | 0.03566 | -0.5893 | 6.6% | 95.5% | False |
| F03 | 0.0565 | 4.599e-06 | 0.004075 | 0.899 | 80.4% | 86.2% | True |
| G01 | 1.792 | 1.255e-05 | 0.1041 | -15.14 | -51.9% | 96.9% | False |
| G02 | 1.132 | 1.116e-05 | 0.01518 | 0.2971 | 67.3% | 96.0% | False |
| G03 | 0.6899 | 8.515e-06 | 0.007348 | 0.9168 | 76.5% | 98.2% | True |

## 4. ML 项评估

| 单元 | 是否启用 | 门控原因 | 残差 R² | 相对 EKF RMSE 改善 | 主要特征 |
| --- | --- | --- | ---: | ---: | --- |
| A01 | False | 残差解释力 0.000 < 0.20；RMSE 改善 0.2% < 5% | 7.657e-05 | 0.0% | membrane_age_norm=0.000479, pH_deviation_norm=0.000446, dss_norm=0.000101 |
| A02 | False | 残差解释力 0.004 < 0.20；RMSE 改善 0.4% < 5% | 0.004466 | 0.0% | dss_norm=0.00323, turbidity_norm=0.00183, TOC_load_norm=0.00111 |
| A03 | False | 残差解释力 0.001 < 0.20；RMSE 改善 0.0% < 5% | 0.0007315 | 0.0% | dss_norm=0.000169, turbidity_norm=9.35e-07, TOC_load_norm=1.41e-14 |
| B01 | False | 残差解释力 -0.030 < 0.20；RMSE 改善 -1.1% < 5% | -0.02981 | 0.0% | EC_norm=0.00179, TOC_load_norm=0.00146, membrane_age_norm=0.000572 |
| B02 | False | 残差解释力 -0.008 < 0.20；RMSE 改善 -0.3% < 5% | -0.007727 | 0.0% | pH_deviation_norm=0.00166, EC_norm=0.000778, TOC_load_norm=2.08e-08 |
| B03 | False | 残差解释力 -0.313 < 0.20；RMSE 改善 -14.5% < 5% | -0.3131 | 0.0% | deltaSF_7d_norm=0.0895, EC_norm=0.00138, membrane_age_norm=2.53e-10 |
| C01 | False | 残差解释力 -0.335 < 0.20；RMSE 改善 0.4% < 5% | -0.3352 | 0.0% | dss_norm=0.00132, pH_deviation_norm=0.0004, TOC_load_norm=1.65e-08 |
| C02 | False | 残差解释力 0.001 < 0.20；RMSE 改善 0.2% < 5% | 0.001003 | 0.0% | pH_deviation_norm=0.00167, EC_norm=2.54e-05, TOC_load_norm=4.94e-11 |
| C03 | False | 残差解释力 -0.016 < 0.20；RMSE 改善 -0.8% < 5% | -0.01619 | 0.0% | turbidity_norm=0.00296, EC_norm=0.000575, membrane_age_norm=2.13e-09 |
| D01 | False | 残差解释力 0.001 < 0.20；RMSE 改善 0.1% < 5% | 0.0005632 | 0.0% | turbidity_norm=0.00023, EC_norm=7.16e-09, dss_norm=2.34e-12 |
| D02 | False | 残差解释力 -0.002 < 0.20；RMSE 改善 -0.0% < 5% | -0.002067 | 0.0% | pH_deviation_norm=0.000634, dss_norm=1.94e-11, membrane_age_norm=1.2e-15 |
| D03 | False | 残差解释力 -0.004 < 0.20；RMSE 改善 1.1% < 5% | -0.004323 | 0.0% | dss_norm=0.000318, EC_norm=7.55e-09, pH_deviation_norm=2.24e-19 |
| E01 | False | 残差解释力 -0.028 < 0.20；RMSE 改善 2.0% < 5% | -0.02817 | 0.0% | EC_norm=0.000901, pH_deviation_norm=0.000426, TOC_load_norm=8.23e-08 |
| E02 | False | 残差解释力 -0.009 < 0.20；RMSE 改善 -0.2% < 5% | -0.009144 | 0.0% | turbidity_norm=0.00357, pH_deviation_norm=0.00144, EC_norm=2.89e-10 |
| E03 | False | 残差解释力 0.007 < 0.20；RMSE 改善 0.5% < 5% | 0.006533 | 0.0% | EC_norm=0.00109, membrane_age_norm=0.00072, TOC_load_norm=0.000128 |
| F01 | False | 残差解释力 -9.920 < 0.20；RMSE 改善 -230.4% < 5% | -9.92 | 0.0% | deltaSF_7d_norm=0.209, membrane_age_norm=0.035, EC_norm=1.14e-10 |
| F02 | False | 残差解释力 0.094 < 0.20 | 0.09416 | 0.0% | deltaSF_7d_norm=0.1, TOC_load_norm=0.0097, membrane_age_norm=0.00491 |
| F03 | False | 残差解释力 -0.015 < 0.20；RMSE 改善 -0.5% < 5% | -0.01453 | 0.0% | EC_norm=0.00427, TOC_load_norm=0.00241, turbidity_norm=0.00194 |
| G01 | True | 通过两级门控 | 0.2072 | 11.6% | deltaSF_7d_norm=0.204, TOC_load_norm=0.0343, membrane_age_norm=0.0104 |
| G02 | False | 残差解释力 -4.611 < 0.20；RMSE 改善 -136.0% < 5% | -4.611 | 0.0% | deltaSF_7d_norm=0.262, EC_norm=0.00763, TOC_load_norm=0.00488 |
| G03 | False | 残差解释力 -3.371 < 0.20；RMSE 改善 -106.8% < 5% | -3.371 | 0.0% | deltaSF_7d_norm=0.0795, TOC_load_norm=0.00029, EC_norm=9.79e-18 |

门控未通过时，混合模型自动退回机理+EKF，避免在噪声上过拟合。

## 4.1 三模型对比

| 单元 | 模型 | RMSE | MAE | R² | Durbin-Watson |
| --- | --- | ---: | ---: | ---: | ---: |
| A01 | 纯机理 | 0.01886 | 0.01568 | 0.04644 | 0.08523 |
| A01 | 机理+EKF | 0.006135 | 0.002207 | 0.8991 | 1.773 |
| A01 | 机理+EKF+ML | 0.006135 | 0.002207 | 0.8991 | 1.773 |
| A02 | 纯机理 | 0.0109 | 0.008614 | 0.07041 | 0.4365 |
| A02 | 机理+EKF | 0.006508 | 0.001899 | 0.6683 | 1.583 |
| A02 | 机理+EKF+ML | 0.006508 | 0.001899 | 0.6683 | 1.583 |
| A03 | 纯机理 | 0.009245 | 0.007679 | 0.1687 | 0.2036 |
| A03 | 机理+EKF | 0.003979 | 0.001703 | 0.846 | 2.148 |
| A03 | 机理+EKF+ML | 0.003979 | 0.001703 | 0.846 | 2.148 |
| B01 | 纯机理 | 0.02454 | 0.01939 | 0.4087 | 0.1635 |
| B01 | 机理+EKF | 0.00916 | 0.002647 | 0.9176 | 1.91 |
| B01 | 机理+EKF+ML | 0.00916 | 0.002647 | 0.9176 | 1.91 |
| B02 | 纯机理 | 0.01611 | 0.01495 | -1.402 | 0.04416 |
| B02 | 机理+EKF | 0.003397 | 0.001445 | 0.8932 | 1.77 |
| B02 | 机理+EKF+ML | 0.003397 | 0.001445 | 0.8932 | 1.77 |
| B03 | 纯机理 | 0.01416 | 0.01137 | -0.754 | 0.05258 |
| B03 | 机理+EKF | 0.004842 | 0.001693 | 0.7949 | 1.293 |
| B03 | 机理+EKF+ML | 0.004842 | 0.001693 | 0.7949 | 1.293 |
| C01 | 纯机理 | 0.05513 | 0.04323 | -1.16 | 0.02083 |
| C01 | 机理+EKF | 0.0134 | 0.008222 | 0.8723 | 0.8263 |
| C01 | 机理+EKF+ML | 0.0134 | 0.008222 | 0.8723 | 0.8263 |
| C02 | 纯机理 | 0.03083 | 0.02501 | -2.946 | 0.0132 |
| C02 | 机理+EKF | 0.003402 | 0.001312 | 0.9519 | 1.781 |
| C02 | 机理+EKF+ML | 0.003402 | 0.001312 | 0.9519 | 1.781 |
| C03 | 纯机理 | 0.01068 | 0.009298 | -1.028 | 0.1356 |
| C03 | 机理+EKF | 0.003605 | 0.001442 | 0.7691 | 2.071 |
| C03 | 机理+EKF+ML | 0.003605 | 0.001442 | 0.7691 | 2.071 |
| D01 | 纯机理 | 0.03319 | 0.02965 | -0.2751 | 0.01956 |
| D01 | 机理+EKF | 0.004759 | 0.001836 | 0.9738 | 1.302 |
| D01 | 机理+EKF+ML | 0.004759 | 0.001836 | 0.9738 | 1.302 |
| D02 | 纯机理 | 0.03192 | 0.02848 | -0.4355 | 0.02455 |
| D02 | 机理+EKF | 0.005303 | 0.001794 | 0.9604 | 2.122 |
| D02 | 机理+EKF+ML | 0.005303 | 0.001794 | 0.9604 | 2.122 |
| D03 | 纯机理 | 0.02537 | 0.02172 | -5.541 | 0.02178 |
| D03 | 机理+EKF | 0.003826 | 0.001514 | 0.8513 | 1.289 |
| D03 | 机理+EKF+ML | 0.003826 | 0.001514 | 0.8513 | 1.289 |
| E01 | 纯机理 | 0.04835 | 0.048 | -63.57 | 0.001261 |
| E01 | 机理+EKF | 0.00176 | 0.001019 | 0.9144 | 1.504 |
| E01 | 机理+EKF+ML | 0.00176 | 0.001019 | 0.9144 | 1.504 |
| E02 | 纯机理 | 0.01847 | 0.01502 | -0.4748 | 0.04615 |
| E02 | 机理+EKF | 0.003866 | 0.001607 | 0.9354 | 1.205 |
| E02 | 机理+EKF+ML | 0.003866 | 0.001607 | 0.9354 | 1.205 |
| E03 | 纯机理 | 0.02953 | 0.02683 | -12.91 | 0.01414 |
| E03 | 机理+EKF | 0.003756 | 0.001472 | 0.775 | 1.459 |
| E03 | 机理+EKF+ML | 0.003756 | 0.001472 | 0.775 | 1.459 |
| F01 | 纯机理 | 0.04976 | 0.04671 | -2.155 | 0.001906 |
| F01 | 机理+EKF | 0.007014 | 0.002223 | 0.9373 | 0.7203 |
| F01 | 机理+EKF+ML | 0.007014 | 0.002223 | 0.9373 | 0.7203 |
| F02 | 纯机理 | 0.03819 | 0.03016 | -0.8233 | 0.07843 |
| F02 | 机理+EKF | 0.03566 | 0.007716 | -0.5893 | 1.332 |
| F02 | 机理+EKF+ML | 0.03566 | 0.007716 | -0.5893 | 1.332 |
| F03 | 纯机理 | 0.02077 | 0.01799 | -1.622 | 0.03979 |
| F03 | 机理+EKF | 0.004075 | 0.002304 | 0.899 | 1.792 |
| F03 | 机理+EKF+ML | 0.004075 | 0.002304 | 0.899 | 1.792 |
| G01 | 纯机理 | 0.06857 | 0.055 | -5.997 | 0.02353 |
| G01 | 机理+EKF | 0.1041 | 0.01397 | -15.14 | 1.022 |
| G01 | 机理+EKF+ML | 0.09208 | 0.01825 | -11.62 | 1.344 |
| G02 | 纯机理 | 0.04643 | 0.04505 | -5.579 | 0.008426 |
| G02 | 机理+EKF | 0.01518 | 0.004008 | 0.2971 | 0.8381 |
| G02 | 机理+EKF+ML | 0.01518 | 0.004008 | 0.2971 | 0.8381 |
| G03 | 纯机理 | 0.0313 | 0.02559 | -0.5089 | 0.0467 |
| G03 | 机理+EKF | 0.007348 | 0.002493 | 0.9168 | 2.199 |
| G03 | 机理+EKF+ML | 0.007348 | 0.002493 | 0.9168 | 2.199 |

## 4.2 长步长滚动预测

| 模型 | 步长 | RMSE | MAE | Bias | 样本数 |
| --- | ---: | ---: | ---: | ---: | ---: |
| ekf | 1 | 0.01933 | 0.003125 | 0.0008748 | 2142 |
| ekf | 7 | 0.01907 | 0.004917 | 0.0004611 | 14994 |
| ekf | 14 | 0.01929 | 0.006337 | -6.164e-05 | 29988 |
| ekf | 30 | 0.02037 | 0.008825 | -0.001049 | 64260 |
| mechanistic | 1 | 0.02047 | 0.01357 | -0.001182 | 2142 |
| mechanistic | 7 | 0.02074 | 0.01387 | -0.00134 | 14994 |
| mechanistic | 14 | 0.02105 | 0.01413 | -0.001624 | 29988 |
| mechanistic | 30 | 0.02164 | 0.01466 | -0.002192 | 64260 |

## 5. 预测能力

| 单元 | 当前预警 | 黄色阈值 | 红色阈值 | TTT 黄色中位数 | TTT 红色中位数 | CIP 命中率 | 误报率 | 提前量中位数 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A01 | red | 0.0695 | 0.05957 | 1 | 1 | 100.0% | 100.0% | 29 |
| A02 | red | 0.07518 | 0.06444 | 1 | 5 | 66.7% | 66.7% | 27 |
| A03 | normal | 0.06814 | 0.0584 | NA | NA | 66.7% | 100.0% | 9 |
| B01 | normal | 0.0824 | 0.07063 | 28 | NA | 100.0% | 100.0% | 29 |
| B02 | normal | 0.09155 | 0.07848 | NA | NA | 100.0% | 100.0% | 23.25 |
| B03 | normal | 0.0703 | 0.06026 | 28 | NA | 100.0% | 100.0% | 29 |
| C01 | normal | 0.06008 | 0.0515 | NA | NA | 100.0% | 100.0% | 29 |
| C02 | yellow | 0.07323 | 0.06277 | 9 | 28 | 100.0% | 100.0% | 29 |
| C03 | normal | 0.06255 | 0.05361 | NA | NA | 75.0% | 100.0% | 18 |
| D01 | normal | 0.07529 | 0.06453 | 27 | NA | 100.0% | 100.0% | 29 |
| D02 | normal | 0.06399 | 0.05485 | NA | NA | 100.0% | 100.0% | 29 |
| D03 | normal | 0.06653 | 0.05703 | NA | NA | 75.0% | 100.0% | 29 |
| E01 | normal | 0.06791 | 0.05821 | 25 | NA | 100.0% | 100.0% | 29 |
| E02 | normal | 0.06915 | 0.05927 | NA | NA | 100.0% | 100.0% | 29 |
| E03 | normal | 0.0654 | 0.05605 | NA | NA | 75.0% | 100.0% | 23 |
| F01 | red | 0.09121 | 0.07818 | 1 | 1 | 100.0% | 100.0% | 29 |
| F02 | normal | 0.08923 | 0.07648 | 26 | NA | 100.0% | 71.4% | 29 |
| F03 | red | 0.09534 | 0.08172 | 1 | 7.5 | 66.7% | 50.0% | 21.5 |
| G01 | red | 0.09636 | 0.08259 | 1 | 1 | 100.0% | 100.0% | 29 |
| G02 | normal | 0.09109 | 0.07808 | 24 | NA | 100.0% | 100.0% | 29 |
| G03 | red | 0.08679 | 0.0744 | 1 | 1 | 100.0% | 100.0% | 29 |

## 6. RO→MBR 迁移分析

- 可迁移部分：达西定律/阻力状态框架、EKF 的预测-更新结构、残差 ML 的物理符号约束方法。
- 需要修改部分：驱动力从 NDP 改为 TMP；污染源从 TOC/EC/浊度/pH 改为 SMP、EPS、MLSS 等；清洗模式从低频 CIP 改为维护清洗、反洗、松弛和空气冲刷；运行模式从连续 RO 改为 MBR 的间歇过滤。
- 数据差距：MBR 迁移需要 MLSS、SMP/EPS、DO、ORP、曝气/冲刷空气流量、反洗和维护清洗日志等 RO 数据集中不存在的变量。

## 7. 关键图表

### A01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A01_forecast_30d.png)

### A02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A02_forecast_30d.png)

### A03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/A03_forecast_30d.png)

### B01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B01_forecast_30d.png)

### B02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B02_forecast_30d.png)

### B03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/B03_forecast_30d.png)

### C01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C01_forecast_30d.png)

### C02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C02_forecast_30d.png)

### C03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/C03_forecast_30d.png)

### D01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D01_forecast_30d.png)

### D02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D02_forecast_30d.png)

### D03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/D03_forecast_30d.png)

### E01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E01_forecast_30d.png)

### E02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E02_forecast_30d.png)

### E03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/E03_forecast_30d.png)

### F01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F01_forecast_30d.png)

### F02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F02_forecast_30d.png)

### F03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/F03_forecast_30d.png)

### G01
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G01_forecast_30d.png)

### G02
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G02_forecast_30d.png)

### G03
- stage0: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_00_s3sf_ndp_cip.png)
- mechanistic: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_mechanistic_prediction.png)
- rf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_rf_state.png)
- ekf: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_ekf_prediction.png)
- innovation: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_ekf_innovation.png)
- forecast: ![](output/experiments/20260707_165950_two-layer-all-pools/figures/G03_forecast_30d.png)
