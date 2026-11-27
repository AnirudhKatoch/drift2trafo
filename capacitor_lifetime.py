"""
capacitor_lifetime.py

Hot spot and lifetime of the LCL filter capacitor bank for every case of a
PLECS run. Works for any sweep: the cases are read from results.parquet of the
run folder, and the inputs that differ between the cases are printed with the
results.

Capacitor type: metallized polypropylene film (MPP), self-healing AC capacitor
(IEC 61071 3.8, 3.9). Wear-out: capacitance loss by self-healing, end of life
|dC/C| = 3 % (IEC 61071 5.15.6, [B3237X] p.3).

Chain (one value per case, per can):
    spectra of ic_a and VCa  ->  current per can (bank of N_PARALLEL cans)
    ->  losses, per harmonic h       P = sum I_h^2 Rs(T_hs) + sum V_h^2 w_h C tan d0  [IEC] 3.38
    ->  hot spot                     T_hs = T_amb + Rth P                          [B3237X] p.29
            Rs(T_hs) linear between Rs(20 °C) and 1.25 Rs(20 °C) at 85 °C,         [B3237X] p.29
            iterated with T_hs until the hot spot settles
    ->  lifetime (Arrhenius x inverse power law)                                [WB14] Eq. (1)
            L = L0 (V_rms / V_RMS)^(-n) exp(Ea/kB (1/T_hs - 1/T0))
        Ea, n and L0 fitted to the lifetime curves of [B3237X] Fig. 18.
    ->  rating checks                V_peak <= V_N, I_rms <= I_max, T_hs <= T_hs,max
    ->  reliability (section 3)      Monte Carlo (static parameters) on the hot-spot rise,     [Nov]
                                     L0, Ea and n, normal, sigma = MC_SIGMA -> lives of one can
                                     -> Weibull (eta, beta) -> R(t) of one can and of the bank
                                     (2 cans x 3 phases in series), B10.
                                     Reference: deterministic life as eta with beta = 5.13       [Zhou20]
                                     and the film range beta = 1.2 ... 1.8 as sensitivity        [Gal]

The datasheet supplies constants and the lifetime-curve points only; the loss,
temperature and lifetime equations come from the standard and the literature.
Lifetimes are reported as given by the fitted law, also outside the range of
the curves.

Run this file directly to evaluate RUN_FOLDER, or call evaluate_run(folder)
from another file (life_modelling_run_*.py).

Sources:
    [IEC]    IEC 61071:2017, Capacitors for power electronics (DIN EN IEC 61071, VDE 0560-120:2026-07)
    [WB14]   H. Wang, F. Blaabjerg, IEEE Trans. Ind. Appl. 50(5), 3569-3578, 2014
    [Zhou19] D. Zhou et al., IEEE Trans. Power Electron. 34(5), 4665-4677, 2019
    [B3237X] TDK Electronics, FilterCap MKD-AC single phase, B3237X series, 2019-12-02
    [B3236]  TDK Electronics, FilterCap MKP AC single phase, B3236* series, v10, 2026-09-18
    [Nov]    M. Novak, A. Sangwongwanich, F. Blaabjerg, IEEE Open J. Power Electron. 2, 523-534, 2021
             (Monte Carlo with static parameters, normal variation, Weibull fit, Eq. (7)-(9))
    [Mad]    V. Madonna et al., IEEE Trans. Transp. Electrific. 7(3), 1888-1900, 2021
             (Weibull through two percentiles, Eq. (14)-(18); series system, Eq. (19))
    [Zhou20] D. Zhou, H. Wang, F. Blaabjerg, IEEE Open J. Power Electron. 1, 139-148, 2020
             (beta = 5.13 for the filter capacitors, from tests on electrolytic capacitors)
    [Gal]    R. Gallay, Metallized film capacitor lifetime evaluation and failure mode analysis,
             CERN-2015-003, doi:10.5170/CERN-2015-003.45 (Weibull slope 1.2 and 1.8 for film capacitors)
"""

import os
import numpy as np
import pandas as pd
import plecs_inputs_controller as inp      # only for the names of the model inputs


# =====================================================================
# 1. Inputs
# =====================================================================

# --- PLECS results ----------------------------------------------------
DATAFRAME_DIR = r"E:\drift2trafo\Dataframes"
RUN_FOLDER    = "Q_sweep_21.11.2026_13.40.10"   # <-- used only when this file is run directly
CASES         = None                    # None = every case in the run; or a list of case names
SIG_I         = "ic_a"                  # capacitor current, phase A (whole bank)
SIG_V         = "VCa"                   # capacitor voltage, phase A
H_MAX         = 300                    # highest order evaluated (15 kHz at 50 Hz)

# --- Bank -------------------------------------------------------------
N_PARALLEL = 2                          # cans in parallel per phase, all intact

# --- Can: TDK B32373A2407J050 (datasheet constants) -------------------
CAN_NAME     = "TDK B32373A2407J050"
C_CAN_R      = 400e-6                   # [F]    rated capacitance                        [B3237X] p.16
V_RMS_R      = 250.0                    # [V]    V_RMS rating (continuous sinusoidal)      [B3237X] p.3
V_N          = 350.0                    # [V]    rated AC voltage = max recurrent peak    [B3237X] p.24, [IEC] 3.17
I_MAX        = 60.0                     # [A]    max rms current, continuous              [B3237X] p.16, [IEC] 3.23
T_HS_MAX     = 85.0                     # [°C]   max hot spot                             [B3237X] p.3
T_AMB_MAX    = 70.0                     # [°C]   max operating ambient                    [B3237X] p.3
RS_20        = 1.5e-3                   # [Ohm]  Rs at 20 °C: not in [B3237X]; value of the
                                        #        same rating B32362A2407J050 (400 uF/250 V) [B3236] p.10
RS_FACTOR_HS = 1.25                     # [-]    Rs at max hot spot = 1.25 Rs(20 °C)      [B3237X] p.29
TAN_D_100    = 1.0e-3                   # [-]    tan delta at 100 Hz (upper limit)        [B3237X] p.3

# --- Rs iteration with the hot spot -----------------------------------
T_RS_REF  = 20.0                        # [°C]   temperature of RS_20
RS_ALPHA  = (RS_FACTOR_HS - 1.0) / (T_HS_MAX - T_RS_REF)   # [1/K] linear coefficient through the two
                                        #        datasheet points, 0.385 %/K (aluminium about 0.39 %/K)
ITER_TOL  = 1e-6                        # [K]    stop when the hot spot changes less than this
ITER_MAX  = 100                         # [-]    maximum number of iterations

# --- Operating condition ----------------------------------------------
T_AMB = 40.0                            # [°C]   air around the capacitors in the cabinet [ASSUMED]

# --- Lifetime model ---------------------------------------------------
K_B        = 8.617333e-5                # [eV/K] Boltzmann constant
T0_REF     = 85.0                       # [°C]   reference hot spot of the curves         [B3237X] p.31
T_LIFE_REF = 1.0e5                      # [h]    rated life at V_RMS and 85 °C, |dC/C|<=3 % [B3237X] p.3 (check of L0)
N_RANGE_WB = (7.0, 9.4)                 # [-]    voltage exponent of MPP capacitors       [WB14] Sec. III-B

# Points of the lifetime curves: {V/V_RMS: {"T": hot spots [°C], "L": lifetime [h]}}
# Read from [B3237X] Figure 18 (t_LD / t_LD(co) x 1e5 h). Read by eye, about ±5 %.
LIFETIME_POINTS = {
    1.3: {"T": np.array([85, 75, 70, 65, 60, 55, 50]),
          "L": np.array([0.155, 0.33, 0.49, 0.73, 1.05, 1.56, 2.22]) * 1e5},
    1.2: {"T": np.array([85, 75, 70, 65, 60]),
          "L": np.array([0.28, 0.59, 0.86, 1.29, 1.87]) * 1e5},
    1.1: {"T": np.array([85, 75, 70, 65]),
          "L": np.array([0.52, 1.05, 1.61, 2.32]) * 1e5},
    1.0: {"T": np.array([85, 75]),
          "L": np.array([1.0, 2.15]) * 1e5},
    0.9: {"T": np.array([85]),
          "L": np.array([2.1]) * 1e5},
}

HOURS_PER_YEAR = 8760.0

# --- Reliability: Monte Carlo (section 3) -------------------------------
MONTE_CARLO  = True                     # add the reliability columns to every case
MC_SIGMA     = 0.05                     # [-]  relative standard deviation of the four varied parameters,
                                        #      the same as for the inductors (1 / 5 / 10 % in [Nov])
MC_RUNS      = 10000                    # [-]  samples per case                              [Nov] Sec. VI
MC_SEED      = 2                        # [-]  same random numbers for every case (common random numbers)
N_PHASES     = 3
N_CANS       = N_PARALLEL * N_PHASES    # [-]  cans in the bank; any can failing ends the bank (series)
B_PERCENT    = 10.0                     # [%]  B_x lifetime reported (B10)
BETA_REF     = 5.13                     # [-]  Weibull shape used for the filter capacitors   [Zhou20]
BETA_FILM    = (1.2, 1.8)               # [-]  Weibull slopes reported for film capacitors    [Gal]


# =====================================================================
# 2. Functions
# =====================================================================

def tan_delta_0(C=C_CAN_R, Rs=RS_20, tan_d=TAN_D_100, f=100.0):
    """Dielectric part of tan d:  tan d = tan d0 + Rs w C                  [IEC] 3.38, [B3237X] p.27"""
    td0 = tan_d - Rs * 2.0 * np.pi * f * C
    if td0 <= 0.0:
        raise ValueError(f"tan_delta_0 = {td0:.3e} <= 0: Rs, C and tan delta are inconsistent.")
    return td0


def rs_at(T_hs):
    """Rs at hot spot T_hs [°C], linear through Rs(20 °C) and 1.25 Rs(20 °C) at 85 °C   [B3237X] p.29"""
    return RS_20 * (1.0 + RS_ALPHA * (T_hs - T_RS_REF))


def thermal_resistance():
    """
    Hot spot to ambient thermal resistance from the datasheet ratings.
    I_max is the continuous rms current at the max ambient ([B3237X] p.25: higher
    currents are allowed at lower ambient), so at I_max and T_AMB_MAX the hot spot
    reaches T_HS_MAX. I_max is rated at high frequency (f2, [IEC] Annex B), where
    the loss is the resistive part only:
        Rth = (T_hs,max - T_amb,max) / (I_max^2 Rs(T_hs,max))             [B3237X] p.29
    """
    return (T_HS_MAX - T_AMB_MAX) / (I_MAX ** 2 * rs_at(T_HS_MAX))


def curve_points(points):
    """Flatten the curve points to arrays T [°C], V/V_RMS [-], L [h]."""
    T, V, L = [], [], []
    for vr, d in points.items():
        T += list(d["T"]); V += [vr] * len(d["T"]); L += list(d["L"])
    return np.array(T, float), np.array(V, float), np.array(L, float)


def fit_arrhenius(points, T0=T0_REF):
    """
    Least-squares fit of [WB14] Eq. (1) to the curve points:
        ln L = ln L0 + Ea/kB (1/T - 1/T0) - n ln(V/V_RMS)
    Returns Ea [eV], n [-], L0 [h] at (T0, V_RMS) and the max relative error.
    """
    T, V, L = curve_points(points)
    TK, T0K = T + 273.15, T0 + 273.15
    X = np.column_stack([np.ones_like(T), (1.0 / TK - 1.0 / T0K) / K_B, -np.log(V)])
    (ln_L0, Ea, n), *_ = np.linalg.lstsq(X, np.log(L), rcond=None)
    L0 = np.exp(ln_L0)
    err = np.max(np.abs(life_arrhenius(T, V, Ea, n, L0, T0) / L - 1.0))
    return Ea, n, L0, err


def life_arrhenius(T_hs, V_ratio, Ea, n, L0, T0=T0_REF):
    """L = L0 (V/V_RMS)^(-n) exp(Ea/kB (1/T - 1/T0))                        [WB14] Eq. (1)"""
    return L0 * V_ratio ** (-n) * np.exp(Ea / K_B * (1.0 / (T_hs + 273.15) - 1.0 / (T0 + 273.15)))


def fit_exponential(points, T0=T0_REF):
    """
    Comparison law with a constant halving step, [WB14] Eq. (2), [Zhou19] Eq. (7):
        ln L = ln L0 + (T0 - T)/A - n ln(V/V_RMS),   halving step = A ln 2
    Returns A [K], n [-], L0 [h] and the max relative error.
    """
    T, V, L = curve_points(points)
    X = np.column_stack([np.ones_like(T), T0 - T, -np.log(V)])
    (ln_L0, inv_A, n), *_ = np.linalg.lstsq(X, np.log(L), rcond=None)
    A, L0 = 1.0 / inv_A, np.exp(ln_L0)
    err = np.max(np.abs(life_exponential(T, V, A, n, L0, T0) / L - 1.0))
    return A, n, L0, err


def life_exponential(T_hs, V_ratio, A, n, L0, T0=T0_REF):
    """L = L0 (V/V_RMS)^(-n) exp((T0 - T)/A)                               [WB14] Eq. (2)"""
    return L0 * V_ratio ** (-n) * np.exp((T0 - T_hs) / A)


def lifetime_model():
    """Both fitted laws and the thermal resistance, computed once per run."""
    Ea, n, L0, err = fit_arrhenius(LIFETIME_POINTS)
    A, n_e, L0_e, err_e = fit_exponential(LIFETIME_POINTS)
    return {"Ea": Ea, "n": n, "L0": L0, "err": err,
            "A": A, "n_e": n_e, "L0_e": L0_e, "err_e": err_e,
            "Rth": thermal_resistance(), "td0": tan_delta_0()}


def varying_inputs(res, cases):
    """Model inputs (and the controller) whose value differs between the given cases."""
    sub = res[res["case"].isin(cases)]
    names = [c for c in list(inp.INIT_INPUTS) + ["controller"] if c in sub.columns]
    return [c for c in names if sub[c].nunique(dropna=False) > 1]


def load_run(run_folder, cases=None):
    """results.parquet of the run, the cases to evaluate and the inputs that differ between them."""
    res = pd.read_parquet(os.path.join(DATAFRAME_DIR, run_folder, "results.parquet"))

    case_list = res["case"].tolist() if cases is None else list(cases)
    missing = [c for c in case_list if c not in set(res["case"])]
    if missing:
        raise ValueError(f"Cases not in results.parquet of {run_folder}: {missing}")

    return res, case_list, varying_inputs(res, case_list)


def load_case(run_folder, case, res):
    """Spectra, waveforms and results row of one case."""
    run_dir = os.path.join(DATAFRAME_DIR, run_folder)
    for name in (f"spectra_{case}.parquet", f"waveforms_{case}.parquet"):
        if not os.path.isfile(os.path.join(run_dir, name)):
            raise FileNotFoundError(name)
    sp  = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
    wf  = pd.read_parquet(os.path.join(run_dir, f"waveforms_{case}.parquet"))
    row = res[res["case"] == case].iloc[0]
    sp  = sp[(sp["order"] >= 1) & (sp["order"] <= H_MAX)].sort_values("order")
    return sp, wf, row


def assess(sp, wf, row, m, n_active=N_PARALLEL, fundamental_only=False):
    """Losses, hot spot, lifetime and utilisation of ONE can."""
    h   = sp["order"].to_numpy(float)
    f   = sp["freq_Hz"].to_numpy(float)
    Ipk = sp[SIG_I].to_numpy(float)                   # bank current, peak per order
    Vpk = sp[SIG_V].to_numpy(float)                   # capacitor voltage, peak per order
    if fundamental_only:
        Ipk = np.where(h == 1, Ipk, 0.0)
        Vpk = np.where(h == 1, Vpk, 0.0)

    C_bank = row["C_nom"] * row["Capacitor_rating"]   # simulated capacitance per phase
    C_can  = C_bank / n_active

    I_can_h   = Ipk / np.sqrt(2.0) / n_active         # rms per order, per can
    V_h       = Vpk / np.sqrt(2.0)                    # rms per order
    I_can     = np.sqrt(np.sum(I_can_h ** 2))
    I_can_1   = I_can_h[h == 1][0]
    I_can_rip = np.sqrt(np.sum(I_can_h[h > 1] ** 2))

    V_rms  = np.sqrt(np.sum(V_h ** 2))
    V_peak = Vpk[h == 1][0] if fundamental_only else np.max(np.abs(wf[SIG_V].to_numpy()))

    # Losses per harmonic, ESR(f) = Rs + tan d0 / (w C)                     [IEC] 3.38, 3.39
    # Dielectric part does not depend on Rs; resistive part is iterated with the hot spot.
    P_D    = np.sum(V_h ** 2 * 2.0 * np.pi * f * C_can * m["td0"])
    I2_sum = np.sum(I_can_h ** 2)
    T_hs   = T_AMB                                    # start value
    for it in range(1, ITER_MAX + 1):
        Rs_hs = rs_at(T_hs)                           # [B3237X] p.29
        P_R   = I2_sum * Rs_hs
        P     = P_D + P_R
        T_new = T_AMB + m["Rth"] * P                  # [B3237X] p.29, [Zhou19] Sec. IV-A
        if abs(T_new - T_hs) < ITER_TOL:
            T_hs = T_new
            break
        T_hs = T_new
    else:
        raise RuntimeError(f"Hot-spot iteration did not converge in {ITER_MAX} steps.")
    Rs_hs = rs_at(T_hs)
    P_R   = I2_sum * Rs_hs
    P     = P_D + P_R

    V_ratio = V_rms / V_RMS_R
    life_h  = life_arrhenius(T_hs, V_ratio, m["Ea"], m["n"], m["L0"])
    life_e  = life_exponential(T_hs, V_ratio, m["A"], m["n_e"], m["L0_e"])

    return {
        "cans intact [-]": n_active,
        "C per can [uF]": C_can * 1e6,
        "I per can [A]": I_can,
        "  fundamental [A]": I_can_1,
        "  ripple [A]": I_can_rip,
        "V_rms [V]": V_rms,
        "V_peak [V]": V_peak,
        "I / I_max [-]": I_can / I_MAX,
        "V_rms / V_RMS [-]": V_ratio,
        "V_peak / V_N [-]": V_peak / V_N,
        "Rs at hot spot [mOhm]": Rs_hs * 1e3,
        "Iterations [-]": it,
        "P_D dielectric [W]": P_D,
        "P_R resistive [W]": P_R,
        "P total [W]": P,
        "T_hs [°C]": T_hs,
        "T_hs margin to 85 °C [K]": T_HS_MAX - T_hs,
        "Life to 3 % [h]": life_h,
        "Life to 3 % [years]": life_h / HOURS_PER_YEAR,
        "Life, exponential law [years]": life_e / HOURS_PER_YEAR,
    }


def fmt(x):
    """Compact number format for the printout; text stays as it is."""
    if isinstance(x, (float, np.floating)):
        return f"{x:.5g}"
    return x


def print_inputs(run_folder, m, cases, varying):
    in_range = N_RANGE_WB[0] <= m["n"] <= N_RANGE_WB[1]
    print("\nInputs")
    print(f"  Run folder                   {run_folder}")
    print(f"  Cases                        {len(cases)}: {', '.join(cases)}")
    print(f"  Inputs varied in this run    {', '.join(varying) if varying else 'none'}")
    print(f"  Can                          {CAN_NAME}, {N_PARALLEL} in parallel per phase")
    print(f"  C / V_RMS / V_N / I_max      {C_CAN_R*1e6:.0f} uF / {V_RMS_R:.0f} V / {V_N:.0f} V / {I_MAX:.0f} A")
    print(f"  Rs(20 °C) / Rs(85 °C)        {RS_20*1e3:.2f} / {rs_at(T_HS_MAX)*1e3:.3f} mOhm, "
          f"linear {RS_ALPHA*100:.3f} %/K, iterated with the hot spot")
    print(f"  tan d0                       {m['td0']:.3e}")
    print(f"  Rth (from I_max, 70->85 °C)  {m['Rth']:.3f} K/W,  T_amb = {T_AMB:.0f} °C")
    print(f"  Orders evaluated             1 ... {H_MAX}")
    print(f"  Arrhenius fit [WB14] Eq. (1) Ea = {m['Ea']:.3f} eV, n = {m['n']:.2f} "
          f"({'inside' if in_range else 'OUTSIDE'} {N_RANGE_WB[0]}-{N_RANGE_WB[1]} of [WB14]), "
          f"L0(85 °C, V_RMS) = {m['L0']:.4g} h (datasheet {T_LIFE_REF:.0f} h), "
          f"max fit error {m['err']*100:.1f} %")
    print(f"  Exponential fit [WB14] Eq.(2) A = {m['A']:.2f} K (halving every {m['A']*np.log(2):.1f} K), "
          f"n = {m['n_e']:.2f}, max fit error {m['err_e']*100:.1f} %")
    if T_AMB > T_AMB_MAX:
        print(f"  WARNING: T_amb = {T_AMB:.0f} °C is above the rated ambient {T_AMB_MAX:.0f} °C")


def evaluate_run(run_folder=RUN_FOLDER, cases=CASES, verbose=True, save=True):
    """
    Every case of one run folder, each with its own fundamental-only reference.
    Returns a DataFrame indexed by case; prints it and saves capacitor_lifetime.parquet.
    """
    m = lifetime_model()
    res, case_list, varying = load_run(run_folder, cases)
    if verbose:
        print_inputs(run_folder, m, case_list, varying)
        if MONTE_CARLO:
            print_reliability_inputs(m)

    rows, skipped = [], []
    for case in case_list:
        try:
            sp, wf, row = load_case(run_folder, case, res)
        except FileNotFoundError as e:
            skipped.append(f"{case} ({e})")
            continue

        full = assess(sp, wf, row, m)
        fund = assess(sp, wf, row, m, fundamental_only=True)
        rel  = (reliability_point(full["T_hs [°C]"], full["V_rms / V_RMS [-]"],
                                  full["Life to 3 % [years]"], m) if MONTE_CARLO else {})

        rows.append({"case": case,
                     **{name: row[name] for name in varying},
                     **full,
                     "T_hs fundamental only [°C]": fund["T_hs [°C]"],
                     "Life fundamental only [years]": fund["Life to 3 % [years]"],
                     "Life lost to harmonics [%]":
                         100.0 * (1.0 - full["Life to 3 % [h]"] / fund["Life to 3 % [h]"]),
                     **rel})

    if skipped:
        print("\nSkipped (file missing):", ", ".join(skipped))
    if not rows:
        raise RuntimeError(f"No case of {run_folder} could be evaluated.")

    df = pd.DataFrame(rows).set_index("case")

    if verbose:
        print("\nCapacitor lifetime (per can)")
        print(df.T.apply(lambda col: col.map(fmt)).to_string())

        flags = df[(df["I / I_max [-]"] > 1) | (df["V_peak / V_N [-]"] > 1) | (df["T_hs [°C]"] > T_HS_MAX)]
        print("\nRating violations (I_max, V_N, T_hs,max):", "none" if flags.empty else ", ".join(flags.index))
        if MONTE_CARLO:
            print_reliability(df)

    if save:
        out_file = os.path.join(DATAFRAME_DIR, run_folder, "capacitor_lifetime.parquet")
        df.reset_index().to_parquet(out_file, index=False)
        if verbose:
            print(f"\nSaved to {out_file}")

    return df


# =====================================================================
# 3. Reliability: Monte Carlo and Weibull                       [Nov], [Mad], [Zhou20], [Gal]
# =====================================================================
#
# Monte Carlo with static parameters [Nov] Sec. IV-A, as for the inductors: the stress
# of a case is a constant hot spot and voltage. Varied, each normal with relative
# standard deviation MC_SIGMA, independently:
#   1. hot-spot rise over the cooling air  (stress: losses, Rth, C tolerance, manufacturing)
#   2. L0                                  (life constant at 85 °C and V_RMS)
#   3. Ea                                  (life constant, temperature slope)
#   4. n                                   (life constant, voltage slope)
# The capacitor voltage is not varied: it is set by the grid and the operating point
# and is the same for every can of a phase (an operating condition, like T_AMB).
# The life law [WB14] Eq. (1) is anchored at (T0, V_RMS), so the varied constants act
# around the reference point of the curves.
# Reference case for comparison: the deterministic life taken as eta with beta = BETA_REF
# [Zhou20], and the film range BETA_FILM [Gal]; the Monte Carlo captures the stress
# scatter only, which is small at the low rise of the cans.

_MC_DRAWS = {}


def mc_draws():
    """Standard normal numbers (MC_RUNS x 4), the same for every case."""
    key = (MC_RUNS, MC_SEED)
    if key not in _MC_DRAWS:
        _MC_DRAWS[key] = np.random.default_rng(MC_SEED).standard_normal((MC_RUNS, 4))
    return _MC_DRAWS[key]


def mc_lives_hours(T_hs, V_ratio, m, sigma=None):
    """
    Lives [h] of one can at hot spot T_hs [°C] and voltage ratio V/V_RMS, with the four
    parameters varied. Factors (1 + sigma z) are kept above 1 % so that no sample turns negative.
    """
    sigma = MC_SIGMA if sigma is None else sigma
    f = np.maximum(1.0 + sigma * mc_draws(), 0.01)
    T  = T_AMB + (T_hs - T_AMB) * f[:, 0]
    L0 = m["L0"] * f[:, 1]
    Ea = m["Ea"] * f[:, 2]
    n  = m["n"]  * f[:, 3]
    return life_arrhenius(T, V_ratio, Ea, n, L0)


def weibull_fit(t, x=B_PERCENT):
    """
    Two-parameter Weibull F(t) = 1 - exp(-(t/eta)^beta) through two percentiles of the
    samples, the 63.2 % point (eta) and the B_x point:                [Mad] Eq. (14)-(18), [Nov] Eq. (7)
        eta  = t at F = 1 - 1/e
        beta = ln(-ln(1 - x/100)) / ln(B_x / eta)
    The Monte Carlo lives are close to lognormal; a fit over the whole sample would follow
    the upper tail and misplace B_x. Returns (eta, beta) in the unit of t.
    """
    t   = np.asarray(t, float)
    t   = t[np.isfinite(t) & (t > 0)]
    eta = np.percentile(t, 100.0 * (1.0 - np.exp(-1.0)))
    bx  = np.percentile(t, x)
    beta = np.log(-np.log(1.0 - x / 100.0)) / np.log(bx / eta)
    return eta, beta


def reliability(t, eta, beta, n=1):
    """
    R(t) = exp(-n (t/eta)^beta): one can (n = 1) or n identical cans in series,
    i.e. 1 - (1 - F)^n.                                                       [Nov] Eq. (8)-(9)
    t and eta in the same unit.
    """
    return np.exp(-n * (np.asarray(t, float) / eta) ** beta)


def b_life(eta, beta, x=B_PERCENT, n=1):
    """B_x lifetime: time at which x % of the cans (or of the n-can banks) have failed."""
    return eta * n ** (-1.0 / beta) * (-np.log(1.0 - x / 100.0)) ** (1.0 / beta)


def reliability_point(T_hs, V_ratio, life_years, m):
    """Weibull parameters and B_x lifetimes of one can and of the bank at one case."""
    life_y = mc_lives_hours(T_hs, V_ratio, m) / HOURS_PER_YEAR
    eta, beta = weibull_fit(life_y)
    bx = f"B{B_PERCENT:g}"
    q_bank = 100.0 * (1.0 - (1.0 - B_PERCENT / 100.0) ** (1.0 / N_CANS))   # one can's % at the bank's B_x
    out = {
        "MC eta [years]": eta,
        "MC beta [-]": beta,
        f"MC {bx} [years]": b_life(eta, beta),
        "MC life 5 % [years]": np.percentile(life_y, 5.0),
        "MC life median [years]": np.percentile(life_y, 50.0),
        "MC life 95 % [years]": np.percentile(life_y, 95.0),
        f"MC eta bank of {N_CANS} [years]": eta * N_CANS ** (-1.0 / beta),          # [Mad] Eq. (19)
        f"MC {bx} bank of {N_CANS} [years]": b_life(eta, beta, n=N_CANS),
        f"MC {bx} bank of {N_CANS} from samples [years]": np.percentile(life_y, q_bank),   # check of the fit
        f"Ref {bx} bank, beta {BETA_REF:g} [years]": b_life(life_years, BETA_REF, n=N_CANS),
    }
    for b in BETA_FILM:
        out[f"Ref {bx} bank, beta {b:g} [years]"] = b_life(life_years, b, n=N_CANS)
    return out


def print_reliability_inputs(m):
    print(f"  Reliability (Monte Carlo)    static parameters [Nov], {MC_RUNS} samples, seed {MC_SEED}, "
          f"normal, sigma = {MC_SIGMA*100:g} % on: hot-spot rise, L0 = {m['L0']:.4g} h, "
          f"Ea = {m['Ea']:.3f} eV, n = {m['n']:.2f}; voltage not varied")
    print(f"                               Weibull through the 63.2 % and B{B_PERCENT:g} points [Mad]; "
          f"bank = {N_CANS} cans in series")
    print(f"  Reference                    deterministic life = eta, beta = {BETA_REF:g} [Zhou20]; "
          f"film range beta = {BETA_FILM[0]:g} ... {BETA_FILM[1]:g} [Gal]")


def print_reliability(df):
    """Compact reliability table: one row per case."""
    bx = f"B{B_PERCENT:g}"
    bank = f"bank of {N_CANS}"
    tab = pd.DataFrame({
        "life [y]": df["Life to 3 % [years]"],
        "MC eta [y]": df["MC eta [years]"],
        "MC beta": df["MC beta [-]"],
        f"MC {bx} [y]": df[f"MC {bx} [years]"],
        f"MC {bx} bank [y]": df[f"MC {bx} {bank} [years]"],
        f"{bx} bank b={BETA_REF:g} [y]": df[f"Ref {bx} bank, beta {BETA_REF:g} [years]"],
        **{f"{bx} bank b={b:g} [y]": df[f"Ref {bx} bank, beta {b:g} [years]"] for b in BETA_FILM},
    }, index=df.index)
    print(f"\nCapacitor reliability (Monte Carlo, sigma = {MC_SIGMA*100:g} %; bank = {N_CANS} cans in series; "
          f"reference: life = eta with beta from tests)")
    print(tab.apply(lambda col: col.map(fmt)).to_string())
    ratio = df[f"MC {bx} {bank} [years]"] / df[f"MC {bx} {bank} from samples [years]"] - 1.0
    print(f"  Bank {bx}, Weibull vs samples: {ratio.min()*100:+.1f} ... {ratio.max()*100:+.1f} % "
          f"(negative = Weibull conservative)")
    print(f"  MC beta range {df['MC beta [-]'].min():.2f} ... {df['MC beta [-]'].max():.2f}: stress scatter only; "
          f"tested values {BETA_FILM[0]:g} ... {BETA_FILM[1]:g} (film) and {BETA_REF:g} [Zhou20]")


# =====================================================================
# 4. Run directly: evaluate RUN_FOLDER
# =====================================================================

if __name__ == "__main__":
    evaluate_run()