import os
import numpy as np
import pandas as pd


def build_component_dataframe(run_dir=r"E:\drift2trafo\Dataframes\Q_sweep_controller_27.11.2026_17.18.45",
                              out_dir=r"E:\drift2trafo\IEEE\Dataframes",
                              file_name="Q_sweep_component_stresses",
                              h_max=300,                                   # highest harmonic order (as in the life models)
                              n_cans=2,                                    # capacitor cans in parallel per phase (values per can)
                              components=("L1", "L2", "C"),
                              voltage_signals={"L1": "VL1a", "L2": "VL2a", "C": "VCa"},
                              current_signals={"L1": "iL1_a", "L2": "iL2_a", "C": "ic_a"},
                              loss_cols={"L1": "L1 P_total [W]", "L2": "L2 P_total [W]", "C": "P total [W]"},
                              hotspot_cols={"L1": "L1 T_hs [°C]", "L2": "L2 T_hs [°C]", "C": "T_hs [°C]"},
                              life_cols={"L1": "L1 Life [years]", "L2": "L2 Life [years]", "C": "Life to 3 % [years]"},
                              reliability_cols={"L1": "L1 MC B10 group of 3 [years]",
                                                "L2": "L2 MC B10 group of 3 [years]",
                                                "C": "MC B10 bank of 6 [years]"},
                              v1_from_current=("L1", "L2"),                # inductors whose fundamental voltage is computed from the current
                              inductance={"L1": 43.55e-6, "L2": 7.38e-6},  # [H]   from the LCL design
                              resistance={"L1": 0.5e-3, "L2": 0.5e-3},     # [Ohm] series resistances R1, R2 (assumed in the model)
                              f_grid=50.0,                                 # [Hz]
                              thd_plecs_col="THD_plecs",                   # PLECS THD block of the grid current at the PCC (results.parquet)
                              thd_plecs_scale=1.0,                         # 1 if the THD outport is in %, 100 if it is a ratio
                              save=True):
    """One row per operating point (ind_0 ... ind_0.9, pf_1, cap_0.9 ... cap_0); columns per component:
    The fundamental voltage of the inductors in v1_from_current is V_1 = sqrt(R^2 + (w L)^2) I_1 from the
    fundamental current, because the DFT of the sampled pulse voltage across an inductor misplaces the PWM
    edges and scatters by a few volts; total RMS and THD of these inductors use this V_1, the harmonic RMS
    and the peak stay as measured.
    voltage and current (total RMS, fundamental, harmonics, peak, THD), the THD of the grid current at the PCC (PLECS),
    losses, hot spot, life, reliability (B10 of the group)."""
    res = pd.read_parquet(os.path.join(run_dir, "results.parquet")).set_index("case")
    life = {}
    for file in ("capacitor_lifetime.parquet", "inductor_lifetime.parquet"):
        path = os.path.join(run_dir, file)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"{file} missing in {run_dir}: run life_modelling_run_Q_sweep.py first.")
        life[file] = pd.read_parquet(path).set_index("case")
    source = {c: life["capacitor_lifetime.parquet"] if c == "C" else life["inductor_lifetime.parquet"] for c in components}

    def parts(sp, wf, sig, scale):
        """Total RMS, fundamental RMS, harmonic RMS (orders 2 ... h_max), peak and THD [%] of one signal."""
        h = sp["order"].to_numpy(float)
        x = sp[sig].to_numpy(float) / np.sqrt(2.0) * scale       # peak per order -> RMS per order
        x_1 = x[h == 1][0]
        x_h = np.sqrt(np.sum(x[h > 1] ** 2))
        return (np.sqrt(x_1 ** 2 + x_h ** 2), x_1, x_h, np.max(np.abs(wf[sig].to_numpy(float))) * scale,
                100.0 * x_h / x_1)                                   # THD = harmonic RMS / fundamental RMS

    rows, order = {}, {}
    for case, r in res.iterrows():
        if r["pf"] == 1.0:
            name, key = "pf_1", (1, 0.0)
        elif r["Q_mode"] > 0:
            name, key = f"cap_{r['pf']:g}", (2, -r["pf"])
        else:
            name, key = f"ind_{r['pf']:g}", (0, r["pf"])
        sp = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
        sp = sp[(sp["order"] >= 1) & (sp["order"] <= h_max)]
        wf = pd.read_parquet(os.path.join(run_dir, f"waveforms_{case}.parquet"))

        V = {c: parts(sp, wf, voltage_signals[c], 1.0) for c in components}
        I = {c: parts(sp, wf, current_signals[c], 1.0 / n_cans if c == "C" else 1.0) for c in components}
        for c in v1_from_current:                                  # inductor fundamental voltage from its current
            z  = np.hypot(resistance[c], 2.0 * np.pi * f_grid * inductance[c])
            v1 = z * I[c][1]
            vh = V[c][2]
            V[c] = (np.hypot(v1, vh), v1, vh, V[c][3], 100.0 * vh / v1)

        row = {}
        for q, vals, unit in (("V", V, "V"), ("I", I, "A")):
            for k, label in enumerate(("RMS total", "RMS fundamental", "RMS harmonics", "peak", "THD")):
                for c in components:
                    row[f"{q} {label} {c} [{'%' if label == 'THD' else unit}]"] = vals[c][k]
        row["I THD PCC [%]"] = res.loc[case, thd_plecs_col] * thd_plecs_scale   # PLECS THD block, grid current at the PCC
        for label, cols, unit in (("Losses", loss_cols, "W"), ("Hot spot", hotspot_cols, "°C"),
                                  ("Life", life_cols, "years"), ("Reliability B10", reliability_cols, "years")):
            for c in components:
                row[f"{label} {c} [{unit}]"] = source[c].loc[case, cols[c]]
        rows[name], order[name] = row, key

    df = pd.DataFrame.from_dict(rows, orient="index")
    df = df.loc[sorted(df.index, key=lambda n: order[n])]
    df.index.name = "operating point"

    with pd.option_context("display.width", 250, "display.max_columns", 30, "display.max_rows", 100):
        print(df.T.apply(lambda col: col.map(lambda v: f"{v:.4g}")).to_string())

    if save:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir, f"{file_name}.parquet")
        df.to_parquet(path)
        print(f"\nSaved {df.shape[0]} operating points x {df.shape[1]} columns to {path}")
    return df


build_component_dataframe()