# Technical Audit: Sample Size ($N$) Discrepancy Between AGU 2026 Strategy and SATM Reproduction (`JET3`)

**Date:** November 24, 2026  
**Prepared For:** Gregory H. Halverson (NASA Jet Propulsion Laboratory, 321H)  
**Reference Documents:**
1. `2026-11-24 AGU Strategy.md` (AGU 2026 Annual Meeting Strategy & Execution Plan)
2. `ECOv003_JET_SATM_Reproduction.pdf` (Notebook reproducing the August 12, 2026 ECOSTRESS Science and Applications Team Meeting [SATM] presentations)

---

## 1. Executive Summary

A direct comparison between the draft **AGU 2026 Strategy** (`2026-11-24 AGU Strategy.md`) and the **ECOSTRESS Collection 3 SATM Reproduction Notebook** (`ECOv003_JET_SATM_Reproduction.pdf`) identified a systematic discrepancy in reported validation sample sizes ($N$):

* **AGU 2026 Strategy Draft:** Cites **$N = 999$** observations across 121 flux tower sites after applying an $\text{NDVI} \ge 0.05$ filter.
* **SATM Reproduction Notebook (`JET3`):** Starts with **$1,065$** raw rows in `load_ECOv002_calval_JET_inputs()`. Applying only the $\text{NDVI} \ge 0.05$ filter (`use_dropna=False`) yields **$N = 1,063$** observations for the `JET3` ensemble and `BESS-JPL`, and **$N = 1,059$** observations for `Verma Rn`, `PM-JPL`, `PT-JPL-SM`, and `STIC-JPL`.

To maintain strict numerical consistency with the August 2026 SATM presentations, all AGU 2026 poster text, figure captions, and benchmark tables should transition from **$N = 999$** to **$N = 1,063$ / $1,059$** (and explicitly note **$N = 270$** where the bounded $[0, 50^\circ\text{C}]$ complete-case subset is referenced).

---

## 2. Root-Cause Breakdown of Sample Counts in `JET3`

The `ECOv002-calval-tables` dataset loaded by `load_ECOv002_calval_JET_inputs()` contains **$1,065$ total rows**. Depending on filtering criteria and variable-specific missingness (`NaN` handling), the notebook partitions the dataset into distinct sample sizes:

| Dataset Partition / Model Output | Filtering & Missing-Data Rule | Sample Size ($N$) | SATM Presentation Reference |
| :--- | :--- | :---: | :--- |
| **Raw Cal-Val Input Table** | Unfiltered `load_ECOv002_calval_JET_inputs()` | **1,065** | Deck 2, Slide 3 |
| **Full Collection 3 Cal-Val Subset** | `NDVI >= 0.05` (`use_dropna=False`), full empirical $\text{ST}_C$ range ($-13.19^\circ\text{C}$ to $86.11^\circ\text{C}$) | **1,063** | Deck 1, Slides 4–5, 8; Deck 2, Slides 4, 9 |
| **JET3 Ensemble (`LE_Wm2`, `ET_daylight_kg`)** | Valid non-`NaN` pairs within `input_df_full` ($N=1,063$) | **1,063** | Deck 1, Slides 4–5 |
| **BESS-JPL (`Rn_BESS_Wm2`, `LE_BESS_Wm2`)** | Valid non-`NaN` pairs within `input_df_full` ($N=1,063$) | **1,063** | Deck 1, Slide 8; Deck 2, Slides 4, 9 |
| **Verma Net Radiation (`Rn_verma_Wm2`)** | Valid non-`NaN` pairs within `input_df_full` ($4$ rows drop due to missing inputs/outputs) | **1,059** | Deck 2, Slide 4 |
| **PM-JPL (`LE_PMJPL_Wm2`)** | Valid non-`NaN` pairs within `input_df_full` ($4$ rows drop) | **1,059** | Deck 2, Slide 9 |
| **PT-JPL-SM (`LE_PTJPLSM_Wm2`)** | Valid non-`NaN` pairs within `input_df_full` ($4$ rows drop) | **1,059** | Deck 2, Slide 9 |
| **STIC-JPL (`LE_STIC_Wm2`)** | Valid non-`NaN` pairs within `input_df_full` ($4$ rows drop) | **1,059** | Deck 1, Slide 9; Deck 2, Slide 9 |
| **Bounded Complete-Case Subset** | Complete-case (`dropna()`) with $0 \le \text{ST}_C \le 50^\circ\text{C}$, $0.05 \le \text{NDVI} \le 1.0$, and non-negative meteorological/surface bounds | **270** | Deck 2, Slide 14b (BESS-JPL bounded LOWESS) & Slide 15 (Calibration) |

### Why $N = 999$ Appeared in Earlier Drafts
The $N = 999$ figure in `2026-11-24 AGU Strategy.md` reflects an intermediate or stricter row-filtering pass (such as dropping rows with missing auxiliary variables across all columns simultaneously or bounding extreme outliers prior to `use_dropna=False` standardization in the August 2026 SATM pipeline). Because the published SATM accuracy metrics ($R^2 = 0.61$, $\text{RMSE} = 91.92\text{ W m}^{-2}$ for ensemble $LE$) were computed on the **$N = 1,063$** (`use_dropna=False`) dataset, citing $N = 999$ alongside SATM metrics creates a methodological mismatch.

---

## 3. Downstream Metric Impacts Associated with Sample Size

Reconciling the sample size also resolves several subtle parameter differences between the AGU strategy draft and the SATM reproduction:

1. **Ensemble Benchmark Inclusion ($N = 1,063$):**
   * The AGU strategy draft omitted the `JET3` ensemble row from its quantitative reference matrix. Including it ($N = 1,063$, $R^2 = 0.61$, $\text{RMSE} = 91.92\text{ W m}^{-2}$ for $LE$; $R^2 = 0.56$, $\text{RMSE} = 1.31\text{ kg}$ for daylight ET) anchors the Collection 3 story on the exact SATM Deck 1 Slide 4–5 headline numbers.
2. **Full Bounds ($N = 1,063$) vs. Bounded Subset ($N = 270$) Sobol Indices:**
   * In the AGU strategy draft, `BESS-JPL` $LE$ Sobol sensitivity was listed as $S_1 = 0.32, S_T = 0.56$.
   * In the SATM reproduction notebook, `BESS-JPL` $LE$ on the **full empirical bounds ($N = 1,063$, $-13.19 \le \text{ST}_C \le 86.11^\circ\text{C}$)** yields **$S_1 = 0.401, S_T = 0.638$** (Deck 2, Slide 13), whereas on the **bounded $[0, 50^\circ\text{C}]$ complete-case subset ($N = 270$)** it yields **$S_1 = 0.323, S_T = 0.421$** (Deck 2, Slide 14b).
3. **Exact Constituent Sample Counts ($N = 1,063$ vs. $N = 1,059$):**
   * Four observations in `input_df_full` ($N = 1,063$) produce valid outputs for `BESS-JPL` and the `JET3` ensemble (`N = 1,063`) but evaluate to `NaN` in `Verma Rn`, `PM-JPL`, `PT-JPL-SM`, and `STIC-JPL` (`N = 1,059`). Explicitly reporting both counts (or noting "$N = 1,063$ [$N = 1,059$ for standalone models]") prevents confusion during peer review and poster Q&A.

---

## 4. Recommended Poster & Text Revisions

To ensure 100% consistency across your AGU 2026 abstract, poster figures, and spoken narrative:

* **Column 1 (Methods Text):** Replace *"N = 999 eddy covariance benchmark (ECOv002-calval-tables, NDVI ≥ 0.05)"* with:
  > *"Collection 3 Cal-Val benchmark ($N = 1,063$ observations filtered at $\text{NDVI} \ge 0.05$ from $1,065$ total records across $121$ flux tower sites; $N = 1,059$ for standalone constituent models; $N = 270$ complete-case $[0, 50^\circ\text{C}]$ subset)."*
* **Column 2 (Figure Captions):**
  * **Figure 1 (Site Map):** Reference the $121$ flux tower sites contributing the $N = 1,063$ post-filter observations.
  * **Figure 2 ($R_n$ Comparison):** Note $N = 1,059$ for Verma $R_n$ ($R^2 = 0.69$, $\text{RMSE} = 115.72\text{ W m}^{-2}$) and $N = 1,063$ for BESS-JPL $R_n$ ($R^2 = 0.54$, $\text{RMSE} = 116.27\text{ W m}^{-2}$).
  * **Figures 3 & 4 (Sensitivity Analyses):** Specify full empirical bounds ($N = 1,063$, $-13.19^\circ\text{C}$ to $86.11^\circ\text{C}$) and annotate the $N = 270$ $[0, 50^\circ\text{C}]$ bounded comparison where shown.
* **Column 3 (Benchmark Table):** Add an explicit **$N$** column listing `1,063` for `JET3 Ensemble` and `BESS-JPL`, and `1,059` for `Verma Rn`, `PM-JPL`, `PT-JPL-SM`, and `STIC-JPL`.