import contextlib
import logging
import os
import warnings

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["KERAS_VERBOSE"] = "0"
logging.basicConfig(level=logging.ERROR, force=True)
logging.disable(logging.WARNING)
warnings.filterwarnings("ignore")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from SALib.analyze import sobol
from SALib.sample import sobol as sobol_sample

from JET3 import load_ECOv002_calval_JET_inputs, process_JET_table
from monte_carlo_sensitivity import divide_absolute_by_unperturbed, sensitivity_analysis

# 1. Load full (N=1,063) and [0, 50 C] bounded (N=270) datasets
raw_df = load_ECOv002_calval_JET_inputs()
df_full = raw_df[raw_df["NDVI"] >= 0.05].copy()

bounds_270 = {
    "ST_C": (0.0, 50.0),
    "NDVI": (0.05, 1.0),
    "albedo": (0.0, 1.0),
    "Ta_C": (0.0, np.inf),
    "RH": (0.0, np.inf),
    "AOT": (0.0, np.inf),
    "COT": (0.0, np.inf),
    "vapor_gccm": (0.0, np.inf),
    "ozone_cm": (0.0, np.inf),
    "elevation_m": (0.0, np.inf),
    "canopy_height_meters": (0.0, np.inf),
}
mask_270 = pd.Series(True, index=raw_df.index)
for var, (lo, hi) in bounds_270.items():
  if var in raw_df.columns:
    mask_270 &= (raw_df[var] >= lo) & (raw_df[var] <= hi)
df_270 = raw_df[mask_270].dropna().copy()

input_vars = ["ST_C", "Ta_C", "RH", "NDVI", "albedo"]
target_models = [
    "LE_Wm2",
    "LE_BESS_Wm2",
    "LE_PMJPL_Wm2",
    "LE_PTJPLSM_Wm2",
    "LE_STIC_Wm2",
]


def run_sobol_experiment(
    df: pd.DataFrame,
    mode: str = "standard",
    N: int = 256,
    seed: int = 42,
):
  """Modes:

  - 'standard': Unconstrained uniform Sobol on median baseline row
  - 'empirical_rows': Sample empirical baseline rows (preserves site SM/SWin
  context)
  - 'coupled_dT': Sample dT = ST_C - Ta_C instead of independent ST_C, keeping
  physical thermal coupling
  """
  sub = df.dropna(subset=input_vars).copy().reset_index(drop=True)
  sub["dT"] = sub["ST_C"] - sub["Ta_C"]

  if mode == "coupled_dT":
    vars_used = ["dT", "Ta_C", "RH", "NDVI", "albedo"]
    # Use 5th-95th percentiles to avoid extreme unphysical corners
    bounds = [
        [np.percentile(sub[v], 5), np.percentile(sub[v], 95)] for v in vars_used
    ]
  else:
    vars_used = input_vars
    bounds = [[sub[v].min(), sub[v].max()] for v in vars_used]

  problem = {
      "num_vars": len(vars_used),
      "names": vars_used,
      "bounds": bounds,
  }
  param_values = sobol_sample.sample(
      problem, N, calc_second_order=True, seed=seed
  )
  n_samples = len(param_values)

  if mode == "empirical_rows":
    rng = np.random.default_rng(seed)
    idx_draw = rng.integers(0, len(sub), size=n_samples)
    samples_df = sub.iloc[idx_draw].copy().reset_index(drop=True)
  else:
    base_row = sub.iloc[[0]].copy()
    for col, val in sub.select_dtypes(include=[np.number]).median().items():
      base_row[col] = val
    samples_df = pd.concat([base_row] * n_samples, ignore_index=True)

  for i, var in enumerate(vars_used):
    samples_df[var] = param_values[:, i]

  if mode == "coupled_dT":
    samples_df["ST_C"] = samples_df["Ta_C"] + samples_df["dT"]

  with (
      open(os.devnull, "w") as fnull,
      contextlib.redirect_stdout(fnull),
      contextlib.redirect_stderr(fnull),
  ):
    processed = process_JET_table(samples_df, use_calibration=False)

  results = {}
  for target in target_models:
    Y = processed[target].values.astype(float)
    if np.isnan(Y).any():
      Y = np.nan_to_num(Y, nan=np.nanmean(Y))
    Si = sobol.analyze(problem, Y, calc_second_order=True, seed=seed)
    st_vals = np.maximum(0.0, Si["ST"])
    results[target] = dict(zip(vars_used, np.round(st_vals, 3)))
  return pd.DataFrame(results).T


# 2. Run the 4 diagnostic regimes
print("=== 1. Standard Sobol (Full Bounds: -13 to 86 C, Median Row) ===")
res_full = run_sobol_experiment(df_full, mode="standard")
print(res_full, "\n")

print("=== 2. Bounded Sobol ([0 to 50 C], Median Row) ===")
res_270 = run_sobol_experiment(df_270, mode="standard")
print(res_270, "\n")

print(
    "=== 3. Bounded Sobol + Empirical Site Context (Preserves Site SM/SWin) ==="
)
res_emp = run_sobol_experiment(df_270, mode="empirical_rows")
print(res_emp, "\n")

print("=== 4. Bounded Sobol + Coupled dT = ST_C - Ta_C (5th-95th Pct) ===")
res_coupled = run_sobol_experiment(df_270, mode="coupled_dT")
print(res_coupled, "\n")

# 3. Quick Diagnostic Plot focusing on PT-JPL-SM and Ensemble driver shifts
fig, axes = plt.subplots(1, 2, figsize=(14, 5.2), sharey=True)
for ax, model_name, title in zip(
    axes,
    ["LE_PTJPLSM_Wm2", "LE_Wm2"],
    [
        "PT-JPL-SM Driver Shift Across Regimes",
        "JET Ensemble Driver Shift Across Regimes",
    ],
):
  comp = pd.DataFrame({
      "1. Full Standard": res_full.loc[model_name],
      "2. [0-50°C] Standard": res_270.loc[model_name],
      "3. [0-50°C] Empirical Sites": res_emp.loc[model_name],
  })
  comp.plot(
      kind="bar", ax=ax, width=0.75, edgecolor="black", colormap="viridis"
  )
  ax.set_title(title, fontweight="bold")
  ax.set_ylabel("Total-Order Sobol Index ($S_T$)", fontweight="bold")
  ax.set_xlabel("Input Driver", fontweight="bold")
  ax.tick_params(axis="x", rotation=0)
  ax.grid(axis="y", linestyle="--", alpha=0.4)

plt.suptitle(
    "Diagnostic: Why Sobol and Monte Carlo Disagree (Bounds vs. Site Context)",
    fontsize=13,
    fontweight="bold",
)
plt.tight_layout()
plt.show()