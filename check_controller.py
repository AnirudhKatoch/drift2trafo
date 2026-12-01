"""
check_controller.py

Checks the results of run_plecs_controller.py (PQ controller inside PLECS) for every case:
  1. PCC setpoint   |S_PCC - S_set| / S_set <= PCC_TOL (independent fundamental-phasor check)
  2. Loop settled   change of dphi and dV over the last period below the change that a
                    remaining error of PCC_TOL would cause (gain x PCC_TOL x one period)
  3. No saturation  |dphi| below its limit of 0.2 rad
  4. No overmod.    peak of the modulation index m_a below 1

It also evaluates the apparent power at three locations (as apparent_power_check.py), from the
fundamental phasors of the last period, S_1 = 3 V_1 conj(I_1):
    HV (setpoint)  vg_HV_a, ig_HV_a                20 kV side, where the setpoint is defined
    LV             vg_LV_a, ig_LV_a                400 V side of the transformer
    Inverter       VCa + R3 ic_a + VL1a, iL1_a     inverter terminals (R1 drop neglected)

Works for the Q sweep (one S) and the PQ sweep (several S). For several S, the apparent power
figure is made once per S, and heat maps over power factor (x) and S / S_rated (y) are made for
every quantity in HEATMAPS (e.g. PCC_error_%).

Optionally the filter stresses are compared with an earlier run (e.g. the Python-iterated
open-loop sweep 'Q_sweep_...'), to show that the controller gives the same operating points.

Reads from and saves to DATAFRAME_DIR/<run folder>/:
    controller_check.csv          one row per case with all checks
    apparent_power.csv            S, P, Q, V_1, I_1 per case and location
    controller_vs_reference.csv   relative differences to REFERENCE_RUN (if set)
Figures in FIGURE_DIR:
    <run folder>_apparent_power_S<s>.png     one per S / S_rated
    <run folder>_heatmap_<quantity>.png      one per entry of HEATMAPS

Run with F5.
"""

import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm, Normalize

import plecs_inputs_controller as inp

# =====================================================================
# 1. Inputs
# =====================================================================
DATAFRAME_DIR = inp.DATAFRAME_DIR       # E:\drift2trafo\Dataframes
FIGURE_DIR    = r"E:\drift2trafo\Figures"
RUN_FOLDER    = "PQ_sweep_controller_27.11.2026_19.47.13"
                                        # e.g. "Q_sweep_controller_26.11.2026_18.40.56"
REFERENCE_RUN = None                    # e.g. "Q_sweep_26.11.2026_14.02.11"; None = no comparison
PCC_TOL       = inp.PCC_TOL             # 5e-4 = 0.05 %
DPHI_LIMIT    = 0.2                     # Saturation limit of the dphi integrator (rad)
S_RATED       = inp.INIT_INPUTS["S_rated"]

# Quantities compared with the reference run (results.parquet columns)
COMPARE_RESULTS   = ["P_PCC", "Q_PCC", "ic_rms", "VC_rms", "ig_LV_rms"]
# Quantities compared with the reference run (rms over the last period of the waveforms)
COMPARE_WAVEFORMS = ["iL1_a", "iL2_a", "VCa", "ic_a"]

# Apparent power check
F_GRID = inp.INIT_INPUTS["fac"]                   # [Hz]
V_MV   = inp.INIT_INPUTS["Vmv"]                   # [V]  line-to-line, HV side
V_LV   = inp.INIT_INPUTS["Vlv"]                   # [V]  line-to-line, LV side
R3     = inp.INIT_INPUTS["R3"]                    # [Ohm] damping resistor in series with C

# Locations: (name, voltage signal(s), current signal, rated line-to-line voltage,
#             check whether the voltage signal is line-to-line). A list of voltage signals
# is summed (inverter terminal voltage). The line-to-line check is only done at HV.
LOCATIONS = [
    ("HV (setpoint)", ["vg_HV_a"],  "ig_HV_a", V_MV, True),
    ("LV",            ["vg_LV_a"],  "ig_LV_a", V_LV, False),
    ("Inverter",      ["VCa", "R3*ic_a", "VL1a"], "iL1_a", V_LV, False),
]

# =====================================================================
# 2. Plot settings (all figure styling is controlled here)
# =====================================================================
SAVE_FIGURE = True
SHOW_FIGURE = False
DPI         = 300

# Fonts: Times New Roman to match IEEE figures; falls back to similar serif fonts
FONT_SIZE = 15
plt.rcParams.update({"font.size": FONT_SIZE, "font.family": "sans-serif",
                     "font.sans-serif": ["Calibri", "Carlito", "Arial", "DejaVu Sans"],
                     "mathtext.fontset": "custom", "mathtext.rm": "Calibri",
                     "mathtext.it": "Calibri:italic", "mathtext.bf": "Calibri:bold",
                     "axes.labelsize": FONT_SIZE, "axes.titlesize": FONT_SIZE,
                     "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE,
                     "legend.fontsize": FONT_SIZE})

# Legend (apparent power figure)
LEGEND_KW = dict(ncol=4, loc="upper center", bbox_to_anchor=(0.5, 0.02), frameon=True,
                 fontsize=FONT_SIZE, handlelength=1.0, handleheight=0.5 / 2,
                 handletextpad=0.5 / 2, columnspacing=0.75 / 2, borderpad=0.5 / 2,
                 labelspacing=0.25 / 2)

# Apparent power figure
POWER_FIGSIZE   = (20, 5.5)                       # (width, height) in inches
POWER_BOTTOM    = 0.30                            # space below the panels for the legend (0 ... 1)
POWER_LINESTYLE = {"HV (setpoint)": "-", "LV": "--", "Inverter": ":"}
POWER_MARKER    = "o"
POWER_MARKSIZE  = 3
COLOR_IND       = "tab:blue"                      # inductive: Q absorbed (Q_mode = -1)
COLOR_CAP       = "tab:red"                       # capacitive: Q injected (Q_mode = +1)
COLOR_SET       = "k"                             # setpoint line
POWER_TITLE     = True                            # figure title with the run folder and S

# Heat maps: one figure per entry
#   (column of controller_check.csv, colour bar label, log scale, cell number format)
HEATMAPS = [
    ("PCC_error_%", r"PCC setpoint error (%)", True, "{:.1e}"),
    # ("m_peak",   r"Peak modulation index $m$ (-)",          False, "{:.3f}"),
]
HEAT_FIGSIZE     = (9.0, 3.6)                     # (width, height) in inches
HEAT_CMAP        = "viridis"
HEAT_VMIN        = None                           # None = from the data
HEAT_VMAX        = None                           # None = from the data
HEAT_LOG_FLOOR   = 1e-6                           # values below are shown as this (log scale only)
HEAT_ANNOTATE    = True                           # write the value into every cell
HEAT_ANNOT_SIZE  = 9                              # font size of the cell values
HEAT_GRID_COLOR  = "white"                        # lines between the cells
HEAT_GRID_WIDTH  = 1.0
HEAT_XLABEL      = r"Power factor $\cos\varphi$ (-)"
HEAT_YLABEL      = r"$S/S_\mathrm{r}$ (-)"
HEAT_SIDE_LABELS = ("inductive", "capacitive")    # written below the x axis
HEAT_SIDE_Y      = -0.40                          # vertical position of these labels (axes units)
HEAT_TITLE       = False                          # figure title with the run folder


# =====================================================================
# 3. Functions - checks
# =====================================================================
def newest_run(prefix):
    """Newest folder in DATAFRAME_DIR named prefix (no date) or prefix + '_<date>'."""
    folders = [f for f in os.listdir(DATAFRAME_DIR)
               if (f == prefix or f.startswith(prefix + "_"))
               and os.path.isdir(os.path.join(DATAFRAME_DIR, f))]
    if not folders:
        raise FileNotFoundError(f"No folder '{prefix}_...' in {DATAFRAME_DIR}.")
    return max(folders, key=lambda f: os.path.getmtime(os.path.join(DATAFRAME_DIR, f)))


def s_fraction(row):
    """S / S_rated of a case, rounded so that equal setpoints group together."""
    return round(row["S"] / S_RATED, 4)


def check_case(row):
    """All checks of one case. Returns a flat dictionary."""
    if row.get("status", "ok") != "ok":
        return {"case": row["case"], "status": row["status"], "pass": False}

    period    = 1.0 / row["fac"]
    dphi_tol  = row["Kphi"] * PCC_TOL * period      # rad change per period at error PCC_TOL
    dV_tol    = row["KV"] * PCC_TOL * period        # V change per period at error PCC_TOL

    c = {"case":             row["case"],
         "status":           row["status"],
         "S/S_rated":        s_fraction(row),
         "pf":               row["pf"],
         "Q_mode":           row["Q_mode"],
         "P_PCC_set_kW":     row["P_PCC_set"] / 1e3,
         "P_PCC_kW":         row["P_PCC"] / 1e3,
         "Q_PCC_set_kvar":   row["Q_PCC_set"] / 1e3,
         "Q_PCC_kvar":       row["Q_PCC"] / 1e3,
         "S_PCC_set_kVA":    row["S_PCC_set"] / 1e3,
         "S_PCC_kVA":        row["S_PCC"] / 1e3,
         "PCC_error_%":      row["PCC_error"] * 100.0,
         "dphi_end_mrad":    row["dphi_end"] * 1e3,
         "dphi_change_mrad": row["dphi_change"] * 1e3,
         "dV_end_V":         row["dV_end"],
         "dV_change_V":      row["dV_change"],
         "m_peak":           row["m_peak"]}

    c["ok_setpoint"]   = row["PCC_error"] <= PCC_TOL
    c["ok_settled"]    = (abs(row["dphi_change"]) <= dphi_tol) and (abs(row["dV_change"]) <= dV_tol)
    c["ok_no_satur"]   = abs(row["dphi_end"]) < 0.99 * DPHI_LIMIT
    c["ok_no_overmod"] = row["m_peak"] < 1.0
    c["pass"] = c["ok_setpoint"] and c["ok_settled"] and c["ok_no_satur"] and c["ok_no_overmod"]
    return c


def waveform_rms(run_dir, case, signal):
    """RMS of one signal over the last grid period (works for last-period and full-time files)."""
    w = one_period_wf(pd.read_parquet(os.path.join(run_dir, f"waveforms_{case}.parquet")))
    x = w[signal].to_numpy()
    return np.sqrt(np.mean(x ** 2))


def compare(run_dir, ref_dir, res, ref):
    """Relative difference (%) of the filter stresses to the reference run, per case."""
    ref = ref.set_index("case")
    rows = []
    for _, r in res.iterrows():
        if r.get("status", "ok") != "ok" or r["case"] not in ref.index:
            continue
        d = {"case": r["case"]}
        for col in COMPARE_RESULTS:
            d[f"{col}_diff_%"] = 100.0 * (r[col] - ref.loc[r["case"], col]) / abs(ref.loc[r["case"], col]) \
                if abs(ref.loc[r["case"], col]) > 1e-9 else np.nan
        for sig in COMPARE_WAVEFORMS:
            a = waveform_rms(run_dir, r["case"], sig)
            b = waveform_rms(ref_dir, r["case"], sig)
            d[f"{sig}_rms_diff_%"] = 100.0 * (a - b) / b
        rows.append(d)
    return pd.DataFrame(rows)


# =====================================================================
# 4. Functions - apparent power at HV, LV and the inverter
# =====================================================================
def one_period_wf(wf):
    """Exactly the last grid period of the waveforms (drops the repeated end point).
    Works for files with the last period only and for files with the full time (SAVE_FULL_TIME)."""
    t  = wf["time"].to_numpy(float)
    n  = int(round(1.0 / F_GRID / np.median(np.diff(t))))
    return wf.iloc[-(n + 1):-1]


def wf_signal(wf, name):
    """One waveform; 'R3*ic_a' is the voltage across the damping resistor."""
    if name == "R3*ic_a":
        return R3 * wf["ic_a"].to_numpy(float)
    return wf[name].to_numpy(float)


def phasor_1(x):
    """Rms phasor of the fundamental of one period of samples."""
    return np.fft.rfft(x)[1] / len(x) * np.sqrt(2.0)


def measure(wf, v_names, i_name, v_ll_rated, check_ll):
    """V_1, I_1, S, P, Q at one location (phase quantities, three phases)."""
    v = sum(wf_signal(wf, n) for n in v_names)
    i = wf[i_name].to_numpy(float)
    v_rms = np.sqrt(np.mean(v ** 2))
    V1, I1 = phasor_1(v), phasor_1(i)
    if check_ll and abs(v_rms - v_ll_rated) < abs(v_rms - v_ll_rated / np.sqrt(3.0)):
        V1 = V1 / np.sqrt(3.0) * np.exp(-1j * np.pi / 6.0)       # line-to-line -> phase
    S1 = 3.0 * V1 * np.conj(I1)
    return {"V_1 [V]": abs(V1), "I_1 [A]": abs(I1),
            "S [VA]": abs(S1), "P [W]": S1.real, "Q [var]": S1.imag}


def apparent_power(run_dir, res):
    """One row per case and location."""
    rows = []
    for _, r in res.iterrows():
        if r.get("status", "ok") != "ok":
            continue
        wf = one_period_wf(pd.read_parquet(os.path.join(run_dir, f"waveforms_{r['case']}.parquet")))
        for loc, v_names, i_name, v_ll, check_ll in LOCATIONS:
            rows.append({"case": r["case"], "S/S_rated": s_fraction(r),
                         "pf": r["pf"], "Q_mode": r["Q_mode"],
                         "S_set [VA]": r["S_PCC_set"], "P_set [W]": r["P_PCC_set"],
                         "Q_set [var]": r["Q_PCC_set"], "location": loc,
                         **measure(wf, v_names, i_name, v_ll, check_ll)})
    df = pd.DataFrame(rows)
    df["S / S_set - 1 [%]"] = 100.0 * (df["S [VA]"] / df["S_set [VA]"] - 1.0)
    return df


def print_power_table(df):
    """S at every location per case in kVA, the inverter V_1, I_1 and the deviation at the PCC."""
    idx = ["S/S_rated", "Q_mode", "pf"]
    tab = df.pivot_table(index=idx, columns="location", values="S [VA]", aggfunc="first") / 1e3
    tab.columns = [f"S_1 {c} [kVA]" for c in tab.columns]
    inv = df[df["location"] == "Inverter"].set_index(idx)
    tab["V_1 Inverter [V]"] = inv["V_1 [V]"]
    tab["I_1 Inverter [A]"] = inv["I_1 [A]"]
    hv = df[df["location"] == LOCATIONS[0][0]].set_index(idx)
    tab["S_set [kVA]"]      = hv["S_set [VA]"] / 1e3
    tab["HV deviation [%]"] = hv["S / S_set - 1 [%]"]
    tab["Q_set [kvar]"]     = hv["Q_set [var]"] / 1e3
    tab["Q HV [kvar]"]      = hv["Q [var]"] / 1e3
    with pd.option_context("display.width", 250, "display.max_columns", 20,
                           "display.float_format", "{:.2f}".format):
        print("\nFundamental apparent power S_1 = |3 V_1 conj(I_1)| per case "
              "(Q_mode: -1 inductive, +1 capacitive)")
        print(tab.sort_index().to_string())


def lines_of(d):
    """Inductive and capacitive line; the pf = 1 case belongs to both."""
    out = []
    for label, q, color in (("inductive", -1, COLOR_IND), ("capacitive", 1, COLOR_CAP)):
        g = d[(d["Q_mode"] == q) | (d["pf"] == 1.0)].sort_values("pf")
        if len(g):
            out.append((label, color, g))
    return out


def plot_power(df, run_folder, s_frac):
    """S, P, Q and the deviation of S from the setpoint against the power factor, for one S."""
    df = df[df["S/S_rated"] == s_frac]
    panels = [("S [VA]", 1e-3, "Fundamental apparent power $S_1$ (kVA)", "S_set [VA]"),
              ("P [W]", 1e-3, "Active power $P$ (kW)", "P_set [W]"),
              ("Q [var]", 1e-3, "Reactive power $Q$ (kvar)", "Q_set [var]"),
              ("S / S_set - 1 [%]", 1.0, "Deviation of $S$ from setpoint (%)", None)]
    fig, axes = plt.subplots(1, len(panels), figsize=POWER_FIGSIZE)
    for ax, (col, scale, ylab, set_col) in zip(axes, panels):
        for loc in pd.unique(df["location"]):
            for label, color, g in lines_of(df[df["location"] == loc]):
                ax.plot(g["pf"], g[col] * scale, POWER_LINESTYLE.get(loc, "-"),
                        marker=POWER_MARKER, markersize=POWER_MARKSIZE, color=color,
                        label=f"{loc}, {label}")
        if set_col is not None:
            ref = df[df["location"] == LOCATIONS[0][0]]
            for label, color, g in lines_of(ref):
                ax.plot(g["pf"], g[set_col] * scale, color=COLOR_SET, linewidth=0.8, alpha=0.6,
                        label="setpoint" if label == "inductive" else None)
        else:
            ax.axhline(0.0, color=COLOR_SET, linewidth=0.8, alpha=0.6)
        ax.set_xlabel(r"Power factor $\cos\varphi$ (-)")
        ax.set_ylabel(ylab)
        ax.set_xlim(-0.03, 1.03)
        ax.grid(True, alpha=0.3)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles=handles, labels=labels, **LEGEND_KW)
    if POWER_TITLE:
        fig.suptitle(f"Apparent power at the PCC (HV), the LV side and the inverter, "
                     f"$S/S_\\mathrm{{r}}$ = {s_frac:.2f}   |   {run_folder}")
    fig.tight_layout(rect=(0, POWER_BOTTOM, 1, 0.95 if POWER_TITLE else 1))
    save(fig, f"{run_folder}_apparent_power_S{s_frac:.2f}".replace(".", "p"))
    return fig


# =====================================================================
# 5. Functions - heat maps over power factor and S
# =====================================================================
def heat_columns(check):
    """
    x positions of the heat map: inductive pf ascending (without 1), pf = 1,
    capacitive pf descending (without 1). Returns a list of (Q_mode, pf) and the tick labels.
    """
    pfs = sorted(set(check["pf"]))
    ind = [(-1, p) for p in pfs if p < 1.0]
    mid = [(1, 1.0)] if 1.0 in pfs else []
    cap = [(1, p) for p in reversed(pfs) if p < 1.0]
    cols = ind + mid + cap
    return cols, [f"{p:g}" for _, p in cols], len(ind)


def heat_matrix(check, column):
    """Matrix of one quantity: rows = S / S_rated ascending, columns = heat_columns."""
    cols, labels, n_ind = heat_columns(check)
    s_vals = sorted(set(check["S/S_rated"]))
    M = np.full((len(s_vals), len(cols)), np.nan)
    for i, s in enumerate(s_vals):
        for j, (q, p) in enumerate(cols):
            sel = check[(check["S/S_rated"] == s) & (check["pf"] == p)]
            if p < 1.0:
                sel = sel[sel["Q_mode"] == q]
            if len(sel):
                M[i, j] = sel[column].iloc[0]
    return M, s_vals, labels, n_ind


def plot_heatmap(check, run_folder, column, cbar_label, log_scale, fmt,
                 # --- figure ---
                 figsize=(6.4, 4.8/2),  # (width, height) in inches
                 title=None,  # None = no title; e.g. run_folder
                 title_size=FONT_SIZE,
                 file_name="Controller_check",  # saved as <file_name>.png in FIGURE_DIR
                 # --- colours ---
                 interpolation="bilinear",  # "nearest" = blocks, "bilinear" = smooth blend
                 show_grid=False,  # white lines between the cells
                 cmap="viridis",
                 vmin=None,  # None = from the data
                 vmax=None,  # None = from the data
                 log_floor=1e-6,  # values below are shown as this (log scale only)
                 aspect="auto",  # "auto" fills the figure, "equal" = square cells
                 # --- axes ---
                 xlabel=r"Power factor (-)",
                 ylabel=r"$S/S_\mathrm{rated}$ (-)",
                 label_size=FONT_SIZE,  # axis label font size
                 tick_size=FONT_SIZE,  # tick label font size
                 xtick_rotation=0,
                 xtick_step=2,  # label every n-th power factor (1 = all)
                 ylabel_pad=2.5,  # gap between y label and tick labels (points)
                 xlabel_pad=2.5,  # gap between x label and tick labels (points)
                 xlim="ends",  # "ends" = from pf 0 inductive to pf 0 capacitive; None = full cells; or (x0, x1)
                 ylim=(0.25, 1.0),  # y range in S / S_rated; None = only the simulated range
                 yticks=(0, 0.25, 0.5, 0.75, 1.0),  # y tick positions; None = the simulated S values
                 extend_to_zero=True,  # repeat the lowest simulated S row down to S = 0 (extrapolation)
                 # --- cell borders ---
                 grid_color="white",
                 grid_width=1.0,
                 # --- inductive / capacitive labels below the x axis ---
                 side_labels=("Inductive", "Capacitive"),  # None or () = no labels
                 side_y=None,  # None = same height as the x label; number = axes units (< 0 = below)
                 side_size=FONT_SIZE,
                 side_style="normal",  # "normal" or "italic"
                 # --- numbers in the cells ---
                 annotate=False,
                 annot_size=9,
                 annot_dark="black",  # text colour on light cells
                 annot_light="white",  # text colour on dark cells
                 annot_threshold=0.5,  # cell brightness above which the dark colour is used
                 # --- colour bar ---
                 cbar_size=FONT_SIZE,  # colour bar label font size
                 cbar_tick_size=FONT_SIZE,  # colour bar tick font size
                 cbar_shrink=1.0,  # length relative to the axes
                 cbar_pad=0.03,  # gap between heat map and colour bar
                 cbar_fraction=0.05,  # width of the colour bar
                 cbar_label_pad=6.0,  # gap between colour bar and its label (points)
                 # --- saving ---
                 save_figure=True):
    """Heat map of one quantity over power factor (x) and S / S_rated (y). All styling via keywords."""
    M, s_vals, labels, n_ind = heat_matrix(check, column)
    data = np.where(np.isnan(M), np.nan, np.maximum(M, log_floor)) if log_scale else M
    vmin = vmin if vmin is not None else np.nanmin(data)
    vmax = vmax if vmax is not None else np.nanmax(data)
    if vmin == vmax:                               # all cells equal: widen the scale slightly
        vmin, vmax = (vmin / 10, vmax * 10) if log_scale else (vmin - 1e-12, vmax + 1e-12)
    norm = LogNorm(vmin=vmin, vmax=vmax) if log_scale else Normalize(vmin=vmin, vmax=vmax)

    # rows placed at their real S / S_rated values, so that ylim works in S units
    s_arr = np.asarray(s_vals, float)
    ds    = s_arr[1] - s_arr[0] if len(s_arr) > 1 else 1.0      # spacing of the simulated S values
    if extend_to_zero:                             # copy the lowest row down to S = 0, one step at a time
        while s_arr[0] - ds > -1e-9:
            s_arr = np.insert(s_arr, 0, s_arr[0] - ds)
            data  = np.vstack([data[:1], data])
    n      = len(labels)
    extent = (-0.5, n - 0.5, s_arr[0] - ds / 2, s_arr[-1] + ds / 2)

    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(data, cmap=cmap, norm=norm, origin="lower", aspect=aspect,
                   interpolation=interpolation, extent=extent)

    ax.set_xticks(range(0, n, xtick_step))
    ax.set_xticklabels(labels[::xtick_step], fontsize=tick_size, rotation=xtick_rotation)
    if xlim == "ends":
        ax.set_xlim(0, n - 1)
    elif xlim is not None:
        ax.set_xlim(*xlim)
    y_t = yticks if yticks is not None else s_vals
    ax.set_yticks(y_t)
    ax.set_yticklabels([f"{s:g}" for s in y_t], fontsize=tick_size)
    if ylim is not None:
        ax.set_ylim(*ylim)
    ax.set_xlabel(xlabel, fontsize=label_size, labelpad=xlabel_pad)
    ax.set_ylabel(ylabel, fontsize=label_size, labelpad=ylabel_pad)

    # cell borders
    if show_grid:
        ax.set_xticks(np.arange(-0.5, n, 1), minor=True)
        ax.set_yticks(s_arr[0] - ds / 2 + ds * np.arange(len(s_arr) + 1), minor=True)
        ax.tick_params(which="minor", length=0)
        ax.grid(which="minor", color=grid_color, linewidth=grid_width)
    else:
        ax.grid(False, which="both")

    if annotate:                                   # numbers only at the simulated S values
        cm = plt.get_cmap(cmap)
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                if np.isnan(M[i, j]):
                    continue
                value = max(M[i, j], log_floor) if log_scale else M[i, j]
                r, g, b, _ = cm(norm(value))
                color = annot_dark if (0.299 * r + 0.587 * g + 0.114 * b) > annot_threshold else annot_light
                ax.text(j, s_vals[i], fmt.format(M[i, j]), ha="center", va="center",
                        fontsize=annot_size, color=color)

    cbar = fig.colorbar(im, ax=ax, shrink=cbar_shrink, pad=cbar_pad, fraction=cbar_fraction)
    cbar.set_label(cbar_label, fontsize=cbar_size, labelpad=cbar_label_pad)
    cbar.ax.tick_params(labelsize=cbar_tick_size)
    if title:
        ax.set_title(title, fontsize=title_size)
    fig.tight_layout()

    # inductive / capacitive, centred on each half; by default at the height of the x label
    if side_labels and n_ind:
        if side_y is None:
            fig.canvas.draw()                      # places the x label, so its height is known
            box = ax.xaxis.label.get_window_extent()
            y = ax.transAxes.inverted().transform((0.0, 0.5 * (box.y0 + box.y1)))[1]
        else:
            y = side_y
        x0, x1 = ax.get_xlim()                     # centre of each half in the visible x range
        for xc, text in (((n_ind - 1) / 2, side_labels[0]), (n - 1 - (n_ind - 1) / 2, side_labels[1])):
            ax.text((xc - x0) / (x1 - x0), y, text, transform=ax.transAxes, ha="center", va="center",
                    fontsize=side_size, style=side_style)

    if save_figure:
        save(fig, file_name)
    return fig












def save(fig, name):
    """Save a figure to FIGURE_DIR as <name>.png."""
    if SAVE_FIGURE:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        path = os.path.join(FIGURE_DIR, name + ".pdf")
        fig.savefig(path, dpi=DPI, bbox_inches="tight")
        print(f"Figure saved to {path}")


# =====================================================================
# 6. Main
# =====================================================================
run_folder = RUN_FOLDER or newest_run(inp.RUN_NAME)
run_dir    = os.path.join(DATAFRAME_DIR, run_folder)
res        = pd.read_parquet(os.path.join(run_dir, "results.parquet"))
print(f"Checking {run_folder} ({len(res)} cases)\n")

check = pd.DataFrame([check_case(r) for _, r in res.iterrows()])

cols = ["case", "S_PCC_set_kVA", "S_PCC_kVA", "P_PCC_kW", "Q_PCC_kvar", "PCC_error_%",
        "dphi_end_mrad", "dV_end_V", "m_peak", "pass"]
with pd.option_context("display.width", 200, "display.max_columns", 20,
                       "display.float_format", "{:10.4f}".format):
    print(check[[c for c in cols if c in check.columns]].to_string(index=False))

n_pass = int(check["pass"].sum())
print(f"\n{n_pass} of {len(check)} cases pass all checks.")
if "PCC_error_%" in check.columns:
    print(f"Largest PCC setpoint error over all cases: {check['PCC_error_%'].max():.2e} %")
for name, col in (("setpoint at the PCC", "ok_setpoint"), ("loop settled", "ok_settled"),
                  ("dphi not saturated", "ok_no_satur"), ("no overmodulation", "ok_no_overmod")):
    if col in check.columns:
        failed = check.loc[check[col] == False, "case"].tolist()   # noqa: E712
        if failed:
            print(f"  failed '{name}': {', '.join(failed)}")

out_file = os.path.join(run_dir, "controller_check.csv")
check.to_csv(out_file, index=False)
print(f"\nSaved {out_file}")

power = apparent_power(run_dir, res)
print_power_table(power)
out_file = os.path.join(run_dir, "apparent_power.csv")
power.to_csv(out_file, index=False)
print(f"\nSaved {out_file}")
#for s_frac in sorted(set(power["S/S_rated"])):
#    plot_power(power, run_folder, s_frac)

ok = check[check.get("status", "ok") == "ok"]
for column, cbar_label, log_scale, fmt in HEATMAPS:
    plot_heatmap(ok, run_folder, column, cbar_label, log_scale, fmt)

if SHOW_FIGURE:
    plt.show()

if REFERENCE_RUN:
    ref_dir = os.path.join(DATAFRAME_DIR, REFERENCE_RUN)
    ref     = pd.read_parquet(os.path.join(ref_dir, "results.parquet"))
    comp    = compare(run_dir, ref_dir, res, ref)
    with pd.option_context("display.width", 200, "display.max_columns", 20,
                           "display.float_format", "{:8.3f}".format):
        print(f"\nRelative difference to {REFERENCE_RUN} (%):")
        print(comp.to_string(index=False))
    out_file = os.path.join(run_dir, "controller_vs_reference.csv")
    #comp.to_csv(out_file, index=False)
    print(f"\nSaved {out_file}")