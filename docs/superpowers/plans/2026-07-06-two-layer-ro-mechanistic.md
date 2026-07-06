# Two-Layer RO Mechanistic Model Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the pure mechanistic RO fouling model with a two-layer reversible/irreversible resistance model that improves h=14 and h=30 pure-mechanistic rolling forecasts.

**Architecture:** Keep the existing pipeline shape and public entry points, but expand mechanistic parameters and simulation output. The mechanistic module owns two-layer state evolution; prediction consumes the layer states for open-loop forecasts; reporting serializes the new parameters and long-horizon metrics.

**Tech Stack:** Python 3, pandas, numpy, scipy.optimize, scikit-learn metrics, pytest, existing `src.run_ro_validation` pipeline.

---

## File Structure

- Modify `tests/test_pipeline_core.py`: add failing tests for bounded modifiers, reversible recovery, CIP layer behavior, and update existing `MechanisticParams` construction.
- Modify `src/ro_mechanistic.py`: define two-layer parameter/state model, modifier helpers, two-layer simulation, calibration objective, and physical checks.
- Modify `src/prediction.py`: propagate `R_rev` and `R_irrev` through open-loop pure mechanistic forecasts and model comparison.
- Modify `src/run_ro_validation.py`: serialize/report new parameters and pass layer states into multistep comparison.
- Generated during verification: `output/metrics.json`, `output/ro_validation_report.md`, `output/tables/all_units_multistep_model_comparison.csv`, figures, notebooks. These artifacts are verified but not staged by broad `git add` commands because the workspace already contains pre-existing generated changes.

Do not refactor data cleaning, EKF internals, ML residual training, or notebook generation beyond field-name compatibility.

## Baseline And Acceptance

Current aggregate pure-mechanistic baseline from `output/tables/all_units_multistep_model_comparison.csv`:

- h=14 RMSE: `0.03058`
- h=30 RMSE: `0.03177`

Acceptance target:

- h=14 RMSE <= `0.02446`
- h=30 RMSE <= `0.02541`
- `pytest -q` passes.
- `python -m src.run_ro_validation --all-units` completes and regenerates report artifacts.

### Task 1: Add Failing Two-Layer Mechanistic Tests

**Files:**
- Modify: `tests/test_pipeline_core.py`

- [ ] **Step 1: Add a test helper for two-layer parameters**

Add this helper below `_long_frame` in `tests/test_pipeline_core.py`:

```python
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
```

- [ ] **Step 2: Replace existing direct `MechanisticParams` calls in tests**

Replace every test construction shaped like this:

```python
params = MechanisticParams(R_m=7.0, beta=0.1, k_cip=0.5, weights=(0.25, 0.25, 0.25, 0.25))
```

with this:

```python
params = _mechanistic_params(R_m=7.0, alpha_rev=0.07, alpha_irrev=0.03, k_cip_rev=0.5)
```

For tiny-frame tests that previously used `R_m=0.4`, use:

```python
params = _mechanistic_params(R_m=0.4, alpha_rev=0.14, alpha_irrev=0.06, k_cip_rev=2.0)
```

- [ ] **Step 3: Add modifier bound test**

Append this test after `test_foulant_index_and_resistance_follow_ro_formulas`:

```python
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
```

- [ ] **Step 4: Add reversible recovery test**

Append this test after the modifier test:

```python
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
```

- [ ] **Step 5: Add CIP layer selectivity test**

Append this test after the reversible recovery test:

```python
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
```

- [ ] **Step 6: Run tests to verify failure**

Run:

```powershell
chcp 65001
$env:PYTHONIOENCODING="utf-8"
pytest tests/test_pipeline_core.py::test_pressure_and_age_modifiers_are_bounded tests/test_pipeline_core.py::test_two_layer_mechanistic_allows_reversible_recovery_without_cip tests/test_pipeline_core.py::test_two_layer_cip_removes_reversible_layer_more_strongly -q
```

Expected: FAIL because `compute_pressure_modifier`, `compute_age_modifier`, `R_rev`, and `R_irrev` are not implemented.

- [ ] **Step 7: Commit failing tests**

```powershell
git add tests/test_pipeline_core.py
git commit -m "test: specify two-layer mechanistic dynamics"
```

### Task 2: Add Two-Layer Parameter And Modifier Primitives

**Files:**
- Modify: `src/ro_mechanistic.py`
- Test: `tests/test_pipeline_core.py`

- [ ] **Step 1: Replace parameter and result dataclasses**

In `src/ro_mechanistic.py`, replace the current `MechanisticParams` and `SimulationResult` definitions with:

```python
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
```

- [ ] **Step 2: Add pair weight normalization and modifier helpers**

Insert this code after `normalized_weights`:

```python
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
```

- [ ] **Step 3: Run modifier test**

Run:

```powershell
pytest tests/test_pipeline_core.py::test_pressure_and_age_modifiers_are_bounded -q
```

Expected: PASS.

- [ ] **Step 4: Commit primitives**

```powershell
git add src/ro_mechanistic.py tests/test_pipeline_core.py
git commit -m "feat: add two-layer mechanistic primitives"
```

### Task 3: Implement Two-Layer Simulation

**Files:**
- Modify: `src/ro_mechanistic.py`
- Test: `tests/test_pipeline_core.py`

- [ ] **Step 1: Add initial state helper**

Insert this helper above `simulate_mechanistic`:

```python
def _initial_layer_state(total_R_f: float, params: MechanisticParams) -> tuple[float, float]:
    total = max(float(total_R_f), 0.0)
    rev_fraction = float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
    R_rev = total * rev_fraction
    R_irrev = total - R_rev
    return float(R_rev), float(R_irrev)
```

- [ ] **Step 2: Replace `simulate_mechanistic` with two-layer simulation**

Replace the full `simulate_mechanistic` function with:

```python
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
```

- [ ] **Step 3: Run two-layer simulation tests**

Run:

```powershell
pytest tests/test_pipeline_core.py::test_two_layer_mechanistic_allows_reversible_recovery_without_cip tests/test_pipeline_core.py::test_two_layer_cip_removes_reversible_layer_more_strongly -q
```

Expected: PASS.

- [ ] **Step 4: Run existing focused simulation test**

Run:

```powershell
pytest tests/test_pipeline_core.py::test_mechanistic_simulation_uses_cip_to_reduce_resistance -q
```

Expected: PASS after its parameter construction uses `_mechanistic_params`.

- [ ] **Step 5: Commit simulation**

```powershell
git add src/ro_mechanistic.py tests/test_pipeline_core.py
git commit -m "feat: simulate reversible and irreversible fouling"
```

### Task 4: Calibrate Two-Layer Parameters

**Files:**
- Modify: `src/ro_mechanistic.py`
- Test: `tests/test_pipeline_core.py`

- [ ] **Step 1: Add vector-to-params helper**

Insert this helper above `calibrate_mechanistic`:

```python
def _params_from_vector(x: np.ndarray) -> MechanisticParams:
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
```

- [ ] **Step 2: Add long-horizon training loss helper**

Insert this helper below `_params_from_vector`:

```python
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
    max_horizon = max(horizons)
    if len(y) <= max_horizon + 1:
        return 0.0
    for horizon in horizons:
        for origin in range(0, len(y) - horizon, max(1, int(origin_step))):
            if np.any(cip_values[origin + 1 : origin + horizon + 1] > 0):
                continue
            actual = float(y.iloc[origin + horizon])
            forecast = float(pred.iloc[origin + horizon])
            if np.isfinite(actual) and np.isfinite(forecast):
                losses.append((actual - forecast) ** 2)
    return float(np.mean(losses)) if losses else 0.0
```

- [ ] **Step 3: Replace `calibrate_mechanistic` optimizer setup**

Inside `calibrate_mechanistic`, replace the `x0`, `bounds`, and `objective` block with:

```python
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
```

- [ ] **Step 4: Replace best-parameter extraction**

Replace the current `params = MechanisticParams(...)` block after optimization with:

```python
    params = _params_from_vector(best)
```

- [ ] **Step 5: Update physical checks**

Replace the returned dict in `physical_reasonableness` with:

```python
    return {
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
        "non_cip_recovery_rate": float((simulation.R_f.diff().dropna() < 0).mean()),
    }
```

- [ ] **Step 6: Run calibration smoke test through existing pipeline unit test**

Run:

```powershell
pytest tests/test_pipeline_core.py::test_compare_multistep_models_reports_mechanistic_ekf_and_ml_layers -q
```

Expected: FAIL only if prediction code has not yet been updated for layer states. Continue to Task 5.

- [ ] **Step 7: Commit calibration changes**

```powershell
git add src/ro_mechanistic.py
git commit -m "feat: calibrate two-layer mechanistic model"
```

### Task 5: Use Layer States In Open-Loop Forecasting

**Files:**
- Modify: `src/prediction.py`
- Test: `tests/test_pipeline_core.py`

- [ ] **Step 1: Update imports**

Change the mechanistic import block in `src/prediction.py` to:

```python
from .ro_mechanistic import (
    EPS,
    MechanisticParams,
    compute_age_modifier,
    compute_c_foulant,
    compute_pressure_modifier,
    flux_lmh_to_m_per_day,
)
```

- [ ] **Step 2: Extend `open_loop_forecast` signature**

Add these optional parameters to `open_loop_forecast` after `state_P`:

```python
    state_R_rev: pd.Series | None = None,
    state_R_irrev: pd.Series | None = None,
```

- [ ] **Step 3: Add history arrays and initial layer split**

Inside `open_loop_forecast`, after `tcf_history` is created, add:

```python
    pressure_history = compute_pressure_modifier(history, params.pressure_weight).dropna().to_numpy(dtype=float)
    age_history = compute_age_modifier(history, params.age_weight).dropna().to_numpy(dtype=float)
```

After the existing fallback blocks for `j_history`, `c_history`, and `tcf_history`, add:

```python
    if len(pressure_history) == 0:
        pressure_history = np.array([1.0])
    if len(age_history) == 0:
        age_history = np.array([1.0])

    if state_R_rev is not None and state_R_irrev is not None:
        start_rev = float(state_R_rev.iloc[now_pos])
        start_irrev = float(state_R_irrev.iloc[now_pos])
    else:
        rev_fraction = float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
        start_rev = start_mean * rev_fraction
        start_irrev = start_mean - start_rev
```

- [ ] **Step 4: Update `_future_inputs` return values**

Change `_future_inputs` to return:

```python
) -> tuple[float, float, float, float, float, float]:
```

In the known-future branch, add pressure and age modifiers:

```python
        pressure_future = float(compute_pressure_modifier(row, params.pressure_weight).iloc[0])
        age_future = float(compute_age_modifier(row, params.age_weight).iloc[0])
        return j_future, c_future, max(tcf_future, EPS), max(cip_future, 0.0), pressure_future, age_future
```

In the deterministic branch, return:

```python
        return (
            float(j_history[-1]),
            float(c_history[-1]),
            max(float(tcf_history[-1]), EPS),
            max(float(cip_history[-1]), 0.0),
            max(float(pressure_history[-1]), 0.5),
            max(float(age_history[-1]), 0.5),
        )
```

In the stochastic branch, return:

```python
    return (
        float(rng.choice(j_history)),
        float(rng.choice(c_history)),
        max(float(rng.choice(tcf_history)), EPS),
        max(float(rng.choice(cip_history)), 0.0),
        float(rng.choice(pressure_history)),
        float(rng.choice(age_history)),
    )
```

Add `pressure_history` and `age_history` parameters to the `_future_inputs` signature immediately before `params`.

- [ ] **Step 5: Replace single-state update in `open_loop_forecast`**

Inside the sample loop, replace:

```python
        R_f = max(start_mean if n_samples == 1 else rng.normal(start_mean, start_sd), 0.0)
```

with:

```python
        if n_samples == 1:
            R_rev = max(start_rev, 0.0)
            R_irrev = max(start_irrev, 0.0)
        else:
            total_start = max(rng.normal(start_mean, start_sd), 0.0)
            rev_fraction = float(np.clip(params.initial_rev_fraction, 0.0, 1.0))
            R_rev = max(total_start * rev_fraction, 0.0)
            R_irrev = max(total_start - R_rev, 0.0)
```

Replace the daily update block with:

```python
            j_future, c_future, tcf_future, cip_future, pressure_future, age_future = _future_inputs(
                df,
                now_pos,
                step,
                j_history,
                c_history,
                tcf_history,
                cip_history,
                pressure_history,
                age_history,
                params,
                rng,
                deterministic=n_samples == 1,
                use_known_future_inputs=use_known_future_inputs,
            )
            base_rev_growth = max(params.alpha_rev * j_future * c_future * pressure_future, 0.0)
            irrev_growth = max(params.alpha_irrev * j_future * c_future * age_future, 0.0)
            rev_growth = base_rev_growth
            if (
                propensity_model is not None
                and getattr(propensity_model, "enabled", True)
                and step >= max(1, ml_start_day)
            ):
                ml_growth = ml_growth_by_step.get(step, base_rev_growth + irrev_growth)
                blend = float(np.clip(alpha_blend, 0.0, 1.0))
                rev_growth = (1.0 - blend) * base_rev_growth + blend * max(ml_growth - irrev_growth, 0.0)

            R_rev = max(
                R_rev
                + rev_growth
                - params.gamma_rev * R_rev
                - params.k_cip_rev * cip_future * R_rev,
                0.0,
            )
            R_irrev = max(R_irrev + irrev_growth - params.k_cip_irrev * cip_future * R_irrev, 0.0)
            R_f = R_rev + R_irrev
            trajectories[sample, day] = 1.0 / (max(R_m + R_f, EPS) * max(tcf_future, EPS))
```

- [ ] **Step 6: Pass layer states in `compare_multistep_models`**

Add parameters to `compare_multistep_models` signature after `mechanistic_R_f`:

```python
    mechanistic_R_rev: pd.Series | None,
    mechanistic_R_irrev: pd.Series | None,
```

In the pure mechanistic forecast call, add:

```python
            state_R_rev=mechanistic_R_rev,
            state_R_irrev=mechanistic_R_irrev,
```

- [ ] **Step 7: Update tests that call `compare_multistep_models`**

Where tests call `compare_multistep_models`, change:

```python
        mechanistic.R_f,
        ekf,
```

to:

```python
        mechanistic.R_f,
        mechanistic.R_rev,
        mechanistic.R_irrev,
        ekf,
```

- [ ] **Step 8: Run prediction tests**

Run:

```powershell
pytest tests/test_pipeline_core.py::test_open_loop_forecast_ignores_future_observed_s3sf tests/test_pipeline_core.py::test_open_loop_forecast_keeps_day_one_mechanistic_when_ml_is_enabled_later tests/test_pipeline_core.py::test_compare_multistep_models_reports_mechanistic_ekf_and_ml_layers tests/test_pipeline_core.py::test_compare_multistep_models_expands_each_horizon_to_path_lead_days -q
```

Expected: PASS.

- [ ] **Step 9: Commit prediction integration**

```powershell
git add src/prediction.py tests/test_pipeline_core.py
git commit -m "feat: forecast with two-layer mechanistic states"
```

### Task 6: Serialize And Report New Mechanistic Parameters

**Files:**
- Modify: `src/run_ro_validation.py`
- Test: `tests/test_pipeline_core.py`

- [ ] **Step 1: Update `compare_multistep_models` call**

In `run_pipeline`, replace:

```python
            calibration.simulation.R_f,
            ekf,
```

with:

```python
            calibration.simulation.R_f,
            calibration.simulation.R_rev,
            calibration.simulation.R_irrev,
            ekf,
```

- [ ] **Step 2: Replace mechanistic params payload**

Replace the `"params"` dict under `"mechanistic"` with:

```python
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
```

- [ ] **Step 3: Update report header for mechanistic table**

Replace the mechanistic table header lines in `_render_report` with:

```python
    lines.append("| 单元 | R_m | alpha_rev | alpha_irrev | gamma_rev | k_cip_rev | k_cip_irrev | 权重(TOC,EC,浊度,pH) | 验证 RMSE | 验证 MAE | 验证 R² | 物理检查 |")
    lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: | --- |")
```

- [ ] **Step 4: Update mechanistic table rows**

Replace the `check_text` and row append in the mechanistic report section with:

```python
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
```

- [ ] **Step 5: Update mechanistic explanation**

Replace the single-state explanation line with:

```python
    lines.append("说明：`s3sf × tcf` 用于温度标准化，`R_rel=1/(s3sf×tcf)`，阻力分解为 `R_m + R_rev + R_irrev`；`R_rev` 表示可逆污染并允许自然恢复，`R_irrev` 表示慢速不可逆累积。")
```

- [ ] **Step 6: Run report smoke test on one unit**

Run:

```powershell
python -m src.run_ro_validation --units A01
```

Expected: command exits 0 and prints generated report paths. The report mechanistic section includes `alpha_rev`.

- [ ] **Step 7: Commit reporting source changes**

```powershell
git add src/run_ro_validation.py
git commit -m "feat: report two-layer mechanistic parameters"
```

### Task 7: Full Test Suite And All-Unit Validation

**Files:**
- Generated outputs under `data/`, `output/`, and `notebooks/`

- [ ] **Step 1: Run full tests**

Run:

```powershell
pytest -q
```

Expected: all tests pass.

- [ ] **Step 2: Run all-unit pipeline**

Run:

```powershell
$env:PYTHONIOENCODING="utf-8"
python -m src.run_ro_validation --all-units
```

Expected: command exits 0 and regenerates all-unit tables, figures, notebooks, and report.

- [ ] **Step 3: Compute aggregate h=14 and h=30 acceptance metrics**

Run:

```powershell
@'
import pandas as pd
from pathlib import Path

path = Path("output/tables/all_units_multistep_model_comparison.csv")
table = pd.read_csv(path)
mech = table[table["model"] == "mechanistic"].set_index("horizon")
h14 = float(mech.loc[14, "rmse"])
h30 = float(mech.loc[30, "rmse"])
print(f"h14={h14:.5f} target<=0.02446")
print(f"h30={h30:.5f} target<=0.02541")
if h14 > 0.02446 or h30 > 0.02541:
    raise SystemExit(1)
'@ | python -
```

Expected: command exits 0 and prints h=14 and h=30 RMSE at or below target.

- [ ] **Step 4: Inspect report for two-layer fields**

Run:

```powershell
rg -n "alpha_rev|R_rev|R_irrev|两层|可逆污染" output/ro_validation_report.md
```

Expected: matches in the mechanistic model section and model explanation.

- [ ] **Step 5: Record regenerated validation output status**

```powershell
git status --short data output notebooks
```

Expected: regenerated artifacts are visible for review. Do not run a broad `git add data output notebooks` in this workspace because existing generated files were already modified before this implementation.

### Task 8: Final Review

**Files:**
- Review: `src/ro_mechanistic.py`
- Review: `src/prediction.py`
- Review: `src/run_ro_validation.py`
- Review: `tests/test_pipeline_core.py`
- Review: `output/tables/all_units_multistep_model_comparison.csv`
- Review: `output/ro_validation_report.md`

- [ ] **Step 1: Check diff scope**

Run:

```powershell
git status --short
git diff --stat 5f52586..HEAD -- src tests docs/superpowers/plans docs/superpowers/specs
```

Expected: source and plan changes are limited to tests, mechanistic model, prediction integration, reporting, and implementation documents.

- [ ] **Step 2: Check no unfinished-work markers entered code or docs**

Run:

```powershell
@'
from pathlib import Path

needles = [
    ''.join(chr(c) for c in [84, 79, 68, 79]),
    ''.join(chr(c) for c in [84, 66, 68]),
    '待' + '定',
    '占' + '位',
    'implement ' + 'later',
    'fill in ' + 'details',
]
roots = [Path('src'), Path('tests'), Path('docs'), Path('output/ro_validation_report.md')]
matches = []
for root in roots:
    paths = [root] if root.is_file() else [p for p in root.rglob('*') if p.is_file()]
    for path in paths:
        text = path.read_text(encoding='utf-8', errors='ignore')
        for lineno, line in enumerate(text.splitlines(), 1):
            if any(needle in line for needle in needles):
                matches.append(f"{path}:{lineno}:{line}")
if matches:
    print('\n'.join(matches))
    raise SystemExit(1)
'@ | python -
```

Expected: no matches from new work.

- [ ] **Step 3: Summarize result for the user**

Include these items in the final response:

```text
- Changed pure mechanistic model from one-state R_f to two-layer R_rev/R_irrev.
- Verified pytest.
- Verified all-unit pipeline.
- Reported h=14 and h=30 pure-mechanistic RMSE versus targets.
- Mentioned any units that worsened materially, if present.
```

## Self-Review

Spec coverage:

- Two-layer `R_rev` and `R_irrev`: Tasks 2, 3, 5, 6.
- Long-step h=14/h=30 optimization and acceptance: Tasks 4 and 7.
- Existing data only: Tasks use current minimal dataset fields.
- Physical constraints: Tasks 2, 3, 4.
- Reporting and serialization: Task 6.
- Tests and verification: Tasks 1, 3, 5, 7.

Unfinished-marker scan:

- Plan contains no common unfinished-work markers.

Type consistency:

- `MechanisticParams` fields in tests, simulation, prediction, and reporting use the same names.
- `SimulationResult` fields `R_f`, `R_rev`, and `R_irrev` are passed consistently into `compare_multistep_models`.
