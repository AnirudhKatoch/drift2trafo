import os
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

FONT_SIZE = 15

plt.rcParams.update({"font.size": FONT_SIZE, "font.family": "sans-serif",
                     "font.sans-serif": ["Calibri", "Carlito", "Arial", "DejaVu Sans"],
                     "mathtext.fontset": "custom", "mathtext.rm": "Calibri",
                     "mathtext.it": "Calibri:italic", "mathtext.bf": "Calibri:bold",
                     "axes.labelsize": FONT_SIZE, "axes.titlesize": FONT_SIZE,
                     "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE,
                     "legend.fontsize": FONT_SIZE})

BAND_NAMES = ("band f_sw", "band 2 f_sw", "band 3 f_sw")


def check_L1_harmonic_bands(run_dir=r"D:\drift2trafo\Dataframes\Q_sweep_controller_28.11.2026_09.01.37",
                            cases=("pf_1", "cap_0", "ind_0"),   # operating points to compare
                            v_signal="VL1a",                     # L1 voltage, phase a (peak per order in the spectra)
                            i_signal="iL1_a",                    # L1 current, phase a
                            L1=43.55e-6, f1=50.0, f_sw=5000.0,
                            h_max=300):
    """Check 1: RMS of the L1 harmonic voltage and current per carrier band (around f_sw, 2 f_sw, 3 f_sw).
    Check 2: L1 harmonic current rebuilt from the voltage spectrum as V_h / (h w L1), against the simulated one."""
    res = pd.read_parquet(os.path.join(run_dir, "results.parquet")).set_index("case")
    name_of = {}
    for case, r in res.iterrows():
        name_of[case] = "pf_1" if r["pf"] == 1.0 else (f"cap_{r['pf']:g}" if r["Q_mode"] > 0 else f"ind_{r['pf']:g}")
    case_of = {v: k for k, v in name_of.items()}

    k_sw = f_sw / f1                                             # switching frequency as harmonic order (100)
    bands = dict(zip(BAND_NAMES, ((0.5 * k_sw, 1.5 * k_sw), (1.5 * k_sw, 2.5 * k_sw), (2.5 * k_sw, h_max + 1))))
    w = 2 * np.pi * f1
    rows = {}
    for name in cases:
        sp = pd.read_parquet(os.path.join(run_dir, f"spectra_{case_of[name]}.parquet"))
        sp = sp[(sp["order"] >= 2) & (sp["order"] <= h_max)]
        h = sp["order"].to_numpy(float)
        v = sp[v_signal].to_numpy(float) / np.sqrt(2)            # peak per order -> RMS per order
        i = sp[i_signal].to_numpy(float) / np.sqrt(2)
        row = {}
        for b, (lo, hi) in bands.items():
            m = (h >= lo) & (h < hi)
            row[f"V {b} [V]"] = np.sqrt(np.sum(v[m] ** 2))
            row[f"I {b} [A]"] = np.sqrt(np.sum(i[m] ** 2))
        row["V harmonics total [V]"] = np.sqrt(np.sum(v ** 2))
        row["I harmonics simulated [A]"] = np.sqrt(np.sum(i ** 2))
        row["I harmonics from V/(h w L1) [A]"] = np.sqrt(np.sum((v / (h * w * L1)) ** 2))
        rows[name] = row
    df = pd.DataFrame(rows)
    df[f"{cases[1]} vs {cases[0]} [%]"] = (df[cases[1]] / df[cases[0]] - 1) * 100
    with pd.option_context("display.width", 200, "display.float_format", "{:.2f}".format):
        print(df)
    return df


def plot_L1_harmonic_bands(df,
                           figure_dir=r"D:\drift2trafo\IEEE\Figures",
                           file_name="11_L1_harmonic_bands",
                           figsize=(6.4, 4.8*0.6),             # (width, height) of the whole figure in inches
                           cases=(("ind_0", "inductive, pf = 0", "blue"),
                                  ("pf_1", "pf = 1", "grey"),
                                  ("cap_0", "capacitive, pf = 0", "red")),
                           band_labels=(r"$f_\mathrm{sw}$", r"$2f_\mathrm{sw}$", r"$3f_\mathrm{sw}$"),
                           total_label="total",
                           bar_width=0.26,
                           show_values=False,                     # value on top of each bar
                           value_fmt="{:.0f}",
                           value_size=11,
                           legend_fontsize=FONT_SIZE,
                           legend_frame=True,
                           legend_y=1.0,                         # bottom edge of the legend above the panels (figure units)
                           outer_pad=0.02,
                           file_format="pdf"):
    """Two panels side by side: harmonic RMS voltage (left) and harmonic RMS current (right) of L1 per carrier
    band and in total, grouped bars for inductive pf = 0, pf = 1 and capacitive pf = 0."""
    x = np.arange(len(BAND_NAMES) + 1)
    fig, axes = plt.subplots(1, 2, figsize=figsize)
    panels = ((axes[0], "V", "V", "I harmonics simulated", "Harmonic RMS voltage of $L_1$ (V)", "V harmonics total [V]"),
              (axes[1], "I", "A", "I harmonics simulated", "Harmonic RMS current of $L_1$ (A)", "I harmonics simulated [A]"))
    for ax, q, unit, _, ylabel, total_col in panels:
        for k, (name, label, color) in enumerate(cases):
            vals = [df.loc[f"{q} {b} [{unit}]", name] for b in BAND_NAMES] + [df.loc[total_col, name]]
            pos = x + (k - (len(cases) - 1) / 2) * bar_width
            bars = ax.bar(pos, vals, width=bar_width, color=color, label=label)
            if show_values:
                for p, val in zip(pos, vals):
                    ax.text(p, val, value_fmt.format(val), ha="center", va="bottom", fontsize=value_size)
        ax.axvline(len(BAND_NAMES) - 0.5, color="green", linestyle="--", linewidth=1.5)
        ax.set_xticks(x)
        ax.set_xticklabels(list(band_labels) + [total_label])
        ax.set_ylabel(ylabel)
        ax.set_ylim(0, ax.get_ylim()[1] * 1.08)
    handles = [Line2D([], [], color=color, linewidth=8, label=label) for _, label, color in cases]
    fig.tight_layout()
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=len(handles),
               fontsize=legend_fontsize, frameon=legend_frame)
    os.makedirs(figure_dir, exist_ok=True)
    path = os.path.join(figure_dir, f"{file_name}.{file_format}")
    fig.savefig(path, bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {path}")


df = check_L1_harmonic_bands()
plot_L1_harmonic_bands(df)