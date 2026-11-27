"""
run_plecs.py

Functions to run the PLECS model via XML-RPC and evaluate phase A.
All inputs are taken from plecs_inputs.py. Before each simulation the
inputs are written to model_inputs.m, which the init script reads.

The setpoint S, pf is met at the PCC (20 kV side). After each simulation, P and Q at the
PCC are measured from the fundamental phasors of vg_HV_a and ig_HV_a. If the error exceeds
inp.PCC_TOL, the missing P and Q are added as P_corr and Q_corr and the case is simulated
again (at most inp.PCC_MAX_ITER simulations). Only the last simulation is saved.

Results are saved as parquet files in DATAFRAME_DIR/<run_id>/:
    results.parquet          one row per case: inputs + scalar results (incl. PCC check)
    waveforms_<case>.parquet time + all outport signals (last period)
    spectra_<case>.parquet   harmonic order, frequency, peak amplitudes

Usage from another script:
    from run_plecs import main
    main()
"""

import os
from datetime import datetime
import xmlrpc.client
import numpy as np
import pandas as pd

import plecs_inputs as inp

MODEL_FILE = os.path.join(inp.MODEL_DIR, inp.MODEL_NAME + ".plecs")

# Outport signals that are waveforms (the averaged P, Q and THD are not)
WAVEFORM_SIGNALS = [s for s in inp.OUTPORTS
                    if s not in ("P_HV", "Q_HV", "P_LV", "Q_LV", "THD")]

# =====================================================================
# PLECS interface
# =====================================================================
def connect():
    """Connect to PLECS and load the model."""
    server = xmlrpc.client.Server(f"http://localhost:{inp.PORT}/RPC2")
    server.plecs.load(MODEL_FILE)
    return server


def show_controller_parameters(server):
    """Print all parameters of the controller block (to check parameter names)."""
    print(server.plecs.get(inp.CONTROLLER_PATH))


def set_controller(server, config):
    """Select the controller configuration."""
    server.plecs.set(inp.CONTROLLER_PATH, "Configuration", config)


def write_init_inputs(values):
    """Write all inputs to model_inputs.m for the init script."""
    lines = ["% Written by run_plecs.py before each simulation.",
             "% Read by the model initialisation commands via run(...).",
             ""]
    for name, value in values.items():
        lines.append(f"{name} = {float(value)!r};")
    with open(inp.INIT_INPUTS_FILE, "w") as f:
        f.write("\n".join(lines) + "\n")


def period_points(fac):
    """Number of output points in one grid period (must be an integer)."""
    n = 1.0 / (fac * inp.DT_OUT)
    if abs(n - round(n)) > 1e-9:
        raise ValueError(f"DT_OUT = {inp.DT_OUT} does not divide one period of {fac} Hz.")
    return int(round(n))


def simulate(server, fac):
    """Run one simulation; return time, signals and points per period."""
    n_period  = period_points(fac)
    t_period  = 1.0 / fac
    out_times = np.linspace(inp.T_SPAN - t_period, inp.T_SPAN, n_period + 1)

    opts = {"SolverOpts": {"TimeSpan": inp.T_SPAN,
                           "OutputTimes": out_times.tolist()}}

    result = server.plecs.simulate(inp.MODEL_NAME, opts)

    time   = np.array(result["Time"])
    values = np.array(result["Values"], dtype=float)
    if values.size == 0:
        raise RuntimeError("Model returned no outport signals. "
                           "Add outports 1-14 at the top level of the model.")
    if values.ndim == 1:
        values = values[np.newaxis, :]

    if values.shape[0] != len(inp.OUTPORTS):
        raise RuntimeError(f"Model returned {values.shape[0]} outport signals, "
                           f"expected {len(inp.OUTPORTS)}. Check the outports.")

    signals = {name: values[i] for i, name in enumerate(inp.OUTPORTS)}
    return time, signals, n_period


# =====================================================================
# Signal evaluation
# =====================================================================
def sideband_orders(fac, fs):
    """Dominant sideband orders of three-phase sine PWM around fs and 2*fs."""
    n = fs / fac
    if abs(n - round(n)) > 1e-9:
        return []                    # non-integer carrier ratio: no fixed orders
    n = int(round(n))
    return [n - 2, n + 2, 2 * n - 1, 2 * n + 1]


def one_period(x, n_period):
    """Exactly one period: drop the last point (same phase as the first)."""
    return x[:n_period]


def spectrum(x, n_period):
    """Peak amplitude per harmonic order. amp[h] = order h."""
    X   = np.fft.rfft(one_period(x, n_period)) / n_period
    amp = 2.0 * np.abs(X)
    amp[0]  = np.abs(X[0])           # DC is not doubled
    amp[-1] = np.abs(X[-1])          # Nyquist bin is not doubled
    return amp


def rms(x, n_period):
    return np.sqrt(np.mean(one_period(x, n_period) ** 2))


def pcc_setpoint(values):
    """P and Q demanded at the PCC (generator convention, Q > 0 capacitive)."""
    P = values["S"] * values["pf"]
    Q = values["Q_mode"] * values["S"] * np.sqrt(max(0.0, 1.0 - values["pf"] ** 2))
    return P, Q


def pcc_power(sig, n_period, v_ll_rated):
    """
    P and Q at the PCC from the fundamental rms phasors of vg_HV_a and ig_HV_a,
    S_1 = 3 V_1 conj(I_1). A line-to-line voltage signal (detected from its magnitude)
    is converted to the phase voltage V_LL / sqrt(3) at -30 deg (positive sequence).
    """
    v = one_period(sig["vg_HV_a"], n_period)
    i = one_period(sig["ig_HV_a"], n_period)
    V1 = np.fft.rfft(v)[1] / n_period * np.sqrt(2.0)
    I1 = np.fft.rfft(i)[1] / n_period * np.sqrt(2.0)
    v_rms = np.sqrt(np.mean(v ** 2))
    if abs(v_rms - v_ll_rated) < abs(v_rms - v_ll_rated / np.sqrt(3.0)):
        V1 = V1 / np.sqrt(3.0) * np.exp(-1j * np.pi / 6.0)
    S1 = 3.0 * V1 * np.conj(I1)
    return S1.real, S1.imag


def thd(amp, h_max):
    """THD in % up to order h_max."""
    return 100.0 * np.sqrt(np.sum(amp[2:h_max + 1] ** 2)) / amp[1]


def evaluate(sig, n_period, sidebands):
    """Evaluate one run and return a flat dictionary of scalar results."""
    r = {}

    # Operating point: last value of the averaged power signals
    for key in ["P_HV", "Q_HV", "P_LV", "Q_LV"]:
        r[key] = sig[key][-1]
    r["P_loss_trafo"] = r["P_LV"] - r["P_HV"]
    r["Q_trafo"]      = r["Q_LV"] - r["Q_HV"]

    # LV grid current (transformer loading)
    a = spectrum(sig["ig_LV_a"], n_period)
    r["ig_LV_dc"]     = a[0]
    r["ig_LV_h1"]     = a[1]
    r["ig_LV_rms"]    = rms(sig["ig_LV_a"], n_period)
    r["ig_LV_thd40"]  = thd(a, 40)
    r["ig_LV_thd500"] = thd(a, 500)
    r["ig_LV_thdall"] = thd(a, len(a) - 2)
    for h in sidebands:
        r[f"ig_LV_h{h}"] = a[h]
    r["THD_plecs"]    = sig["THD"][-1]

    # Capacitor current and voltage
    a = spectrum(sig["ic_a"], n_period)
    r["ic_h1"]  = a[1]
    r["ic_rms"] = rms(sig["ic_a"], n_period)
    for h in sidebands:
        r[f"ic_h{h}"] = a[h]
    r["VC_peak"] = np.max(np.abs(one_period(sig["VCa"], n_period)))
    r["VC_rms"]  = rms(sig["VCa"], n_period)

    return r


def report(name, r, sidebands):
    print(f"\n=== {name} ===")
    print(f"P_HV  = {r['P_HV']/1e3:9.2f} kW    Q_HV = {r['Q_HV']/1e3:9.2f} kvar")
    print(f"P_LV  = {r['P_LV']/1e3:9.2f} kW    Q_LV = {r['Q_LV']/1e3:9.2f} kvar")
    print(f"Transformer: P_loss = {r['P_loss_trafo']/1e3:6.2f} kW, "
          f"Q = {r['Q_trafo']/1e3:6.2f} kvar")
    print(f"ig_LV_a: DC = {r['ig_LV_dc']:7.3f} A, h1 = {r['ig_LV_h1']:8.1f} A pk, "
          f"RMS = {r['ig_LV_rms']:8.1f} A")
    print(f"         THD40 = {r['ig_LV_thd40']:.3f} %, THD500 = {r['ig_LV_thd500']:.3f} %, "
          f"THDall = {r['ig_LV_thdall']:.3f} %, PLECS = {r['THD_plecs']:.3f} %")
    print("         sidebands (A pk): " +
          ", ".join(f"h{h} = {r[f'ig_LV_h{h}']:.3f}" for h in sidebands))
    print(f"ic_a:    h1 = {r['ic_h1']:7.2f} A pk, RMS = {r['ic_rms']:7.2f} A")
    print("         sidebands (A pk): " +
          ", ".join(f"h{h} = {r[f'ic_h{h}']:.3f}" for h in sidebands))
    print(f"VCa:     peak = {r['VC_peak']:7.1f} V, RMS = {r['VC_rms']:7.1f} V")


# =====================================================================
# Dataframes
# =====================================================================

def waveform_frame(time, sig):
    """Time + all outport signals of the last period."""
    return pd.DataFrame({"time": time, **sig})

def spectra_frame(sig, n_period, fac):
    """Harmonic order, frequency and peak amplitude of every waveform signal."""
    amps   = {name: spectrum(sig[name], n_period) for name in WAVEFORM_SIGNALS}
    orders = np.arange(len(next(iter(amps.values()))))
    return pd.DataFrame({"order": orders, "freq_Hz": orders * fac, **amps})

def save_results(rows, run_dir):
    """Write the results table (rewritten after every case)."""
    pd.DataFrame(rows).to_parquet(os.path.join(run_dir, "results.parquet"),index=False)

# =====================================================================
# Run all cases
# =====================================================================

def main():
    run_id = f"{getattr(inp, 'RUN_NAME', 'run')}_{datetime.now().strftime('%d.%m.%Y_%H.%M.%S')}"
    run_dir = os.path.join(inp.DATAFRAME_DIR, run_id)
    os.makedirs(run_dir, exist_ok=True)

    server = connect()
    rows   = []

    correct  = getattr(inp, "PCC_CORRECTION", False)
    tol      = getattr(inp, "PCC_TOL", 5e-4)
    max_iter = max(1, int(getattr(inp, "PCC_MAX_ITER", 1))) if correct else 1

    for case in inp.CASES:
        values = {**inp.INIT_INPUTS, **case.get("inputs", {}), "P_corr": 0.0, "Q_corr": 0.0}
        config = case.get("controller", inp.CONTROLLER_CONFIG)
        P_set, Q_set = pcc_setpoint(values)
        S_set = np.hypot(P_set, Q_set)

        print(f"\nRunning case '{case['name']}' ({config}) ...")
        try:
            set_controller(server, config)
            for it in range(1, max_iter + 1):
                write_init_inputs(values)
                time, sig, n_period = simulate(server, values["fac"])
                P_pcc, Q_pcc = pcc_power(sig, n_period, values["Vmv"])
                err = np.hypot(P_set - P_pcc, Q_set - Q_pcc) / S_set if S_set > 0 else 0.0
                print(f"  iteration {it}: P_PCC = {P_pcc/1e3:8.2f} kW, Q_PCC = {Q_pcc/1e3:8.2f} kvar, "
                      f"error = {err*100:.3f} %")
                if err <= tol or it == max_iter:
                    break
                values["P_corr"] += P_set - P_pcc       # add what is missing at the PCC
                values["Q_corr"] += Q_set - Q_pcc
        except xmlrpc.client.Fault as err_plecs:
            print(f"PLECS error: {err_plecs.faultString}")
            row = {"run_id": run_id, "case": case["name"], "controller": config, **values,
                   "status": err_plecs.faultString}
            rows.append(row)
            save_results(rows, run_dir)
            continue

        print(f"Received {len(time)} points from {time[0]:.6f} s to {time[-1]:.6f} s")
        if err > tol:
            print(f"  WARNING: PCC error {err*100:.3f} % above the tolerance {tol*100:.3f} % "
                  f"after {it} simulation(s)")

        sidebands = sideband_orders(values["fac"], values["fs"])
        res = evaluate(sig, n_period, sidebands)
        #report(case["name"], res, sidebands)

        row = {"run_id": run_id, "case": case["name"], "controller": config, **values}
        row["status"] = "ok"
        row.update({"P_PCC_set": P_set, "Q_PCC_set": Q_set, "S_PCC_set": S_set,
                    "P_PCC": P_pcc, "Q_PCC": Q_pcc, "S_PCC": np.hypot(P_pcc, Q_pcc),
                    "PCC_error": err, "PCC_iterations": it})
        row.update(res)
        rows.append(row)

        waveform_frame(time, sig).to_parquet(
            os.path.join(run_dir, f"waveforms_{case['name']}.parquet"), index=False)
        spectra_frame(sig, n_period, values["fac"]).to_parquet(
            os.path.join(run_dir, f"spectra_{case['name']}.parquet"), index=False)
        save_results(rows, run_dir)

    print(f"\nSaved {len(rows)} case(s) to {run_dir}")

main()