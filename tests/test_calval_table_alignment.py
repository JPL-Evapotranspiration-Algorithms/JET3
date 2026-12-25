"""The PM-JPL columns of the cal-val input table must belong to the tower on the same row."""
import os

import pandas as pd

TABLE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "JET3", "ECOv002-cal-val-JET-inputs.csv")
PER_TOWER_COLUMNS = ["IGBP", "gl_sh", "gl_e_wv", "RBL_min", "RBL_max", "CL", "Tmin_open", "Tmin_closed", "VPD_open", "VPD_closed"]


def test_land_cover_and_lookup_parameters_are_constant_per_tower():
    df = pd.read_csv(TABLE, low_memory=False)
    varying = {c: int((df.groupby("ID")[c].nunique(dropna=False) > 1).sum()) for c in PER_TOWER_COLUMNS}
    assert not any(varying.values()), f"towers with more than one value: {varying}"


def test_pmjpl_columns_are_present_on_every_row():
    df = pd.read_csv(TABLE, low_memory=False)
    missing = {c: int(df[c].isna().sum()) for c in PER_TOWER_COLUMNS + ["Tmin_C"]}
    assert not any(missing.values()), f"rows without a value: {missing}"


def test_land_cover_matches_the_pmjpl_tower_table():
    # values from PM-JPL's ECOv002-cal-val-PM-JPL-inputs.csv
    expected = {"PR-xGU": 8, "US-CS5": 12, "US-HB2": 1, "US-NR4": 8}
    land_cover = pd.read_csv(TABLE, low_memory=False).groupby("ID")["IGBP"].first()
    assert {tower: int(land_cover[tower]) for tower in expected} == expected
