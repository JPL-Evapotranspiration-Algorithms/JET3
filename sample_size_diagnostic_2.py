import pandas as pd
from sklearn.metrics import r2_score, root_mean_squared_error
from ECOv002_calval_tables import load_calval_table

df_raw = load_calval_table()
df_base = df_raw[df_raw["NDVI"] >= 0.05]

# Verify all 10 combinations yield the exact same 999 row indices
subsets = [
    df_base.dropna(subset=["LEcorr25", "RH_percentage", "ESIrn_STIC"]),
    df_base.dropna(subset=["LEcorr25", "RH_percentage", "ESIrn_PTJPLSM"]),
    df_base.dropna(subset=["LEcorr25", "RH_percentage", "ESIrn_MOD16"]),
    df_base.dropna(subset=["LEcorr25", "RH_percentage", "ESIrn_BESS"]),
    df_base.dropna(subset=["LEcorr25", "insitu_RH", "ESIrn_STIC"]),
]
all_identical = all(s.index.equals(subsets[0].index) for s in subsets)
print(f"All candidate filters select the exact same 999 rows: {all_identical}")

sub = subsets[0]
print("\nColumns available in calval table:")
print([c for c in sub.columns if any(k in c for k in ["Rn", "LE", "ET", "BESS", "PM", "PT", "STIC"])])

# Check any precomputed JET vs In-Situ columns directly
satm_targets = {
    ("Rn_verma_Wm2", "JET_Rn_verma_Wm2"): (0.69, 115.72),
    ("Rn_BESS_Wm2", "JET_Rn_BESS_Wm2"): (0.54, 116.27),
    ("LE_Wm2", "JET_LE_Wm2"): (0.61, 91.92),
    ("LE_PMJPL_Wm2", "JET_LE_PMJPL_Wm2"): (0.52, 104.29),
    ("LE_BESS_Wm2", "JET_LE_BESS_Wm2"): (0.55, 109.48),
    ("LE_PTJPLSM_Wm2", "JET_LE_PTJPLSM_Wm2"): (0.49, 133.17),
    ("LE_STIC_Wm2", "JET_LE_STIC_Wm2"): (0.39, 154.45),
}

print("\n--- Precomputed Metric Comparison (n=999) ---")
for (obs_col, pred_col), (exp_r2, exp_rmse) in satm_targets.items():
    if obs_col in sub.columns and pred_col in sub.columns:
        valid = sub[[obs_col, pred_col]].dropna()
        r2 = r2_score(valid[obs_col], valid[pred_col])
        rmse = root_mean_squared_error(valid[obs_col], valid[pred_col])
        print(f"{obs_col:16s} | n={len(valid)} | R2={r2:.4f} (slide: {exp_r2}) | RMSE={rmse:.2f} (slide: {exp_rmse})")