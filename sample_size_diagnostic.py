import itertools
import numpy as np
import pandas as pd
from sklearn.metrics import r2_score, root_mean_squared_error
from ECOv002_calval_tables import load_calval_table
from JET3 import process_JET_table

# 1. Load the raw 1,065-row calval table
df_raw = load_calval_table()
print(f"Total raw rows: {len(df_raw)}")

target_n = 999
target_dropped = len(df_raw) - target_n
print(f"Looking for filter combinations that drop {target_dropped} rows -> {target_n} rows\n")

matches = []

# --- CHECK 1: Single-column thresholds ---
for col in df_raw.select_dtypes(include=[np.number]).columns:
    for op_name, mask in [
        (f"{col} >= 0.05", df_raw[col] >= 0.05),
        (f"{col} > 0.05", df_raw[col] > 0.05),
        (f"{col} > 0", df_raw[col] > 0),
        (f"{col}.notna()", df_raw[col].notna()),
    ]:
        if mask.sum() == target_n:
            matches.append((op_name, df_raw[mask].copy()))

# --- CHECK 2: NDVI >= 0.05 + single-column .notna() or physical bound ---
base_mask = df_raw["NDVI"] >= 0.05
df_base = df_raw[base_mask]
print(f"Rows after NDVI >= 0.05: {len(df_base)} (need to drop {len(df_base) - target_n} more)\n")

for col in df_raw.columns:
    sub = df_base[df_base[col].notna()]
    if len(sub) == target_n:
        matches.append((f"NDVI >= 0.05 & {col}.notna()", sub.copy()))

    if pd.api.types.is_numeric_dtype(df_base[col]):
        for bound_name, b_mask in [
            (f"{col} <= 50", df_base[col] <= 50.0),
            (f"{col} <= 1", df_base[col] <= 1.0),
            (f"{col} >= 0", df_base[col] >= 0.0),
            (f"{col} > 0", df_base[col] > 0.0),
        ]:
            if b_mask.sum() == target_n:
                matches.append((f"NDVI >= 0.05 & {bound_name}", df_base[b_mask].copy()))

# --- CHECK 3: NDVI >= 0.05 + dropna(subset=...) for 2- and 3-column combinations ---
cols_with_nans = [c for c in df_base.columns if df_base[c].isna().any()]
for k in [2, 3]:
    for combo in itertools.combinations(cols_with_nans, k):
        sub = df_base.dropna(subset=list(combo))
        if len(sub) == target_n:
            matches.append((f"NDVI >= 0.05 + dropna(subset={list(combo)})", sub.copy()))

# --- REPORT ALL 999-ROW MATCHES ---
print(f"Found {len(matches)} exact 999-row filter match(es):")
for name, _ in matches:
    print(f"  * {name}")

# --- CHECK 4: Run JET3 on matching subsets and compare against SATM Slide Metrics ---
satm_targets = {
    ("Rn_verma_Wm2", "JET_Rn_verma_Wm2"): (0.69, 115.72),
    ("Rn_BESS_Wm2", "JET_Rn_BESS_Wm2"): (0.54, 116.27),
    ("LE_Wm2", "JET_LE_Wm2"): (0.61, 91.92),
    ("LE_PMJPL_Wm2", "JET_LE_PMJPL_Wm2"): (0.52, 104.29),
    ("LE_BESS_Wm2", "JET_LE_BESS_Wm2"): (0.55, 109.48),
    ("LE_PTJPLSM_Wm2", "JET_LE_PTJPLSM_Wm2"): (0.49, 133.17),
    ("LE_STIC_Wm2", "JET_LE_STIC_Wm2"): (0.39, 154.45),
}

print("\n--- Verifying Candidate Subsets Against SATM Slide Metrics ---")
for name, sub in matches:
    print(f"\nCandidate: {name}")
    processed = process_JET_table(sub.copy())
    for (obs_col, pred_col), (exp_r2, exp_rmse) in satm_targets.items():
        # Handle column naming variations in processed JET3 output
        actual_pred = pred_col if pred_col in processed.columns else pred_col.replace("JET_", "")
        if obs_col in processed.columns and actual_pred in processed.columns:
            valid = processed[[obs_col, actual_pred]].dropna()
            r2 = r2_score(valid[obs_col], valid[actual_pred])
            rmse = root_mean_squared_error(valid[obs_col], valid[actual_pred])
            print(
                f"  {obs_col:16s} | n={len(valid)} | "
                f"R2={r2:.4f} (slide: {exp_r2}) | RMSE={rmse:.2f} (slide: {exp_rmse})"
            )