import contextlib
from functools import partial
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
from sklearn.metrics import r2_score, root_mean_squared_error

import PMJPL.model as pm_model
from PMJPL.soil_moisture_constraint import calculate_fSM as orig_calculate_fSM
from JET3 import load_ECOv002_calval_JET_inputs, process_JET_table

# 1. Load Cal-Val dataset (NDVI >= 0.05)
raw_df = load_ECOv002_calval_JET_inputs()
df = (
    raw_df[raw_df["NDVI"] >= 0.05]
    .dropna(subset=["ST_C", "Ta_C", "RH", "NDVI", "albedo"])
    .copy()
    .reset_index(drop=True)
)
df["dT"] = df["ST_C"] - df["Ta_C"]

# Identify in-situ LE column
obs_col = "LEcorr25" if "LEcorr25" in df.columns else "LE_Wm2"

# Precompute Saltelli samples for Coupled dT Sobol (Sparse vs. Dense Vegetation)
def build_sobol_samples(sub_df, N=256, seed=42):
    vars_used = ["dT", "Ta_C", "RH", "NDVI", "albedo"]
    bounds = [[np.percentile(sub_df[v], 5), np.percentile(sub_df[v], 95)] for v in vars_used]
    problem = {"num_vars": len(vars_used), "names": vars_used, "bounds": bounds}
    param_values = sobol_sample.sample(problem, N, calc_second_order=False, seed=seed)

    base_row = sub_df.iloc[[0]].copy()
    for col, val in sub_df.select_dtypes(include=[np.number]).median().items():
        base_row[col] = val

    samples_df = pd.concat([base_row] * len(param_values), ignore_index=True)
    for i, var in enumerate(vars_used):
        samples_df[var] = param_values[:, i]
    samples_df["ST_C"] = samples_df["Ta_C"] + samples_df["dT"]
    return problem, samples_df

prob_arid, samp_arid = build_sobol_samples(df[df["NDVI"] < 0.35])
prob_veg, samp_veg = build_sobol_samples(df[df["NDVI"] >= 0.35])

# +5 C perturbation input table
df_plus5 = df.copy()
df_plus5["ST_C"] = df["ST_C"] + 5.0

beta_values = [200.0, 500.0, 1000.0, 1500.0, 2000.0]
records = []

try:
    for beta in beta_values:
        # Monkey-patch calculate_fSM inside PMJPL.model namespace
        pm_model.calculate_fSM = partial(orig_calculate_fSM, beta=beta)

        with open(os.devnull, "w") as fnull, contextlib.redirect_stdout(fnull), contextlib.redirect_stderr(fnull):
            base_out = process_JET_table(df, use_calibration=False)
            pert_out = process_JET_table(df_plus5, use_calibration=False)
            arid_out = process_JET_table(samp_arid, use_calibration=False)
            veg_out = process_JET_table(samp_veg, use_calibration=False)

        # Compute empirical fSM distribution for diagnostics
        SVP_Pa = 610.7 * np.exp((17.27 * df["Ta_C"]) / (df["Ta_C"] + 237.3))
        VPD_Pa = np.clip(SVP_Pa * (1.0 - df["RH"]), 0.0, None)
        fsm_vals = df["RH"] ** (VPD_Pa / beta)

        # Cal-Val accuracy metrics (PM-JPL and JET Ensemble)
        valid_pm = df[[obs_col]].assign(pred=base_out["LE_PMJPL_Wm2"]).dropna()
        r2_pm = r2_score(valid_pm[obs_col], valid_pm["pred"])
        rmse_pm = root_mean_squared_error(valid_pm[obs_col], valid_pm["pred"])
        bias_pm = float(np.mean(valid_pm["pred"] - valid_pm[obs_col]))

        valid_ens = df[[obs_col]].assign(pred=base_out["LE_Wm2"]).dropna()
        r2_ens = r2_score(valid_ens[obs_col], valid_ens["pred"])
        rmse_ens = root_mean_squared_error(valid_ens[obs_col], valid_ens["pred"])

        # Thermal slope (+5 C ST_C perturbation)
        dLE_pm = pert_out["LE_PMJPL_Wm2"] - base_out["LE_PMJPL_Wm2"]
        slope_all = float(np.nanmedian(dLE_pm / 5.0))
        slope_arid = float(np.nanmedian(dLE_pm[df["NDVI"] < 0.35] / 5.0))

        # Coupled dT Sobol ST
        Y_arid = np.nan_to_num(arid_out["LE_PMJPL_Wm2"].values.astype(float), nan=np.nanmean(arid_out["LE_PMJPL_Wm2"].values))
        Si_arid = sobol.analyze(prob_arid, Y_arid, calc_second_order=False, seed=42)
        st_dt_arid = max(0.0, float(Si_arid["ST"][0]))

        Y_veg = np.nan_to_num(veg_out["LE_PMJPL_Wm2"].values.astype(float), nan=np.nanmean(veg_out["LE_PMJPL_Wm2"].values))
        Si_veg = sobol.analyze(prob_veg, Y_veg, calc_second_order=False, seed=42)
        st_dt_veg = max(0.0, float(Si_veg["ST"][0]))

        records.append({
            "beta (Pa)": int(beta),
            "Mean fSM": round(float(np.mean(fsm_vals)), 3),
            "PM R2": round(r2_pm, 4),
            "PM RMSE": round(rmse_pm, 2),
            "PM Bias": round(bias_pm, 2),
            "JET Ens R2": round(r2_ens, 4),
            "JET Ens RMSE": round(rmse_ens, 2),
            "dLE/dST All": round(slope_all, 3),
            "dLE/dST Arid": round(slope_arid, 3),
            "Sobol ST(dT) Arid": round(st_dt_arid, 4),
            "Sobol ST(dT) Veg": round(st_dt_veg, 4),
        })
finally:
    # Always restore original calculate_fSM
    pm_model.calculate_fSM = orig_calculate_fSM

res_df = pd.DataFrame(records)
print("=== PM-JPL Soil Moisture Beta Parameter Sweep (Monkey-Patch Experiment) ===")
print(res_df.to_string(index=False))

# 2. Plot Accuracy & Thermal Sensitivity Trade-off Across Beta
fig, axes = plt.subplots(1, 3, figsize=(16.5, 4.8))

axes[0].plot(res_df["beta (Pa)"], res_df["PM RMSE"], marker="o", lw=2, color="#0072B2", label="PM-JPL RMSE")
axes[0].plot(res_df["beta (Pa)"], res_df["JET Ens RMSE"], marker="s", lw=2, color="black", label="JET Ensemble RMSE")
axes[0].axvline(200, color="gray", ls="--", lw=1, label="Default MOD16 (200 Pa)")
axes[0].axvline(1000, color="#009E73", ls=":", lw=1.5, label="PT-JPL Value (1000 Pa)")
axes[0].set_title("A. Cal-Val RMSE vs. Beta (W m⁻²)", fontweight="bold")
axes[0].set_xlabel("Beta (Pa)", fontweight="bold")
axes[0].set_ylabel("RMSE (W m⁻²)", fontweight="bold")
axes[0].legend(fontsize=8.5)
axes[0].grid(True, alpha=0.35)

axes[1].plot(res_df["beta (Pa)"], res_df["PM Bias"], marker="o", lw=2, color="#D55E00")
axes[1].axhline(0, color="black", lw=1, ls="--")
axes[1].axvline(200, color="gray", ls="--", lw=1)
axes[1].axvline(1000, color="#009E73", ls=":", lw=1.5)
axes[1].set_title("B. PM-JPL Mean Bias vs. Beta (W m⁻²)", fontweight="bold")
axes[1].set_xlabel("Beta (Pa)", fontweight="bold")
axes[1].set_ylabel("Mean Bias (Pred - Obs, W m⁻²)", fontweight="bold")
axes[1].grid(True, alpha=0.35)

axes[2].plot(res_df["beta (Pa)"], res_df["Sobol ST(dT) Arid"], marker="o", lw=2, color="#E69F00", label="Sparse/Arid (NDVI < 0.35)")
axes[2].plot(res_df["beta (Pa)"], res_df["Sobol ST(dT) Veg"], marker="s", lw=2, color="#009E73", label="Dense Canopy (NDVI ≥ 0.35)")
axes[2].axvline(200, color="gray", ls="--", lw=1)
axes[2].axvline(1000, color="#009E73", ls=":", lw=1.5)
axes[2].set_title("C. Coupled dT Sobol Sensitivity vs. Beta", fontweight="bold")
axes[2].set_xlabel("Beta (Pa)", fontweight="bold")
axes[2].set_ylabel("Sobol Total-Order Index $S_T (dT)$", fontweight="bold")
axes[2].legend(fontsize=8.5)
axes[2].grid(True, alpha=0.35)

plt.suptitle("PM-JPL Beta Parameter Experiment: Restoring the Soil Evaporation Thermal Pathway", fontsize=13, fontweight="bold", y=1.02)
plt.tight_layout()
plt.show()