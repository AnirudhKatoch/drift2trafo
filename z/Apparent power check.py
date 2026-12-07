"""
apparent_power_check.py

Checks the apparent power that the inverter actually delivers at every reactive-power
setpoint of a PLECS run, and compares it with the setpoint.

The setpoint (S, pf, Q_mode) is defined at the 20 kV grid behind the transformer
(see the phasor back-trace of the init script). The inverter runs open loop, so the
simulated power lands close to, but not exactly on, the setpoint. This file measures:

    HV       vg_HV_a, ig_HV_a          20 kV side of the transformer (where the setpoint is)
    LV       vg_LV_a, ig_LV_a          400 V side of the transformer
    Inverter VCa + R3 ic_a + VL1a,     inverter terminals (approximate: the R1 drop is
             iL1_a                     neglected, VL1a is taken as the voltage across L1)

For each location and case (one phase, balanced three-phase system assumed):
    from the fundamental phasors (FFT of the last grid period, rms phasors):
        S_1 = 3 V_1 conj(I_1),  S = |S_1|,  P = Re(S_1),  Q = Im(S_1)
        Q > 0: reactive power delivered (capacitive, Q_mode = +1)
    from the waveforms (fundamental + harmonics), for reference only:
        S_rms = 3 V_rms I_rms (inflated at the inverter by the PWM voltage harmonics,
        which carry almost no power)

At HV only, a line-to-line voltage signal (detected from its magnitude) is converted
to the phase voltage: V_phase = V_LL / sqrt(3) at -30 deg (positive sequence).

Output: printed table, figure <run>_apparent_power.png in FIGURE_DIR.
Run this file directly (F5).
"""

import os

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import plecs_inputs as inp


# =====================================================================
# 1. Inputs
# =====================================================================

DATAFRAME_DIR = r"D:\drift2trafo\Dataframes"
FIGURE_DIR    = r"D:\drift2trafo\Figures"
RUN_FOLDER    = "Q_sweep_26.11.2026_12.00.21"     # <-- run to check

F_GRID  = inp.INIT_INPUTS["fac"]                  # [Hz]
S_RATED = inp.INIT_INPUTS["S_rated"]              # [VA]
V_MV    = inp.INIT_INPUTS["Vmv"]                  # [V]  line-to-line, HV side
V_LV    = inp.INIT_INPUTS["Vlv"]                  # [V]  line-to-line, LV side
R3      = inp.INIT_INPUTS["R3"]                   # [Ohm] damping resistor in series with C

# Locations: (name, voltage signal(s), current signal, rated line-to-line voltage,
#             check whether the voltage signal is line-to-line)
# A list of voltage signals is summed (inverter terminal voltage). The check is only
# done at HV: the PWM inverter voltage has a large rms and would be mistaken for one.
LOCATIONS = [
    ("HV (setpoint)", ["vg_HV_a"],  "ig_HV_a", V_MV, True),
    ("LV",            ["vg_LV_a"],  "ig_LV_a", V_LV, False),
    ("Inverter",      ["VCa", "R3*ic_a", "VL1a"], "iL1_a", V_LV, False),
]
LINESTYLE = {"HV (setpoint)": "-", "LV": "--", "Inverter": ":"}

COLOR_IND = "tab:blue"                            # inductive: Q absorbed (Q_mode = -1)
COLOR_CAP = "tab:red"                             # capacitive: Q injected (Q_mode = +1)

SAVE_FIGURE = True
SHOW_FIGURE = False


# =====================================================================
# 2. Functions
# =====================================================================

def one_period(wf):
    """Exactly one grid period of the waveforms (drops a repeated end point, if saved)."""
    t  = wf["time"].to_numpy(float) if "time" in wf.columns else wf.iloc[:, 0].to_numpy(float)
    dt = np.median(np.diff(t))
    n  = int(round(1.0 / F_GRID / dt))
    if len(t) < n:
        raise ValueError(f"Waveform shorter than one period ({len(t)} < {n} points).")
    return wf.iloc[:n]


def signal(wf, name):
    """One waveform; 'R3*ic_a' is the voltage across the damping resistor."""
    if name == "R3*ic_a":
        return R3 * wf["ic_a"].to_numpy(float)
    return wf[name].to_numpy(float)


def phasor_1(x):
    """Rms phasor of the fundamental of one period of samples."""
    return np.fft.rfft(x)[1] / len(x) * np.sqrt(2.0)


def measure(wf, v_names, i_name, v_ll_rated, check_ll):
    """V_rms, I_rms, S (fundamental and rms), P, Q at one location (phase quantities, three phases)."""
    if any(n.replace("R3*", "") not in wf.columns for n in v_names) or i_name not in wf.columns:
        return None
    v = sum(signal(wf, n) for n in v_names)
    i = wf[i_name].to_numpy(float)
    v_rms = np.sqrt(np.mean(v ** 2))
    i_rms = np.sqrt(np.mean(i ** 2))
    V1, I1 = phasor_1(v), phasor_1(i)

    # Line-to-line voltage? Its rms is close to the rated V_LL, a phase voltage close to V_LL / sqrt(3).
    line_to_line = check_ll and abs(v_rms - v_ll_rated) < abs(v_rms - v_ll_rated / np.sqrt(3.0))
    if line_to_line:
        v_rms = v_rms / np.sqrt(3.0)
        V1    = V1 / np.sqrt(3.0) * np.exp(-1j * np.pi / 6.0)

    S1 = 3.0 * V1 * np.conj(I1)
    return {"V_1 [V]": abs(V1), "I_1 [A]": abs(I1), "V_rms [V]": v_rms, "I_rms [A]": i_rms,
            "S [VA]": abs(S1), "S_rms [VA]": 3.0 * v_rms * i_rms,
            "P [W]": S1.real, "Q [var]": S1.imag,
            "line-to-line voltage": line_to_line}


def evaluate(run_folder):
    """One row per case and location."""
    run_dir = os.path.join(DATAFRAME_DIR, run_folder)
    res = pd.read_parquet(os.path.join(run_dir, "results.parquet"))
    rows, skipped = [], set()
    for _, r in res.iterrows():
        path = os.path.join(run_dir, f"waveforms_{r['case']}.parquet")
        if not os.path.isfile(path):
            skipped.add(r["case"])
            continue
        wf = one_period(pd.read_parquet(path))
        P_set = r["S"] * r["pf"]
        Q_set = r["Q_mode"] * r["S"] * np.sqrt(max(0.0, 1.0 - r["pf"] ** 2))
        for loc, v_names, i_name, v_ll, check_ll in LOCATIONS:
            m = measure(wf, v_names, i_name, v_ll, check_ll)
            if m is None:
                skipped.add(f"{loc} (signal missing)")
                continue
            rows.append({"case": r["case"], "pf": r["pf"], "Q_mode": r["Q_mode"],
                         "S_set [VA]": r["S"], "P_set [W]": P_set, "Q_set [var]": Q_set,
                         "location": loc, **m})
    if skipped:
        print("Skipped:", ", ".join(sorted(skipped)))
    if not rows:
        raise RuntimeError(f"No case of {run_folder} could be evaluated.")
    df = pd.DataFrame(rows)
    df["S / S_set - 1 [%]"] = 100.0 * (df["S [VA]"] / df["S_set [VA]"] - 1.0)
    return df


def lines_of(d):
    """Inductive and capacitive line; the pf = 1 case belongs to both."""
    out = []
    for label, q, color in (("inductive", -1, COLOR_IND), ("capacitive", 1, COLOR_CAP)):
        g = d[(d["Q_mode"] == q) | (d["pf"] == 1.0)].sort_values("pf")
        if len(g):
            out.append((label, color, g))
    return out


def plot(df, run_folder):
    """S, P, Q and the deviation of S from the setpoint against the power factor."""
    panels = [("S [VA]", 1e-3, "Fundamental apparent power S_1 [kVA]", "S_set [VA]"),
              ("P [W]", 1e-3, "Active power P [kW]", "P_set [W]"),
              ("Q [var]", 1e-3, "Reactive power Q [kvar]", "Q_set [var]"),
              ("S / S_set - 1 [%]", 1.0, "S deviation from setpoint [%]", None)]
    fig, axes = plt.subplots(1, len(panels), figsize=(20, 4.8))
    for ax, (col, scale, ylab, set_col) in zip(axes, panels):
        for loc in pd.unique(df["location"]):
            for label, color, g in lines_of(df[df["location"] == loc]):
                ax.plot(g["pf"], g[col] * scale, LINESTYLE.get(loc, "-"), marker="o", markersize=3,
                        color=color, label=f"{loc}, {label}")
        if set_col is not None:
            ref = df[df["location"] == df["location"].iloc[0]]
            for label, color, g in lines_of(ref):
                ax.plot(g["pf"], g[set_col] * scale, color="k", linewidth=0.8, alpha=0.6,
                        label="setpoint" if label == "inductive" else None)
        else:
            ax.axhline(0.0, color="k", linewidth=0.8, alpha=0.6)
        ax.set_xlabel("Power factor [-]   (1 = active power only, 0 = reactive power only)", fontsize=8)
        ax.set_ylabel(ylab)
        ax.set_xlim(-0.03, 1.03)
        ax.grid(True, alpha=0.3)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="center right", fontsize=8)
    fig.suptitle(f"Apparent power at the setpoint (HV), the LV side and the inverter   |   {run_folder}")
    fig.tight_layout(rect=(0, 0, 0.86, 0.95))
    if SAVE_FIGURE:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        path = os.path.join(FIGURE_DIR, f"{run_folder}_apparent_power.png")
        fig.savefig(path, dpi=200)
        print(f"Figure saved to {path}")
    return fig


def print_table(df):
    """S at every location per case, in kVA, and the deviation at the setpoint location."""
    tab = df.pivot_table(index=["Q_mode", "pf"], columns="location", values="S [VA]", aggfunc="first") / 1e3
    tab.columns = [f"S_1 {c} [kVA]" for c in tab.columns]
    inv = df[df["location"] == "Inverter"].set_index(["Q_mode", "pf"])
    if len(inv):
        tab["V_1 Inverter [V]"] = inv["V_1 [V]"]
        tab["I_1 Inverter [A]"] = inv["I_1 [A]"]
    hv = df[df["location"] == LOCATIONS[0][0]].set_index(["Q_mode", "pf"])
    tab["S_set [kVA]"] = hv["S_set [VA]"] / 1e3
    tab["HV deviation [%]"] = hv["S / S_set - 1 [%]"]
    tab["Q_set [kvar]"] = hv["Q_set [var]"] / 1e3
    tab["Q HV [kvar]"] = hv["Q [var]"] / 1e3
    pd.set_option("display.width", 250)
    pd.set_option("display.max_columns", 20)
    pd.set_option("display.float_format", "{:.1f}".format)
    print("\nFundamental apparent power S_1 = |3 V_1 conj(I_1)| per case (Q_mode: -1 inductive, +1 capacitive)")
    print(tab.sort_index().to_string())
    ll = df.groupby("location")["line-to-line voltage"].any()
    for loc, flag in ll.items():
        if flag:
            print(f"Note: the voltage at {loc} was detected as line-to-line and converted to phase voltage.")


# =====================================================================
# 3. Run
# =====================================================================

if __name__ == "__main__":
    DF = evaluate(RUN_FOLDER)
    print_table(DF)
    plot(DF, RUN_FOLDER)
    if SHOW_FIGURE:
        plt.show()