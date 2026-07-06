# 两层 RO 机理模型设计

## 背景

当前纯机理模型使用单一污染阻力 `R_f`：

`R_f(t+1) = max(R_f(t) + beta * flux * C_foulant - k_cip * I_cip * R_f(t), 0)`

观测关系为：

`s3sf_pred = 1 / ((R_m + R_f) * tcf)`

诊断结果显示，现有模型在验证段存在明显系统漂移：全单元验证 RMSE 平均约为训练 RMSE 的 2.5 倍，验证残差 Durbin-Watson 中位数约为 0.04。实测非 CIP 日约 38%-40% 会出现阻力下降，而当前 `R_f` 在非 CIP 日几乎只能增长。这说明低精度的主要原因不是随机噪声，而是单一不可逆污染状态不能表达可逆污染的自然恢复和运行波动。

## 目标

- 提高纯机理模型自身能力，不依赖 EKF 或 ML 校正。
- 优先改善 rolling-origin 多步预测中 h=14 和 h=30 的纯机理 RMSE。
- 保留 70/30 历史验证 RMSE 作为辅助指标，避免长步长改善来自过拟合或短期拟合崩坏。
- 使用现有最小数据集字段，不引入额外实验数据要求。

成功标准：

- 全 21 个 RO 单元的纯机理 h=14 和 h=30 平均 RMSE 明显下降，目标降幅至少 20%。
- 当前聚合基线为 h=14 RMSE 0.03058、h=30 RMSE 0.03177；目标上限分别为 h=14 不高于 0.02446、h=30 不高于 0.02541。
- 70/30 验证 RMSE 不应系统性恶化。
- 物理检查仍通过：阻力非负、增长/恢复/清洗参数非负、预测 `s3sf` 为正、日增长不过度爆炸。

## 非目标

- 不改变 EKF 的观测更新逻辑。
- 不改变 ML 残差模型或趋势 ML 的训练策略。
- 不引入新的外部依赖。
- 不重构数据清洗、列映射或 notebook 生成流程。

## 方案

将污染阻力拆成两层：

- `R_rev`：可逆污染阻力，响应短期水质和运行压力，可在非 CIP 日自然恢复。
- `R_irrev`：不可逆污染阻力，慢速累积，CIP 只能部分清除。

总阻力：

`R_total = R_m + R_rev + R_irrev`

观测关系：

`s3sf_pred = 1 / (R_total * tcf)`

每日更新：

`R_rev(t+1) = max(R_rev(t) + alpha_rev * J(t) * C(t) * P(t) - gamma_rev * R_rev(t) - k_cip_rev * I_cip(t) * R_rev(t), 0)`

`R_irrev(t+1) = max(R_irrev(t) + alpha_irrev * J(t) * C(t) * A(t) - k_cip_irrev * I_cip(t) * R_irrev(t), 0)`

其中：

- `J(t)` 为第三段通量，沿用现有 `flux_lmh_to_m_per_day`。
- `C(t)` 为复合污染指数，沿用 TOC、EC、浊度、pH 权重拟合。
- `P(t)` 为运行压力修正项，来自 `stage_3_net_driving_press` 和 `stage_3_ndelta_p` 的归一化组合，取值裁剪到 `[0.5, 1.5]`。
- `A(t)` 为膜龄/污染周期修正项，来自 `dss` 和 `days_since_replacement` 的归一化组合，取值裁剪到 `[0.5, 1.5]`。
- `I_cip(t)` 沿用现有三日衰减清洗效应。

第一版实现使用固定结构、拟合参数，不增加模型选择开关。旧单状态模型可以保留为兼容函数，但报告默认使用两层模型作为“纯机理”。

## 参数

新增参数：

- `R_m`
- `alpha_rev`
- `alpha_irrev`
- `gamma_rev`
- `k_cip_rev`
- `k_cip_irrev`
- `weights`: TOC、EC、浊度、pH 四项权重
- `pressure_weight`: NDP 与压差修正权重
- `age_weight`: DSS 与膜龄修正权重
- `initial_rev_fraction`: 初始污染阻力分配到 `R_rev` 的比例

约束：

- 所有速率参数非负。
- `k_cip_rev >= k_cip_irrev`，表示 CIP 对可逆污染更有效。
- `alpha_irrev <= alpha_rev`，表示不可逆污染累积慢于可逆污染。
- `initial_rev_fraction` 在 `[0, 1]`。
- 各组权重归一化到 `[0, 1]` 且和为 1。

## 校准

沿用 70/30 时间切分。目标函数改为训练段一日路径误差与长步长滚动误差的加权和：

`loss = train_mse_1d + lambda_14 * train_rolling_mse_h14 + lambda_30 * train_rolling_mse_h30 + regularization`

第一版建议：

- `lambda_14 = 0.5`
- `lambda_30 = 1.0`
- rolling-origin 在训练段内部抽样，步长可设为 7 天以控制耗时。
- regularization 约束参数保持在物理合理范围内，避免用极端恢复项拟合噪声。

验证时不使用验证段真实 `s3sf` 校正状态；纯机理多步预测从 rolling origin 的机理状态出发，向未来开环推进。

## 代码影响

主要修改点：

- `src/ro_mechanistic.py`
  - 扩展参数 dataclass。
  - 扩展 `SimulationResult`，输出 `R_rev`、`R_irrev`、`R_f` 和污染/修正项。
  - 新增两层模拟函数，或让 `simulate_mechanistic` 直接使用两层实现。
  - 更新 `calibrate_mechanistic` 的优化参数、约束、目标函数和物理检查。

- `src/prediction.py`
  - 开环预测使用 `R_rev + R_irrev` 作为纯机理状态。
  - `compare_multistep_models` 中纯机理层使用两层状态，不使用 EKF 状态。

- `src/run_ro_validation.py`
  - 报告机理参数表增加 `alpha_rev`、`alpha_irrev`、`gamma_rev`、`k_cip_rev`、`k_cip_irrev`。
  - 机理说明改为两层阻力模型。
  - 多步模型对比表保持原结构，便于和现有结果对比。

- `tests/test_pipeline_core.py`
  - 更新纯机理模拟测试，验证非 CIP 日可逆阻力允许下降。
  - 新增两层阻力非负、CIP 清除可逆污染更强、长步长验证输出有限值的测试。
  - 保留现有数据清洗、EKF、ML 和 rolling-origin 评分测试。

## 数据流

1. 清洗后的最小数据集进入 `calibrate_mechanistic`。
2. 校准函数计算污染指数、压力修正项、膜龄/周期修正项。
3. 优化器在训练段拟合两层参数。
4. `simulate_mechanistic` 输出全时段 `s3sf_pred`、`R_rev`、`R_irrev`、`R_f`。
5. 报告生成历史验证指标、h=1/7/14/30 多步指标和物理检查。

## 测试与验证

实现完成后运行：

`pytest -q`

然后运行：

`python -m src.run_ro_validation --all-units`

验收检查：

- `output/tables/all_units_multistep_model_comparison.csv` 中 `mechanistic` 的 h=14、h=30 平均 RMSE 相比当前基线下降至少 20%。
- `output/ro_validation_report.md` 的机理模型段落显示两层参数和物理检查。
- 图表 `*_mechanistic_prediction.png` 不出现明显越界、空值或负值。
- `metrics.json` 中机理预测、EKF、ML 仍可序列化生成。

## 风险与缓解

- 参数增加可能过拟合：用训练段内部长步长目标、参数边界和正则项约束。
- 优化耗时上升：训练段 rolling-origin 使用 7 天步长抽样，必要时只在校准目标中计算 h=14 和 h=30。
- 某些单元可能偏好单状态模型：第一版不做自动模型选择，先以全单元平均和长步长主目标评估；若少数单元恶化明显，再考虑增加简单回退规则。
- EKF 仍使用 `R_f` 单状态：本次目标是纯机理能力，EKF 兼容可以先让其使用 `R_rev + R_irrev` 的总阻力预测项，避免同时重写状态估计。
