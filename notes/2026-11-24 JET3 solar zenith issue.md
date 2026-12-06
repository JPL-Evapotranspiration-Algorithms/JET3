# Technical Issue Report: `AttributeError` on `rasters.solar_zenith` in `JET3`

**Date:** November 24, 2026  
**Repository / Package:** `JET3` (`v3.3.0`, branch `notebooks`)  
**Environment:** Python `3.13.18` (`conda` environment: `JET3`)  
**Affected File:** `JET3/JET.py` (Line 242)

---

## 1. Executive Summary

Executing `JET3.process_JET_table()` raises an unhandled `AttributeError` during the solar geometry initialization phase of the `JET()` forward model. Specifically, `JET3/JET.py` attempts to invoke `rt.solar_zenith()`, which is no longer exposed as a top-level attribute in the currently installed version of the `rasters` (`rt`) dependency. This halts all downstream evapotranspiration and net radiation evaluations when running against the calibration/validation dataset.

---

## 2. Error Traceback

```text
[2026-11-24 11:42:14 INFO] starting JET table processing
[2026-11-24 11:42:14 INFO] started extracting geometry from JET input table
[2026-11-24 11:42:14 INFO] completed extracting geometry from JET input table (0.003 seconds)
[2026-11-24 11:42:14 INFO] started extracting time from JET input table
[2026-11-24 11:42:14 INFO] completed extracting time from JET input table (0.003 seconds)
[2026-11-24 11:42:14 INFO] retrieving solar zenith angle
Traceback (most recent call last):
  File "/Users/halverso/Projects/JET3/sample_size_diagnostic.py", line 76, in <module>
    processed = process_JET_table(sub.copy())
  File "/Users/halverso/Projects/JET3/JET3/process_JET_table.py", line 178, in process_JET_table
    results = JET(
        ST_C=ST_C,
    ...<50 lines>...
        use_calibration=use_calibration
    )
  File "/Users/halverso/Projects/JET3/JET3/JET.py", line 242, in JET
    SZA_deg = rt.solar_zenith(geometry=geometry, time_UTC=time_UTC)
              ^^^^^^^^^^^^^^^
AttributeError: module 'rasters' has no attribute 'solar_zenith'
```

---

## 3. Root Cause Analysis

1. **API Drift Between `JET3` and `rasters`:**  
   In `JET3/JET.py` (line 242), solar zenith angle ($SZA$) calculation is delegated directly to the `rasters` library:
   ```python
   SZA_deg = rt.solar_zenith(geometry=geometry, time_UTC=time_UTC)
   ```
2. **Upstream Refactoring:**  
   In newer releases of `rasters` (or refactored astronomy/solar geometry sub-packages such as `solar_angles` / `sun_angles`), the `solar_zenith` helper function was either deprecated, renamed, or decoupled from the top-level `rasters` namespace.
3. **Impact on Reproducibility:**  
   Because `process_JET_table()` fails prior to executing any surface energy balance (`Verma`, `BESS-JPL`) or latent heat flux (`PT-JPL-SM`, `PM-JPL`, `BESS-JPL`, `STIC-JPL`) sub-models, no model outputs can be generated in the current environment until the solar geometry call is updated or shimmed.

---

## 4. Diagnostic Commands

Run the following one-liner in the `JET3` conda environment to inspect the installed `rasters` version and locate where solar zenith calculation currently resides:

```bash
python -c "import rasters as rt; print('rasters version:', getattr(rt, '__version__', 'unknown')); print('matching attrs:', [a for a in dir(rt) if 'solar' in a.lower() or 'zenith' in a.lower() or 'sun' in a.lower()])"
```

If no matching attributes exist in `rasters`, check whether a dedicated solar geometry package (e.g., `solar_angles` or `pysolar`) is installed in the environment:

```bash
pip list | grep -iE "raster|solar|sun|zenith|astron"
```

---

## 5. Recommended Fixes

### Option A: Update `JET3/JET.py` to Use the Current Solar Geometry Function (Recommended)
If the diagnostic check shows that `rasters` renamed the function (for example, to `rt.solar_zenith_angle` or moved it to a dedicated `solar_angles` package), update line 242 in `JET3/JET.py` accordingly and pin the minimum `rasters` version in `pyproject.toml` / `setup.py`.

### Option B: Add a Backward-Compatible Fallback in `JET3/JET.py`
To ensure `JET3` works across both older and newer versions of `rasters` without breaking existing environments, wrap the call in `JET3/JET.py` around line 242:

```python
if hasattr(rt, "solar_zenith"):
    SZA_deg = rt.solar_zenith(geometry=geometry, time_UTC=time_UTC)
elif hasattr(rt, "solar_zenith_angle"):
    SZA_deg = rt.solar_zenith_angle(geometry=geometry, time_UTC=time_UTC)
else:
    from solar_angles import solar_zenith  # Adjust import if using standalone package
    SZA_deg = solar_zenith(geometry=geometry, time_UTC=time_UTC)
```

### Option C: Pin `rasters` to a Compatible Historical Release
If immediate notebook reproduction is needed without modifying `JET3` source code, downgrade `rasters` in the `JET3` conda environment to the version active when the SATM notebooks were originally executed.

---

## 6. Next Steps

1. Run the diagnostic inspection command in Section 4 to identify the exact `rasters` version and available solar angle functions.
2. Apply **Option A** or **Option B** in `JET3/JET.py` at line 242.
3. Re-run `sample_size_diagnostic.py` on the **999-row** filtered subset (`NDVI >= 0.05` + `dropna` on `LEcorr25`, `RH_percentage`, and `ESIrn_*`) to confirm baseline $R^2$ and RMSE alignment with the SATM presentation slides.