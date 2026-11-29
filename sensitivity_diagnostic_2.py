import contextlib
import logging
import os
import warnings

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["KERAS_VERBOSE"] = "0"
logging.basicConfig(level=logging.ERROR, force=True)
logging.disable(logging.WARNING)
warnings.filterwarnings("ignore")

import numpy as np
import pandas as pd
from SALib.analyze import sobol
from SALib.sample import sobol as sobol_sample

from JET3 import load_ECOv002_calval_JET_inputs, process_JET_table

raw_df = load_ECOv002_calval_JET_inputs()
df = raw_df[raw_df["NDVI"] >= 0.05].dropna(subset=["ST_C", "Ta_C", "RH", "NDVI", "albedo"]).copy()
df["dT"] = df["ST_C"] - df["Ta_C"]

# Fit linear conditional trend RH ~ NDVI to test residual humidity decorrelation
rh_slope, rh_intercept = np.polyfit(df["NDVI"], df["RH"], 1)
df["RH_resid"] = df["RH"] - (rh_slope * df["NDVI"] + rh_intercept)

models = ["LE_Wm2", "LE_BESS_Wm2", "LE_PMJPL_Wm2", "LE_PTJPLSM_Wm2", "LE_STIC_Wm2"]


def analyze_coupled_regime(sub_df, decorrelate_rh=False, N=256, seed=42):
    vars_used = ["dT", "Ta_C", "RH_resid" if decorrelate_rh else "RH", "NDVI", "albedo"]
    bounds = [[np.percentile(sub_df[v], 5), np.percentile(sub_df[v], 95)] for v in vars_used]
    problem = {"num_vars": len(vars_used), "names": vars_used, "bounds": bounds}

    param_values = sobol_sample.sample(problem, N, calc_second_order=True, seed=seed)
    base_row = sub_df.iloc[[0]].copy()
    for col, val in sub_df.select_dtypes(include=[np.number]).median().items():
        base_row[col] = val

    samples_df = pd.concat([base_row] * len(param_values), ignore_index=True)
    for i, var in enumerate(vars_used):
        samples_df[var] = param_values[:, i]

    samples_df["ST_C"] = samples_df["Ta_C"] + samples_df["dT"]
    if decorrelate_rh:
        samples_df["RH"] = np.clip(rh_slope * samples_df["NDVI"] + rh_intercept + samples_df["RH_resid"], 0.0, 1.0)

    with open(os.devnull, "w") as fnull, contextlib.redirect_stdout(fnull), contextlib.redirect_stderr(fnull):
        processed = process_JET_table(samples_df, use_calibration=False)

    st_rows, s2_rows = {}, {}
    for m in models:
        Y = np.nan_to_num(processed[m].values.astype(float), nan=np.nanmean(processed[m].values))
        Si = sobol.analyze(problem, Y, calc_second_order=True, seed=seed)
        st_rows[m] = dict(zip(vars_used, np.round(np.maximum(0.0, Si["ST"]), 3)))
        # Top pairwise S2 interactions involving dT (index 0)
        s2_rows[m] = {
            "dT x Ta_C": round(max(0.0, float(Si["S2"][0, 1])), 3),
            "dT x RH": round(max(0.0, float(Si["S2"][0, 2])), 3),
            "dT x NDVI": round(max(0.0, float(Si["S2"][0, 3])), 3),
        }
    return pd.DataFrame(st_rows).T, pd.DataFrame(s2_rows).T


# 1. Second-Order S2 Interactions on [0, 50 C]
df_270 = df[(df["ST_C"] >= 0) & (df["ST_C"] <= 50)]
st_coupled, s2_coupled = analyze_coupled_regime(df_270, decorrelate_rh=False)
print("=== 1. Pairwise Second-Order Sobol Interactions (S2) Involving dT ===")
print(s2_coupled, "\n")

# 2. Decorrelated RH | NDVI Check
st_decorr, _ = analyze_coupled_regime(df_270, decorrelate_rh=True)
print("=== 2. Coupled dT + Decorrelated RH_resid (Preserves r(NDVI, RH) = 0.73) ===")
print(st_decorr, "\n")

# 3. Regime Stratification: Arid/Low-NDVI vs. Vegetated/High-NDVI
st_arid, _ = analyze_coupled_regime(df[df["NDVI"] < 0.35], decorrelate_rh=False)
st_veg, _ = analyze_coupled_regime(df[df["NDVI"] >= 0.35], decorrelate_rh=False)
print("=== 3A. Sparse / Arid Regime (NDVI < 0.35) Coupled dT Sobol ST ===")
print(st_arid, "\n")
print("=== 3B. Dense Vegetation Regime (NDVI >= 0.35) Coupled dT Sobol ST ===")
print(st_veg)