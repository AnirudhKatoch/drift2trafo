"""
life_modelling_run_Q_sweep.py

Runs the capacitor and inductor lifetime models for every PLECS
run folder in RUN_FOLDERS, prints the tables per run, joins everything into one
table (one row per case), saves it, and plots it.

For each run:
    capacitor_lifetime.evaluate_run(folder)    -> printed, capacitor_lifetime.parquet
    inductor_lifetime.evaluate_run(folder)     -> printed, inductor_lifetime.parquet
                                                  (skipped with a message if the inductor currents are not in the spectra)
    electrical quantities                      -> RMS, fundamental and harmonic current and voltage (spectra),
                                                  peak current and voltage (waveforms) of L1, L2 and
                                                  the capacitor (printed)
Then:
    combined table       -> life_modelling_<timestamp>.parquet in DATAFRAME_DIR
    six figures per run, one panel per component (L1, capacitor, L2):
        1. lifetime
        2. reliability: B10 of each component group from the Monte Carlo of
           inductor_lifetime / capacitor_lifetime (L1: 3 in series, L2: 3 in series,
           capacitor bank: 6 cans in series)
        3. current RMS (fundamental + harmonics)
        4. voltage RMS (fundamental + harmonics)
        5. harmonics only (current and voltage, orders 2 ... H_MAX_EL)
        6. peak voltage: full waveform (solid) and fundamental only (dashed, sqrt(2) V_1),
           with the capacitor's rated recurrent peak V_N
    x-axis: power factor if the run sweeps pf (inductive blue, capacitive red),
            otherwise the capacitance factor
    runs that sweep C also get the critical-drift table and the 3 x 3 rating figure

Column names in the combined table:
    run, case, group, every model input, "cap | <capacitor result>",
    "ind | <L1 or L2 result>", "el | <electrical quantity>"
"""

import os
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

import plecs_inputs_controller as inp
import capacitor_lifetime as cl
import inductor_lifetime as il


# =====================================================================
# 1. Inputs
# =====================================================================

DATAFRAME_DIR = r"E:\drift2trafo\Dataframes"
FIGURE_DIR    = r"E:\drift2trafo\Figures\Q_sweep"

RUN_FOLDERS = [                          # <-- folder names in DATAFRAME_DIR (missing folders are skipped)
    "Q_sweep_controller_27.11.2026_17.18.45",   # <-- reactive-power sweep with the PQ controller, C = 1.0
    # "Q_sweep_26.11.2026_12.00.21",            # earlier sweep, Python-iterated open loop
    #"C_sweep_21.11.2026_13.35.02",       # C sweep with the L1/L2 outports
    # "fs_sweep_20.11.2026_16.34.13",
    # "mod_sweep_20.11.2026_17.03.03",
    # "pf_sweep_20.11.2026_16.47.32",
    # "S_sweep_20.11.2026_16.40.10",
    # "Vdc_sweep_20.11.2026_16.43.28",
]

C_COL  = "Capacitor_rating"              # drift axis
PF_COL = "pf"                            # power-factor axis

# Reliability columns written by the Monte Carlo of inductor_lifetime / capacitor_lifetime
BX       = f"B{il.B_PERCENT:g}"
IND_REL  = "ind | {n} MC " + BX + f" group of {il.N_PER_GROUP} [years]"
CAP_REL  = f"cap | MC {BX} bank of {cl.N_CANS} [years]"

# The four components: phase-A current and voltage signals, the lifetime column, the
# voltage rating drawn in the peak-voltage figure (None = no rating line), and for the
# reliability figure: the column and its y-axis label
COMPONENTS = {
    "L1":          {"title": "L1 (inverter side)",      "I": "iL1_a",   "V": "VL1a",
                    "life": "ind | L1 Life [years]",      "V_limit": None,
                    "rel": IND_REL.format(n="L1"),
                    "rel_label": f"{BX} of the {il.N_PER_GROUP} in series [years]"},
    "Capacitor":   {"title": f"Capacitor ({cl.N_CANS} cans, {cl.N_PHASES} phases)", "I": "ic_a", "V": "VCa",
                    "life": "cap | Life to 3 % [years]",
                    "V_limit": (cl.V_N, f"V_N = {cl.V_N:.0f} V (rated recurrent peak)"),
                    "rel": CAP_REL,
                    "rel_label": f"{BX} of the {cl.N_CANS} cans in series [years]"},
    "L2":          {"title": "L2 (grid side)",          "I": "iL2_a",   "V": "VL2a",
                    "life": "ind | L2 Life [years]",      "V_limit": None,
                    "rel": IND_REL.format(n="L2"),
                    "rel_label": f"{BX} of the {il.N_PER_GROUP} in series [years]"},
}
H_MAX_EL = 2000                          # highest order in the electrical quantities (100 kHz); clipped to the spectra

# Line colours on the power-factor axis
COLOR_IND = "tab:blue"                   # inductive: Q absorbed (Q_mode = -1)
COLOR_CAP = "tab:red"                    # capacitive: Q injected (Q_mode = +1)

# The figures: (file key, figure title, rows). One row = four panels (one per component):
#   (column template, y-axis label, log y-axis[, dashed-line template[, draw the V_limit line
#    [, label of the dashed lines]]])
#   {life} = lifetime column, {comp} = component name, {rel} / {rel_label} =
#   reliability column and its y-axis label.
FIGURES = [
    ("lifetime",  "Lifetime",
        [("{life}",                  "Life [years]",               True)]),
    ("reliability",
        f"Reliability: {BX} of each component group (Monte Carlo, sigma = {il.MC_SIGMA*100:g} %)",
        [("{rel}",                   "{rel_label}",                True)]),
    ("current",   "Current RMS (fundamental + harmonics)",
        [("el | {comp} I_RMS [A]",   "Current RMS [A]",            False)]),
    ("voltage",   "Voltage RMS (fundamental + harmonics)",
        [("el | {comp} V_RMS [V]",   "Voltage RMS [V]",            False)]),
    ("harmonics", f"Harmonics only (orders 2 ... {H_MAX_EL})",
        [("el | {comp} I_h [A]",     "Harmonic current RMS [A]",   False),
         ("el | {comp} V_h [V]",     "Harmonic voltage RMS [V]",   False)]),
    ("peak",      "Peak voltage: full waveform (solid) vs fundamental only (dashed)",
        [("el | {comp} V_peak [V]",  "Peak voltage [V]",           False,
          "el | {comp} V_peak fundamental [V]", True)]),
]

# Limit that defines the critical drift C_crit (runs that sweep C only)
CAP_LIMIT_COL = "cap | utilisation [-]"  # capacitor: max(I/I_max, V_peak/V_N, T_hs/85 °C)
CAP_LIMIT     = 1.0

# Rating figure for runs that sweep C: (column, y-axis label, limit line or None, log y-axis)
PANELS = [
    ("cap | T_hs [°C]",             "Capacitor hot spot [°C]",                cl.T_HS_MAX,    False),
    ("cap | V_peak / V_N [-]",      "Capacitor V_peak / V_N [-]",             1.0,            False),
    ("cap | I / I_max [-]",         "Capacitor I per can / I_max [-]",        1.0,            False),
    ("ind | L1 T_hs [°C]",          "L1 hot spot [°C]",                       None,           False),
    ("ind | L2 T_hs [°C]",          "L2 hot spot [°C]",                       None,           False),
    ("ind | L2 P_core [W]",         "L2 core loss [W]",                       None,           False),
]

SAVE_FIGURES = True
SHOW_FIGURES = False


# =====================================================================
# 2. Functions: tables
# =====================================================================

def input_columns(res):
    """Every model input present in results.parquet (and the controller, if saved)."""
    return [c for c in list(inp.INIT_INPUTS) + ["controller"] if c in res.columns]


def group_label(row, params):
    """Readable label of one parameter value, e.g. 'fs 7.5 kHz' or 'pf 0.5, ind'."""
    parts = []
    for p in params:
        v = row[p]
        if p == "fs":
            parts.append(f"fs {v/1e3:g} kHz")
        elif p == "S":
            parts.append(f"S {v/row['S_rated']:g} pu")
        elif p == "Vdc":
            parts.append(f"Vdc {v:g} V")
        elif p == "pf":
            parts.append(f"pf {v:g}")
        elif p == "Q_mode":
            if not ("pf" in row and row["pf"] == 1.0):
                parts.append("cap" if v > 0 else "ind")
        elif isinstance(v, str):
            parts.append(v)
        else:
            parts.append(f"{p} {v:g}")
    return ", ".join(parts) if parts else "all cases"


def electrical_quantities(run_folder, cases):
    """
    Per component and case:
      from the spectra (peak per order, orders 1 ... H_MAX_EL; order 0 = dc excluded):
        X_RMS = sqrt(X_1^2 + X_h^2),  X_1 = fundamental RMS,  X_h = sqrt(sum of orders >= 2)
        X_peak fundamental = sqrt(2) X_1   (the peak if the harmonics are ignored)
      from the waveforms (last grid period):
        X_peak = max |x(t)|                (the real peak, fundamental + switching ripple)
    Signals that are not saved are left out (their panels stay empty).
    """
    rows, missing = [], set()
    for case in cases:
        path = os.path.join(DATAFRAME_DIR, run_folder, f"spectra_{case}.parquet")
        if not os.path.isfile(path):
            continue
        sp = pd.read_parquet(path)
        sp = sp[(sp["order"] >= 1) & (sp["order"] <= H_MAX_EL)]
        h  = sp["order"].to_numpy(float)
        wf_path = os.path.join(DATAFRAME_DIR, run_folder, f"waveforms_{case}.parquet")
        wf = pd.read_parquet(wf_path) if os.path.isfile(wf_path) else pd.DataFrame()
        row = {"case": case}
        for comp, d in COMPONENTS.items():
            for q, unit in (("I", "A"), ("V", "V")):
                sig = d[q]
                if sig not in sp.columns:
                    missing.add(sig)
                    continue
                x   = sp[sig].to_numpy(float) / np.sqrt(2.0)          # peak -> RMS per order
                x_1 = x[h == 1][0]
                x_h = np.sqrt(np.sum(x[h > 1] ** 2))
                row[f"el | {comp} {q}_RMS [{unit}]"] = np.sqrt(x_1 ** 2 + x_h ** 2)
                row[f"el | {comp} {q}_1 [{unit}]"]   = x_1
                row[f"el | {comp} {q}_h [{unit}]"]   = x_h
                row[f"el | {comp} {q}_peak fundamental [{unit}]"] = np.sqrt(2.0) * x_1
                if sig in wf.columns:
                    row[f"el | {comp} {q}_peak [{unit}]"] = np.max(np.abs(wf[sig].to_numpy(float)))
                else:
                    missing.add(f"{sig} (waveform)")
        rows.append(row)
    if missing:
        print(f"\nNot in the spectra of {run_folder} (panels left empty): {', '.join(sorted(missing))}")
    return pd.DataFrame(rows).set_index("case") if rows else None


def combine(run_folder, cap, ind=None, el=None):
    """One row per case: inputs, capacitor, inductor (if any) and electrical results."""
    res = pd.read_parquet(os.path.join(DATAFRAME_DIR, run_folder, "results.parquet"))
    in_cols = input_columns(res)

    cases  = list(cap.index)
    varied = cl.varying_inputs(res, cases)
    params = [p for p in varied if p != C_COL]          # what this run sweeps besides drift

    base = res.loc[res["case"].isin(cases), ["case"] + in_cols].copy()
    base.insert(0, "run", run_folder)
    base["group"] = base.apply(lambda r: group_label(r, params), axis=1)
    base["swept"] = ", ".join(varied) if varied else "none"

    cap_part = cap.drop(columns=[c for c in cap.columns if c in in_cols])
    cap_part = cap_part.rename(columns=lambda c: "cap | " + c.strip())

    out = base.merge(cap_part, left_on="case", right_index=True)
    if ind is not None:
        ind_part = ind.drop(columns=[c for c in ind.columns if c in in_cols])
        ind_part = ind_part.rename(columns=lambda c: "ind | " + c.strip())
        out = out.merge(ind_part, left_on="case", right_index=True, how="left")
    if el is not None:
        out = out.merge(el, left_on="case", right_index=True, how="left")

    out["cap | utilisation [-]"] = np.maximum.reduce([
        out["cap | I / I_max [-]"].to_numpy(),
        out["cap | V_peak / V_N [-]"].to_numpy(),
        out["cap | T_hs [°C]"].to_numpy() / cl.T_HS_MAX])

    sort_cols = params + [C_COL]
    return out.sort_values(sort_cols, ascending=[True] * len(params) + [False]).reset_index(drop=True)


def print_electrical(df_run):
    """Short table of the electrical quantities: one row per case."""
    cols = [c for c in df_run.columns if c.startswith("el | ")
            and ("_RMS" in c or "_h " in c or "V_peak" in c)]
    if not cols:
        return
    tab = df_run.set_index("case")[cols].rename(columns=lambda c: c.replace("el | ", ""))
    for comp, d in COMPONENTS.items():                  # peak / rating, where a rating is given
        col = f"{comp} V_peak [V]"
        if d["V_limit"] is not None and col in tab.columns:
            tab[f"{comp} V_peak / rating [-]"] = tab[col] / d["V_limit"][0]
            tab[f"{comp} V_peak fundamental / rating [-]"] = tab[f"{comp} V_peak fundamental [V]"] / d["V_limit"][0]
    print("\nElectrical quantities (RMS = fundamental + harmonics; _h = harmonics only;"
          " V_peak = real peak of the waveform; V_peak fundamental = sqrt(2) V_1)")
    print(tab.T.apply(lambda col: col.map(lambda v: f"{v:.4g}")).to_string())


def sweeps_C(df_run):
    return df_run[C_COL].nunique() > 1


def sweeps_pf(df_run):
    return PF_COL in df_run.columns and df_run[PF_COL].nunique() > 1


def critical_C(c, y, limit):
    """
    Going from C = 1.0 towards smaller C, the C at which y first reaches the limit
    (linear interpolation between the two cases around the crossing).
    Returns (C_crit, note).
    """
    order = np.argsort(np.asarray(c, float))[::-1]
    c = np.asarray(c, float)[order]
    y = np.asarray(y, float)[order]
    above = y >= limit
    if not above.any():
        return np.nan, f"not reached down to C = {c[-1]:g}"
    i = int(np.argmax(above))
    if i == 0:
        return c[0], f"already reached at C = {c[0]:g}"
    c0, c1, y0, y1 = c[i - 1], c[i], y[i - 1], y[i]
    return c0 + (limit - y0) * (c1 - c0) / (y1 - y0), "crossing"


def critical_table(df):
    """C_crit of the capacitor for every run that sweeps C, per parameter value."""
    rows = []
    for run in pd.unique(df["run"]):
        d = df[df["run"] == run]
        if not sweeps_C(d):
            continue
        for group in pd.unique(d["group"]):
            g = d[d["group"] == group]
            c_c, n_c = critical_C(g[C_COL], g[CAP_LIMIT_COL], CAP_LIMIT)
            rows.append({"run": run, "swept": g["swept"].iloc[0], "group": group,
                         "C_crit capacitor [-]": c_c, "capacitor note": n_c})
    return pd.DataFrame(rows)


# =====================================================================
# 3. Functions: figures
# =====================================================================

def x_axis(df_run):
    """x column and axis label of one run: power factor if pf is swept, otherwise C."""
    if sweeps_pf(df_run):
        return PF_COL, "Power factor [-]   (1 = active power only, 0 = reactive power only)"
    return C_COL, "Capacitance factor C / C_nom [-]"


def lines_of(df_run, x_col):
    """
    Lines to draw: (label, colour, rows sorted by x).
    pf axis: one inductive (blue) and one capacitive (red) line; the pf = 1 case (no Q)
    belongs to both, so the two lines meet there. Otherwise: one line per parameter value.
    """
    if x_col == PF_COL and "Q_mode" in df_run.columns:
        lines = []
        for label, q, color in (("inductive", -1, COLOR_IND), ("capacitive", 1, COLOR_CAP)):
            g = df_run[(df_run["Q_mode"] == q) | (df_run[PF_COL] == 1.0)]
            if len(g):
                lines.append((label, color, g.sort_values(x_col)))
        return lines
    return [(grp, None, df_run[df_run["group"] == grp].sort_values(x_col))
            for grp in pd.unique(df_run["group"])]


def finish_axis(ax, x_col, x_label, log_y, y=None):
    """Log y-axis only if asked for and the values span more than one decade (else plain numbers)."""
    if log_y and y is not None:
        y = np.asarray(y, float)
        y = y[np.isfinite(y) & (y > 0)]
        log_y = len(y) > 0 and y.max() / y.min() > 10.0
    if log_y:
        ax.set_yscale("log")
    if x_col == C_COL:
        ax.invert_xaxis()                              # drift grows to the right
    else:
        ax.set_xlim(-0.03, 1.03)
    ax.set_xlabel(x_label, fontsize=8)
    ax.grid(True, which="both", alpha=0.3)


def plot_components(df_run, run_folder, key, title, rows):
    """
    One figure: one row of three panels (L1, capacitor, L2) per entry in rows.
    Optional per row: a dashed-line template (same colours, dashed) and the component's V_limit line.
    """
    x_col, x_label = x_axis(df_run)
    lines = lines_of(df_run, x_col)
    fig, axes = plt.subplots(len(rows), len(COMPONENTS), figsize=(18, 4.3 * len(rows)), squeeze=False)
    for r, row in enumerate(rows):
        template, y_label, log_y = row[:3]
        dashed = row[3] if len(row) > 3 else None
        limit  = row[4] if len(row) > 4 else False
        dlabel = row[5] if len(row) > 5 else "fundamental only"
        for c, (comp, d) in enumerate(COMPONENTS.items()):
            ax   = axes[r, c]
            keys = {"comp": comp, "life": d["life"], "rel": d.get("rel") or "",
                    "rel_label": d.get("rel_label") or ""}
            col  = template.format(**keys)
            ylab = y_label.format(**keys)
            if col not in df_run.columns or df_run[col].isna().all():
                ax.set_axis_off()
                ax.text(0.5, 0.5, f"{d['title']}\n{ylab}\nnot available",
                        ha="center", va="center", transform=ax.transAxes)
                continue
            y_all = [df_run[col]]
            for label, color, g in lines:
                ax.plot(g[x_col], g[col], marker="o", markersize=4, color=color, label=label)
            if dashed is not None:
                dcol = dashed.format(**keys)
                if dcol in df_run.columns:
                    for label, color, g in lines:
                        ax.plot(g[x_col], g[dcol], linestyle="--", marker="x", markersize=4,
                                color=color, alpha=0.8, label=f"{label}, {dlabel}")
                    y_all.append(df_run[dcol])
            if limit and d.get("V_limit") is not None:
                value, text = d["V_limit"]
                ax.axhline(value, color="k", linestyle="-.", linewidth=1.2, label=text)
            ax.set_title(d["title"], fontsize=10)
            ax.set_ylabel(ylab)
            finish_axis(ax, x_col, x_label, log_y, pd.concat(y_all))
    handles, labels = [], []
    for ax in axes.flat:                               # legend from the panel with the most entries
        h, l = ax.get_legend_handles_labels()
        if len(h) > len(handles):
            handles, labels = h, l
    right = 0.86 if len(handles) > 2 else 0.95          # room for a long legend on the right
    if handles:
        fig.legend(handles, labels, loc="center right", fontsize=9)
    fig.suptitle(f"{title}   |   {run_folder}  (swept: {df_run['swept'].iloc[0]})")
    fig.tight_layout(rect=(0, 0, right, 0.96))
    if SAVE_FIGURES:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        fig.savefig(os.path.join(FIGURE_DIR, f"{run_folder}_{key}.png"), dpi=200)
    return fig


def plot_ratings(df_run, run_folder):
    """Six rating panels against capacitor drift (runs that sweep C), one line per parameter value."""
    fig, axes = plt.subplots(2, 3, figsize=(16, 9))
    lines = lines_of(df_run, C_COL)
    for ax, (col, label, limit, log_y) in zip(axes.flat, PANELS):
        if col not in df_run.columns or df_run[col].isna().all():
            ax.set_axis_off()
            ax.text(0.5, 0.5, f"{label}\nnot available", ha="center", va="center", transform=ax.transAxes)
            continue
        for grp, color, g in lines:
            ax.plot(g[C_COL], g[col], marker="o", color=color, label=grp)
        if limit is not None:
            ax.axhline(limit, color="k", linestyle="--", linewidth=1)
        ax.set_ylabel(label)
        finish_axis(ax, C_COL, "Capacitance factor C / C_nom [-]", log_y, df_run[col])
    axes.flat[0].legend(fontsize=8)
    fig.suptitle(f"Ratings   |   {run_folder}  (swept: {df_run['swept'].iloc[0]})")
    fig.tight_layout()
    if SAVE_FIGURES:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        fig.savefig(os.path.join(FIGURE_DIR, f"{run_folder}_ratings.png"), dpi=200)
    return fig


def plot_critical(crit):
    """C_crit of the capacitor per parameter value, one panel per run."""
    if crit.empty:
        return None
    runs = [r for r in pd.unique(crit["run"]) if (crit["run"] == r).sum() > 1]
    if not runs:
        return None
    fig, axes = plt.subplots(1, len(runs), figsize=(5 * len(runs), 4.5), squeeze=False)
    for ax, run in zip(axes.flat, runs):
        c = crit[crit["run"] == run]
        x = np.arange(len(c))
        ax.plot(x, c["C_crit capacitor [-]"], marker="o", label="capacitor: first rating reached")
        ax.set_xticks(x)
        ax.set_xticklabels(c["group"], rotation=45, ha="right", fontsize=8)
        ax.set_ylim(0, 1.05)
        ax.set_ylabel("Critical capacitance factor C_crit [-]")
        ax.set_title(c["swept"].iloc[0])
        ax.grid(True, alpha=0.3)
    axes.flat[0].legend(fontsize=8)
    fig.suptitle("Critical drift: higher C_crit = less drift tolerated")
    fig.tight_layout()
    if SAVE_FIGURES:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        fig.savefig(os.path.join(FIGURE_DIR, "critical_drift.png"), dpi=200)
    return fig


# =====================================================================
# 4. Run
# =====================================================================

if __name__ == "__main__":
    frames = []
    for i, folder in enumerate(RUN_FOLDERS):
        print("\n" + "=" * 100)
        print(f"RUN {i + 1}/{len(RUN_FOLDERS)}: {folder}")
        print("=" * 100)

        if not os.path.isfile(os.path.join(DATAFRAME_DIR, folder, "results.parquet")):
            print(f"results.parquet not found in {folder}: skipped")
            continue

        print("\n--- Capacitor " + "-" * 86)
        cap = cl.evaluate_run(folder, cases=None)
        print("\n--- Inductors " + "-" * 86)
        try:
            ind = il.evaluate_run(folder, cases=None)
        except il.MissingSignal as err:
            print(f"Inductors skipped: {err}")
            ind = None

        print("\n--- Electrical quantities " + "-" * 74)
        el = electrical_quantities(folder, list(cap.index))
        df_run = combine(folder, cap, ind, el)
        print_electrical(df_run)
        frames.append(df_run)

    if not frames:
        raise RuntimeError("No run folder could be evaluated.")

    ALL = pd.concat(frames, ignore_index=True)

    out_file = os.path.join(DATAFRAME_DIR, f"life_modelling_{datetime.now().strftime('%d.%m.%Y_%H.%M.%S')}.parquet")
    ALL.to_parquet(out_file, index=False)

    CRIT = critical_table(ALL)
    if not CRIT.empty:
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 20)
        pd.set_option("display.float_format", "{:.3f}".format)
        print("\n" + "=" * 100)
        print("Critical drift C_crit (going down from C = 1.0), runs that sweep C")
        print("  capacitor:   first of I/I_max, V_peak/V_N, T_hs/85 °C reaches 1")
        print("=" * 100)
        print(CRIT.drop(columns="run").to_string(index=False))

    print(f"\nCombined table: {len(ALL)} cases, {ALL.shape[1]} columns")
    print(f"Saved to {out_file}")

    for folder in pd.unique(ALL["run"]):
        df_run = ALL[ALL["run"] == folder]
        for key, title, rows in FIGURES:
            plot_components(df_run, folder, key, title, rows)
        if sweeps_C(df_run):
            plot_ratings(df_run, folder)
    plot_critical(CRIT)
    if SAVE_FIGURES:
        print(f"Figures saved to {FIGURE_DIR}")
    if SHOW_FIGURES:
        plt.show()