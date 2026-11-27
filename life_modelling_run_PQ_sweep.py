"""
life_modelling_run_PQ_sweep.py

Runs the capacitor and inductor lifetime models for the P-Q sweep with the
PQ controller (S = 0.25, 0.5, 0.75, 1 pu at the PCC; for every S, pf = 0, 0.2 ... 1,
capacitive and inductive; capacitor at its rated value; 44 cases), prints the tables,
joins everything into one table (one row per case), saves it, and plots it.
The lines and the capability table are grouped by GROUP_COL (S for this sweep; set it
to P_COL for the earlier sweep at fixed P).

For each run:
    capacitor_lifetime.evaluate_run(folder)    -> printed, capacitor_lifetime.parquet
    inductor_lifetime.evaluate_run(folder)     -> printed, inductor_lifetime.parquet
                                                  (same inductor design as the Q sweep: rated point pf_1p00)
    electrical quantities                      -> RMS, fundamental, harmonic and peak values (printed)
Then:
    P [pu] and Q [pu] of every case            -> from S, pf and Q_mode
    reactive-power capability per P            -> largest capacitive Q before the capacitor reaches V_N
                                                  (full waveform and fundamental only), largest inductive Q
                                                  before L1 exceeds its rated current; printed, saved
    combined table                             -> life_modelling_PQ_<timestamp>.parquet in DATAFRAME_DIR
    figures in FIGURE_DIR:
        1-6. line figures against Q, one line per S, the rating edge (S = 1 pu) dashed black,
             one panel per component (L1, capacitor, L2):
             lifetime; reliability (B10 of each component group from the Monte Carlo of
             inductor_lifetime / capacitor_lifetime: L1 3 in series, L2 3 in series,
             capacitor 6 cans in series);
             current RMS, voltage RMS, harmonics only, peak voltage (with V_N)
        7.   P-Q maps (x = Q, y = P) of lifetimes, hot spots and rating ratios, with the
             rating circle and the boundaries capacitor V_peak = V_N and L1 I_1 = I_rated
        8.   reactive-power capability chart

Sign convention: Q > 0 capacitive (Q injected, Q_mode = +1), Q < 0 inductive (Q absorbed, Q_mode = -1).

Column names in the combined table:
    run, case, group, every model input, "P [pu]", "Q [pu]", "S [pu]",
    "cap | <capacitor result>", "ind | <L1 or L2 result>", "el | <electrical quantity>"
"""

import os
from datetime import datetime

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm
from matplotlib.lines import Line2D
from matplotlib.tri import Triangulation

import plecs_inputs_controller as inp
import capacitor_lifetime as cl
import inductor_lifetime as il


# =====================================================================
# 1. Inputs
# =====================================================================

DATAFRAME_DIR = r"E:\drift2trafo\Dataframes"
FIGURE_DIR    = r"E:\drift2trafo\Figures\PQ_Sweep"

RUN_FOLDERS = [                          # <-- folder names in DATAFRAME_DIR (missing folders are skipped)
    "PQ_sweep_controller_27.11.2026_10.22.32",   # <-- S x pf sweep with the PQ controller, C = 1.0, 44 cases
    # "PQ_sweep_21.11.2026_15.35.42",            # earlier sweep at fixed P, 55 cases (set GROUP_COL = P_COL)
]

P_COL, Q_COL, S_COL = "P [pu]", "Q [pu]", "S [pu]"
GROUP_COL  = S_COL                       # one line / capability row per value of this column
GROUP_NAME = "S" if GROUP_COL == S_COL else "P"
EDGE_TOL = 1e-3                          # |S - 1| below this = case on the rating edge

# Reliability columns written by the Monte Carlo of inductor_lifetime / capacitor_lifetime
BX       = f"B{il.B_PERCENT:g}"
IND_REL  = "ind | {n} MC " + BX + f" group of {il.N_PER_GROUP} [years]"
CAP_REL  = f"cap | MC {BX} bank of {cl.N_CANS} [years]"

# The three components (panel order L1, capacitor, L2): phase-A current and voltage signals, the lifetime column, the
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
H_MAX_EL = 2000                          # highest order in the electrical quantities (100 kHz)

# Line figures: (file key, figure title, rows). One row = three panels (one per component):
#   (column template, y-axis label, log y-axis[, dashed-line template[, draw the V_limit line]])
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

# P-Q maps: (column, title, log colour scale)
MAPS = [
    ("ind | L1 Life [years]",       "L1 life [years]",                     True),
    ("cap | Life to 3 % [years]",   "Capacitor life to 3 % [years]",       True),
    ("ind | L2 Life [years]",       "L2 life [years]",                     True),
    ("ind | L1 T_hs [°C]",          "L1 hot spot [°C]",                    False),
    ("ind | L1 I_1 / I_rated [-]",  "L1 fundamental current / rated [-]",  False),
    ("cap | V_peak / V_N [-]",      "Capacitor V_peak / V_N [-]",          False),
    ("cap | T_hs [°C]",             "Capacitor hot spot [°C]",             False),
]

# Rating boundaries (drawn on every map and used for the capability table)
CAP_V_COL      = "cap | V_peak / V_N [-]"                   # capacitor: real peak vs rated recurrent peak
CAP_V_FUND_COL = "Capacitor V_peak fundamental / V_N [-]"   # capacitor: fundamental only (sqrt(2) V_1)
L1_I_COL       = "ind | L1 I_1 / I_rated [-]"               # L1: fundamental current vs rated current
L1_I_LIMIT     = 1.0 + il.I_TOL

LINE_CMAP     = "viridis"                # one colour per group (S or P)
SAVE_FIGURES  = True
SHOW_FIGURES  = False


# =====================================================================
# 2. Functions: tables
# =====================================================================

def input_columns(res):
    """Every model input present in results.parquet (and the controller, if saved)."""
    return [c for c in list(inp.INIT_INPUTS) + ["controller"] if c in res.columns]


def electrical_quantities(run_folder, cases):
    """
    Per component and case:
      from the spectra (peak per order, orders 1 ... H_MAX_EL; order 0 = dc excluded):
        X_RMS = sqrt(X_1^2 + X_h^2),  X_1 = fundamental RMS,  X_h = sqrt(sum of orders >= 2)
        X_peak fundamental = sqrt(2) X_1   (the peak if the harmonics are ignored)
      from the waveforms (last grid period):
        X_peak = max |x(t)|                (the real peak, fundamental + switching ripple)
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
                x   = sp[sig].to_numpy(float) / np.sqrt(2.0)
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


def add_pq(df):
    """P, Q and S in pu from S, pf and Q_mode (Q > 0 capacitive, Q < 0 inductive)."""
    s_rated = df["S_rated"] if "S_rated" in df.columns else inp.INIT_INPUTS["S_rated"]
    s  = df["S"] / s_rated
    pf = df["pf"].clip(0.0, 1.0)
    df[P_COL] = (s * pf).round(4)
    df[Q_COL] = (np.sign(df["Q_mode"]) * s * np.sqrt(1.0 - pf ** 2)).round(4)
    df[S_COL] = s.round(4)
    df["group"] = df[GROUP_COL].map(lambda v: f"{GROUP_NAME} = {v:.2f} pu")
    return df


def combine(run_folder, cap, ind=None, el=None):
    """One row per case: inputs, P/Q/S, capacitor, inductor and electrical results."""
    res = pd.read_parquet(os.path.join(DATAFRAME_DIR, run_folder, "results.parquet"))
    in_cols = input_columns(res)
    cases   = list(cap.index)
    varied  = cl.varying_inputs(res, cases)

    base = res.loc[res["case"].isin(cases), ["case"] + in_cols].copy()
    base.insert(0, "run", run_folder)
    base["swept"] = ", ".join(varied) if varied else "none"
    base = add_pq(base)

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
    vcol = "el | Capacitor V_peak fundamental [V]"
    if vcol in out.columns:
        out[CAP_V_FUND_COL] = out[vcol] / cl.V_N

    return out.sort_values([P_COL, Q_COL]).reset_index(drop=True)


def print_electrical(df_run):
    """Short table of the electrical quantities: one row per case."""
    cols = [c for c in df_run.columns if c.startswith("el | ")
            and ("_RMS" in c or "_h " in c or "V_peak" in c)]
    if not cols:
        return
    tab = df_run.set_index("case")[[P_COL, Q_COL] + cols].rename(columns=lambda c: c.replace("el | ", ""))
    for comp, d in COMPONENTS.items():
        col = f"{comp} V_peak [V]"
        if d["V_limit"] is not None and col in tab.columns:
            tab[f"{comp} V_peak / rating [-]"] = tab[col] / d["V_limit"][0]
            tab[f"{comp} V_peak fundamental / rating [-]"] = tab[f"{comp} V_peak fundamental [V]"] / d["V_limit"][0]
    print("\nElectrical quantities (RMS = fundamental + harmonics; _h = harmonics only;"
          " V_peak = real peak of the waveform; V_peak fundamental = sqrt(2) V_1)")
    print(tab.T.apply(lambda col: col.map(lambda v: f"{v:.4g}")).to_string())


def crossing(q_abs, y, limit):
    """
    Going from Q = 0 outwards (q_abs ascending), the |Q| at which y first reaches the limit
    (linear interpolation between the two cases around the crossing). Returns (|Q|, note).
    """
    q_abs, y = np.asarray(q_abs, float), np.asarray(y, float)
    ok = np.isfinite(y)
    q_abs, y = q_abs[ok], y[ok]
    if len(y) == 0:
        return np.nan, "no data"
    above = y >= limit
    if not above.any():
        return np.nan, "not reached"
    i = int(np.argmax(above))
    if i == 0:
        return q_abs[0], "already at Q = 0"
    q0, q1, y0, y1 = q_abs[i - 1], q_abs[i], y[i - 1], y[i]
    return q0 + (limit - y0) * (q1 - q0) / (y1 - y0), "crossing"


def p_at(v, q):
    """P [pu] at reactive power |q| on the line of one group (fixed S or fixed P)."""
    if GROUP_COL == S_COL:
        return np.sqrt(max(0.0, v * v - q * q)) if np.isfinite(q) else np.nan
    return v


def capability_table(df_run):
    """
    Reactive-power capability per group (fixed S, or fixed P for the earlier sweep):
      capacitive side: |Q| at which the capacitor peak reaches V_N (full waveform and fundamental only)
      inductive side:  |Q| at which the L1 fundamental exceeds its rated current (with I_TOL)
    'not reached' = the limit is not met up to the end of the line (pf = 0 or the rating edge).
    """
    rows = []
    for v in sorted(df_run[GROUP_COL].unique()):
        g    = df_run[df_run[GROUP_COL] == v]
        room = v if GROUP_COL == S_COL else np.sqrt(max(0.0, 1.0 - v * v))
        cap  = g[g[Q_COL] >= 0.0].sort_values(Q_COL)
        ind  = g[g[Q_COL] <= 0.0].sort_values(Q_COL, ascending=False)
        q_c,  n_c  = crossing(cap[Q_COL], cap[CAP_V_COL], 1.0) if CAP_V_COL in g else (np.nan, "no data")
        q_cf, n_cf = (crossing(cap[Q_COL], cap[CAP_V_FUND_COL], 1.0)
                      if CAP_V_FUND_COL in g else (np.nan, "no data"))
        q_i,  n_i  = (crossing(-ind[Q_COL], ind[L1_I_COL], L1_I_LIMIT)
                      if L1_I_COL in g else (np.nan, "no data"))

        def pf(q):
            p = p_at(v, q)
            return p / np.hypot(p, q) if np.isfinite(q) and np.hypot(p, q) > 0 else np.nan
        rows.append({
            GROUP_COL: v,
            "Q room [pu]": room,
            "Q_cap max, V_peak = V_N [pu]": q_c,   "pf there (cap)": pf(q_c),   "cap note": n_c,
            "Q_cap max, fundamental only [pu]": q_cf, "fund. note": n_cf,
            "Q_ind max, L1 I_1 = I_rated [pu]": q_i, "pf there (ind)": pf(q_i), "ind note": n_i,
        })
    return pd.DataFrame(rows)


# =====================================================================
# 3. Functions: figures
# =====================================================================

def save(fig, run_folder, key):
    if SAVE_FIGURES:
        os.makedirs(FIGURE_DIR, exist_ok=True)
        fig.savefig(os.path.join(FIGURE_DIR, f"{run_folder}_{key}.png"), dpi=200)


def p_colors(df_run):
    """One colour per group value (S or P)."""
    cmap = plt.get_cmap(LINE_CMAP)
    vs = sorted(df_run[GROUP_COL].unique())
    return {v: cmap(0.05 + 0.85 * i / max(1, len(vs) - 1)) for i, v in enumerate(vs)}


def edge_rows(df_run):
    """Cases on the rating edge (S = 1 pu), sorted by Q."""
    return df_run[(df_run[S_COL] - 1.0).abs() < EDGE_TOL].sort_values(Q_COL)


def finish_q_axis(ax, log_y, y=None):
    """Q axis from inductive (left) to capacitive (right); log y only if > one decade."""
    if log_y and y is not None:
        y = np.asarray(y, float)
        y = y[np.isfinite(y) & (y > 0)]
        log_y = len(y) > 0 and y.max() / y.min() > 10.0
    if log_y:
        ax.set_yscale("log")
    ax.axvline(0.0, color="grey", linewidth=0.8, alpha=0.6)
    ax.set_xlim(-1.05, 1.05)
    ax.set_xlabel("Q [pu]   (< 0 inductive, > 0 capacitive)", fontsize=8)
    ax.grid(True, which="both", alpha=0.3)


def plot_lines(df_run, run_folder, key, title, rows):
    """
    One figure: one row of three panels per entry in rows. One line per group against Q,
    the rating edge (S = 1 pu) as a dashed black line; optional dashed fundamental-only
    lines and the component's V_limit line.
    """
    colors = p_colors(df_run)
    edge   = edge_rows(df_run)
    fig, axes = plt.subplots(len(rows), len(COMPONENTS), figsize=(18, 4.3 * len(rows)), squeeze=False)
    for r, row in enumerate(rows):
        template, y_label, log_y = row[:3]
        dashed = row[3] if len(row) > 3 else None
        limit  = row[4] if len(row) > 4 else False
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
            for v, color in colors.items():
                g = df_run[df_run[GROUP_COL] == v].sort_values(Q_COL)
                ax.plot(g[Q_COL], g[col], marker="o", markersize=4, color=color,
                        label=f"{GROUP_NAME} = {v:.2f} pu")
                if dashed is not None:
                    dcol = dashed.format(**keys)
                    if dcol in df_run.columns:
                        ax.plot(g[Q_COL], g[dcol], linestyle="--", marker="x", markersize=3,
                                color=color, alpha=0.6)
                        y_all.append(df_run[dcol])
            if len(edge) > 1:
                ax.plot(edge[Q_COL], edge[col], color="k", linestyle="--", linewidth=1.6,
                        label="rating edge (S = 1 pu)")
            if limit and d.get("V_limit") is not None:
                value, text = d["V_limit"]
                ax.axhline(value, color="k", linestyle="-.", linewidth=1.2, label=text)
            ax.set_title(d["title"], fontsize=10)
            ax.set_ylabel(ylab)
            finish_q_axis(ax, log_y, pd.concat(y_all))
    handles, labels = [], []
    for ax in axes.flat:
        h, l = ax.get_legend_handles_labels()
        if len(h) > len(handles):
            handles, labels = h, l
    if dashed_any(rows):
        handles.append(Line2D([], [], color="grey", linestyle="--", marker="x"))
        labels.append("fundamental only")
    if handles:
        fig.legend(handles, labels, loc="center right", fontsize=9)
    fig.suptitle(f"{title}   |   {run_folder}")
    fig.tight_layout(rect=(0, 0, 0.86, 0.96))
    save(fig, run_folder, key)
    return fig


def dashed_any(rows):
    return any(len(row) > 3 and row[3] is not None for row in rows)


def draw_boundaries(ax, tri, df_run):
    """Rating circle and the rating boundaries (level 1 of the ratio fields)."""
    th = np.linspace(0.0, np.pi, 200)
    ax.plot(np.cos(th), np.sin(th), color="k", linewidth=1.2)
    for col, level, color, style in ((CAP_V_COL, 1.0, "tab:red", "-"),
                                     (CAP_V_FUND_COL, 1.0, "tab:red", "--"),
                                     (L1_I_COL, L1_I_LIMIT, "tab:blue", "-")):
        if col not in df_run.columns:
            continue
        z = df_run[col].to_numpy(float)
        if np.all(np.isfinite(z)) and np.nanmin(z) < level < np.nanmax(z):
            ax.tricontour(tri, z, levels=[level], colors=color, linestyles=style, linewidths=1.8)


def plot_maps(df_run, run_folder):
    """P-Q maps (x = Q, y = P) of lifetimes, hot spots and rating ratios with the rating boundaries."""
    q, p = df_run[Q_COL].to_numpy(float), df_run[P_COL].to_numpy(float)
    tri  = Triangulation(q, p)
    ncol = 4
    nrow = int(np.ceil(len(MAPS) / ncol))
    fig, axes = plt.subplots(nrow, ncol, figsize=(20, 5.0 * nrow), squeeze=False)
    for ax, (col, label, log_c) in zip(axes.flat, MAPS):
        if col not in df_run.columns or df_run[col].isna().all():
            ax.set_axis_off()
            ax.text(0.5, 0.5, f"{label}\nnot available", ha="center", va="center", transform=ax.transAxes)
            continue
        z = df_run[col].to_numpy(float)
        if not np.all(np.isfinite(z)):
            ax.set_axis_off()
            ax.text(0.5, 0.5, f"{label}\nmissing cases", ha="center", va="center", transform=ax.transAxes)
            continue
        zmin, zmax = z.min(), z.max()
        if log_c and zmin > 0 and zmax / zmin > 1.5:
            levels = np.logspace(np.log10(zmin), np.log10(zmax), 21)
            cs = ax.tricontourf(tri, z, levels=levels, norm=LogNorm(zmin, zmax), cmap="viridis")
        else:
            levels = np.linspace(zmin, zmax if zmax > zmin else zmin + 1e-9, 21)
            cs = ax.tricontourf(tri, z, levels=levels, cmap="viridis")
        fig.colorbar(cs, ax=ax, shrink=0.85)
        ax.plot(q, p, "k.", markersize=3)
        draw_boundaries(ax, tri, df_run)
        ax.set_title(label, fontsize=10)
        ax.set_xlim(-1.05, 1.05)
        ax.set_ylim(-0.02, 1.05)
        ax.set_aspect("equal")
        ax.set_xlabel("Q [pu]   (< 0 inductive, > 0 capacitive)", fontsize=8)
        ax.set_ylabel("P [pu]", fontsize=8)
    for ax in list(axes.flat)[len(MAPS):]:
        ax.set_axis_off()
    legend = [Line2D([], [], color="k", linewidth=1.2, label="rating circle S = 1 pu"),
              Line2D([], [], color="tab:red", linewidth=1.8, label="capacitor V_peak = V_N"),
              Line2D([], [], color="tab:red", linestyle="--", linewidth=1.8,
                     label="capacitor V_peak = V_N, fundamental only"),
              Line2D([], [], color="tab:blue", linewidth=1.8,
                     label=f"L1 I_1 = I_rated (+{il.I_TOL*100:.1f} %)")]
    fig.legend(handles=legend, loc="lower center", ncol=4, fontsize=9)
    fig.suptitle(f"P-Q maps   |   {run_folder}")
    fig.tight_layout(rect=(0, 0.04, 1, 0.96))
    save(fig, run_folder, "maps")
    return fig


def plot_capability(cap_tab, run_folder):
    """Reactive-power capability chart: rating circle and the limits of capacitor and L1 per P."""
    fig, ax = plt.subplots(figsize=(8, 5.2))
    th = np.linspace(0.0, np.pi, 200)
    ax.plot(np.cos(th), np.sin(th), color="k", linewidth=1.2, label="rating circle S = 1 pu")
    vs = cap_tab[GROUP_COL].to_numpy(float)
    for col, sign, color, style, label in (
            ("Q_cap max, V_peak = V_N [pu]",      +1, "tab:red",  "-",  "capacitor reaches V_N"),
            ("Q_cap max, fundamental only [pu]",  +1, "tab:red",  "--", "capacitor reaches V_N, fundamental only"),
            ("Q_ind max, L1 I_1 = I_rated [pu]",  -1, "tab:blue", "-",  "L1 reaches its rated current")):
        qv = cap_tab[col].to_numpy(float)
        p  = np.array([p_at(v, q) for v, q in zip(vs, qv)])
        ok = np.isfinite(qv) & np.isfinite(p)
        if ok.any():
            ax.plot(sign * qv[ok], p[ok], color=color, linestyle=style, marker="o", label=label)
    ax.axvline(0.0, color="grey", linewidth=0.8, alpha=0.6)
    ax.set_xlim(-1.05, 1.05)
    ax.set_ylim(0.0, 1.05)
    ax.set_aspect("equal")
    ax.set_xlabel("Q [pu]   (< 0 inductive, > 0 capacitive)")
    ax.set_ylabel("P [pu]")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8, loc="lower center")
    ax.set_title(f"Reactive-power capability of the filter   |   {run_folder}", fontsize=10)
    fig.tight_layout()
    save(fig, run_folder, "capability")
    return fig


# =====================================================================
# 4. Run
# =====================================================================

if __name__ == "__main__":
    frames, cap_tabs = [], []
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

        cap_tab = capability_table(df_run)
        cap_tab.insert(0, "run", folder)
        cap_tabs.append(cap_tab)
        pd.set_option("display.width", 250)
        pd.set_option("display.max_columns", 20)
        print("\n" + "=" * 100)
        print(f"Reactive-power capability per {GROUP_NAME} (going outwards from Q = 0)")
        print("  capacitive: capacitor V_peak reaches V_N (full waveform, and fundamental only)")
        print(f"  inductive:  L1 fundamental exceeds its rated current by more than {il.I_TOL*100:.1f} %")
        print("=" * 100)
        print(cap_tab.drop(columns="run").to_string(index=False, float_format=lambda v: f"{v:.3f}"))
        cap_tab.to_parquet(os.path.join(DATAFRAME_DIR, folder, "q_capability.parquet"), index=False)

    if not frames:
        raise RuntimeError("No run folder could be evaluated.")

    ALL = pd.concat(frames, ignore_index=True)
    out_file = os.path.join(DATAFRAME_DIR, f"life_modelling_PQ_{datetime.now().strftime('%d.%m.%Y_%H.%M.%S')}.parquet")
    #ALL.to_parquet(out_file, index=False)
    print(f"\nCombined table: {len(ALL)} cases, {ALL.shape[1]} columns")
    print(f"Saved to {out_file}")

    for folder, cap_tab in zip(pd.unique(ALL["run"]), cap_tabs):
        df_run = ALL[ALL["run"] == folder]
        for key, title, rows in FIGURES:
            plot_lines(df_run, folder, key, title, rows)
        plot_maps(df_run, folder)
        plot_capability(cap_tab, folder)
    if SAVE_FIGURES:
        print(f"Figures saved to {FIGURE_DIR}")
    if SHOW_FIGURES:
        plt.show()