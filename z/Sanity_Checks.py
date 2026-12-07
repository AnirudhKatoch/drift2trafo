import os
import numpy as np
import pandas as pd

def sanity_check(run_folder, base_dir=r"D:\drift2trafo\Dataframes", n_top=10):
    """Print the content of one run folder for a manual sanity check.

    run_folder : name of the folder, e.g. "20.11.2026_13.55.18"
    base_dir   : folder that contains the run folders
    n_top      : number of largest spectral components printed per signal
    """
    run_dir = os.path.join(base_dir, run_folder)
    line = "=" * 78

    pd.set_option("display.max_rows", None)
    pd.set_option("display.max_columns", None)
    pd.set_option("display.width", 200)
    pd.set_option("display.float_format", "{:.6g}".format)

    # -----------------------------------------------------------------
    # Files in the folder
    # -----------------------------------------------------------------
    print(line)
    print(f"Run folder: {run_dir}")
    print(line)
    for f in sorted(os.listdir(run_dir)):
        size_kb = os.path.getsize(os.path.join(run_dir, f)) / 1024
        print(f"  {f:40s} {size_kb:8.1f} kB")

    # -----------------------------------------------------------------
    # 1. results.parquet
    # -----------------------------------------------------------------
    res = pd.read_parquet(os.path.join(run_dir, "results.parquet"))
    print(f"\n{line}\n1. results.parquet: {res.shape[0]} row(s), {res.shape[1]} columns\n{line}")
    print(res.T.to_string())

    for _, row in res.iterrows():
        case = row["case"]
        if row["status"] != "ok":
            print(f"\nCase '{case}' failed: {row['status']}")
            continue

        # -------------------------------------------------------------
        # 2. waveforms_<case>.parquet
        # -------------------------------------------------------------
        wf = pd.read_parquet(os.path.join(run_dir, f"waveforms_{case}.parquet"))
        t  = wf["time"].to_numpy()
        dt = np.diff(t)

        print(f"\n{line}\n2. waveforms_{case}.parquet: {wf.shape[0]} rows, {wf.shape[1]} columns\n{line}")
        print(f"Time: {t[0]:.6f} s to {t[-1]:.6f} s")
        print(f"Step: min {dt.min()*1e6:.4f} us, max {dt.max()*1e6:.4f} us")

        sig    = wf.drop(columns="time")
        period = sig.iloc[:-1]                     # one period without the duplicated end point
        stats  = pd.DataFrame({
            "first": sig.iloc[0],
            "last":  sig.iloc[-1],
            "min":   sig.min(),
            "max":   sig.max(),
            "mean":  period.mean(),
            "rms":   np.sqrt((period ** 2).mean()),
        })
        print(stats.to_string())

        # -------------------------------------------------------------
        # 3. spectra_<case>.parquet
        # -------------------------------------------------------------
        sp = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
        signals = [c for c in sp.columns if c not in ("order", "freq_Hz")]

        print(f"\n{line}\n3. spectra_{case}.parquet: {sp.shape[0]} rows, {sp.shape[1]} columns\n{line}")
        print(f"Orders: {sp['order'].min()} to {sp['order'].max()}, "
              f"frequency: {sp['freq_Hz'].min():.0f} Hz to {sp['freq_Hz'].max():.0f} Hz")

        # Selected orders: DC, fundamental, low harmonics, sidebands around fs and 2*fs
        n = int(round(row["fs"] / row["fac"]))
        orders = [0, 1, 2, 3, 5, 7, 11, 13,
                  n - 4, n - 2, n, n + 2, n + 4,
                  2 * n - 3, 2 * n - 1, 2 * n, 2 * n + 1, 2 * n + 3]
        orders = [o for o in orders if o <= sp["order"].max()]

        print("\nSelected orders (peak amplitudes):")
        print(sp[sp["order"].isin(orders)].set_index("order").to_string())

        print(f"\nLargest {n_top} components per signal (fundamental excluded):")
        no_fund = sp[sp["order"] != 1]
        for col in signals:
            top = no_fund.nlargest(n_top, col)
            entries = ", ".join(f"h{int(o)}={v:.4g}" for o, v in zip(top["order"], top[col]))
            print(f"  {col:8s}: {entries}")

    print(f"\n{line}\nEnd of sanity check\n{line}")

sanity_check("20.11.2026_14.00.02")