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
from PMJPL import PMJPL
from PTJPLSM import PTJPLSM

# 1. Load Cal-Val dataset (NDVI >= 0.05)
raw_df = load_ECOv002_calval_JET_inputs()
df = (
    raw_df[raw_df["NDVI"] >= 0.05]
    .dropna(subset=["ST_C", "Ta_C", "RH", "NDVI", "albedo"])
    .copy()
    .reset_index(drop=True)
)
df["dT"] = df["ST_C"] - df["Ta_C"]

with (
    open(os.devnull, "w") as fnull,
    contextlib.redirect_stdout(fnull),
    contextlib.redirect_stderr(fnull),
):
  base_out = process_JET_table(df, use_calibration=False)

# 2. Controlled +5 C Surface Temperature Perturbation (Holding Ta_C, RH, NDVI, albedo fixed)
df_plus5 = df.copy()
df_plus5["ST_C"] = df["ST_C"] + 5.0

with (
    open(os.devnull, "w") as fnull,
    contextlib.redirect_stdout(fnull),
    contextlib.redirect_stderr(fnull),
):
  pert_out = process_JET_table(df_plus5, use_calibration=False)

dST = 5.0
dRn = pert_out["Rn_verma_Wm2"] - base_out["Rn_verma_Wm2"]
dG = pert_out["G_Wm2"] - base_out["G_Wm2"]
dAvail = dRn - dG  # Change in available energy (Rn - G)

dLE_pm = pert_out["LE_PMJPL_Wm2"] - base_out["LE_PMJPL_Wm2"]
dLE_pt = pert_out["LE_PTJPLSM_Wm2"] - base_out["LE_PTJPLSM_Wm2"]
dLE_bess = pert_out["LE_BESS_Wm2"] - base_out["LE_BESS_Wm2"]
dLE_stic = pert_out["LE_STIC_Wm2"] - base_out["LE_STIC_Wm2"]

valid = (
    np.isfinite(dAvail)
    & (dAvail.abs() > 1.0)
    & np.isfinite(dLE_pm)
    & np.isfinite(dLE_pt)
)

print(
    "=== 1. Step-by-Step Thermal Propagation (+5 °C ST_C Perturbation, Median"
    " Values) ==="
)
summary_step = pd.DataFrame({
    "Quantity": [
        "dRn_verma / dST_C (W m^-2 K^-1)",
        "dG_SEBAL / dST_C (W m^-2 K^-1)",
        "d(Rn - G) / dST_C (W m^-2 K^-1)",
        "Transmission Ratio: dLE_PMJPL / d(Rn - G)",
        "Transmission Ratio: dLE_PTJPLSM / d(Rn - G)",
        "Net Thermal Slope PM-JPL: dLE / dST_C (W m^-2 K^-1)",
        "Net Thermal Slope PT-JPL-SM: dLE / dST_C (W m^-2 K^-1)",
        "Net Thermal Slope BESS-JPL: dLE / dST_C (W m^-2 K^-1)",
        "Net Thermal Slope STIC-JPL: dLE / dST_C (W m^-2 K^-1)",
    ],
    "All Sites (N=1,059)": [
        np.nanmedian(dRn[valid] / dST),
        np.nanmedian(dG[valid] / dST),
        np.nanmedian(dAvail[valid] / dST),
        np.nanmedian(dLE_pm[valid] / dAvail[valid]),
        np.nanmedian(dLE_pt[valid] / dAvail[valid]),
        np.nanmedian(dLE_pm[valid] / dST),
        np.nanmedian(dLE_pt[valid] / dST),
        np.nanmedian(dLE_bess[valid] / dST),
        np.nanmedian(dLE_stic[valid] / dST),
    ],
    "Sparse/Arid (NDVI < 0.35)": [
        np.nanmedian(dRn[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(dG[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(dAvail[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(
            dLE_pm[valid & (df["NDVI"] < 0.35)]
            / dAvail[valid & (df["NDVI"] < 0.35)]
        ),
        np.nanmedian(
            dLE_pt[valid & (df["NDVI"] < 0.35)]
            / dAvail[valid & (df["NDVI"] < 0.35)]
        ),
        np.nanmedian(dLE_pm[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(dLE_pt[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(dLE_bess[valid & (df["NDVI"] < 0.35)] / dST),
        np.nanmedian(dLE_stic[valid & (df["NDVI"] < 0.35)] / dST),
    ],
    "Dense Canopy (NDVI >= 0.35)": [
        np.nanmedian(dRn[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(dG[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(dAvail[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(
            dLE_pm[valid & (df["NDVI"] >= 0.35)]
            / dAvail[valid & (df["NDVI"] >= 0.35)]
        ),
        np.nanmedian(
            dLE_pt[valid & (df["NDVI"] >= 0.35)]
            / dAvail[valid & (df["NDVI"] >= 0.35)]
        ),
        np.nanmedian(dLE_pm[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(dLE_pt[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(dLE_bess[valid & (df["NDVI"] >= 0.35)] / dST),
        np.nanmedian(dLE_stic[valid & (df["NDVI"] >= 0.35)] / dST),
    ],
})
print(summary_step.to_string(index=False, float_format=lambda x: f"{x:+.3f}"))


# 3. Inspect Internal PM-JPL Damping Terms (rs/ra resistance factor & fSM) vs. PT-JPL-SM Multipliers
# Run a representative median site across NDVI to inspect the exact analytical damping factors
def inspect_internal_damping(sub_df):
  med = sub_df.select_dtypes(include=[np.number]).median()
  from rasters import Point

  geom = Point(float(med["lon"]), float(med["lat"]))
  t_utc = pd.to_datetime(sub_df["time_UTC"].iloc[0])

  pm_res = PMJPL(
      NDVI=np.array([med["NDVI"]]),
      ST_C=np.array([med["ST_C"]]),
      emissivity=np.array([med["emissivity"]]),
      albedo=np.array([med["albedo"]]),
      Rn_Wm2=np.array([base_out["Rn_verma_Wm2"].median()]),
      G_Wm2=np.array([base_out["G_Wm2"].median()]),
      Ta_C=np.array([med["Ta_C"]]),
      Tmin_C=np.array([med["Tmin_C"]]),
      RH=np.array([med["RH"]]),
      elevation_m=np.array([med["elevation_m"]]),
      IGBP=np.array([int(med["IGBP"])]),
      geometry=geom,
      time_UTC=t_utc,
      offline_mode=True,
  )
  pt_res = PTJPLSM(
      NDVI=np.array([med["NDVI"]]),
      ST_C=np.array([med["ST_C"]]),
      emissivity=np.array([med["emissivity"]]),
      albedo=np.array([med["albedo"]]),
      Rn_Wm2=np.array([base_out["Rn_verma_Wm2"].median()]),
      G_Wm2=np.array([base_out["G_Wm2"].median()]),
      Ta_C=np.array([med["Ta_C"]]),
      RH=np.array([med["RH"]]),
      soil_moisture=np.array([med["SM"]]),
      Topt_C=np.array([med["Topt_C"]]),
      fAPARmax=np.array([med["fAPARmax"]]),
      field_capacity=np.array([med["field_capacity"]]),
      wilting_point=np.array([med["wilting_point"]]),
      canopy_height_meters=np.array([med["canopy_height_meters"]]),
      geometry=geom,
      time_UTC=t_utc,
      offline_mode=True,
  )
  delta = float(pm_res["delta_Pa"][0])
  gamma = 67.0
  rs = float(pm_res["rs"][0])
  ra = float(pm_res["ra"][0])
  fSM = float(pm_res["fSM"][0])

  pm_canopy_gain = delta / (delta + gamma * (1.0 + rs / ra))
  pt_gain = 1.26 * (delta / (delta + gamma))
  return {
      "PM rs (s/m)": rs,
      "PM ra (s/m)": ra,
      "PM (1 + rs/ra)": 1.0 + rs / ra,
      "PM fSM = RH^(VPD/200)": fSM,
      "PM dLEc/dAc = delta/(delta + gamma*(1+rs/ra))": pm_canopy_gain,
      "PT-JPL-SM max gain = 1.26*delta/(delta+gamma)": pt_gain,
  }


print("\n=== 2. Analytical Gain Comparison at Median Ecosystem State ===")
for name, subset in [
    ("Sparse/Arid (NDVI < 0.35)", df[df["NDVI"] < 0.35]),
    ("Dense Canopy (NDVI >= 0.35)", df[df["NDVI"] >= 0.35]),
]:
  stats = inspect_internal_damping(subset)
  print(f"\n[{name}]")
  for k, v in stats.items():
    print(f"  {k:48s}: {v:.3f}")


# 4. Counterfactual Test: Coupled dT Sobol with Rn_model_name='verma' vs 'BESS' & Total Variance Comparison
def coupled_sobol_variance_check(
    sub_df, rn_model="verma", N=256, seed=42
):
  vars_used = ["dT", "Ta_C", "RH", "NDVI", "albedo"]
  bounds = [
      [np.percentile(sub_df[v], 5), np.percentile(sub_df[v], 95)]
      for v in vars_used
  ]
  problem = {"num_vars": len(vars_used), "names": vars_used, "bounds": bounds}
  param_values = sobol_sample.sample(
      problem, N, calc_second_order=False, seed=seed
  )

  base_row = sub_df.iloc[[0]].copy()
  for col, val in sub_df.select_dtypes(include=[np.number]).median().items():
    base_row[col] = val

  samples_df = pd.concat([base_row] * len(param_values), ignore_index=True)
  for i, var in enumerate(vars_used):
    samples_df[var] = param_values[:, i]
  samples_df["ST_C"] = samples_df["Ta_C"] + samples_df["dT"]

  with (
      open(os.devnull, "w") as fnull,
      contextlib.redirect_stdout(fnull),
      contextlib.redirect_stderr(fnull),
  ):
    proc = process_JET_table(
        samples_df, Rn_model_name=rn_model, use_calibration=False
    )

  rows = []
  for col, label in [
      ("LE_PMJPL_Wm2", "PM-JPL"),
      ("LE_PTJPLSM_Wm2", "PT-JPL-SM"),
  ]:
    Y = np.nan_to_num(
        proc[col].values.astype(float), nan=np.nanmean(proc[col].values)
    )
    Si = sobol.analyze(problem, Y, calc_second_order=False, seed=seed)
    tot_var = float(np.var(Y))
    st_dt = max(0.0, float(Si["ST"][0]))
    st_ndvi = max(0.0, float(Si["ST"][3]))
    rows.append({
        "Rn Source": rn_model,
        "Model": label,
        "Total Var(LE) [(W/m2)^2]": round(tot_var, 1),
        "Abs dT Var = ST_dT * Var(LE)": round(st_dt * tot_var, 1),
        "Sobol ST (dT)": round(st_dt, 4),
        "Sobol ST (NDVI)": round(st_ndvi, 4),
    })
  return pd.DataFrame(rows)


print(
    "\n=== 3. Variance Denominator & Counterfactual Rn Source (Dense Canopy"
    " NDVI >= 0.35) ==="
)
df_veg = df[df["NDVI"] >= 0.35]
print(
    pd.concat([
        coupled_sobol_variance_check(df_veg, rn_model="verma"),
        coupled_sobol_variance_check(df_veg, rn_model="BESS"),
    ]).to_string(index=False)
)

# 5. Plot Comparison of dLE vs d(Rn - G) Transmission
fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4), sharey=True)
for ax, (col, label, color) in zip(
    axes,
    [
        ("LE_PMJPL_Wm2", "PM-JPL (Penman-Monteith)", "#0072B2"),
        ("LE_PTJPLSM_Wm2", "PT-JPL-SM (Priestley-Taylor)", "#009E73"),
    ],
):
  dLE = pert_out[col] - base_out[col]
  m_valid = valid & np.isfinite(dLE)
  ax.scatter(
      dAvail[m_valid], dLE[m_valid], c=df.loc[m_valid, "NDVI"], cmap="YlGn", s=12, alpha=0.7
  )
  ax.axhline(0, color="gray", lw=1, ls="--")
  ax.axvline(0, color="gray", lw=1, ls="--")
  ax.plot([-60, 10], [-60, 10], color="black", lw=1.2, ls=":", label="1:1 (100% Energy Transmission)")
  slope = np.nanmedian(dLE[m_valid] / dAvail[m_valid])
  ax.set_title(f"{label}\nMedian Transmission dLE / d(Rn - G) = {slope:.2f}", fontweight="bold")
  ax.set_xlabel("Change in Available Energy d(Rn - G) for +5 °C ST_C (W m⁻²)", fontweight="bold")
  ax.grid(True, alpha=0.35)
  ax.legend(loc="upper left")

axes[0].set_ylabel("Change in Latent Heat Flux dLE (W m⁻²)", fontweight="bold")
cbar = fig.colorbar(axes[1].collections[0], ax=axes, shrink=0.88, label="NDVI")
plt.suptitle("Why PM-JPL Attenuates the Net Radiation Thermal Signal Relative to PT-JPL-SM", fontsize=13, fontweight="bold", y=1.02)
plt.tight_layout()
plt.show()