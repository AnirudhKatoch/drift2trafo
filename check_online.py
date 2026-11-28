import os
import pandas as pd


def check_online(dataframe_dir=r"E:\drift2trafo\Dataframes",
                 run_folder="Q_sweep_controller_online_27.11.2026_17.18.45",
                 reference_folder="Q_sweep_controller_26.11.2026_18.40.56",
                 compare_cols=("P_PCC", "Q_PCC", "ic_rms", "VC_rms", "ig_LV_rms", "iL1_rms", "iL2_rms"),
                 save_csv=True):
    """PCC error and controller state of the online run, and the difference of the filter stresses to the reference run."""
    new = pd.read_parquet(os.path.join(dataframe_dir, run_folder, "results.parquet")).set_index("case")
    ref = pd.read_parquet(os.path.join(dataframe_dir, reference_folder, "results.parquet")).set_index("case")
    cases = [c for c in new.index if c in ref.index]

    out = pd.DataFrame(index=cases)
    out["PCC_error_new_%"] = new.loc[cases, "PCC_error"] * 100.0
    out["PCC_error_ref_%"] = ref.loc[cases, "PCC_error"] * 100.0
    out["dphi_end_mrad"]   = new.loc[cases, "dphi_end"] * 1e3
    out["dV_end_V"]        = new.loc[cases, "dV_end"]
    out["m_peak"]          = new.loc[cases, "m_peak"]
    for col in compare_cols:
        out[f"{col}_diff_%"] = 100.0 * (new.loc[cases, col] - ref.loc[cases, col]) / ref.loc[cases, col].abs()

    with pd.option_context("display.width", 250, "display.max_columns", 30,
                           "display.float_format", "{:.2e}".format):
        print(f"{run_folder} vs {reference_folder} ({len(cases)} cases)\n")
        print(out.to_string())
        print(f"\nLargest PCC error: new {out['PCC_error_new_%'].max():.2e} %, "
              f"reference {out['PCC_error_ref_%'].max():.2e} %")
        print(f"Largest |difference| of the filter stresses: "
              f"{out[[f'{c}_diff_%' for c in compare_cols]].abs().max().max():.2e} %")

    if save_csv:
        path = os.path.join(dataframe_dir, run_folder, "check_online.csv")
        out.to_csv(path)
        print(f"\nSaved {path}")


check_online()
