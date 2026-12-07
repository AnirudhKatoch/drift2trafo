import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.optimize import brentq

# Fonts: Calibri; falls back to similar sans-serif fonts
FONT_SIZE = 15
plt.rcParams.update({"font.size": FONT_SIZE, "font.family": "sans-serif",
                     "font.sans-serif": ["Calibri", "Carlito", "Arial", "DejaVu Sans"],
                     "mathtext.fontset": "custom", "mathtext.rm": "Calibri",
                     "mathtext.it": "Calibri:italic", "mathtext.bf": "Calibri:bold",
                     "axes.labelsize": FONT_SIZE, "axes.titlesize": FONT_SIZE,
                     "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE,
                     "legend.fontsize": FONT_SIZE})

RUN_DIR = r"D:\drift2trafo\Dataframes\Q_sweep_controller_28.11.2026_09.01.37"
FIGURE_DIR = r"D:\drift2trafo\IEEE\Figures"
# units in series, any one failing ends the filter: (name, number, eta column, beta column, file)
GROUPS = (("L1", 3, "L1 MC eta [years]", "L1 MC beta [-]", "inductor_lifetime.parquet"),
          ("L2", 3, "L2 MC eta [years]", "L2 MC beta [-]", "inductor_lifetime.parquet"),
          ("C",  6, "MC eta [years]",    "MC beta [-]",    "capacitor_lifetime.parquet"))
B_PERCENT = 10.0


def unreliability(t, p):
    """F_LCL(t) = 1 - exp(-sum_i n_i (t/eta_i)^beta_i), p = [(n, eta, beta), ...]."""
    return 1.0 - np.exp(-sum(n * (np.asarray(t, float) / eta) ** beta for n, eta, beta in p))


def load_lcl(run_dir=RUN_DIR, groups=GROUPS, b_percent=B_PERCENT):
    """Weibull (eta, beta) of every unit per operating point and the B10 of the LCL filter from R_LCL = 0.9.
    Operating-point names as in Dataframe_builder: ind_0 ... ind_0.9, pf_1, cap_0.9 ... cap_0."""
    res = pd.read_parquet(os.path.join(run_dir, "results.parquet")).set_index("case")
    life = {f: pd.read_parquet(os.path.join(run_dir, f)).set_index("case") for f in {g[4] for g in groups}}

    name, pf, side = {}, {}, {}
    for case, r in res.iterrows():
        if r["pf"] == 1.0:
            name[case], side[case] = "pf_1", "both"
        elif r["Q_mode"] > 0:
            name[case], side[case] = f"cap_{r['pf']:g}", "cap"
        else:
            name[case], side[case] = f"ind_{r['pf']:g}", "ind"
        pf[case] = float(r["pf"])
    case_of = {v: k for k, v in name.items()}

    params = {case: [(n, life[f].loc[case, ce], life[f].loc[case, cb]) for _, n, ce, cb, f in groups]
              for case in res.index}

    target = b_percent / 100.0
    b10 = {}
    for case, p in params.items():
        upper = min(eta * n ** (-1.0 / beta) * (-np.log(1.0 - target)) ** (1.0 / beta) for n, eta, beta in p)
        b10[case] = brentq(lambda t: unreliability(t, p) - target, 0.0, upper * (1.0 + 1e-9))

    # share of each group in the failure probability at the filter B10
    shares = {}
    for case, p in params.items():
        h = [n * (b10[case] / eta) ** beta for n, eta, beta in p]
        shares[case] = [100.0 * x / sum(h) for x in h]
    return name, pf, side, case_of, params, b10, shares


def plot_lcl_b10(run_dir=RUN_DIR,
                 figure_dir=FIGURE_DIR,
                 file_name="8_Reliability_B10_LCL",
                 groups=GROUPS,
                 b_percent=B_PERCENT,
                 figsize=(6.4, 4.8*0.66),
                 sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                 line_width=1.5,
                 marker="o",
                 marker_size=3,
                 center_line_color="grey",
                 center_line_style=":",
                 center_line_width=2,
                 center_label="pf = 1",
                 xlabel="Power factor (-)",
                 ylabel="B10 of the LCL filter (years)",
                 legend_y=1.0,
                 legend_line_width=2.0,
                 legend_line_length=1.5,
                 legend_text_gap=0.5,
                 legend_col_gap=1.0,
                 file_format="pdf"):
    """B10 of the LCL filter (3 L1 + 3 L2 + 6 capacitor cans in series) over the power factor,
    with the printout of the B10 and the share of each group in the failures."""
    name, pf, side, case_of, params, b10, shares = load_lcl(run_dir, groups, b_percent)

    print(f"{'point':>8} {'B10 LCL [y]':>12} " + " ".join(f"{g[0] + ' share':>9}" for g in groups))
    for case in sorted(b10, key=lambda c: ({"ind": 0, "both": 1, "cap": 2}[side[c]],
                                           pf[c] if side[c] == "ind" else -pf[c])):
        print(f"{name[case]:>8} {b10[case]:12.3f} " + " ".join(f"{s:8.1f}%" for s in shares[case]))

    fig, ax = plt.subplots(figsize=figsize)
    for key, label, color in sides:
        cases = sorted([c for c in b10 if side[c] in (key, "both")], key=lambda c: pf[c])
        ax.plot([pf[c] for c in cases], [b10[c] for c in cases], color=color, linewidth=line_width,
                marker=marker, markersize=marker_size, label=label)
    ax.axhline(b10[case_of["pf_1"]], color=center_line_color, linestyle=center_line_style,
               linewidth=center_line_width, label=center_label, zorder=0)
    ax.set_xlim(0.0, 1.0)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)

    leg = ax.legend(loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=3,
                    handlelength=legend_line_length, handletextpad=legend_text_gap, columnspacing=legend_col_gap)
    for line in leg.get_lines():
        line.set_linewidth(legend_line_width)

    fig.tight_layout()
    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight")
    plt.close(fig)
    print(f"\nSaved {file_name}.{file_format} to {figure_dir}")


def plot_lcl_unreliability(run_dir=RUN_DIR,
                           figure_dir=FIGURE_DIR,
                           file_name="9_Unreliability_LCL",
                           groups=GROUPS,
                           b_percent=B_PERCENT,
                           figsize=(6.4, 4.8*0.66),
                           curve_points=(("ind_0", "pf = 0 inductive", "blue"),
                                         ("pf_1",  "pf = 1",           "green"),
                                         ("cap_0", "pf = 0 capacitive", "red")),
                           t_max=None,                 # None = until the longest-lived point reaches the top of ylim
                           xlim_factor=1.1,            # x-axis = xlim_factor * t_max
                           ylim=(0.0, 0.12),           # zoom on B10
                           n_t=2000,
                           line_width=1.5,
                           marker_size=6,
                           show_share=True,            # label "L1 (88 %)" instead of "L1"
                           label_sides=("left", "right", "left"),    # side of the dashed line per curve point
                           label_y=0.005,              # height of the label (y-axis units)
                           label_dx=3,                 # gap between dashed line and label (points)
                           label_fontsize=FONT_SIZE - 2,
                           xlabel="Lifetime (years)",
                           ylabel="Unreliability of the LCL filter (-)",
                           grid=False,
                           legend_y=1.0,
                           legend_line_width=2.0,
                           legend_line_length=1.5,
                           legend_text_gap=0.5,
                           legend_col_gap=1.0,
                           file_format="pdf"):
    """Unreliability F(t) = 1 - R_LCL(t) of the LCL filter at pf = 0 inductive, pf = 1 and pf = 0 capacitive,
    with the B10 marked and labelled next to its dashed line with the component that causes most of the
    failures at that time."""
    name, pf, side, case_of, params, b10, shares = load_lcl(run_dir, groups, b_percent)
    target = b_percent / 100.0

    if t_max is None:
        t_max = max(brentq(lambda t: unreliability(t, params[case_of[k]]) - ylim[1], 0.0,
                           1e3 * max(e for _, e, _ in params[case_of[k]])) for k, _, _ in curve_points)
    t = np.linspace(0.0, xlim_factor * t_max, n_t)

    fig, ax = plt.subplots(figsize=figsize)
    for (key, label, color), lside in zip(curve_points, label_sides):
        case = case_of[key]
        ax.plot(t, unreliability(t, params[case]), color=color, linewidth=line_width, label=label)
        ax.plot([b10[case]] * 2, [0.0, target], color=color, linestyle="--", linewidth=line_width)
        ax.plot(b10[case], target, "o", color=color, markersize=marker_size)

        k = int(np.argmax(shares[case]))
        text = f"{groups[k][0]} ({shares[case][k]:.0f} %)" if show_share else groups[k][0]
        ax.annotate(text, (b10[case], label_y),
                    xytext=(-label_dx if lside == "left" else label_dx, 0), textcoords="offset points",
                    ha="right" if lside == "left" else "left", va="bottom", color=color, fontsize=label_fontsize)

    ax.axhline(target, color="black", linestyle="--", linewidth=1.0, zorder=0)
    ax.set_xlim(0.0, xlim_factor * t_max)
    ax.set_ylim(*ylim)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    if grid:
        ax.grid(True, alpha=0.4)

    leg = ax.legend(loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=len(curve_points),
                    handlelength=legend_line_length, handletextpad=legend_text_gap, columnspacing=legend_col_gap)
    for line in leg.get_lines():
        line.set_linewidth(legend_line_width)

    fig.tight_layout()
    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight")
    plt.close(fig)
    print(f"Saved {file_name}.{file_format} to {figure_dir}")


plot_lcl_b10()
plot_lcl_unreliability()