import os
import numpy as np
import pandas as pd


def check_IL2_shunt(run_dir=r"E:\drift2trafo\Dataframes\Q_sweep_controller_28.11.2026_09.01.37",
                    cases=("pf_0p00_ind", "pf_1p00", "pf_0p00_cap"),
                    i_lv="iL2_a", i_hv="ig_HV_a", v_lv="vg_LV_a",
                    ratio=20e3 / 400.0, S_rated=1e6, V_ll=400.0, i0=0.01):
    """Fundamental RMS of I_L2 and of the HV grid current referred to the LV side (x ratio).
    The series impedance of the transformer carries the same current on both sides, so any
    difference comes from its shunt branch (magnetising and no-load loss current).
    Expected shunt current: i0 x rated current x V_LV / V_rated (no new simulation, no plot)."""
    I_rated = S_rated / (np.sqrt(3.0) * V_ll)
    rows = {}
    for case in cases:
        sp = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
        h1 = sp["order"] == 1
        I_L2 = sp.loc[h1, i_lv].to_numpy(float)[0] / np.sqrt(2.0)
        I_HV = sp.loc[h1, i_hv].to_numpy(float)[0] / np.sqrt(2.0) * ratio
        V_LV = sp.loc[h1, v_lv].to_numpy(float)[0] / np.sqrt(2.0)
        V_ph = V_LV if V_LV < 0.8 * V_ll else V_LV / np.sqrt(3.0)          # phase or line-to-line signal
        rows[case] = {"I_L2 fundamental [A]": I_L2,
                      "I_HV x ratio [A]": I_HV,
                      "difference [A]": I_L2 - I_HV,
                      "V_LV phase [V]": V_ph,
                      "expected shunt i0 I_R V/V_R [A]": i0 * I_rated * V_ph / (V_ll / np.sqrt(3.0))}
    tab = pd.DataFrame(rows)
    print(tab.apply(lambda col: col.map(lambda v: f"{v:.2f}")).to_string())
    return tab


check_IL2_shunt()
