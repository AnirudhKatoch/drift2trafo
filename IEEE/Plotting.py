import os
import pandas as pd
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D


FONT_SIZE = 15
plt.rcParams.update({"font.size": FONT_SIZE, "font.family": "sans-serif",
                     "font.sans-serif": ["Calibri", "Carlito", "Arial", "DejaVu Sans"],
                     "mathtext.fontset": "custom", "mathtext.rm": "Calibri",
                     "mathtext.it": "Calibri:italic", "mathtext.bf": "Calibri:bold",
                     "axes.labelsize": FONT_SIZE, "axes.titlesize": FONT_SIZE,
                     "xtick.labelsize": FONT_SIZE, "ytick.labelsize": FONT_SIZE,
                     "legend.fontsize": FONT_SIZE})


def plot_lv_voltage_current(data_file=r"E:\drift2trafo\IEEE\Dataframes\Simulation_S_rated_pf_1_1_sec\waveforms_S_1p00_pf_1p00.parquet",
                            figure_dir=r"E:\drift2trafo\IEEE\Figures",
                            file_name="Simulation_S_rated_pf_1_LV",
                            figsize=(6.4, 4.8*0.9),
                            t_start=0.0,
                            t_end=0.2,
                            voltage_cols=("vg_LV_a", "vg_LV_b", "vg_LV_c"),
                            current_cols=("ig_LV_a", "ig_LV_b", "ig_LV_c"),
                            phase_labels=("a", "b", "c"),
                            colors=("red", "blue", "green"),
                            line_width=1,
                            voltage_label="Voltage (V)",
                            current_label="Current (A)",
                            time_label="Time (s)",
                            # --- legend ---
                            legend_loc="lower right",      # position inside the current plot
                            legend_ncol=3,                 # number of columns
                            legend_fontsize=FONT_SIZE,          # text size
                            legend_line_width=2.0,         # thickness of the lines in the legend
                            legend_line_length=1.5,        # length of the lines in the legend (font sizes)
                            legend_text_gap=0.5,           # gap between line and its letter (font sizes)
                            legend_col_gap=1.0,            # gap between the columns a, b, c (font sizes)
                            legend_row_gap=0.25,            # gap between rows (font sizes)
                            legend_box_pad=0.25,            # space between the box edge and its content (font sizes)
                            legend_frame=True,             # draw the box
                            file_format="pdf"):
    """LV voltage (top) and LV current (bottom) of all three phases from t_start to t_end."""
    df = pd.read_parquet(data_file)
    df = df[(df["time"] >= t_start) & (df["time"] <= t_end)]

    fig, (ax_v, ax_i) = plt.subplots(2, 1, sharex=True, figsize=figsize)

    for col, label, color in zip(voltage_cols, phase_labels, colors):
        ax_v.plot(df["time"], df[col], color=color, linewidth=line_width, label=label)
    for col, label, color in zip(current_cols, phase_labels, colors):
        ax_i.plot(df["time"], df[col], color=color, linewidth=line_width, label=label)

    ax_v.set_ylabel(voltage_label)
    ax_i.set_ylabel(current_label)
    ax_i.set_xlabel(time_label)
    ax_i.set_xlim(t_start, t_end)
    ax_i.set_ylim(-4600, 3750)

    leg = ax_i.legend(loc=legend_loc, ncol=legend_ncol, fontsize=legend_fontsize,
                      handlelength=legend_line_length, handletextpad=legend_text_gap,
                      columnspacing=legend_col_gap, labelspacing=legend_row_gap,
                      borderpad=legend_box_pad, frameon=legend_frame)
    for line in leg.get_lines():
        line.set_linewidth(legend_line_width)

    fig.align_ylabels((ax_v, ax_i))
    fig.tight_layout()

    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), dpi=600, bbox_inches="tight")


def plot_all_dataframe(data_file=r"E:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                       figure_dir=r"E:\drift2trafo\IEEE\Figures\All_dataframe_plot",
                       figsize=(6.4*2, 4.8*0.75),         # (width, height) of the WHOLE figure (all 3 panels) in inches
                       components=("L1", "C", "L2"),      # one panel each, left to right
                       quantities=(                       # (column prefix in the dataframe, unit, file name)
                           ("V RMS total",      "V",     "V_RMS_total"),
                           ("V RMS fundamental", "V",    "V_RMS_fundamental"),
                           ("V RMS harmonics",  "V",     "V_RMS_harmonics"),
                           ("V peak",           "V",     "V_peak"),
                           ("I RMS total",      "A",     "I_RMS_total"),
                           ("I RMS fundamental", "A",    "I_RMS_fundamental"),
                           ("I RMS harmonics",  "A",     "I_RMS_harmonics"),
                           ("I peak",           "A",     "I_peak"),
                           ("Losses",           "W",     "Losses"),
                           ("Hot spot",         "°C",    "Hot_spot"),
                           ("Life",             "years", "Life"),
                           ("Reliability B10",  "years", "Reliability_B10"),
                       ),
                       # --- graph 13: one quantity normalised to its value at pf = 1 ---
                       normalised=("Reliability B10", "years", "Reliability_B10_normalised"),
                       normalise_to="pf_1",                # operating point that becomes 1
                       normalised_ylabel="Reliability B10 / B10 at pf = 1 (-)",
                       normalised_margin=1.1,              # space above the largest ratio (1.1 = 10 % on the log scale)
                       # --- graph 14: one THD column in a single panel ---
                       thd_col="I THD PCC [%]",            # grid current at the PCC, PLECS THD block
                       thd_ylabel="Grid current THD at the PCC (%)",
                       thd_file="THD",
                       thd_figsize=(6.4, 4.8),
                       thd_limit=None,                     # e.g. 5.0 for the IEEE 1547 limit line; None = no line
                       # --- style ---
                       sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                       line_width=1.5,
                       marker="o",
                       marker_size=3,
                       xlabel="Power factor (-)",
                       xlim=(0.0, 1.0),
                       legend_panel=0,                     # panel with the legend (0 = left); None = no legend
                       legend_loc="best",
                       legend_fontsize=FONT_SIZE,
                       legend_frame=True,
                       outer_pad=0.02,                     # white border around the saved figure (inches)
                       file_format="png"):
    """One figure per quantity, three panels side by side (L1, C, L2) against the power factor,
    inductive and capacitive as two lines that meet at pf = 1. Then one quantity normalised to pf = 1
    (three panels, log scale, 1 in the vertical middle) and one THD column (single panel).
    Files are numbered in plotting order."""
    df = pd.read_parquet(data_file)
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}

    def draw(ax, y):
        """Inductive and capacitive line of one series y (indexed by operating point)."""
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            ax.plot([pf[n] for n in names], y.loc[names], color=color, linewidth=line_width,
                    marker=marker, markersize=marker_size, label=label)
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)

    def three_panels(i, prefix, unit, file_name, ylabel, scale_to=None):
        fig, axes = plt.subplots(1, len(components), sharex=True, figsize=figsize)
        ys = {}
        for comp in components:
            y = df[f"{prefix} {comp} [{unit}]"]
            ys[comp] = y / y.loc[scale_to] if scale_to else y
        if scale_to:                                   # same limits in every panel, 1 in the vertical middle (log scale)
            r = max(max(y.max(), 1.0 / y.min()) for y in ys.values()) * normalised_margin
        for ax, comp in zip(axes, components):
            draw(ax, ys[comp])
            ax.set_title(comp)
            if scale_to:
                ax.set_yscale("log")
                ax.set_ylim(1.0 / r, r)
                ax.axhline(1.0, color="grey", linestyle="--", linewidth=1.0)
        axes[0].set_ylabel(ylabel)
        if legend_panel is not None:
            axes[legend_panel].legend(loc=legend_loc, fontsize=legend_fontsize, frameon=legend_frame)
        fig.tight_layout()
        fig.savefig(os.path.join(figure_dir, f"{i}_{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
        plt.close(fig)

    os.makedirs(figure_dir, exist_ok=True)
    for i, (prefix, unit, file_name) in enumerate(quantities, start=1):
        three_panels(i, prefix, unit, file_name, f"{prefix} ({unit})")
    i = len(quantities)

    # graph 13: normalised to the value at normalise_to
    if normalised:
        i += 1
        prefix, unit, file_name = normalised
        three_panels(i, prefix, unit, file_name, normalised_ylabel, scale_to=normalise_to)

    # graph 14: one THD column, single panel
    if thd_col:
        i += 1
        fig, ax = plt.subplots(figsize=thd_figsize)
        draw(ax, df[thd_col])
        if thd_limit is not None:
            ax.axhline(thd_limit, color="k", linestyle="--", linewidth=1.0, label=f"limit {thd_limit:g} %")
        ax.set_ylabel(thd_ylabel)
        ax.legend(loc=legend_loc, fontsize=legend_fontsize, frameon=legend_frame)
        fig.tight_layout()
        fig.savefig(os.path.join(figure_dir, f"{i}_{thd_file}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
        plt.close(fig)

    print(f"Saved {i} figures to {figure_dir}")


def plot_heatmap_dataframe(data_file=r"E:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                           figure_dir=r"E:\drift2trafo\IEEE\Figures\All_dataframe_plot",
                           file_name="13_Heatmap_normalised",
                           figsize=(6.4*2, 4.8*2),                   # (width, height) in inches: 21 columns x 36 rows
                           cmap="viridis",
                           # --- numbers in the cells ---
                           annotate=True,                      # write the real value into every cell
                           annot_fmt="{:.4g}",
                           annot_size=6,
                           annot_dark="black",                 # text colour on light cells
                           annot_light="white",                # text colour on dark cells
                           annot_threshold=0.5,                # cell brightness above which the dark colour is used
                           # --- axes ---
                           tick_size=9,
                           xlabel="Power factor (-)",
                           side_labels=("inductive", "capacitive"),   # written above the top row
                           side_size=11,
                           group_size=3,                       # rows per quantity (L1, L2, C): line after every group
                           group_line_color="white",
                           group_line_width=1.5,
                           pf1_lines=True,                     # white lines around the pf = 1 column
                           # --- colour bar ---
                           cbar_label="Per row: 0 = minimum, 1 = maximum",
                           cbar_size=11,
                           cbar_tick_size=9,
                           cbar_fraction=0.03,
                           cbar_pad=0.02,
                           # --- saving ---
                           outer_pad=0.02,                     # white border around the saved figure (inches)
                           file_format="pdf"):
    """Heat map of the whole dataframe: x = operating points (ind 0 ... pf 1 ... cap 0), y = every column.
    Each row is coloured from its own minimum (0) to its own maximum (1); the cells show the real values."""
    df = pd.read_parquet(data_file)
    names = list(df.index)                                     # ind_0 ... ind_0.9, pf_1, cap_0.9 ... cap_0
    M = df.T.to_numpy(float)                                   # rows = quantities, columns = operating points
    lo = M.min(axis=1, keepdims=True)
    hi = M.max(axis=1, keepdims=True)
    N = np.where(hi > lo, (M - lo) / np.where(hi > lo, hi - lo, 1.0), 0.5)

    fig, ax = plt.subplots(figsize=figsize)
    im = ax.imshow(N, cmap=cmap, vmin=0.0, vmax=1.0, aspect="auto", interpolation="nearest")

    ax.set_xticks(range(len(names)))
    ax.set_xticklabels(["1" if n == "pf_1" else n.split("_")[1] for n in names], fontsize=tick_size)
    ax.set_yticks(range(M.shape[0]))
    ax.set_yticklabels(df.columns, fontsize=tick_size)
    ax.set_xlabel(xlabel)

    if group_size:
        for k in range(group_size, M.shape[0], group_size):
            ax.axhline(k - 0.5, color=group_line_color, linewidth=group_line_width)
    if pf1_lines and "pf_1" in names:
        j = names.index("pf_1")
        for x in (j - 0.5, j + 0.5):
            ax.axvline(x, color=group_line_color, linewidth=group_line_width)

    if side_labels:
        n_ind = sum(n.startswith("ind") for n in names)
        n_cap = sum(n.startswith("cap") for n in names)
        for xc, text in (((n_ind - 1) / 2, side_labels[0]), (len(names) - 1 - (n_cap - 1) / 2, side_labels[1])):
            ax.text(xc, -0.7, text, ha="center", va="bottom", fontsize=side_size)

    if annotate:
        cm = plt.get_cmap(cmap)
        for i in range(M.shape[0]):
            for j in range(M.shape[1]):
                r, g, b, _ = cm(N[i, j])
                color = annot_dark if (0.299 * r + 0.587 * g + 0.114 * b) > annot_threshold else annot_light
                ax.text(j, i, annot_fmt.format(M[i, j]), ha="center", va="center", fontsize=annot_size, color=color)

    cbar = fig.colorbar(im, ax=ax, fraction=cbar_fraction, pad=cbar_pad)
    cbar.set_label(cbar_label, fontsize=cbar_size)
    cbar.ax.tick_params(labelsize=cbar_tick_size)

    fig.tight_layout()
    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {os.path.join(figure_dir, f'{file_name}.{file_format}')}")

#plot_lv_voltage_current()
#plot_all_dataframe()
#plot_heatmap_dataframe()


def plot_total_and_harmonics(data_file=r"E:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                             figure_dir=r"E:\drift2trafo\IEEE\Figures",
                             file_name="1_V_RMS_total_harmonics",
                             figsize=(6.4*2, 4.8*0.5),            # (width, height) of the WHOLE figure (all 3 panels) in inches
                             components=("L1", "C", "L2"),         # one panel each, left to right
                             total_prefix="V RMS total",           # solid lines
                             harm_prefix="V RMS harmonics",        # dashed lines
                             unit="V",
                             ylabel="Voltage RMS (V)",
                             center_on="pf_1",                     # this point of the total sits in the vertical middle
                             center_margin=1.1,                    # space beyond the farthest point (1.1 = 10 %)
                             sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                             total_style="-",
                             harm_style="--",
                             total_label="total",
                             harm_label="harmonics",
                             line_width=2,
                             marker="o",
                             marker_size=3,
                             xlabel="Power factor (-)",
                             xlim=(0.0, 1.0),
                             legend_fontsize=FONT_SIZE,
                             legend_frame=True,
                             legend_y=0.9,                         # bottom edge of the legend above the panels (figure units)
                             outer_pad=0.02,                       # white border around the saved figure (inches)
                             file_format="pdf"):
    """Total RMS (solid) and harmonic RMS (dashed) of one quantity, three panels side by side (L1, C, L2)
    against the power factor, inductive blue and capacitive red. In every panel the total at center_on
    (pf = 1) sits in the vertical middle. One legend with four entries above the panels."""
    df = pd.read_parquet(data_file)
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}

    fig, axes = plt.subplots(1, len(components), sharex=True, figsize=figsize)
    for ax, comp in zip(axes, components):
        total = df[f"{total_prefix} {comp} [{unit}]"]
        harm  = df[f"{harm_prefix} {comp} [{unit}]"]
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            x = [pf[n] for n in names]
            ax.plot(x, total.loc[names], color=color, linestyle=total_style, linewidth=line_width,
                    marker=marker, markersize=marker_size)
            ax.plot(x, harm.loc[names], color=color, linestyle=harm_style, linewidth=line_width,
                    marker=marker, markersize=marker_size)
        c = total.loc[center_on]                                    # value at pf = 1 in the vertical middle
        d = max((total - c).abs().max(), (harm - c).abs().max()) * center_margin
        ax.set_ylim(c - d, c + d)
        ax.set_title(comp)
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)
    axes[0].set_ylabel(ylabel)

    handles = ([Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
               + [Line2D([], [], color="k", linestyle=total_style, linewidth=line_width, label=total_label),
                  Line2D([], [], color="k", linestyle=harm_style, linewidth=line_width, label=harm_label)])
    fig.tight_layout()
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=len(handles),
               fontsize=legend_fontsize, frameon=legend_frame)

    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {os.path.join(figure_dir, f'{file_name}.{file_format}')}")


#plot_total_and_harmonics()



def plot_total_and_harmonics_new(data_file=r"E:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                                 figure_dir=r"E:\drift2trafo\IEEE\Figures",
                                 file_name="1a_V_RMS_total_harmonics",
                                 figsize=(6.4*2, 4.8*0.5),            # (width, height) of the WHOLE figure (all 3 panels) in inches
                                 components=("L1", "C", "L2"),         # one panel each, left to right
                                 total_prefix="V RMS total",           # solid lines, left axis
                                 harm_prefix="V RMS harmonics",        # dashed lines, right axis if twin_axes
                                 unit="V",
                                 twin_axes=True,                       # True: harmonics on their own right axis; False: one axis
                                 total_ylabel="Total RMS (V)",         # left axis of the first panel
                                 harm_ylabel="Harmonic RMS (V)",       # right axis of the last panel (twin_axes only)
                                 center_on="pf_1",                     # this point sits in the vertical middle of each axis
                                 center_margin=1.1,                    # space beyond the farthest point (1.1 = 10 %)
                                 center_line=True,                     # dotted line through the vertical middle (value at pf = 1)
                                 center_line_color="grey",
                                 center_line_style=":",
                                 center_line_width=2,
                                 sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                                 total_style="-",
                                 harm_style="--",
                                 total_label="total",
                                 harm_label="harmonics",
                                 line_width=2,
                                 marker="o",
                                 marker_size=3,
                                 xlabel="Power factor (-)",
                                 xlim=(0.0, 1.0),
                                 legend_fontsize=FONT_SIZE,
                                 legend_frame=True,
                                 legend_y=0.875,                       # bottom edge of the legend above the panels (figure units)
                                 outer_pad=0.02,                       # white border around the saved figure (inches)
                                 file_format="png",
                                 center_line_label="pf = 1"  # legend text of the dotted line; None = not in the legend
                                 ):
    """Total RMS (solid) and harmonic RMS (dashed) of one quantity, three panels side by side (L1, C, L2)
    against the power factor, inductive blue and capacitive red. With twin_axes the harmonics have their own
    right axis, so both stay visible when they differ by orders of magnitude. On every axis the value at
    center_on (pf = 1) sits in the vertical middle, marked by a dotted grey line. One legend with four
    entries above the panels."""
    df = pd.read_parquet(data_file)
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}

    def centre(ax, series, c):
        """Symmetric limits around c that include every value of the given series."""
        d = max((s - c).abs().max() for s in series) * center_margin
        d = d if d > 0 else abs(c) * 0.05 + 1e-12
        ax.set_ylim(c - d, c + d)

    fig, axes = plt.subplots(1, len(components), sharex=True, figsize=figsize)
    for k, (ax, comp) in enumerate(zip(axes, components)):
        total = df[f"{total_prefix} {comp} [{unit}]"]
        harm  = df[f"{harm_prefix} {comp} [{unit}]"]
        ax_h  = ax.twinx() if twin_axes else ax
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            x = [pf[n] for n in names]
            ax.plot(x, total.loc[names], color=color, linestyle=total_style, linewidth=line_width,
                    marker=marker, markersize=marker_size)
            ax_h.plot(x, harm.loc[names], color=color, linestyle=harm_style, linewidth=line_width,
                      marker=marker, markersize=marker_size)
        if twin_axes:
            centre(ax, [total], total.loc[center_on])
            centre(ax_h, [harm], harm.loc[center_on])
            if k == len(components) - 1:
                ax_h.set_ylabel(harm_ylabel)
        else:
            centre(ax, [total, harm], total.loc[center_on])
        if center_line:
            ax.axhline(total.loc[center_on], color=center_line_color, linestyle=center_line_style,
                       linewidth=center_line_width, zorder=0)
        ax.set_title(comp)
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)
    axes[0].set_ylabel(total_ylabel)

    handles = ([Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in
                sides]
               + [Line2D([], [], color="k", linestyle=total_style, linewidth=line_width, label=total_label),
                  Line2D([], [], color="k", linestyle=harm_style, linewidth=line_width, label=harm_label)])
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))

    fig.tight_layout()
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=len(handles),
               fontsize=legend_fontsize, frameon=legend_frame)

    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {os.path.join(figure_dir, f'{file_name}.{file_format}')}")


plot_total_and_harmonics_new()





def plot_total_and_harmonics_new(data_file=r"E:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                                 figure_dir=r"E:\drift2trafo\IEEE\Figures",
                                 file_name="1b_V_RMS_total_fundamental",
                                 figsize=(6.4*2, 4.8*0.5),            # (width, height) of the WHOLE figure (all 3 panels) in inches
                                 components=("L1", "C", "L2"),         # one panel each, left to right
                                 first_prefix="V RMS total",           # solid lines, left axis
                                 second_prefix="V RMS fundamental",    # dashed lines, right axis if twin_axes
                                 unit="V",
                                 twin_axes=True,                       # True: second quantity on its own right axis; False: one axis
                                 first_ylabel="Total RMS (V)",         # left axis of the first panel
                                 second_ylabel="Fundamental RMS (V)",  # right axis of the last panel (twin_axes only)
                                 first_label="total",                  # legend text of the solid lines
                                 second_label="fundamental",           # legend text of the dashed lines
                                 first_style="-",
                                 second_style="--",
                                 center_on="pf_1",                     # this point sits in the vertical middle of each axis
                                 center_margin=1.1,                    # space beyond the farthest point (1.1 = 10 %)
                                 center_line=True,                     # dotted line through the vertical middle (value at pf = 1)
                                 center_line_color="grey",
                                 center_line_style=":",
                                 center_line_width=2,
                                 center_line_label="pf = 1",           # legend text of the dotted line; None = not in the legend
                                 sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                                 line_width=2,
                                 marker="o",
                                 marker_size=3,
                                 xlabel="Power factor (-)",
                                 xlim=(0.0, 1.0),
                                 legend_fontsize=FONT_SIZE,
                                 legend_frame=True,
                                 legend_y=0.875,                       # bottom edge of the legend above the panels (figure units)
                                 outer_pad=0.02,                       # white border around the saved figure (inches)
                                 file_format="png"):
    """Two quantities of one kind (default: total RMS solid, fundamental RMS dashed), three panels side by side
    (L1, C, L2) against the power factor, inductive blue and capacitive red. With twin_axes the second quantity
    has its own right axis. On every axis the value at center_on (pf = 1) sits in the vertical middle, marked
    by a dotted line. One legend above the panels."""
    df = pd.read_parquet(data_file)
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}

    def centre(ax, series, c):
        """Symmetric limits around c that include every value of the given series."""
        d = max((s - c).abs().max() for s in series) * center_margin
        d = d if d > 0 else abs(c) * 0.05 + 1e-12
        ax.set_ylim(c - d, c + d)

    fig, axes = plt.subplots(1, len(components), sharex=True, figsize=figsize)
    for k, (ax, comp) in enumerate(zip(axes, components)):
        first  = df[f"{first_prefix} {comp} [{unit}]"]
        second = df[f"{second_prefix} {comp} [{unit}]"]
        ax_2   = ax.twinx() if twin_axes else ax
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            x = [pf[n] for n in names]
            ax.plot(x, first.loc[names], color=color, linestyle=first_style, linewidth=line_width,
                    marker=marker, markersize=marker_size)
            ax_2.plot(x, second.loc[names], color=color, linestyle=second_style, linewidth=line_width,
                      marker=marker, markersize=marker_size)
        if twin_axes:
            centre(ax, [first], first.loc[center_on])
            centre(ax_2, [second], second.loc[center_on])
            if k == len(components) - 1:
                ax_2.set_ylabel(second_ylabel)
        else:
            centre(ax, [first, second], first.loc[center_on])
        if center_line:
            ax.axhline(first.loc[center_on], color=center_line_color, linestyle=center_line_style,
                       linewidth=center_line_width, zorder=0)
        ax.set_title(comp)
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)
    axes[0].set_ylabel(first_ylabel)

    handles = ([Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
               + [Line2D([], [], color="k", linestyle=first_style, linewidth=line_width, label=first_label),
                  Line2D([], [], color="k", linestyle=second_style, linewidth=line_width, label=second_label)])
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))

    fig.tight_layout()
    fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=len(handles),
               fontsize=legend_fontsize, frameon=legend_frame)

    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {os.path.join(figure_dir, f'{file_name}.{file_format}')}")


plot_total_and_harmonics_new()


