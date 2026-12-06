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
from sklearn.metrics import mean_squared_error, r2_score
from JET3 import load_ECOv002_calval_JET_inputs, process_JET_table

OBS_COL = "insitu_LE_Wm2"
LE_MODELS = [
    ("LE_Wm2", "JET Ensemble"),
    ("LE_BESS_Wm2", "BESS-JPL"),
    ("LE_PMJPL_Wm2", "PM-JPL"),
    ("LE_PTJPLSM_Wm2", "PT-JPL-SM"),
    ("LE_STIC_Wm2", "STIC-JPL"),
]
RAW_INPUT_VARS = ["ST_C", "Ta_C", "RH", "NDVI", "albedo"]


def run_jet_silent(samples_df: pd.DataFrame) -> pd.DataFrame:
    with open(os.devnull, "w") as fnull, contextlib.redirect_stdout(fnull), contextlib.redirect_stderr(fnull):
        return process_JET_table(samples_df, use_calibration=False)


def evaluate_domain(processed_df: pd.DataFrame, regime_name: str, common_sample: bool = True) -> pd.DataFrame:
    """Compute exact metrics matching ECOv003_JET_Combined_LE_Overlay_Scatter.ipynb."""
    if common_sample:
        eval_df = processed_df.dropna(subset=[OBS_COL] + [m[0] for m in LE_MODELS]).copy()
    else:
        eval_df = processed_df.copy()

    rows = []
    for col_name, label in LE_MODELS:
        sub = eval_df[[OBS_COL, col_name]].dropna()
        x_obs = sub[OBS_COL].values.astype(float)
        y_pred = sub[col_name].values.astype(float)

        m, b = np.polyfit(x_obs, y_pred, 1)
        r2_lin = r2_score(y_pred, m * x_obs + b)  # Exact formula from notebook Cell 3
        rmse = np.sqrt(mean_squared_error(x_obs, y_pred))
        bias = np.mean(y_pred - x_obs)

        rows.append({
            "Regime": regime_name,
            "Model": label,
            "N": len(sub),
            "R2": round(r2_lin, 4),
            "RMSE": round(rmse, 2),
            "Bias": round(bias, 2),
            "Slope": round(m, 3),
            "Intercept": round(b, 2),
        })

    res = pd.DataFrame(rows)
    res["RMSE_Rank"] = res["RMSE"].rank(ascending=True).astype(int)
    res["R2_Rank"] = res["R2"].rank(ascending=False).astype(int)
    return res


def main():
    raw_df = load_ECOv002_calval_JET_inputs()

    # 1. SATM Full Domain (NDVI >= 0.05, matching Combined_LE_Overlay_Scatter Cell 2)
    input_full = raw_df[raw_df["NDVI"] >= 0.05].copy().reset_index(drop=True)
    processed_full = run_jet_silent(input_full)

    # 2. AGU Operational Thermal Regime (0 <= ST_C <= 50, matching Coupled_Sensitivity Cell 1)
    processed_op = processed_full[
        (processed_full["ST_C"] >= 0.0) & (processed_full["ST_C"] <= 50.0)
    ].copy().reset_index(drop=True)

    # 3. AGU 5th-95th Percentile Hypercube Subset (matching Coupled_Sensitivity Cell 3 bounds)
    op_clean = processed_op.dropna(subset=RAW_INPUT_VARS).copy()
    op_clean["dT_C"] = op_clean["ST_C"] - op_clean["Ta_C"]
    rh_slope, rh_intercept = np.polyfit(op_clean["NDVI"], op_clean["RH"], 1)
    op_clean["RH_resid"] = op_clean["RH"] - (rh_slope * op_clean["NDVI"] + rh_intercept)

    coupled_vars = ["ST_C", "dT_C", "RH_resid", "NDVI", "albedo"]
    in_bounds = pd.Series(True, index=op_clean.index)
    for v in coupled_vars:
        lo, hi = np.percentile(op_clean[v], [5, 95])
        in_bounds &= (op_clean[v] >= lo) & (op_clean[v] <= hi)
    processed_agu_5_95 = op_clean[in_bounds].reset_index(drop=True)

    # Evaluate all three regimes (using common N across all 5 models for strict apples-to-apples)
    acc_satm = evaluate_domain(processed_full, "SATM_Full", common_sample=True)
    acc_op = evaluate_domain(processed_op, "AGU_Op_0_50C", common_sample=True)
    acc_5_95 = evaluate_domain(processed_agu_5_95, "AGU_5_95_Box", common_sample=True)

    print("=== 1. SATM Baseline Domain (NDVI >= 0.05, Common N) ===")
    print(acc_satm.set_index("Model").drop(columns=["Regime"]).to_string())

    print("\n=== 2. AGU Operational Regime (0 <= ST_C <= 50 °C, Common N) ===")
    print(acc_op.set_index("Model").drop(columns=["Regime"]).to_string())

    print("\n=== 3. AGU 5th-95th Percentile Box (0–50 °C + 5D 5-95% Filter, Common N) ===")
    print(acc_5_95.set_index("Model").drop(columns=["Regime"]).to_string())

    # Compare Shifts relative to SATM Baseline
    print("\n=== 4. Shift Summary: AGU Operational (0–50 °C) vs. SATM Baseline ===")
    diff_op = pd.DataFrame({
        "dN": acc_op.set_index("Model")["N"] - acc_satm.set_index("Model")["N"],
        "dR2": (acc_op.set_index("Model")["R2"] - acc_satm.set_index("Model")["R2"]).round(4),
        "dRMSE": (acc_op.set_index("Model")["RMSE"] - acc_satm.set_index("Model")["RMSE"]).round(2),
        "dBias": (acc_op.set_index("Model")["Bias"] - acc_satm.set_index("Model")["Bias"]).round(2),
        "Rank_SATM": acc_satm.set_index("Model")["RMSE_Rank"],
        "Rank_AGU_Op": acc_op.set_index("Model")["RMSE_Rank"],
    })
    print(diff_op.to_string())

    print("\n=== 5. Shift Summary: AGU 5th–95th Box vs. SATM Baseline ===")
    diff_box = pd.DataFrame({
        "dN": acc_5_95.set_index("Model")["N"] - acc_satm.set_index("Model")["N"],
        "dR2": (acc_5_95.set_index("Model")["R2"] - acc_satm.set_index("Model")["R2"]).round(4),
        "dRMSE": (acc_5_95.set_index("Model")["RMSE"] - acc_satm.set_index("Model")["RMSE"]).round(2),
        "dBias": (acc_5_95.set_index("Model")["Bias"] - acc_satm.set_index("Model")["Bias"]).round(2),
        "Rank_SATM": acc_satm.set_index("Model")["RMSE_Rank"],
        "Rank_AGU_Box": acc_5_95.set_index("Model")["RMSE_Rank"],
    })
    print(diff_box.to_string())


if __name__ == "__main__":
    main()