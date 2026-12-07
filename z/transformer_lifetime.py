"""
transformer_lifetime.py

Steady-state lifetime of the 1 MVA distribution transformer under the current
spectrum simulated in PLECS, for every case of a run. Works for any sweep:
the cases are read from results.parquet of the run folder, and the inputs that
differ between the cases are printed with the results.

Chain (one value per case):
    spectrum of ig_LV  ->  harmonic loss factors (Annex C weighting)  ->  load loss
                       ->  top-oil rise  ->  hot-spot gradient  ->  hot spot
                       ->  ageing acceleration  ->  equivalent life

Run this file directly to evaluate RUN_FOLDER, or call evaluate_run(folder)
from another file (life_modelling_run_Q_sweep.py).

Sources:
    [C57.110] IEEE Std C57.110-2018   loss split (Eq. (1), (24), (25), Table 14),
                                      load loss (Eq. (19)), top oil (Eq. (18)),
                                      gradient (Eq. (20)-(21)), Annex C (Eq. (C.1)-(C.5))
    [C57.91]  IEEE Std C57.91-2011    ageing acceleration (Eq. (2)), normal life 180 000 h,
                                      exponents (Table 4)
    [Siemens] Siemens AG, Planning data FITformer, Jun. 2020, 1000 kVA, 20/0.4 kV, Dyn5
    [GM]      Katoch, Hamacher, Pant, "Transformer Ageing under Compliant Kilohertz
              Emission from Inverters and Data Centres", IEEE PES GM 2027, Table I
"""

import os
import numpy as np
import pandas as pd
import plecs_inputs as inp      # only for the names of the model inputs


# =====================================================================
# 1. Inputs
# =====================================================================

# --- PLECS results ----------------------------------------------------
DATAFRAME_DIR = r"D:\drift2trafo\Dataframes"
RUN_FOLDER    = "fs_sweep_20.11.2026_XX.XX.XX"   # <-- used only when this file is run directly
CASES         = None                    # None = every case in the run; or a list of case names
SIGNAL        = "ig_LV_a"               # current entering the LV winding (star: line = winding current)
H_MIN         = 1                       # order 0 (dc from the initial magnetising flux) excluded
H_MAX         = 1000                    # highest order evaluated: 50 kHz at 50 Hz, same for every fs

# --- System -----------------------------------------------------------
F_1 = 50.0                              # [Hz] fundamental frequency of the PLECS model

# --- Transformer ratings and losses [Siemens] -------------------------
S_R    = 1e6                            # [VA] rated power
V_LV   = 400.0                          # [V]  rated LV line-to-line voltage
I_R    = S_R / (np.sqrt(3.0) * V_LV)    # [A]  rated LV current = 1443.4 A
P_LL_R = 7600.0                         # [W]  rated load loss at 75 °C
P_NL   = 693.0                          # [W]  no-load loss, kept constant (voltage harmonics not studied)

# --- Load-loss split [C57.110] ----------------------------------------
SIGMA      = 0.17                       # [-] total stray loss / rated load loss       [GM] Table I (assumed)
EDDY_SHARE = 0.50                       # [-] winding eddy share of the stray loss      [C57.110] Eq. (24), Table 14
                                        #     row >300 to <=1000 kVA: LV 40 %, HV 10 %, other stray 50 %
K_STR      = 0.8                        # [-] other-stray exponent h^0.8               [C57.110] 4.1.3

# --- Annex C eddy-loss weighting [C57.110] ----------------------------
RHO    = 2.1e-8                         # [Ohm m] copper at 75 °C                       [GM] Table I
D_COND = 2.5e-3                         # [m]   conductor thickness                    [GM] Table I (assumed)

# --- Eddy-loss concentration at the hot spot [C57.110] 6.2 ------------
EDDY_PEAK_FACTOR = 4.0                  # [-] peak / mean eddy density                  [C57.110] 6.2 e), F.4
LV_EDDY_FRACTION = 0.40 / 0.50          # [-] LV share of the winding eddy loss         [C57.110] Table 14
LV_SHARE_OF_P_R  = 0.5                  # [-] LV share of the I^2R loss                 [GM] (assumed)
C_HOTSPOT = EDDY_PEAK_FACTOR * LV_EDDY_FRACTION / LV_SHARE_OF_P_R   # = 6.4

# --- Thermal model (steady state, ONAN) -------------------------------
THETA_AMB  = 25.0                       # [°C] ambient                                  [GM] Table I
THETA_TO_R = 55.0                       # [K]  rated top-oil rise                       [C57.91], [GM]
THETA_G_R  = 25.0                       # [K]  rated hot-spot gradient (80 K - 55 K)    [C57.91], [GM]
X_OIL      = 0.8                        # [-]  top-oil exponent on the loss ratio       [C57.91] Table 4
Y_WDG      = 0.8                        # [-]  gradient exponent on the loss ratio      [C57.91] Table 4, [C57.110] Eq. (21)

# --- Ageing [C57.91] --------------------------------------------------
THETA_REF  = 110.0                      # [°C] reference hot spot, thermally upgraded paper
L_NORMAL_H = 180000.0                   # [h]  normal insulation life (20.5 years)
B_ARR      = 15000.0                    # [K]  Arrhenius constant, Eq. (2)
HOURS_PER_YEAR = 8760.0


# =====================================================================
# 2. Functions
# =====================================================================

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
    """Spectrum of SIGNAL for one case. Returns orders, RMS currents and the results row."""
    run_dir = os.path.join(DATAFRAME_DIR, run_folder)
    sp = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
    sp = sp[(sp["order"] >= H_MIN) & (sp["order"] <= H_MAX)].sort_values("order")

    h   = sp["order"].to_numpy(dtype=float)
    I_h = sp[SIGNAL].to_numpy(dtype=float) / np.sqrt(2.0)        # file holds peak values -> RMS

    if h[0] != 1 or len(h) != H_MAX - H_MIN + 1:
        raise ValueError(f"Spectrum of '{case}' does not cover orders {H_MIN}...{H_MAX} contiguously.")

    row = res[res["case"] == case].iloc[0]
    return h, I_h, row


def skin_depth(f, rho, mu_r=1.0):
    """delta = sqrt(rho / (pi f mu0 mu_r))                                   [C57.110] Annex C"""
    return np.sqrt(rho / (np.pi * f * 4e-7 * np.pi * mu_r))


def annex_c_F(xi):
    """F(xi) = (3/xi) (sinh xi - sin xi) / (cosh xi - cos xi)                [C57.110] Eq. (C.1)"""
    xi  = np.atleast_1d(np.asarray(xi, dtype=float))
    out = 3.0 / np.maximum(xi, 1e-300)                 # large-xi limit, exact beyond xi ~ 20
    small = xi < 1e-2
    out[small] = 1.0 - xi[small] ** 4 / 630.0          # Taylor series, avoids 0/0 for thin conductors
    m = (~small) & (xi < 20.0)
    x = xi[m]
    out[m] = 3.0 / x * (np.sinh(x) - np.sin(x)) / (np.cosh(x) - np.cos(x))
    return out


def annex_c_weighting(h, f=F_1, d=D_COND, rho=RHO):
    """w(h) = h^2 F(xi_1 sqrt h) / F(xi_1),  xi_1 = d / delta_1             [C57.110] Eq. (C.2), (C.5)"""
    h    = np.asarray(h, dtype=float)
    xi_1 = d / skin_depth(f, rho)
    return h ** 2 * annex_c_F(xi_1 * np.sqrt(h)) / annex_c_F(xi_1)[0]


def harmonic_loss_factor(I_h, weight):
    """F = sum I_h^2 w(h) / sum I_h^2                                      [C57.110] Eq. (10)-(15), (C.5)"""
    e = I_h ** 2
    return np.sum(e * weight) / np.sum(e)


def split_load_loss(P_LL_R=P_LL_R, sigma=SIGMA, eddy_share=EDDY_SHARE):
    """P_R, P_EC, P_OSL = (1 - sigma, eddy_share sigma, (1 - eddy_share) sigma) P_LL_R
                                                                            [C57.110] Eq. (1), (24), (25)"""
    P_TSL = sigma * P_LL_R
    return (1.0 - sigma) * P_LL_R, eddy_share * P_TSL, (1.0 - eddy_share) * P_TSL


def load_loss(I_RMS, F_HL, F_HL_STR, P_R, P_EC, P_OSL, I_R=I_R):
    """P_LL = (I_RMS / I_R)^2 [P_R + P_EC F_HL + P_OSL F_HL_STR]                [C57.110] Eq. (19)"""
    return (I_RMS / I_R) ** 2 * (P_R + P_EC * F_HL + P_OSL * F_HL_STR)


def top_oil_rise(P_LL, P_LL_R=P_LL_R, P_NL=P_NL, theta_TO_R=THETA_TO_R, x=X_OIL):
    """Theta_TO = Theta_TO_R [(P_LL + P_NL) / (P_LL_R + P_NL)]^x                [C57.110] Eq. (18)"""
    return theta_TO_R * ((P_LL + P_NL) / (P_LL_R + P_NL)) ** x


def hotspot_gradient(I_RMS, F_HL, P_R, P_EC, c=C_HOTSPOT, theta_g_R=THETA_G_R, y=Y_WDG, I_R=I_R):
    """Theta_g = Theta_g_R [(I_RMS/I_R)^2 (P_R + c P_EC F_HL) / (P_R + c P_EC)]^y
                                                                            [C57.110] Eq. (20)-(21)"""
    K2 = (I_RMS / I_R) ** 2
    return theta_g_R * (K2 * (P_R + c * P_EC * F_HL) / (P_R + c * P_EC)) ** y


def ageing_factor(theta_H, theta_ref=THETA_REF, B=B_ARR):
    """F_AA = exp(B / (Theta_ref + 273) - B / (Theta_H + 273))                  [C57.91] Eq. (2)"""
    return np.exp(B / (theta_ref + 273.0) - B / (theta_H + 273.0))


def assess(h, I_h):
    """Full chain for one spectrum. Returns a dictionary of every intermediate result."""
    w_annexC = annex_c_weighting(h)
    P_R, P_EC, P_OSL = split_load_loss()

    I_1      = I_h[h == 1][0]
    I_RMS    = np.sqrt(np.sum(I_h ** 2))
    THD      = 100.0 * np.sqrt(np.sum(I_h[h > 1] ** 2)) / I_1
    F_HL     = harmonic_loss_factor(I_h, w_annexC)
    F_HL_sq  = harmonic_loss_factor(I_h, h ** 2)          # square law, for comparison only
    F_HL_STR = harmonic_loss_factor(I_h, h ** K_STR)

    P_LL     = load_loss(I_RMS, F_HL, F_HL_STR, P_R, P_EC, P_OSL)
    theta_TO = top_oil_rise(P_LL)
    theta_g  = hotspot_gradient(I_RMS, F_HL, P_R, P_EC)
    theta_H  = THETA_AMB + theta_TO + theta_g
    F_AA     = ageing_factor(theta_H)
    life     = L_NORMAL_H / F_AA / HOURS_PER_YEAR

    return {
        "I_1 [A]": I_1, "I_RMS [A]": I_RMS, "I_RMS / I_R [-]": I_RMS / I_R, "THD to h_max [%]": THD,
        "F_HL Annex C [-]": F_HL, "F_HL square law [-]": F_HL_sq, "F_HL_STR [-]": F_HL_STR,
        "P_R [W]": P_R, "P_EC [W]": P_EC, "P_OSL [W]": P_OSL,
        "P_LL [W]": P_LL, "P_T [W]": P_LL + P_NL,
        "Theta_TO [K]": theta_TO, "Theta_g [K]": theta_g, "Theta_H [°C]": theta_H,
        "F_AA [-]": F_AA, "Life [years]": life,
    }


def self_test():
    """Reproduce numbers printed in the standards; stops the run if a formula is wrong."""
    out = {}

    faa = float(ageing_factor(105.0))                                         # [C57.91] Table 1
    out["F_AA(105 °C)          [C57.91 Tab. 1: 0.5957]"] = faa
    assert abs(faa - 0.5957) < 5e-4, faa

    TO = top_oil_rise(45782 - 4072, P_LL_R=35953 - 4072, P_NL=4072, theta_TO_R=47.2)   # [C57.110] 6.1.2
    out["Top-oil rise          [C57.110 ex.: 57.3 K]"] = TO
    assert abs(TO - 57.3) < 0.05, TO

    g = hotspot_gradient(np.sqrt(1.19), 6.53, P_R=1.0, P_EC=0.08, c=1.0,
                         theta_g_R=55.3 - 47.2, I_R=1.0)                      # [C57.110] Eq. (21) example
    out["Gradient              [C57.110 ex.: 12.3 K]"] = g
    assert abs(g - 12.3) < 0.06, g

    rho_60 = (9.4e-3) ** 2 * np.pi * 60 * 4e-7 * np.pi                       # delta = 9.4 mm at 60 Hz
    w = annex_c_weighting(np.array([5, 19]), f=60.0, d=11e-3, rho=rho_60)     # [C57.110] Table C.2
    out["Annex C w(5)          [Tab. C.2: 23.39]"] = float(w[0])
    out["Annex C w(19)         [Tab. C.2: 215.70]"] = float(w[1])
    assert abs(w[0] / 23.39 - 1) < 0.005 and abs(w[1] / 215.70 - 1) < 0.005, w

    print("\nSelf-test against published values")
    for k, v in out.items():
        print(f"  {k}  {v:.4f}")


def fmt(x):
    """Compact number format for the printout; text stays as it is."""
    if isinstance(x, (float, np.floating)):
        return f"{x:.6g}"
    return x


def print_inputs(run_folder, cases, varying):
    P_R, P_EC, P_OSL = split_load_loss()
    delta_1 = skin_depth(F_1, RHO)
    print("\nInputs")
    print(f"  Run folder                   {run_folder}")
    print(f"  Cases                        {len(cases)}: {', '.join(cases)}")
    print(f"  Inputs varied in this run    {', '.join(varying) if varying else 'none'}")
    print(f"  Signal / orders              {SIGNAL}, {H_MIN} ... {H_MAX}")
    print(f"  Rated current I_R            {I_R:10.1f} A")
    print(f"  P_LL_R / P_NL                {P_LL_R:10.0f} / {P_NL:.0f} W")
    print(f"  sigma / eddy share / c       {SIGMA:10.2f} / {EDDY_SHARE:.2f} / {C_HOTSPOT:.2f}")
    print(f"  P_R / P_EC / P_OSL           {P_R:10.1f} / {P_EC:.1f} / {P_OSL:.1f} W")
    print(f"  Skin depth at {F_1:.0f} Hz        {delta_1*1e3:10.2f} mm, d = {D_COND*1e3:.1f} mm, "
          f"xi_1 = {D_COND/delta_1:.3f}, h_c = {(delta_1/D_COND)**2:.1f}")
    print(f"  Ambient / Theta_TO_R / Theta_g_R  {THETA_AMB:.0f} °C / {THETA_TO_R:.0f} K / {THETA_G_R:.0f} K")
    print(f"  Theta_ref / L_normal         {THETA_REF:10.0f} °C / {L_NORMAL_H:.0f} h")


def evaluate_run(run_folder=RUN_FOLDER, cases=CASES, verbose=True, save=True, run_self_test=True):
    """
    Every case of one run folder, each with its own sine-only reference
    (its fundamental alone, no harmonics). Returns a DataFrame indexed by case;
    prints it and saves transformer_lifetime.parquet.
    """
    if run_self_test:
        self_test()

    res, case_list, varying = load_run(run_folder, cases)
    if verbose:
        print_inputs(run_folder, case_list, varying)

    rows, skipped = [], []
    for case in case_list:
        try:
            h, I_h, row = load_case(run_folder, case, res)
        except FileNotFoundError as e:
            skipped.append(f"{case} ({os.path.basename(e.filename)})")
            continue

        I_sine = np.where(h == 1, I_h, 0.0)
        full = assess(h, I_h)
        sine = assess(h, I_sine)

        rows.append({"case": case,
                     **{name: row[name] for name in varying},
                     **full,
                     "Theta_H sine only [°C]": sine["Theta_H [°C]"],
                     "Life sine only [years]": sine["Life [years]"],
                     "Life loss vs sine [%]": 100.0 * (1.0 - full["Life [years]"] / sine["Life [years]"])})

    if skipped:
        print("\nSkipped (file missing):", ", ".join(skipped))
    if not rows:
        raise RuntimeError(f"No case of {run_folder} could be evaluated.")

    df = pd.DataFrame(rows).set_index("case")

    if verbose:
        print("\nTransformer lifetime")
        print(df.T.apply(lambda col: col.map(fmt)).to_string())

        above = df[df["Theta_H [°C]"] > THETA_REF]
        print(f"\nHot spot above {THETA_REF:.0f} °C (ageing faster than normal):",
              "none" if above.empty else ", ".join(above.index))

    if save:
        out_file = os.path.join(DATAFRAME_DIR, run_folder, "transformer_lifetime.parquet")
        df.reset_index().to_parquet(out_file, index=False)
        if verbose:
            print(f"\nSaved to {out_file}")

    return df


# =====================================================================
# 3. Run directly: evaluate RUN_FOLDER
# =====================================================================

if __name__ == "__main__":
    evaluate_run()