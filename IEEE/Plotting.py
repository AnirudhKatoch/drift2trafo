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

def plot_lv_voltage_current(data_file=r"D:\drift2trafo\IEEE\Dataframes\Simulation_S_rated_pf_1_1_sec\waveforms_S_1p00_pf_1p00.parquet",
                            figure_dir=r"D:\drift2trafo\IEEE\Figures",
                            file_name="0_Simulation_S_rated_pf_1_LV",
                            figsize=(6.4, 4.8*0.75),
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
                            # --- legend (above the top plot, outside) ---
                            legend_y=1.0,                  # bottom edge of the legend (1.0 = top edge of the voltage plot)
                            legend_ncol=3,                 # number of columns
                            legend_fontsize=FONT_SIZE,     # text size
                            legend_line_width=2.0,         # thickness of the lines in the legend
                            legend_line_length=1.5,        # length of the lines in the legend (font sizes)
                            legend_text_gap=0.5,           # gap between line and its letter (font sizes)
                            legend_col_gap=1.0,            # gap between the columns a, b, c (font sizes)
                            legend_box_pad=0.25,           # space between the box edge and its content (font sizes)
                            legend_frame=True,             # draw the box
                            # --- spacing ---
                            layout_pad=0.2,                # padding of the layout (font sizes)
                            plot_gap=0.3,                  # vertical gap between voltage and current plot (font sizes)
                            axes_right=0.825,               # right edge of the plots as fraction of figure width (1.0 = full width)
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

    leg = ax_v.legend(loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=legend_ncol,
                      fontsize=legend_fontsize, handlelength=legend_line_length, handletextpad=legend_text_gap,
                      columnspacing=legend_col_gap, borderpad=legend_box_pad, frameon=legend_frame)
    for line in leg.get_lines():
        line.set_linewidth(legend_line_width)

    fig.align_ylabels((ax_v, ax_i))
    fig.tight_layout(pad=layout_pad, h_pad=plot_gap)
    fig.subplots_adjust(right=axes_right)          # only the right edge moves, the left stays

    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), dpi=600)   # no tight bbox, so figsize is kept

#plot_lv_voltage_current()

def plot_all_dataframe(data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                       figure_dir=r"D:\drift2trafo\IEEE\Figures\All_dataframe_plot",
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
                       file_format="pdf"):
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


def plot_heatmap_dataframe(data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                           figure_dir=r"D:\drift2trafo\IEEE\Figures\All_dataframe_plot",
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

#plot_all_dataframe()
#plot_heatmap_dataframe()


def plot_thd(data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
             figure_dir=r"D:\drift2trafo\IEEE\Figures",
             column="I THD PCC [%]",                  # grid current at the PCC (PLECS THD block); any THD column works
             ylabel="Grid current THD (%)",
             file_name="7_THD",
             figsize=(6.4, 4.8*0.66),                  # (width, height) of the figure in inches
             limit=None,                              # e.g. 5.0 for the IEEE 1547 limit line; None = no line
             limit_label="IEEE 1547 limit",
             line_style="-",
             center_on="pf_1",                        # this point sits in the vertical middle
             center_margin=1.1,                       # space beyond the farthest point (1.1 = 10 %)
             center_line=True,                        # dotted line through the vertical middle (value at pf = 1)
             center_line_color="grey",
             center_line_style=":",
             center_line_width=2,
             center_line_label="pf = 1",              # legend text of the dotted line; None = not in the legend
             sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
             line_width=2,
             marker="o",
             marker_size=3,
             xlabel="Power factor (-)",
             xlim=(0.0, 1.0),
             legend_fontsize=FONT_SIZE,
             legend_frame=True,
             legend_ncol=3,                           # entries per row of the legend
             legend_y=1.0,                            # bottom edge of the legend above the panel (axes units)
             outer_pad=0.02,                          # white border around the saved figure (inches)
             file_format="pdf"):
    """THD of the grid current at the PCC against the power factor, inductive blue and capacitive red, one panel.
    The value at center_on (pf = 1) sits in the vertical middle, marked by a dotted line. Legend above the panel."""
    df = pd.read_parquet(data_file)
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}
    y    = df[column]

    fig, ax = plt.subplots(figsize=figsize)
    for key, label, color in sides:
        names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
        ax.plot([pf[n] for n in names], y.loc[names], color=color, linestyle=line_style,
                linewidth=line_width, marker=marker, markersize=marker_size)

    c = y.loc[center_on]                                          # value at pf = 1 in the vertical middle
    d = (y - c).abs().max() * center_margin
    d = d if d > 0 else abs(c) * 0.05 + 1e-12
    ax.set_ylim(c - d, c + d)
    if center_line:
        ax.axhline(c, color=center_line_color, linestyle=center_line_style, linewidth=center_line_width, zorder=0)
    if limit is not None:
        ax.axhline(limit, color="k", linestyle="--", linewidth=1.0)
        ax.set_ylim(min(c - d, 0.0), max(c + d, limit * 1.05))   # make room for the limit line
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)
    ax.set_xlim(*xlim)

    handles = [Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))
    if limit is not None:
        handles.append(Line2D([], [], color="k", linestyle="--", linewidth=1.0, label=limit_label))
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=legend_ncol,
              fontsize=legend_fontsize, frameon=legend_frame)

    fig.tight_layout()
    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"), bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {os.path.join(figure_dir, f'{file_name}.{file_format}')}")


#plot_thd()




###########################################################################################################################


# FONT_SIZE and the plt.rcParams settings are defined at the top of Plotting.py


###########################################################################################################################
# Fixed panel layout, identical in every figure (inches). The panels are placed at the same absolute positions in
# every figure and the figures are saved without cropping, so they align exactly when stacked in the paper.
# Tune these once; all figures change together and stay aligned.
###########################################################################################################################


FIG_WIDTH    = 6.4 * 2   # width of every figure
PANEL_LEFT   = 0.8      # left y label and ticks of the first panel
PANEL_RIGHT  = 0.675      # right y label and ticks of a twin axis (kept in every figure, also without twin axis)
PANEL_GAP    = 1.0      # between panels: right ticks of one panel and left ticks of the next
PANEL_BOTTOM = 0.6      # x label and ticks
PANEL_HEIGHT = 1.1      # height of the plotting area of every panel
PANEL_TITLE  = 0.175      # panel titles above the panels
PANEL_LEGEND = 0.5      # legend above the titles

def make_panels(n=3):
    """Figure with n panels at fixed absolute positions. Height = bottom + panel + title + legend."""
    W = FIG_WIDTH
    H = PANEL_BOTTOM + PANEL_HEIGHT + PANEL_TITLE + PANEL_LEGEND
    fig = plt.figure(figsize=(W, H))
    w = (W - PANEL_LEFT - PANEL_RIGHT - (n - 1) * PANEL_GAP) / n
    axes = [fig.add_axes([(PANEL_LEFT + k * (w + PANEL_GAP)) / W, PANEL_BOTTOM / H, w / W, PANEL_HEIGHT / H])
            for k in range(n)]
    return fig, axes


def add_legend(fig, handles, fontsize, frame):
    """One legend centred above the panel titles."""
    H = fig.get_size_inches()[1]
    fig.legend(handles=handles, loc="lower center",
               bbox_to_anchor=(0.5, (PANEL_BOTTOM + PANEL_HEIGHT + PANEL_TITLE) / H),
               ncol=len(handles), fontsize=fontsize, frameon=frame)


def save_figure(fig, figure_dir, file_name, file_format):
    """Save the whole canvas (no cropping), so every figure has the same size and panel positions."""
    os.makedirs(figure_dir, exist_ok=True)
    fig.savefig(os.path.join(figure_dir, f"{file_name}.{file_format}"))
    plt.close(fig)


def centre_limits(ax, series, c, margin):
    """Symmetric y limits around c that include every value of the given series."""
    d = max((s - c).abs().max() for s in series) * margin
    d = d if d > 0 else abs(c) * 0.05 + 1e-12
    ax.set_ylim(c - d, c + d)


def split_index(df):
    """Side (ind, cap or both) and power factor of every operating point name (ind_0.3, pf_1, cap_0)."""
    side = {n: ("both" if n == "pf_1" else n.split("_")[0]) for n in df.index}
    pf   = {n: (1.0 if n == "pf_1" else float(n.split("_")[1])) for n in df.index}
    return side, pf


###########################################################################################################################
# Figures 1 and 2: RMS voltage and current, fundamental (solid) and harmonics (dashed)
###########################################################################################################################
def plot_total_and_harmonics(data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                             figure_dir=r"D:\drift2trafo\IEEE\Figures",
                             symbol="V",                           # "V" = voltage, "I" = current
                             first="fundamental",                  # solid lines: "total" or "fundamental"
                             second="harmonics",                   # dashed lines: "fundamental" or "harmonics"
                             file_name=None,                       # None = "1_V_RMS" (voltage) or "2_I_RMS" (current)
                             components=("L1", "C", "L2"),         # one panel each, left to right
                             current_titles={"C": "C (per capacitor)"},  # panel titles used only for the current figure
                             twin_axes=True,                       # True: second quantity on its own right axis
                             first_style="-",
                             second_style="--",
                             first_line_widths={"L1": 2},          # width of the solid line per panel, others use line_width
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
                             file_format="pdf"):
    """Solid and dashed RMS quantity of the voltage or current, three panels (L1, C, L2) against the power factor,
    inductive blue and capacitive red. With twin_axes the dashed quantity has its own right axis. On every axis the
    value at center_on (pf = 1) sits in the vertical middle, marked by a dotted line. One legend above the panels."""


    if first not in ("total", "fundamental") or second not in ("fundamental", "harmonics") or first == second:
        raise ValueError(
            'first must be "total" or "fundamental", second "fundamental" or "harmonics", and they must differ')
    if symbol not in ("V", "I"):
        raise ValueError('symbol must be "V" or "I"')
    word, unit = ("voltage", "V") if symbol == "V" else ("current", "A")
    name = {"total": "Total", "fundamental": "Fund.", "harmonics": "Harm."}
    first_prefix = f"{symbol} RMS {first}"
    second_prefix = f"{symbol} RMS {second}"
    first_ylabel = f"{name[first]} RMS {word} ({unit})"  # Fund. RMS voltage (V) / Fund. RMS current (A)
    second_ylabel = f"{name[second]} RMS {word} ({unit})"  # Harm. RMS voltage (V) / Harm. RMS current (A)
    file_name = file_name or f"{'1' if symbol == 'V' else '2'}_{symbol}_RMS"

    df = pd.read_parquet(data_file)
    side, pf = split_index(df)

    fig, axes = make_panels(len(components))
    for k, (ax, comp) in enumerate(zip(axes, components)):
        sol  = df[f"{first_prefix} {comp} [{unit}]"]
        dash = df[f"{second_prefix} {comp} [{unit}]"]
        ax_2 = ax.twinx() if twin_axes else ax                     # twin axis takes the position of its panel
        w1   = first_line_widths.get(comp, line_width)
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            x = [pf[n] for n in names]
            ax.plot(x, sol.loc[names], color=color, linestyle=first_style, linewidth=w1,
                    marker=marker, markersize=marker_size, zorder=2)
            ax_2.plot(x, dash.loc[names], color=color, linestyle=second_style, linewidth=line_width,
                      marker=marker, markersize=marker_size, zorder=3)
        if twin_axes:
            centre_limits(ax, [sol], sol.loc[center_on], center_margin)
            centre_limits(ax_2, [dash], dash.loc[center_on], center_margin)
            if k == len(components) - 1:
                ax_2.set_ylabel(second_ylabel)
        else:
            centre_limits(ax, [sol, dash], sol.loc[center_on], center_margin)
        if center_line:
            ax.axhline(sol.loc[center_on], color=center_line_color, linestyle=center_line_style,
                       linewidth=center_line_width, zorder=0)
        ax.set_title(current_titles.get(comp, comp) if symbol == "I" else comp)
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)
    axes[0].set_ylabel(first_ylabel)

    handles = ([Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
               + [Line2D([], [], color="k", linestyle=first_style, linewidth=line_width, label=first),
                  Line2D([], [], color="k", linestyle=second_style, linewidth=line_width, label=second)])
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))

    add_legend(fig, handles, legend_fontsize, legend_frame)
    save_figure(fig, figure_dir, file_name, file_format)


###########################################################################################################################
# Figures 3, 4 and 6: one quantity per component (losses, hot spot, B10)
###########################################################################################################################


def plot_single_quantity(data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                         figure_dir=r"D:\drift2trafo\IEEE\Figures",
                         prefix="Losses",                      # column prefix in the dataframe, e.g. "Losses", "Hot spot", "Life"
                         unit="W",                             # unit in the column name
                         ylabel="Losses (W)",                  # left axis of the first panel
                         file_name="3_Losses",
                         components=("L1", "C", "L2"),         # one panel each, left to right
                         titles={"C": "C (per capacitor)"},    # panel titles that differ from the component name
                         line_style="-",
                         center_on="pf_1",                     # this point sits in the vertical middle of each panel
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
                         file_format="pdf"):
    """One quantity of L1, C and L2, three panels against the power factor, inductive blue and capacitive red.
    In every panel the value at center_on (pf = 1) sits in the vertical middle, marked by a dotted line."""
    df = pd.read_parquet(data_file)
    side, pf = split_index(df)

    fig, axes = make_panels(len(components))
    for ax, comp in zip(axes, components):
        y = df[f"{prefix} {comp} [{unit}]"]
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            ax.plot([pf[n] for n in names], y.loc[names], color=color, linestyle=line_style,
                    linewidth=line_width, marker=marker, markersize=marker_size)
        centre_limits(ax, [y], y.loc[center_on], center_margin)
        if center_line:
            ax.axhline(y.loc[center_on], color=center_line_color, linestyle=center_line_style,
                       linewidth=center_line_width, zorder=0)
        ax.set_title(titles.get(comp, comp))
        ax.set_xlabel(xlabel)
        ax.set_xlim(*xlim)
    axes[0].set_ylabel(ylabel)

    handles = [Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))

    add_legend(fig, handles, legend_fontsize, legend_frame)
    save_figure(fig, figure_dir, file_name, file_format)


###########################################################################################################################
# Figure 12: B10 of the filter, unreliability curves, THD of the grid current
###########################################################################################################################



def plot_filter_reliability_thd(run_dir=r"D:\drift2trafo\Dataframes\Q_sweep_controller_28.11.2026_09.01.37",
                                data_file=r"D:\drift2trafo\IEEE\Dataframes\Q_sweep_component_stresses.parquet",
                                figure_dir=r"D:\drift2trafo\IEEE\Figures",
                                file_name="12_Filter_reliability_THD",
                                # --- groups of the filter: (name, eta column, beta column, units in series, file in run_dir) ---
                                groups=(("L1", "L1 MC eta [years]", "L1 MC beta [-]", 3, "inductor_lifetime.parquet"),
                                        ("C",  "MC eta [years]",    "MC beta [-]",    6, "capacitor_lifetime.parquet"),
                                        ("L2", "L2 MC eta [years]", "L2 MC beta [-]", 3, "inductor_lifetime.parquet")),
                                x_percent=10.0,                       # B_x of the filter (10 = B10)
                                m_col="m_a fundamental [-]",          # modulation index (middle panel)
                                thd_col="I THD PCC [%]",              # grid current THD at the PCC (right panel)
                                n_share=4001,                         # points of the share integral up to B_x (printout)
                                # --- panels ---
                                titles=("(a)", "(b)", "(c)"),         # None = no titles
                                ylabels=("B10 (years)", "Mod. index (-)", "THD (%)"),
                                xlabel="Power factor (-)",
                                center_on="pf_1",                     # every panel: this point in the vertical middle
                                center_margin=1.1,
                                center_line=True,
                                center_line_color="grey",
                                center_line_style=":",
                                center_line_width=2,
                                center_line_label="pf = 1",
                                sides=(("ind", "inductive", "blue"), ("cap", "capacitive", "red")),
                                line_width=2,
                                marker="o",
                                marker_size=3,
                                xlim=(0.0, 1.0),
                                legend_fontsize=FONT_SIZE,
                                legend_frame=True,
                                print_table=False,                    # True: print B_x and the failure shares per point
                                file_format="pdf"):
    """(a) B_x of the whole LCL filter, (b) modulation index, (c) grid current THD, all over the power factor.
    The filter is a series system of all groups: H(t) = sum k_i (t / eta_i)^beta_i, F(t) = 1 - exp(-H(t)), with eta
    and beta of one unit from the Monte Carlo Weibull fit of the life models. Share of group i up to B_x (printout
    only): int h_i S dt / F(B_x)."""

    # --- Weibull parameters per operating point, names as in the dataframe (ind_0.3, pf_1, cap_0) ---
    def to_name(case):
        parts = case.split("_")                                   # pf_0p30_ind, pf_1p00
        p = float(parts[1].replace("p", "."))
        return "pf_1" if p == 1.0 else f"{parts[2]}_{p:g}"

    files = {}
    for _, _, _, _, f in groups:
        if f not in files:
            files[f] = pd.read_parquet(os.path.join(run_dir, f)).set_index("case")
    weib = {to_name(case): [(g, files[f].loc[case, ce], files[f].loc[case, cb], k)
                            for g, ce, cb, k, f in groups]
            for case in files[groups[0][4]].index}

    H_x = -np.log(1.0 - x_percent / 100.0)

    def hazards(t, w):
        """Cumulative hazard of every group at the times t, shape (groups, len(t))."""
        t = np.atleast_1d(np.asarray(t, float))
        return np.array([k * (t / eta) ** beta for _, eta, beta, k in w])

    def b_x(w):
        """Time at which the filter unreliability reaches x_percent (bisection on a log scale)."""
        lo, hi = 1e-6, 1e6
        for _ in range(200):
            mid = np.sqrt(lo * hi)
            if hazards(mid, w).sum() < H_x:
                lo = mid
            else:
                hi = mid
        return np.sqrt(lo * hi)

    def shares(w, tb):
        """Share of the filter failures up to tb caused by each group: int h_i S dt, normalised."""
        u = np.linspace(0.0, tb, n_share)
        Hs = hazards(u, w)
        S = np.exp(-Hs.sum(axis=0))
        P = (np.diff(Hs, axis=1) * 0.5 * (S[1:] + S[:-1])).sum(axis=1)
        return P / P.sum()

    df = pd.read_parquet(data_file)
    side, pf = split_index(df)
    bx = pd.Series({n: b_x(weib[n]) for n in df.index})

    # --- printout with the exact numbers ---
    if print_table:
        tab = pd.DataFrame({f"B{x_percent:g} filter [years]": bx,
                            "change vs pf = 1 [%]": 100.0 * (bx / bx.loc[center_on] - 1.0)})
        for n in df.index:
            for (g, _, _, _), s in zip(weib[n], shares(weib[n], bx.loc[n])):
                tab.loc[n, f"share {g} [%]"] = 100.0 * s
        print(tab.T.apply(lambda col: col.map(lambda v: f"{v:.4g}")).to_string())

    fig, axes = make_panels(3)

    # --- all three panels over the power factor, centred on pf = 1 ---
    for ax, y in zip(axes, (bx, df[m_col], df[thd_col])):         # (a) filter B10, (b) modulation index, (c) THD
        for key, label, color in sides:
            names = sorted([n for n in df.index if side[n] in (key, "both")], key=lambda n: pf[n])
            ax.plot([pf[n] for n in names], y.loc[names], color=color, linewidth=line_width,
                    marker=marker, markersize=marker_size)
        centre_limits(ax, [y], y.loc[center_on], center_margin)
        if center_line:
            ax.axhline(y.loc[center_on], color=center_line_color, linestyle=center_line_style,
                       linewidth=center_line_width, zorder=0)
        ax.set_xlim(*xlim)

    for k, ax in enumerate(axes):
        ax.set_xlabel(xlabel)
        ax.set_ylabel(ylabels[k])
        if titles:
            ax.set_title(titles[k])

    handles = [Line2D([], [], color=color, linestyle="-", linewidth=line_width, label=label) for _, label, color in sides]
    if center_line and center_line_label:
        handles.append(Line2D([], [], color=center_line_color, linestyle=center_line_style,
                              linewidth=center_line_width, label=center_line_label))

    add_legend(fig, handles, legend_fontsize, legend_frame)
    save_figure(fig, figure_dir, file_name, file_format)


###########################################################################################################################
# Run
###########################################################################################################################

#plot_total_and_harmonics(symbol="V", first="fundamental", second="harmonics", first_line_widths={"L1": 2})
#plot_total_and_harmonics(symbol="I", first="fundamental", second="harmonics", first_line_widths={"L1": 5})
#plot_single_quantity()                                                                          # -> 3_Losses
#plot_single_quantity(prefix="Hot spot", unit="°C", ylabel="Hot-spot temperature (°C)", file_name="4_Hot_spot",
#                     titles={"C": "C (per capacitor)"})
#plot_single_quantity(prefix="Reliability B10", unit="years", ylabel="B10 of the group (years)",
#                     file_name="6_Reliability_B10",
#                     titles={"L1": "L1 (3 in series)", "C": "C (6 in series)", "L2": "L2 (3 in series)"})
#plot_filter_reliability_thd()


def plot_filter_unreliability(run_dir=r"D:\drift2trafo\Dataframes\Q_sweep_controller_28.11.2026_09.01.37",
                              figure_dir=r"D:\drift2trafo\IEEE\Figures",
                              file_name="13_Filter_unreliability",
                              figsize=(6.4, 4.8 * 0.6),
                              # --- groups of the filter: (name, eta column, beta column, units in series, file in run_dir) ---
                              groups=(("L1", "L1 MC eta [years]", "L1 MC beta [-]", 3, "inductor_lifetime.parquet"),
                                      ("C",  "MC eta [years]",    "MC beta [-]",    6, "capacitor_lifetime.parquet"),
                                      ("L2", "L2 MC eta [years]", "L2 MC beta [-]", 3, "inductor_lifetime.parquet")),
                              x_percent=10.0,                       # B_x of the filter (10 = B10)
                              # --- curves: (operating point, legend text, colour, line style) ---
                              curve_cases=(("ind_0", "inductive, pf = 0",  "blue", "-"),
                                           ("pf_1",  "pf = 1",             "grey", ":"),
                                           ("cap_0", "capacitive, pf = 0", "red",  "-")),
                              # share text per curve: side of its dashed line, x gap (years), y of text bottom, rotation
                              annotate={"ind_0": {"side": "left",  "dx": 0.1, "y": 0.104, "rotation": 0},
                                        "pf_1":  {"side": "right", "dx": 0.1, "y": 0.002, "rotation": 90},
                                        "cap_0": {"side": "left",  "dx": 0.1, "y": 0.002, "rotation": 90}},
                              tie_label="L1 = L2",                  # text when the two largest shares are equal (pf = 1)
                              tie_tol=0.02,                         # shares within this fraction count as equal
                              annotate_fontsize=FONT_SIZE * 0.9,
                              t_max_factor=1.15,                    # x-axis end = largest B_x of the curves x this factor
                              n_t=400,                              # points of each unreliability curve
                              n_share=4001,                         # points of the share integral up to B_x
                              line_width=2,
                              marker_size=6,
                              xlabel="Time (years)",
                              ylabel="Unreliability (-)",
                              legend_fontsize=FONT_SIZE,
                              legend_frame=True,
                              legend_ncol=3,
                              legend_y=1.0,                         # bottom edge of the legend above the panel (axes units)
                              outer_pad=0.02,
                              file_format="pdf"):
    """Unreliability of the whole LCL filter over time at the operating points of curve_cases, with B_x marked by a
    dashed line and the group that causes most filter failures up to B_x with its share. The filter is a series system
    of all groups: H(t) = sum k_i (t / eta_i)^beta_i, F(t) = 1 - exp(-H(t)). Share of group i: int h_i S dt / F(B_x)."""

    def to_name(case):
        parts = case.split("_")                                   # pf_0p30_ind, pf_1p00
        p = float(parts[1].replace("p", "."))
        return "pf_1" if p == 1.0 else f"{parts[2]}_{p:g}"

    files = {}
    for _, _, _, _, f in groups:
        if f not in files:
            files[f] = pd.read_parquet(os.path.join(run_dir, f)).set_index("case")
    weib = {to_name(case): [(g, files[f].loc[case, ce], files[f].loc[case, cb], k)
                            for g, ce, cb, k, f in groups]
            for case in files[groups[0][4]].index}

    H_x = -np.log(1.0 - x_percent / 100.0)

    def hazards(t, w):
        """Cumulative hazard of every group at the times t, shape (groups, len(t))."""
        t = np.atleast_1d(np.asarray(t, float))
        return np.array([k * (t / eta) ** beta for _, eta, beta, k in w])

    def b_x(w):
        """Time at which the filter unreliability reaches x_percent (bisection on a log scale)."""
        lo, hi = 1e-6, 1e6
        for _ in range(200):
            mid = np.sqrt(lo * hi)
            if hazards(mid, w).sum() < H_x:
                lo = mid
            else:
                hi = mid
        return np.sqrt(lo * hi)

    def shares(w, tb):
        """Share of the filter failures up to tb caused by each group: int h_i S dt, normalised."""
        u = np.linspace(0.0, tb, n_share)
        Hs = hazards(u, w)
        S = np.exp(-Hs.sum(axis=0))
        P = (np.diff(Hs, axis=1) * 0.5 * (S[1:] + S[:-1])).sum(axis=1)
        return P / P.sum()

    x_frac = x_percent / 100.0
    bx = {n: b_x(weib[n]) for n, _, _, _ in curve_cases}
    t_end = max(bx.values()) * t_max_factor
    t = np.linspace(0.0, t_end, n_t)

    fig, ax = plt.subplots(figsize=figsize)
    handles = []
    for n, label, color, style in curve_cases:
        w = weib[n]
        ax.plot(t, 1.0 - np.exp(-hazards(t, w).sum(axis=0)), color=color, linestyle=style, linewidth=line_width)
        handles.append(Line2D([], [], color=color, linestyle=style, linewidth=line_width, label=label))

        tb = bx[n]
        ax.plot([tb, tb], [0.0, x_frac], color=color, linestyle="--", linewidth=line_width * 0.75)
        ax.plot(tb, x_frac, marker="o", color=color, markersize=marker_size)

        if n in annotate:                                         # share label of the group causing most failures
            s = shares(w, tb)
            order = np.argsort(s)[::-1]
            name = tie_label if s[order[0]] - s[order[1]] < tie_tol else w[order[0]][0]
            text = f"{name} ({100.0 * s[order[0]]:.0f} %)"
            a = annotate[n]
            right = a["side"] == "right"
            ax.text(tb + a["dx"] if right else tb - a["dx"], a["y"], text, rotation=a.get("rotation", 90),
                    ha="left" if right else "right", va="bottom", color=color, fontsize=annotate_fontsize)

    ax.axhline(x_frac, color="k", linestyle="--", linewidth=1.0, zorder=0)
    ax.set_xlim(0.0, t_end)
    ax.set_ylim(0.0, x_frac * 1.25)
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.5, legend_y), ncol=legend_ncol,
              fontsize=legend_fontsize, frameon=legend_frame)

    fig.tight_layout()
    os.makedirs(figure_dir, exist_ok=True)
    path = os.path.join(figure_dir, f"{file_name}.{file_format}")
    fig.savefig(path, bbox_inches="tight", pad_inches=outer_pad)
    plt.close(fig)
    print(f"Saved {path}")


plot_filter_unreliability()
