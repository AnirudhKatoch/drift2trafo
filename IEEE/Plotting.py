import os
import pandas as pd
import matplotlib.pyplot as plt

# Fonts: Calibri; falls back to similar sans-serif fonts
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
                            figsize=(6.4, 4.8),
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


plot_lv_voltage_current()