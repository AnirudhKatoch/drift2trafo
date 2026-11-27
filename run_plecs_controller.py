"""
run_plecs_controller.py

Runs the PLECS model 'three_phase_voltage_source_inverter_controller' via XML-RPC for all
cases in plecs_inputs_controller.py and evaluates phase A. Before each simulation the inputs
are written to model_inputs.m, which the init script reads.

The setpoint S, pf at the PCC (20 kV side) is met by the PQ controller inside PLECS, so each
case is simulated once. Afterwards P and Q at the PCC are measured from the fundamental
phasors of vg_HV_a and ig_HV_a as an independent check, and the controller outputs dphi, dV
and m_a are stored to show that the loop has settled without overmodulation.

Results are saved as parquet files in DATAFRAME_DIR/<run_id>/:
    results.parquet          one row per case: inputs + scalar results (incl. PCC and loop check)
    waveforms_<case>.parquet time + all outport signals (last period, or 0 ... T_SPAN if SAVE_FULL_TIME)
    spectra_<case>.parquet   harmonic order, frequency, peak amplitudes

Run with F5.
"""

import os
from datetime import datetime
import xmlrpc.client
import numpy as np
import pandas as pd

import plecs_inputs_controller as inp

MODEL_FILE = os.path.join(inp.MODEL_DIR, inp.MODEL_NAME + ".plecs")

# Outport signals that are not waveforms (averaged powers, THD, controller states)
NON_WAVEFORM = ("P_HV", "Q_HV", "P_LV", "Q_LV", "THD", "dphi", "dV")
WAVEFORM_SIGNALS = [s for s in inp.OUTPORTS if s not in NON_WAVEFORM]

# =====================================================================
# PLECS interface
# =====================================================================
def connect():
    """Connect to PLECS and load the model."""
    server = xmlrpc.client.Server(f"http://localhost:{inp.PORT}/RPC2")
    server.plecs.load(MODEL_FILE)
    return server


def write_init_inputs(values):
    """Write all inputs to model_inputs.m for the init script."""
    lines = ["% Written by run_plecs_controller.py before each simulation.",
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
    """
    Run one simulation; return time, signals and points per period.
    SAVE_FULL_TIME = False: output over the last grid period only.
    SAVE_FULL_TIME = True:  output over 0 ... T_SPAN.
    """
    n_period  = period_points(fac)
    t_period  = 1.0 / fac
    if inp.SAVE_FULL_TIME:
        out_times = np.linspace(0.0, inp.T_SPAN, int(round(inp.T_SPAN / inp.DT_OUT)) + 1)
    else:
        out_times = np.linspace(inp.T_SPAN - t_period, inp.T_SPAN, n_period + 1)

    opts = {"SolverOpts": {"TimeSpan": inp.T_SPAN,
                           "OutputTimes": out_times.tolist()}}

    result = server.plecs.simulate(inp.MODEL_NAME, opts)

    time   = np.array(result["Time"])
    values = np.array(result["Values"], dtype=float)
    if values.size == 0:
        raise RuntimeError("Model returned no outport signals. "
                           f"Add outports 1-{len(inp.OUTPORTS)} at the top level of the model.")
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


def last_period(sig, n_period):
    """Signals of the last grid period (n_period + 1 points), used for all evaluations."""
    return {name: x[-(n_period + 1):] for name, x in sig.items()}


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


def loop_check(sig, n_period):
    """
    Controller state at the end of the run. dphi and dV are integrator outputs, so their
    change over the last period is (gain x remaining error x period): close to zero means
    the loop has settled. m_peak must stay below 1 (no overmodulation).
    """
    dphi = one_period(sig["dphi"], n_period + 1)
    dV   = one_period(sig["dV"],   n_period + 1)
    return {"dphi_end":    dphi[-1],
            "dphi_change": dphi[-1] - dphi[0],
            "dV_end":      dV[-1],
            "dV_change":   dV[-1] - dV[0],
            "m_peak":      np.max(np.abs(one_period(sig["m_a"], n_period)))}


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
    r["THD_plecs"]    = sig["THD"][-1]          # ratio, not %

    # Capacitor current and voltage
    a = spectrum(sig["ic_a"], n_period)
    r["ic_h1"]  = a[1]
    r["ic_rms"] = rms(sig["ic_a"], n_period)
    for h in sidebands:
        r[f"ic_h{h}"] = a[h]
    r["VC_peak"] = np.max(np.abs(one_period(sig["VCa"], n_period)))
    r["VC_rms"]  = rms(sig["VCa"], n_period)

    # Inductor currents
    r["iL1_rms"] = rms(sig["iL1_a"], n_period)
    r["iL2_rms"] = rms(sig["iL2_a"], n_period)

    # PQ controller
    r.update(loop_check(sig, n_period))
    return r


# =====================================================================
# Dataframes
# =====================================================================
def waveform_frame(time, sig):
    """Time + all outport signals."""
    return pd.DataFrame({"time": time, **sig})


def spectra_frame(sig, n_period, fac):
    """Harmonic order, frequency and peak amplitude of every waveform signal."""
    amps   = {name: spectrum(sig[name], n_period) for name in WAVEFORM_SIGNALS}
    orders = np.arange(len(next(iter(amps.values()))))
    return pd.DataFrame({"order": orders, "freq_Hz": orders * fac, **amps})


def save_results(rows, run_dir):
    """Write the results table (rewritten after every case)."""
    pd.DataFrame(rows).to_parquet(os.path.join(run_dir, "results.parquet"), index=False)


# =====================================================================
# Run all cases
# =====================================================================
def main():
    run_id  = (f"{inp.RUN_NAME}_{datetime.now().strftime('%d.%m.%Y_%H.%M.%S')}"
               if inp.ADD_DATE else inp.RUN_NAME)
    run_dir = os.path.join(inp.DATAFRAME_DIR, run_id)
    os.makedirs(run_dir, exist_ok=True)

    server = connect()
    rows   = []

    for case in inp.CASES:
        values = {**inp.INIT_INPUTS, **case.get("inputs", {})}
        P_set, Q_set = pcc_setpoint(values)
        S_set = np.hypot(P_set, Q_set)

        print(f"\nRunning case '{case['name']}' ...")
        try:
            write_init_inputs(values)
            time, sig_all, n_period = simulate(server, values["fac"])
            sig = last_period(sig_all, n_period)          # evaluation on the last period
        except xmlrpc.client.Fault as err_plecs:
            print(f"PLECS error: {err_plecs.faultString}")
            rows.append({"run_id": run_id, "case": case["name"], **values,
                         "status": err_plecs.faultString})
            save_results(rows, run_dir)
            continue

        P_pcc, Q_pcc = pcc_power(sig, n_period, values["Vmv"])
        err = np.hypot(P_set - P_pcc, Q_set - Q_pcc) / S_set if S_set > 0 else 0.0

        sidebands = sideband_orders(values["fac"], values["fs"])
        res = evaluate(sig, n_period, sidebands)

        print(f"  P_PCC = {P_pcc/1e3:8.2f} kW, Q_PCC = {Q_pcc/1e3:8.2f} kvar, "
              f"error = {err*100:.4f} %")
        print(f"  dphi = {res['dphi_end']*1e3:8.3f} mrad, dV = {res['dV_end']:7.3f} V, "
              f"m_peak = {res['m_peak']:.3f}")
        if err > inp.PCC_TOL:
            print(f"  WARNING: PCC error {err*100:.3f} % above the tolerance "
                  f"{inp.PCC_TOL*100:.3f} %")
        if res["m_peak"] >= 1.0:
            print(f"  WARNING: overmodulation, m_peak = {res['m_peak']:.3f}")

        row = {"run_id": run_id, "case": case["name"], **values, "status": "ok"}
        row.update({"P_PCC_set": P_set, "Q_PCC_set": Q_set, "S_PCC_set": S_set,
                    "P_PCC": P_pcc, "Q_PCC": Q_pcc, "S_PCC": np.hypot(P_pcc, Q_pcc),
                    "PCC_error": err})
        row.update(res)
        rows.append(row)

        waveform_frame(time, sig_all).to_parquet(          # full time if SAVE_FULL_TIME
            os.path.join(run_dir, f"waveforms_{case['name']}.parquet"), index=False)
        spectra_frame(sig, n_period, values["fac"]).to_parquet(
            os.path.join(run_dir, f"spectra_{case['name']}.parquet"), index=False)
        save_results(rows, run_dir)

    print(f"\nSaved {len(rows)} case(s) to {run_dir}")

main()