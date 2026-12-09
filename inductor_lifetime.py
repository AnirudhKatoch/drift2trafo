"""
inductor_lifetime.py

Losses, hot spot and insulation life of the two LCL filter inductors (L1 inverter
side, L2 grid side) for every case of a PLECS run, following the loading and
ageing standards of dry-type transformers and reactors.

Chain (one value per case, per inductor):
    design (once)      scaled tape-wound core -> N, air gap, litz bundle, winding build,
                       mean turn length, Rdc, window height
    rated point        pf 1, rated current, rated spectrum (RATED_RUN / RATED_CASE):
                       the inductor is designed so that the hot spot there equals the
                       rated hottest-spot temperature of its insulation class       [C96] 6.1
    winding loss       per harmonic: Rdc(T) I_h^2 (1 + F_P), litz proximity factor    [Sul], [NS]
    core loss          iGSE with major/minor loop separation on B(t) from i(t)       [iGSE]
                       (per-harmonic Steinmetz kept as a comparison column)          [MA]
    hot-spot rise      dT_hs = dT_hs,r ((P_w + w P_c) / (P_w,r + w P_c,r))^m, m = 0.8
                                                                                     [C96] Eq. (2), [60076-11] 14.3.2
    resistance         winding loss re-evaluated at the hot-spot temperature until converged
                                                                                     [60076-11] Annex D, [C96] Eq. (4)
    life               t_life = a exp(b / T),  a, b from 180 000 h at the rated hot spot
                       and the halving interval of the insulation system             [C96] 6.2-6.4, Eq. (16)-(17)
    rating checks      fundamental current vs rated current                          [60076-6] 9.4.1
                       hot spot vs insulation class, B_peak vs B_sat, turn-to-turn voltage
    reliability        Monte Carlo (static parameters) on the hot-spot rise and the two     [Nov]
                       life constants, normal, sigma = MC_SIGMA -> lives of one inductor
                       -> Weibull fit (eta, beta) -> R(t) = exp(-(t/eta)^beta) of one
                       inductor and of the three in series, B10                            [Nov], [Mad]

Run this file directly to evaluate RUN_FOLDER, or call evaluate_run(folder)
from another file (life_modelling_run_*.py).

Sources:
    [C96]       IEEE Std C57.96-2013, Guide for Loading Dry-Type Distribution and Power Transformers
    [60076-11]  IEC 60076-11:2018, Dry-type transformers (14.3.2 rise scaling and combination, Annex D)
    [60076-6]   IEC 60076-6:2007, Reactors, clause 9 (filter reactors): 9.4 rating, 9.7.1 rise limits
    [Sul]       C. R. Sullivan, "Optimal choice for number of strands in a litz-wire transformer winding,"
                IEEE Trans. Power Electron., vol. 14, no. 2, pp. 283-291, 1999
    [NS]        X. Nan and C. R. Sullivan, "An improved calculation of proximity-effect loss in
                high-frequency windings of round conductors," IEEE PESC, 2003 (accuracy at low frequency)
    [iGSE]      K. Venkatachalam, C. R. Sullivan, T. Abdallah, H. Tacca, "Accurate prediction of ferrite
                core loss with nonsinusoidal waveforms using only Steinmetz parameters," IEEE COMPEL, 2002
    [MA]        S. Martin-Arroyo et al., Core losses analysis of the LCL filter inductor for SiC-based
                inverter, ICREPQ 2022 (per-harmonic Steinmetz, Metglas)
    [Core]      U.S. DOE NETL, METGLAS 2605-SA1 core datasheet, Rev. 0.1, 2018 (core 4216L1R-B, MK Magnetics):
                Table 1 dimensions, Table 2 Ae / Lm / kf, Table 5 Steinmetz (sine), Fig. 12 permeability
    [Mat]       Metglas Inc., Amorphous Alloys for Transformer Cores, 2011: density, saturation flux density
    [Wire]      Elektrisola, Enamelled Copper Wire - Manufacturing Programme and Technical Data, 2009
                (Amidester 200, 0.500 mm, grade 1: section, resistance, breakdown voltage, temperature index)
    [Kaz]       M. K. Kazimierczuk, High-Frequency Magnetic Components, 2nd ed., Wiley-IEEE Press, 2014
    [Nov]       M. Novak, A. Sangwongwanich, F. Blaabjerg, "Monte Carlo-based reliability estimation methods
                for power devices in power electronics systems," IEEE Open J. Power Electron., vol. 2,
                pp. 523-534, 2021 (MC with static parameters, normal variation, Weibull fit, Eq. (7)-(9))
    [Liu17]     Y. Liu et al., "LCL filter design of a 50-kW 60-kHz SiC inverter with size and thermal
                considerations for aerospace applications," IEEE Trans. Ind. Electron., vol. 64, no. 10,
                pp. 8321-8333, 2017 (continuous operating temperature of amorphous cores, 150 °C)
    [Mad]       V. Madonna et al., "System-level reliability assessment of short duty electric drives for
                aerospace," IEEE Trans. Transp. Electrific., vol. 7, no. 3, pp. 1888-1900, 2021
                (beta = 3 of magnet-wire insulation, series system Eq. (19))
"""

import os
import numpy as np
import pandas as pd
import plecs_inputs_controller as inp      # only for the names of the model inputs


# =====================================================================
# 1. Inputs
# =====================================================================

# --- PLECS results ----------------------------------------------------
DATAFRAME_DIR = r"D:\drift2trafo\Dataframes"
RUN_FOLDER    = "Q_sweep_21.11.2026_13.40.10"   # used only when this file is run directly
CASES         = None                    # None = every case in the run; or a list of case names
SIGNALS       = {"L1": "iL1_a",         # current through L1, phase A
                 "L2": "iL2_a"}         # current through L2, phase A
VOLTAGES      = {"L1": "VL1a",          # voltage across L1, phase A (turn-to-turn check)
                 "L2": "VL2a"}          # voltage across L2, phase A
H_MAX         = 300                    # highest order evaluated (15 kHz at 50 Hz)
F_GRID        = 50.0                    # [Hz] the waveform file holds one grid period
TIME_COLUMNS  = ("time", "Time", "t")   # used if present; otherwise uniform samples over 1/F_GRID

# --- Rated point: the design point of the inductors --------------------
# pf 1 at rated current (C = 1), with the spectrum PLECS gives there. Its losses define
# the rated hot-spot rise (IEC 60076-6 9.4.2: the filter reactor is rated for a spectrum).
# One fixed rated point for every run that life_modelling_run_*.py evaluates, so the
# inductors are the same physical design in the Q sweep, the C sweep and later the P-Q sweep.
RATED_RUN  = "Q_sweep_controller_28.11.2026_09.01.37"
RATED_CASE = "pf_1p00"                  # pf 1, rated S, C = 1

# --- Rating of the inverter --------------------------------------------
I_TOL       = 0.005                                 # [-]  current flagged above (1 + I_TOL) I_rated (rounding of the grid current)
S_RATED     = 1e6                                   # [VA]
V_LL        = 400.0                                 # [V]
I_RATED_RMS = S_RATED / (np.sqrt(3.0) * V_LL)       # [A]  1443.4 A, rated fundamental current   [60076-6] 9.4.1
I_RATED_PK  = np.sqrt(2.0) * I_RATED_RMS            # [A]  2041.3 A, design current for N and lg

# --- The two inductors ------------------------------------------------
INDUCTORS = {
    "L1": {"L": 43.55e-6, "CORE_SCALE": 2.5},       # [H] from the LCL design
    "L2": {"L": 7.38e-6,  "CORE_SCALE": 1.5},       # [H]
}

# --- Core material: Metglas 2605SA1 ----------------------------------
MU_0      = 4.0 * np.pi * 1e-7                      # [H/m]
K_STEIN   = 0.00336922369454695 * 7180.0            # [W/m^3] Steinmetz k (per kg before impregnation x density),
                                                    #         f in Hz, B in T                   [Core] Table 5
A_STEIN   = 1.30103359460677                        # [-]     Steinmetz alpha (frequency)       [Core] Table 5
B_STEIN   = 2.13595976775746                        # [-]     Steinmetz beta (flux density)     [Core] Table 5
B_SAT     = 1.56                                    # [T]     saturation                        [Mat]
B_MAX     = 0.7 * B_SAT                             # [T]     70 % design limit
MU_R      = 3000.0                                  # [-]     relative permeability             [Core] Fig. 12a
RHO_CORE  = 7180.0                                  # [kg/m^3]                                  [Mat]

CORE_REF = {"A": 180e-3,   # overall width                                            [Core] Table 1
            "B": 240e-3,   # overall height
            "D": 30e-3,    # depth (cast width)
            "E": 50e-3,    # build (thickness)
            "F": 80e-3,    # window width
            "G": 140e-3}   # window height = winding breadth along the leg
AE_REF   = 1230e-6         # [m^2] effective area = kf D E, kf = 0.82                  [Core] Table 2
LE_REF   = 583e-3          # [m]   mean magnetic path length                            [Core] Table 2

# --- Winding: litz bundle of 0.500 mm Amidester 200 strands -------------
J_MAX      = 4e6                                    # [A/m^2] 4 A/mm^2, naturally cooled practice
D_STRAND   = 0.500e-3                               # [m]     bare strand diameter              [Wire] p. 4
A_STRAND   = np.pi * D_STRAND ** 2 / 4.0            # [m^2]   0.19635 mm^2
RHO_CU_20  = 0.08706 * A_STRAND                     # [Ohm m] 1.709e-8, from 0.08706 Ohm/m nominal at 20 °C [Wire] p. 5
T_K_CU     = 235.0                                  # [°C]    copper temperature constant       [60076-11] Annex D
KU_MAX     = 0.5                                    # [-]     maximum window utilisation        [Kaz] Ch. 10
K_CU       = 0.4                                    # [-]     copper fraction of the winding cross-section (litz) [ASSUMED]
K_FIELD    = 1.0                                    # [-]     field factor of the 1-D winding field [Sul]
V_BD       = 2400.0                                 # [V]     minimum breakdown voltage, grade 1, 20 °C [Wire] p. 5

# --- Thermal: loading guide -------------------------------------------
INS_CLASS     = 180.0                               # [°C] thermal class of the insulation system   [ASSUMED]
THETA_HS_RATED = INS_CLASS - 10.0                   # [°C] rated hottest spot, 20-year normal life  [C96] 6.1
T_AMB_DESIGN  = 40.0                                # [°C] cooling air at which the rated point reaches THETA_HS_RATED
                                                    #      (cabinet air never above 40 °C)          [IEC 60076-1] 4.2 f)
T_AMB         = 40.0                                # [°C] cooling air in operation                 [ASSUMED]
M_EXP         = 0.8                                 # [-]  rise ~ loss^0.8, self-cooled             [C96] Eq. (2); [60076-11] 14.3.2
W_CORE        = 1.0                                 # [-]  weight of core loss in the winding hot spot (1 = same air path) [ASSUMED]

# --- Core temperature check (flag only, the run is never stopped) -------
# One-node estimate: T_core = T_AMB + P_c / (H_CORE A_core,exposed). Natural convection only
# (radiation neglected) and both legs taken as covered by winding: both make the estimate high.
T_CORE_MAX    = 150.0                               # [°C] continuous limit of amorphous cores        [Liu17]
H_CORE        = 10.0                                 # [W/m^2K] natural convection, no radiation          [ASSUMED]
WOUND_LEGS    = 1                                   # [-]  legs whose surface the winding covers         [ASSUMED]
RED, END      = "\033[91m", "\033[0m"               # red console text

# --- Ageing: Arrhenius constants of the loading guide -----------------
LIFE_NORMAL_H = 180000.0                            # [h]  normal life at the rated hot spot (~20.5 y) [C96] 6.2 c)
HALVING_K     = 10.0                                # [K]  life halves per 10 K (resin-encapsulated);
                                                    #      6 K for solid-cast                          [C96] 6.2 a)
HOURS_PER_YEAR = 8760.0
K_B_EV         = 8.617333e-5                        # [eV/K] only to report the equivalent activation energy

# --- Reliability: Monte Carlo (section 8) -------------------------------
MONTE_CARLO   = True                                # add the reliability columns to every case
MC_SIGMA      = 0.05                                # [-]  standard deviation, relative, of the three varied
                                                    #      parameters (1 / 5 / 10 % in [Nov]); 5 % gives
                                                    #      beta close to 3 of magnet-wire insulation [Mad]
MC_RUNS       = 10000                               # [-]  samples per inductor and case          [Nov] Sec. VI
MC_SEED       = 1                                   # [-]  same random numbers for every case (common random numbers)
N_PER_GROUP   = 3                                   # [-]  inductors of one kind in series (one per phase)
B_PERCENT     = 10.0                                # [%]  B_x lifetime reported (B10)
BETA_TESTED   = 3.0                                 # [-]  Weibull shape measured on magnet-wire coils [Mad] Table II

class MissingSignal(KeyError):
    """An inductor current is not in the spectra of the run."""

# =====================================================================
# 2. Functions: design (once per inductor)
# =====================================================================

def core_geometry(scale):
    """Core scaled in all dimensions by `scale`: Ae and le from the datasheet, Ve, exposed surface.  [Core] Tables 1-2"""
    g = {key: val * scale for key, val in CORE_REF.items()}
    Ae = AE_REF * scale ** 2
    le = LE_REF * scale
    Ve = Ae * le
    A_surface = (2 * (g["A"] + g["B"]) * g["D"] + 2 * (g["F"] + g["G"]) * g["D"]
                 + 2 * (g["A"] * g["B"] - g["F"] * g["G"]))
    return g, Ae, le, Ve, A_surface


def core_exposed_surface(g, A_surface):
    """Core surface left free by the winding: the leg perimeter 2(D+E) over the height G per wound leg."""
    return A_surface - WOUND_LEGS * 2 * (g["D"] + g["E"]) * g["G"]


def design_inductor(name, L, scale):
    """Turns, air gap and litz bundle of one inductor, sized at the rated peak current."""
    g, Ae, le, Ve, A_surface = core_geometry(scale)

    N  = int(np.ceil(L * I_RATED_PK / (B_MAX * Ae)))                 # N >= L I_pk / (B_max Ae)      [Kaz] Ch. 2
    lg = MU_0 * N ** 2 * Ae / L - le / MU_R                          # lg = mu0 N^2 Ae / L - le/mu_r  [Kaz] Ch. 2
    B_pk = MU_0 * N * I_RATED_PK / (lg + le / MU_R)

    n_str  = int(np.ceil(I_RATED_RMS / J_MAX / A_STRAND))            # strands per litz bundle
    A_wire = n_str * A_STRAND
    ku     = N * A_wire / (g["F"] * g["G"])                          # window utilisation            [Kaz] Ch. 10
    t_w    = N * A_wire / (K_CU * g["G"])                            # radial build of the winding
    l_turn = 2 * (g["D"] + g["E"]) + np.pi * t_w                     # mean turn length
    Rdc_20 = RHO_CU_20 * N * l_turn / A_wire                         # dc resistance at 20 °C

    problems = []
    if B_pk >= B_MAX:
        problems.append(f"B_peak {B_pk:.3f} T >= B_max {B_MAX:.3f} T")
    if lg <= 0:
        problems.append(f"air gap {lg*1e3:.2f} mm <= 0 (core too large)")
    elif lg / le > 0.10:
        problems.append(f"air gap ratio lg/le {lg/le*100:.1f}% > 10% (core too small)")
    if ku > KU_MAX:
        problems.append(f"window utilisation {ku:.3f} > {KU_MAX} (winding does not fit)")
    if t_w > g["F"]:
        problems.append(f"winding build {t_w*1e3:.1f} mm > window width {g['F']*1e3:.0f} mm")
    if problems:
        raise ValueError(f"{name} design check failed at CORE_SCALE = {scale}: " + "; ".join(problems))

    return {"name": name, "L": L, "scale": scale, "N": N, "lg": lg, "Ae": Ae, "le": le, "Ve": Ve,
            "A_surface": A_surface, "A_core_exposed": core_exposed_surface(g, A_surface), "B_pk_design": B_pk, "n_str": n_str, "A_wire": A_wire, "ku": ku,
            "t_w": t_w, "l_turn": l_turn, "Rdc_20": Rdc_20, "b_w": g["G"], "mass": Ve * RHO_CORE}

def design_all():
    return {name: design_inductor(name, spec["L"], spec["CORE_SCALE"]) for name, spec in INDUCTORS.items()}

# =====================================================================
# 3. Functions: winding loss                                              [Sul], [NS]
# =====================================================================

def rho_cu(theta):
    """Copper resistivity at theta [°C]: R ~ (T_K + theta).                              [60076-11] Annex D"""
    return RHO_CU_20 * (T_K_CU + theta) / (T_K_CU + 20.0)


def skin_depth(f, rho):
    return np.sqrt(rho / (np.pi * f * MU_0))


def winding_loss(I_h, f, d, theta):
    """
    Winding loss per harmonic at conductor temperature theta:
        P_w = sum Rdc(T) I_h^2 (1 + F_P(h)),   F_P(h) = (pi n N)^2 d^6 / (192 delta_h^4 b^2)
    The litz winding acts as N n turns of one strand in a 1-D field (twisted bundle).     [Sul] Eq. (2)
    Valid while the strand is thinner than the skin depth; above that it overestimates
    the proximity loss (conservative). Strand skin effect neglected (d < delta).          [Sul], [NS]
    Returns (P_dc, P_prox) [W].
    """
    Rdc   = d["Rdc_20"] * (T_K_CU + theta) / (T_K_CU + 20.0)
    delta = skin_depth(np.maximum(f, 1e-9), rho_cu(theta))
    F_P   = (np.pi * d["n_str"] * d["N"]) ** 2 * D_STRAND ** 6 / (192.0 * delta ** 4 * d["b_w"] ** 2) * K_FIELD
    P_dc  = np.sum(Rdc * I_h ** 2)
    P_px  = np.sum(Rdc * I_h ** 2 * F_P)
    return P_dc, P_px


def strand_limit_frequency(theta):
    """Frequency at which the skin depth falls to the strand diameter (validity of F_P)."""
    return rho_cu(theta) / (np.pi * MU_0 * D_STRAND ** 2)

# =====================================================================
# 4. Functions: core loss                                                 [iGSE], [MA]
# =====================================================================

def _igse_ki():
    """k_i = k / ((2 pi)^(alpha-1) int_0^2pi |cos t|^alpha 2^(beta-alpha) dt)               [iGSE] Eq. (10)"""
    th = np.linspace(0.0, 2.0 * np.pi, 200000, endpoint=False)
    integral = 2.0 * np.pi * np.mean(np.abs(np.cos(th)) ** A_STEIN) * 2.0 ** (B_STEIN - A_STEIN)
    return K_STEIN / ((2.0 * np.pi) ** (A_STEIN - 1.0) * integral)


KI_IGSE = _igse_ki()


def _monotone_pass(t, b):
    """
    One rising section (from the minimum to the maximum of a loop). Points that turn
    back form a minor loop, closed where the waveform crosses the level it left;
    the major loop continues from that crossing.                       [iGSE] Section II-B
    Returns the major-loop segments (db, dt) and the closed minor loops (t, b).
    """
    maj_db, maj_dt, minors = [], [], []
    ct, cb = t[0], b[0]
    i, n = 1, len(b)
    while i < n:
        if b[i] >= cb:
            maj_db.append(b[i] - cb)
            maj_dt.append(t[i] - ct)
            ct, cb = t[i], b[i]
            i += 1
        else:
            level = cb
            lt, lb = [ct], [cb]
            while i < n and b[i] < level:
                lt.append(t[i])
                lb.append(b[i])
                i += 1
            if i == n:                                   # numerical safety; not reached for a closed loop
                lt.append(t[-1])
                lb.append(level)
                minors.append((np.array(lt), np.array(lb)))
                break
            t1, b1, t2, b2 = lt[-1], lb[-1], t[i], b[i]
            tc = t1 + (level - b1) / (b2 - b1) * (t2 - t1)
            lt.append(tc)
            lb.append(level)
            minors.append((np.array(lt), np.array(lb)))
            ct, cb = tc, level
    return maj_db, maj_dt, minors


def split_loops(t, b, period):
    """
    Major and minor loops of a periodic flux waveform, any depth of nesting.  [iGSE] Section II-B
    t, b: samples of one period (open; the last sample connects to the first after `period`).
    Returns a list of (peak-to-peak dB of the loop, |db| per segment, dt per segment).
    """
    loops = []
    stack = [(np.asarray(t, float), np.asarray(b, float), float(period))]
    while stack:
        t, b, T = stack.pop()
        if len(b) < 2 or T <= 0.0:
            continue
        i0 = int(np.argmin(b))
        tt = np.concatenate([t[i0:], t[:i0] + T, [t[i0] + T]])
        bb = np.concatenate([b[i0:], b[:i0], [b[i0]]])
        im = int(np.argmax(bb))
        seg_db, seg_dt = [], []
        for part_t, part_b, sign in ((tt[:im + 1], bb[:im + 1], 1.0), (tt[im:], -bb[im:], -1.0)):
            mdb, mdt, minors = _monotone_pass(part_t, part_b)
            seg_db.extend(mdb)
            seg_dt.extend(mdt)
            for lt, lb in minors:
                stack.append((lt[:-1], sign * lb[:-1], lt[-1] - lt[0]))
        loops.append((bb[im] - bb[0], np.abs(np.array(seg_db)), np.array(seg_dt)))
    return loops


def core_loss_igse(b, t, T, Ve):
    """
    P = Ve / T sum_loops k_i dB^(beta-alpha) sum_segments |db|^alpha dt^(1-alpha)
    (piecewise-linear form of the iGSE, each loop with its own peak-to-peak dB).  [iGSE] Eq. (9), (11), (13)
    b: flux density samples of one period, t: their times, T: the period.
    """
    energy = 0.0
    for dB, db, dt in split_loops(t, b, T):
        ok = (db > 0.0) & (dt > 0.0)
        if dB > 0.0 and np.any(ok):
            energy += KI_IGSE * dB ** (B_STEIN - A_STEIN) * np.sum(db[ok] ** A_STEIN * dt[ok] ** (1.0 - A_STEIN))
    return energy / T * Ve


def core_loss_per_harmonic(B_h, f, Ve):
    """Steinmetz evaluated at every harmonic and summed.                                    [MA] Eq. (8)"""
    return K_STEIN * f ** A_STEIN * B_h ** B_STEIN * Ve


# =====================================================================
# 5. Functions: hot spot and life                           [C96], [60076-11], [60076-6]
# =====================================================================

def arrhenius_constants():
    """
    ln(a) and b of t_life = a exp(b/T) [h, K]: 180 000 h at the rated hot spot and
    90 000 h at HALVING_K above it.                                            [C96] 6.4, Eq. (19)-(22)
    """
    T1 = THETA_HS_RATED + 273.15
    T2 = T1 + HALVING_K
    b  = np.log(2.0) / (1.0 / T1 - 1.0 / T2)
    ln_a = np.log(LIFE_NORMAL_H) - b / T1
    return ln_a, b


LN_A, B_ARR = arrhenius_constants()
DT_HS_RATED = THETA_HS_RATED - T_AMB_DESIGN          # rated hot-spot rise over the cooling air [K]


def life_hours(theta_hs):
    """t_life = exp(ln a + b / T), T in K.                                              [C96] Eq. (17)"""
    return np.exp(LN_A + B_ARR / (theta_hs + 273.15))


def hot_spot_rise(P_w, P_c, ref):
    """dT_hs = dT_hs,r (P_eq / P_eq,r)^m with P_eq = P_w + w P_c.
    For m = K1 = 0.8 this is also the 60076-11 combination of winding and core rises.  [C96] Eq. (2); [60076-11] 14.3.2"""
    return DT_HS_RATED * ((P_w + W_CORE * P_c) / ref["P_eq"]) ** M_EXP


def core_temperature(P_c, d, t_amb=None):
    """One-node core temperature: T_AMB + P_c / (H_CORE A_core,exposed). Estimate for the 150 °C flag only."""
    t_amb = T_AMB if t_amb is None else t_amb
    return t_amb + P_c / (H_CORE * d["A_core_exposed"])


def thermal_point(I_h, f, P_c, d, ref, t_amb=None):
    """Hot spot with the winding loss at the hot-spot temperature, iterated.          [60076-11] Annex D"""
    t_amb = T_AMB if t_amb is None else t_amb
    theta = THETA_HS_RATED
    for _ in range(200):
        P_dc, P_px = winding_loss(I_h, f, d, theta)
        new = t_amb + hot_spot_rise(P_dc + P_px, P_c, ref)
        if abs(new - theta) < 1e-4:
            theta = new
            break
        theta = 0.5 * (theta + new)
    else:
        raise RuntimeError(f"{d['name']}: hot spot did not converge (thermal runaway?)")
    P_dc, P_px = winding_loss(I_h, f, d, theta)
    return theta, P_dc, P_px


# =====================================================================
# 6. Functions: one operating point
# =====================================================================

def waveform_time(wf):
    """Sample times of the waveform file and its period (one grid period)."""
    for col in TIME_COLUMNS:
        if col in wf.columns:
            t = wf[col].to_numpy(float)
            return t - t[0], 1.0 / F_GRID
    return None, 1.0 / F_GRID


def spectrum(sp, sig, fundamental_only=False):
    h   = sp["order"].to_numpy(float)
    f   = sp["freq_Hz"].to_numpy(float)
    Ipk = sp[sig].to_numpy(float)
    if fundamental_only:
        Ipk = np.where(h == 1, Ipk, 0.0)
    return h, f, Ipk


def losses(sp, wf, sig, d, fundamental_only=False):
    """Core losses (iGSE and per-harmonic Steinmetz) and the spectrum of one inductor."""
    h, f, Ipk = spectrum(sp, sig, fundamental_only)
    I_h    = Ipk / np.sqrt(2.0)
    reluct = d["lg"] + d["le"] / MU_R
    B_h    = MU_0 * d["N"] * Ipk / reluct
    P_c_h  = core_loss_per_harmonic(B_h, f, d["Ve"])

    if not fundamental_only and sig in wf.columns:
        i_t = wf[sig].to_numpy(float)
        t, T = waveform_time(wf)
        if t is None:
            t = np.arange(len(i_t)) * T / len(i_t)
        keep = t < T - 0.5 * np.median(np.diff(t))           # drop the end point that repeats the first
        t, i_t = t[keep], i_t[keep]
        b_t = MU_0 * d["N"] * i_t / reluct                   # B(t) of the gapped core, linear
        P_c = core_loss_igse(b_t, t, T, d["Ve"])
        method = "iGSE"
    else:
        P_c    = np.sum(P_c_h)                       # a pure sine: iGSE = Steinmetz
        method = "Steinmetz (fundamental)" if fundamental_only else "Steinmetz per harmonic (no waveform)"
    return {"h": h, "f": f, "Ipk": Ipk, "I_h": I_h, "B_h": B_h, "reluct": reluct,
            "P_c": P_c, "P_c_harm": np.sum(P_c_h), "P_c_fund": P_c_h[h == 1][0], "method": method}


def rated_reference(designs, run):
    """
    Losses at the rated point (RATED_CASE), evaluated at the rated hot spot. They define
    the rated hot-spot rise DT_HS_RATED: the inductor is designed to reach THETA_HS_RATED
    there at T_AMB_DESIGN.                                                       [C96] 6.1; [60076-6] 9.4.2
    """
    res = pd.read_parquet(os.path.join(DATAFRAME_DIR, run, "results.parquet"))
    if RATED_CASE not in set(res["case"]):
        raise ValueError(f"Rated case {RATED_CASE} is not in {run}. Set RATED_RUN / RATED_CASE.")
    sp, wf, _ = load_case(run, RATED_CASE, res)
    ref = {}
    for name, d in designs.items():
        lo = losses(sp, wf, SIGNALS[name], d)
        P_dc, P_px = winding_loss(lo["I_h"], lo["f"], d, THETA_HS_RATED)
        P_w = P_dc + P_px
        ref[name] = {"run": run, "case": RATED_CASE, "P_w": P_w, "P_dc": P_dc, "P_px": P_px,
                     "P_c": lo["P_c"], "P_c_harm": lo["P_c_harm"], "P_eq": P_w + W_CORE * lo["P_c"],
                     "I_1": lo["I_h"][lo["h"] == 1][0],
                     "h_required": (P_w + lo["P_c"]) / (d["A_surface"] * DT_HS_RATED)}
    return ref


def assess(sp, wf, sig, d, ref, vsig=None, fundamental_only=False):
    """Losses, flux, hot spot, ratings and life of ONE inductor at one operating point."""
    lo = losses(sp, wf, sig, d, fundamental_only)
    h, I_h = lo["h"], lo["I_h"]
    I_rms = np.sqrt(np.sum(I_h ** 2))
    I_1   = I_h[h == 1][0]
    I_rip = np.sqrt(np.sum(I_h[h > 1] ** 2))

    theta, P_dc, P_px = thermal_point(I_h, lo["f"], lo["P_c"], d, ref)
    P_w = P_dc + P_px
    P   = P_w + lo["P_c"]
    L_eq = np.sqrt((P_w + W_CORE * lo["P_c"]) / ref["P_eq"])            # equivalent load [pu]   [C96] Eq. (2); [60076-6] 9.7.1
    t_h  = life_hours(theta)
    T_core = core_temperature(lo["P_c"], d)

    if fundamental_only or sig not in wf.columns:
        I_pk_wave = np.sum(lo["Ipk"])
    else:
        I_pk_wave = np.max(np.abs(wf[sig].to_numpy(float)))
    B_pk = MU_0 * d["N"] * I_pk_wave / lo["reluct"]

    if vsig is not None and vsig in wf.columns and not fundamental_only:
        V_turn = np.max(np.abs(wf[vsig].to_numpy(float))) / d["N"]
    else:
        V_turn = np.nan

    return {
        "I_RMS [A]": I_rms,
        "  fundamental [A]": I_1,
        "  ripple [A]": I_rip,
        "I_1 / I_rated [-]": I_1 / I_RATED_RMS,
        "I_peak [A]": I_pk_wave,
        "B_peak [T]": B_pk,
        "B_peak / B_sat [-]": B_pk / B_SAT,
        "V_turn peak [V]": V_turn,
        "V_turn / V_bd [-]": V_turn / V_BD,
        "P_winding dc [W]": P_dc,
        "P_winding proximity [W]": P_px,
        "P_winding [W]": P_w,
        "P_core [W]": lo["P_c"],
        "P_core per-harmonic Steinmetz [W]": lo["P_c_harm"],
        "  core loss above fundamental [%]": 100.0 * (1.0 - lo["P_c_fund"] / lo["P_c"]) if lo["P_c"] > 0 else 0.0,
        "P_total [W]": P,
        "L_eq [pu]": L_eq,
        "hot-spot rise [K]": theta - T_AMB,
        "T_hs [°C]": theta,
        "T_hs margin to class [K]": INS_CLASS - theta,
        "T_core estimate [°C]": T_core,
        "T_core margin to limit [K]": T_CORE_MAX - T_core,
        "Ageing factor [-]": LIFE_NORMAL_H / t_h,
        "Life [years]": t_h / HOURS_PER_YEAR,
    }


# =====================================================================
# 7. Functions: run folders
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
    """Spectra (orders 1 ... H_MAX), waveforms and results row of one case."""
    run_dir = os.path.join(DATAFRAME_DIR, run_folder)
    for name in (f"spectra_{case}.parquet", f"waveforms_{case}.parquet"):
        if not os.path.isfile(os.path.join(run_dir, name)):
            raise FileNotFoundError(name)
    sp  = pd.read_parquet(os.path.join(run_dir, f"spectra_{case}.parquet"))
    wf  = pd.read_parquet(os.path.join(run_dir, f"waveforms_{case}.parquet"))
    absent = [s for s in SIGNALS.values() if s not in sp.columns]
    if absent:
        raise MissingSignal(f"{absent} not in the spectra of {run_folder}. "
                            f"Available: {[c for c in sp.columns if c not in ('order', 'freq_Hz')]}")
    sp  = sp[(sp["order"] >= 1) & (sp["order"] <= H_MAX)].sort_values("order")
    row = res[res["case"] == case].iloc[0]
    return sp, wf, row


def fmt(x):
    """Compact number format for the printout; text stays as it is."""
    if isinstance(x, (float, np.floating)):
        return f"{x:.5g}"
    return x


def print_design(designs, ref):
    print(f"\nInductor design (sized at the rated peak current {I_RATED_PK:.0f} A)")
    rows = {
        "L [uH]": lambda n, d: d["L"] * 1e6,
        "core scale [-]": lambda n, d: d["scale"],
        "turns N [-]": lambda n, d: d["N"],
        "air gap lg [mm]": lambda n, d: d["lg"] * 1e3,
        "lg / le [%]": lambda n, d: d["lg"] / d["le"] * 100,
        "le / (mu_r lg) [%]": lambda n, d: d["le"] / MU_R / d["lg"] * 100,
        "B_peak at rated [T]": lambda n, d: d["B_pk_design"],
        "Ae [cm2]": lambda n, d: d["Ae"] * 1e4,
        "le [mm]": lambda n, d: d["le"] * 1e3,
        "core mass [kg]": lambda n, d: d["mass"],
        "litz strands (0.5 mm) [-]": lambda n, d: d["n_str"],
        "window utilisation [-]": lambda n, d: d["ku"],
        "winding breadth b [mm]": lambda n, d: d["b_w"] * 1e3,
        "winding build t_w [mm]": lambda n, d: d["t_w"] * 1e3,
        "mean turn length [mm]": lambda n, d: d["l_turn"] * 1e3,
        "Rdc at 20 °C [mOhm]": lambda n, d: d["Rdc_20"] * 1e3,
        "rated P_winding [W]": lambda n, d: ref[n]["P_w"],
        "  of which proximity [W]": lambda n, d: ref[n]["P_px"],
        "rated P_core iGSE [W]": lambda n, d: ref[n]["P_c"],
        "rated P_core per-harmonic [W]": lambda n, d: ref[n]["P_c_harm"],
        "rated fundamental [A]": lambda n, d: ref[n]["I_1"],
        "needed h on core surface [W/m2K]": lambda n, d: ref[n]["h_required"],
        "exposed core surface [m2]": lambda n, d: d["A_core_exposed"],
        "rated T_core estimate [°C]": lambda n, d: core_temperature(ref[n]["P_c"], d),
        f"P_core allowed for {T_CORE_MAX:.0f} °C [W]": lambda n, d: H_CORE * d["A_core_exposed"] * (T_CORE_MAX - T_AMB),
    }
    tab = pd.DataFrame({n: {k: fn(n, d) for k, fn in rows.items()} for n, d in designs.items()})
    print(tab.apply(lambda col: col.map(fmt)).to_string())
    r = next(iter(ref.values()))
    print(f"  Rated point          {r['run']} / {r['case']}")
    print(f"  Insulation class     {INS_CLASS:.0f} °C, rated hot spot {THETA_HS_RATED:.0f} °C [C96 6.1], "
          f"reached at {T_AMB_DESIGN:.0f} °C cooling air -> rated rise {DT_HS_RATED:.0f} K")
    print(f"  Rise scaling         (P_w + {W_CORE:g} P_c)^{M_EXP:g}  [C96 Eq. (2), 60076-11 14.3.2]")
    print(f"  Ageing               {LIFE_NORMAL_H:.0f} h at {THETA_HS_RATED:.0f} °C, halving {HALVING_K:g} K: "
          f"ln(a) = {LN_A:.3f}, b = {B_ARR:.0f} K (equivalent Ea = {B_ARR * K_B_EV:.2f} eV)")
    print(f"  Operating air        {T_AMB:.0f} °C")
    print(f"  Winding model valid  strand thinner than skin depth up to "
          f"{strand_limit_frequency(20.0)/1e3:.1f} kHz (20 °C) / {strand_limit_frequency(THETA_HS_RATED)/1e3:.1f} kHz "
          f"({THETA_HS_RATED:.0f} °C); conservative above")
    print(f"  Copper               rho_20 = {RHO_CU_20*1e9:.2f} nOhm m [Wire], T_k = {T_K_CU:.0f} °C [60076-11 Annex D]")
    print(f"  Core temperature     estimate T_amb + P_c / (h A_exposed), h = {H_CORE:g} W/m2K (natural convection, "
          f"no radiation), {WOUND_LEGS} wound leg(s); flagged above {T_CORE_MAX:.0f} °C [Liu17]")


_REF_CACHE = {}


def evaluate_run(run_folder=RUN_FOLDER, cases=CASES, verbose=True, save=True, rated_run=None):
    """
    Both inductors for every case of one run folder, each with its own
    fundamental-only reference. Returns a DataFrame indexed by case with columns
    'L1 <quantity>' and 'L2 <quantity>'; prints it and saves inductor_lifetime.parquet.
    """
    designs = design_all()
    res, case_list, varying = load_run(run_folder, cases)
    ref_run = rated_run or RATED_RUN or run_folder
    if ref_run not in _REF_CACHE:                       # life_modelling_run_*.py calls this once per run
        _REF_CACHE[ref_run] = rated_reference(designs, ref_run)
    ref = _REF_CACHE[ref_run]
    if verbose:
        print("\nInputs")
        print(f"  Run folder                   {run_folder}")
        print(f"  Cases                        {len(case_list)}: {', '.join(case_list)}")
        print(f"  Inputs varied in this run    {', '.join(varying) if varying else 'none'}")
        print(f"  Currents                     L1: {SIGNALS['L1']}, L2: {SIGNALS['L2']}, orders 1 ... {H_MAX}")
        print(f"  Voltages (turn-to-turn)      L1: {VOLTAGES['L1']}, L2: {VOLTAGES['L2']}")
        print(f"  Core loss                    iGSE on the waveform (per-harmonic Steinmetz as comparison;"
              f" Steinmetz per harmonic if a waveform is missing)")
        print_design(designs, ref)
        if MONTE_CARLO:
            print_reliability_inputs()

    rows, skipped = [], []
    for case in case_list:
        try:
            sp, wf, row = load_case(run_folder, case, res)
        except FileNotFoundError as e:
            skipped.append(f"{case} ({e})")
            continue

        out = {"case": case, **{name: row[name] for name in varying}}
        for name, d in designs.items():
            sig  = SIGNALS[name]
            full = assess(sp, wf, sig, d, ref[name], vsig=VOLTAGES[name])
            fund = assess(sp, wf, sig, d, ref[name], fundamental_only=True)
            for key, val in full.items():
                out[f"{name} {key.strip()}"] = val
            out[f"{name} T_hs fundamental only [°C]"] = fund["T_hs [°C]"]
            out[f"{name} Life fundamental only [years]"] = fund["Life [years]"]
            out[f"{name} Life lost to harmonics [%]"] = 100.0 * (1.0 - full["Life [years]"] / fund["Life [years]"])
            if MONTE_CARLO:
                for key, val in reliability_point(name, full["T_hs [°C]"]).items():
                    out[f"{name} {key}"] = val
        rows.append(out)

    if skipped:
        print("\nSkipped (file missing):", ", ".join(skipped))
    if not rows:
        raise RuntimeError(f"No case of {run_folder} could be evaluated.")

    df = pd.DataFrame(rows).set_index("case")

    if verbose:
        print("\nInductor lifetime")
        print(df.T.apply(lambda col: col.map(fmt)).to_string())
        for n in designs:
            flags = {
                f"I_1 > I_rated {I_RATED_RMS:.0f} A (+{I_TOL*100:.1f} %) [60076-6 9.4.1]":
                    df[f"{n} I_1 / I_rated [-]"] > 1.0 + I_TOL,
                f"T_hs > class {INS_CLASS:.0f} °C": df[f"{n} T_hs [°C]"] > INS_CLASS,
                "B_peak > B_sat": df[f"{n} B_peak [T]"] > B_SAT,
                "V_turn >= V_bd": df[f"{n} V_turn / V_bd [-]"] >= 1.0,
            }
            for label, mask in flags.items():
                hit = df.index[mask.fillna(False).to_numpy()].tolist()
                print(f"  {n} {label}: {'none' if not hit else ', '.join(hit)}")
        if os.name == "nt":
            os.system("")                                # lets the Windows console show colours
        for n in designs:
            T_c = df[f"{n} T_core estimate [°C]"]
            hot = df.index[(T_c > T_CORE_MAX).fillna(False).to_numpy()].tolist()
            if hot:
                print(f"{RED}  {n} T_core estimate > {T_CORE_MAX:.0f} °C (max {T_c.max():.1f} °C): "
                      f"{', '.join(hot)}{END}")
            else:
                print(f"  {n} T_core estimate <= {T_CORE_MAX:.0f} °C in every case (max {T_c.max():.1f} °C)")
        if MONTE_CARLO:
            print_reliability(df, designs)

    if save:
        out_file = os.path.join(DATAFRAME_DIR, run_folder, "inductor_lifetime.parquet")
        df.reset_index().to_parquet(out_file, index=False)
        if verbose:
            print(f"\nSaved to {out_file}")

    return df

# =====================================================================
# 8. Reliability: Monte Carlo and Weibull                                 [Nov], [Mad]
# =====================================================================
#
# Monte Carlo with static parameters [Nov] Sec. IV-A: the stress of a case is a constant
# hot spot, so the static, semi-dynamic and dynamic variants of [Nov] coincide.
# Varied, each normal with relative standard deviation MC_SIGMA, independently:
#   1. hot-spot rise over the cooling air  (stress: losses, cooling, manufacturing)
#   2. normal life at the rated hot spot   (life constant, LIFE_NORMAL_H)
#   3. Arrhenius slope b                   (life constant, B_ARR)
# The life law is written anchored at the rated hot spot,
#   t = L_n exp(b (1/T - 1/T_R)),   T_R = THETA_HS_RATED,
# which equals t = a exp(b/T) at the nominal constants; varying a and b of the
# unanchored form would move the life by orders of magnitude through b/T.
# Each case uses the same random numbers (MC_SEED), so the differences between the
# cases come from the stress only, not from sampling noise.

_MC_DRAWS = {}


def mc_draws(name):
    """Standard normal numbers (MC_RUNS x 3) of one inductor, the same for every case."""
    key = (name, MC_RUNS, MC_SEED)
    if key not in _MC_DRAWS:
        offset = sorted(INDUCTORS).index(name) if name in INDUCTORS else 0
        rng = np.random.default_rng(MC_SEED + 1000 * offset)
        _MC_DRAWS[key] = rng.standard_normal((MC_RUNS, 3))
    return _MC_DRAWS[key]


def mc_lives_hours(name, theta_hs, sigma=None):
    """
    Lives [h] of one inductor at hot spot theta_hs [°C], with the three parameters varied.
    Factors (1 + sigma z) are kept above 1 % so that no sample turns negative.
    """
    sigma = MC_SIGMA if sigma is None else sigma
    z = mc_draws(name)
    f = np.maximum(1.0 + sigma * z, 0.01)
    rise = (theta_hs - T_AMB) * f[:, 0]
    L_n  = LIFE_NORMAL_H * f[:, 1]
    b    = B_ARR * f[:, 2]
    T    = T_AMB + rise + 273.15
    T_R  = THETA_HS_RATED + 273.15
    return L_n * np.exp(b * (1.0 / T - 1.0 / T_R))


def weibull_fit(t, x=B_PERCENT):
    """
    Two-parameter Weibull F(t) = 1 - exp(-(t/eta)^beta) through two percentiles of the
    samples, the 63.2 % point (eta) and the B_x point:                [Mad] Eq. (14)-(18), [Nov] Eq. (7)
        eta  = t at F = 1 - 1/e
        beta = ln(-ln(1 - x/100)) / ln(B_x / eta)
    The Monte Carlo lives are close to lognormal; a fit over the whole sample (maximum
    likelihood) follows the long upper tail and puts B_x about 20 % too low. The
    two-percentile fit is exact at B_x and eta, the range that sets B_x of a group
    lies below B_x and is then slightly conservative.
    Returns (eta, beta) in the unit of t.
    """
    t   = np.asarray(t, float)
    t   = t[np.isfinite(t) & (t > 0)]
    eta = np.percentile(t, 100.0 * (1.0 - np.exp(-1.0)))
    bx  = np.percentile(t, x)
    beta = np.log(-np.log(1.0 - x / 100.0)) / np.log(bx / eta)
    return eta, beta


def reliability(t, eta, beta, n=1):
    """
    R(t) = exp(-n (t/eta)^beta): one unit (n = 1) or n identical units in series,
    i.e. 1 - (1 - F)^n.                                                       [Nov] Eq. (8)-(9)
    t and eta in the same unit.
    """
    return np.exp(-n * (np.asarray(t, float) / eta) ** beta)


def b_life(eta, beta, x=B_PERCENT, n=1):
    """B_x lifetime: time at which x % of the units (or of the n-unit series groups) have failed."""
    return eta * n ** (-1.0 / beta) * (-np.log(1.0 - x / 100.0)) ** (1.0 / beta)


def reliability_point(name, theta_hs):
    """Weibull parameters and B_x lifetimes of one inductor and of its group at one case."""
    life_y = mc_lives_hours(name, theta_hs) / HOURS_PER_YEAR
    eta, beta = weibull_fit(life_y)
    eta_grp = eta * N_PER_GROUP ** (-1.0 / beta)                           # [Mad] Eq. (19)
    bx = f"B{B_PERCENT:g}"
    q_grp = 100.0 * (1.0 - (1.0 - B_PERCENT / 100.0) ** (1.0 / N_PER_GROUP))   # one unit's % at the group's B_x
    return {
        "MC eta [years]": eta,
        "MC beta [-]": beta,
        f"MC {bx} [years]": b_life(eta, beta),
        "MC life 5 % [years]": np.percentile(life_y, 5.0),
        "MC life median [years]": np.percentile(life_y, 50.0),
        "MC life 95 % [years]": np.percentile(life_y, 95.0),
        f"MC eta group of {N_PER_GROUP} [years]": eta_grp,
        f"MC {bx} group of {N_PER_GROUP} [years]": b_life(eta, beta, n=N_PER_GROUP),
        f"MC {bx} group of {N_PER_GROUP} from samples [years]": np.percentile(life_y, q_grp),   # check of the fit
    }


def print_reliability_inputs():
    print(f"  Reliability (Monte Carlo)    static parameters [Nov], {MC_RUNS} samples, seed {MC_SEED}, "
          f"normal, sigma = {MC_SIGMA*100:g} % on: hot-spot rise, normal life {LIFE_NORMAL_H:.0f} h, "
          f"slope b = {B_ARR:.0f} K")
    print(f"                               Weibull through the 63.2 % and B{B_PERCENT:g} points [Mad] -> eta, beta; "
          f"group = {N_PER_GROUP} in series; "
          f"B{B_PERCENT:g}; tested beta of magnet-wire insulation {BETA_TESTED:g} [Mad]")


def print_reliability(df, designs):
    """Compact reliability table: one row per case, both inductors."""
    bx = f"B{B_PERCENT:g}"
    cols = {}
    for n in designs:
        cols[f"{n} life [y]"]          = df[f"{n} Life [years]"]
        cols[f"{n} eta [y]"]           = df[f"{n} MC eta [years]"]
        cols[f"{n} beta"]              = df[f"{n} MC beta [-]"]
        cols[f"{n} {bx} [y]"]          = df[f"{n} MC {bx} [years]"]
        cols[f"{n} {bx} x{N_PER_GROUP} [y]"] = df[f"{n} MC {bx} group of {N_PER_GROUP} [years]"]
    tab = pd.DataFrame(cols, index=df.index)
    print(f"\nInductor reliability (Monte Carlo, sigma = {MC_SIGMA*100:g} %; "
          f"x{N_PER_GROUP} = the {N_PER_GROUP} inductors of one kind in series)")
    print(tab.apply(lambda col: col.map(fmt)).to_string())
    g = f"group of {N_PER_GROUP}"
    fit_err = max(np.nanmax(df[f"{n} MC {bx} {g} [years]"] / df[f"{n} MC {bx} {g} from samples [years]"] - 1.0)
                  for n in designs)
    fit_min = min(np.nanmin(df[f"{n} MC {bx} {g} [years]"] / df[f"{n} MC {bx} {g} from samples [years]"] - 1.0)
                  for n in designs)
    print(f"  Group {bx}, Weibull vs samples: {fit_min*100:+.1f} ... {fit_err*100:+.1f} % "
          f"(negative = Weibull conservative)")
    betas = pd.concat([df[f"{n} MC beta [-]"] for n in designs])
    print(f"  beta range {betas.min():.2f} ... {betas.max():.2f} (tested on magnet wire: {BETA_TESTED:g} [Mad])")


# =====================================================================
# 9. Run directly: evaluate RUN_FOLDER
# =====================================================================

if __name__ == "__main__":
    evaluate_run()