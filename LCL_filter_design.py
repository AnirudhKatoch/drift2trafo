import numpy as np


def LCL_filter_design_function(Vg_ll_RMS,
                               S_rated,
                               fsw,
                               fo,
                               Udc_rated,
                               inverter_phases=3,
                               current_ripple_limit=0.30,
                               ripple_base="rms",
                               delta=0.20,
                               num_C_values=500,
                               C_selection="target",
                               C_target_fraction=0.5,
                               L_grid=0.0,
                               print_values=True):
    """
    Source: Han, Y., Yang, M., Li, H., Yang, P., Xu, L., Coelho, E.A.A. and Guerrero, J.M. (2019)
    'Modeling and stability analysis of LCL-type grid-connected inverters: a comprehensive overview',
    IEEE Access, 7, pp. 114975-115001. doi: 10.1109/ACCESS.2019.2935806.

    Design the passive components of an LCL filter for a grid-connected PWM inverter,
    optionally counting a series inductance downstream of the filter (L_grid, e.g. the
    transformer leakage referred to the inverter side) as part of the grid-side inductance.

    Grid-side inductance
    --------------------
    The attenuation target |i_g/i_1| at f_sw = 1/|1 - w_sw^2 L2tot C| <= delta requires
    L2tot >= (1 + 1/delta) / (w_sw^2 C). The physical inductor is whatever L_grid does not
    already provide:  L2 = max(L2tot_required - L_grid, 0).
    If L_grid alone exceeds the requirement, L2 = 0 (no separate inductor) and the
    attenuation is better than delta. Resonance and damping use the actual total
    grid-side inductance L2 + L_grid.

    Parameters
    ----------
    Vg_ll_RMS : float
        RMS line-to-line grid voltage at the filter terminals [V].
        For inverter_phases = 1, give the RMS phase voltage.
    S_rated : float
        Rated apparent power [VA].
    fsw : float
        Switching frequency [Hz].
    fo : float
        Fundamental grid frequency [Hz].
    Udc_rated : float
        Rated DC-link voltage [V].
    inverter_phases : int
        1 (bipolar sine PWM) or 3 (sine PWM).
    current_ripple_limit : float
        Allowed inverter-side ripple as a fraction of the rated current [-]. Typical 0.2-0.3.
    ripple_base : str
        "rms" or "peak": reference current for current_ripple_limit. Check which one
        Han et al. use and set accordingly.
    delta : float
        Maximum attenuation ratio |i_g(f_sw)| / |i_1(f_sw)| [-]. Typical 0.2.
    num_C_values : int
        Number of capacitor candidates between C_max/num_C_values and C_max.
    C_selection : str
        "target": valid C closest to C_target_fraction * C_max (previous behaviour).
        "min"   : smallest valid C (least reactive power and capacitor cost; the usual
                  choice when the transformer already provides the grid-side inductance).
    C_target_fraction : float
        Used with C_selection = "target".
    L_grid : float
        Series inductance between the filter and the ideal grid, referred to the
        inverter side [H]. 0 if not counted.
    print_values : bool
        Print the selected design.

    Returns
    -------
    L1 : float   inverter-side inductance [H]
    L2 : float   physical grid-side inductance [H] (excluding L_grid; may be 0)
    C  : float   per-phase (star-equivalent) filter capacitance [F]
    R3 : float   damping resistor in series with C, PD-3 method [Ohm]
    """

    # ----------------------------------------#
    # Derived quantities
    # ----------------------------------------#
    omega_o = 2 * np.pi * fo
    omega_sw = 2 * np.pi * fsw

    if inverter_phases == 3:
        I_rated_rms = S_rated / (np.sqrt(3) * Vg_ll_RMS)
        # Modulation index referred to Udc/2: peak phase voltage = M * Udc / 2
        M_rated = 2 * np.sqrt(2) * Vg_ll_RMS / (np.sqrt(3) * Udc_rated)
    elif inverter_phases == 1:
        I_rated_rms = S_rated / Vg_ll_RMS
        M_rated = np.sqrt(2) * Vg_ll_RMS / Udc_rated
    else:
        raise ValueError("inverter_phases must be 1 or 3.")

    if M_rated > 1.0:
        raise ValueError(f"Udc_rated too low: required modulation index {M_rated:.3f} "
                         f"exceeds the linear sine-PWM limit of 1.0.")

    if ripple_base == "rms":
        I_ripple_base = I_rated_rms
    elif ripple_base == "peak":
        I_ripple_base = np.sqrt(2) * I_rated_rms
    else:
        raise ValueError("ripple_base must be 'rms' or 'peak'.")

    if C_selection not in ("target", "min"):
        raise ValueError("C_selection must be 'target' or 'min'.")

    # ----------------------------------------#
    # Limits
    # ----------------------------------------#
    # Capacitance: reactive power at rated voltage below 5 % of rated power
    C_max = 0.05 * S_rated / (omega_o * Vg_ll_RMS ** 2)

    # Total filter inductance: fundamental voltage drop below 10 %
    L_T_max = 0.10 * Vg_ll_RMS ** 2 / (omega_o * S_rated)

    # ----------------------------------------#
    # Inverter-side inductance from the ripple limit
    # ----------------------------------------#
    if inverter_phases == 1:
        r = 2  # bipolar sine PWM
        L1 = Udc_rated / (current_ripple_limit * I_ripple_base * r * fsw)
    else:
        L1 = (np.sqrt(3) / 12) * Udc_rated * M_rated / (current_ripple_limit * I_ripple_base * fsw)

    # ----------------------------------------#
    # Candidates for C and the grid-side inductance
    # ----------------------------------------#
    C_candidates = C_max * np.arange(1, num_C_values + 1) / num_C_values

    L2_total_required = (1 + 1 / delta) / (omega_sw ** 2 * C_candidates)
    L2_candidates = np.maximum(L2_total_required - L_grid, 0.0)   # physical inductor, >= 0
    L2_total_candidates = L2_candidates + L_grid                   # actual grid-side inductance

    fr_candidates = np.sqrt((L1 + L2_total_candidates) /
                            (L1 * L2_total_candidates * C_candidates)) / (2 * np.pi)
    fr_min = 10 * fo
    fr_max = 0.5 * fsw

    ok_Ltot = (L1 + L2_candidates) <= L_T_max            # physical filter inductors only
    ok_fr = (fr_candidates > fr_min) & (fr_candidates < fr_max)
    valid = ok_Ltot & ok_fr

    if not np.any(valid):
        msg = ["No LCL design satisfies all constraints.",
               f"L1 = {L1 * 1e6:.2f} uH, L_grid = {L_grid * 1e6:.2f} uH, "
               f"C range = {C_candidates[0] * 1e6:.2f}-{C_max * 1e6:.2f} uF",
               f"Candidates with L1 + L2 <= L_T_max ({L_T_max * 1e6:.1f} uH) : {np.sum(ok_Ltot)}",
               f"... and {fr_min:.0f} Hz < fr < {fr_max:.0f} Hz            : 0"]
        if np.any(ok_Ltot):
            msg.append(f"fr of those candidates: {fr_candidates[ok_Ltot].min():.0f}"
                       f"-{fr_candidates[ok_Ltot].max():.0f} Hz")
            if np.all(fr_candidates[ok_Ltot] >= fr_max):
                msg.append("All resonances too high: reduce delta (larger L2) or allow larger C.")
            elif np.all(fr_candidates[ok_Ltot] <= fr_min):
                msg.append("All resonances too low: increase delta (smaller L2) or use smaller C.")
        else:
            msg.append("Total inductance too large: increase delta, allow more ripple "
                       "(smaller L1) or relax L_T_max.")
        raise ValueError("\n".join(msg))

    # ----------------------------------------#
    # Select C
    # ----------------------------------------#
    idx_valid = np.flatnonzero(valid)
    if C_selection == "min":
        best = idx_valid[0]                                   # candidates sorted ascending
    else:
        C_target = C_target_fraction * C_max
        best = idx_valid[np.argmin(np.abs(C_candidates[idx_valid] - C_target))]

    C = C_candidates[best]
    L2 = L2_candidates[best]
    L2_total = L2_total_candidates[best]
    fr = fr_candidates[best]

    # ----------------------------------------#
    # Passive damping resistor (PD-3, series with C)
    # Verify this expression against the PD-3 entry in Han et al.
    # ----------------------------------------#
    omega_r = 2 * np.pi * fr
    R3_min = (1 / (6 * np.pi)) * (L2_total * fsw / (L1 * fr)) * (1 / (C * omega_r))
    R3_max = 1 / (omega_sw * C)
    if R3_min >= R3_max:
        raise ValueError(f"No valid PD-3 damping range: R3_min = {R3_min:.6f} Ohm, "
                         f"R3_max = {R3_max:.6f} Ohm.")
    R3 = np.sqrt(R3_min * R3_max)

    if print_values:
        attenuation = 1 / abs(1 - omega_sw ** 2 * L2_total * C)
        print("Valid LCL design selected:")
        print(f"  I_rated (RMS)      = {I_rated_rms:.1f} A")
        print(f"  M_rated            = {M_rated:.3f}")
        print(f"  L1                 = {L1 * 1e6:.2f} uH")
        print(f"  L2 (physical)      = {L2 * 1e6:.2f} uH" + ("   (not needed)" if L2 == 0 else ""))
        print(f"  L_grid             = {L_grid * 1e6:.2f} uH")
        print(f"  L2 + L_grid        = {L2_total * 1e6:.2f} uH")
        print(f"  C (per phase)      = {C * 1e6:.2f} uF   (C_max = {C_max * 1e6:.2f} uF, "
              f"selection = '{C_selection}')")
        print(f"  R3                 = {R3 * 1e3:.3f} mOhm   (range {R3_min * 1e3:.3f}-{R3_max * 1e3:.3f} mOhm)")
        print(f"  L1 + L2            = {(L1 + L2) * 1e6:.2f} uH   (L_T_max = {L_T_max * 1e6:.2f} uH)")
        print(f"  fr                 = {fr:.0f} Hz   (allowed {fr_min:.0f}-{fr_max:.0f} Hz)")
        print(f"  Attenuation        = {attenuation:.3f}   (limit {delta:.3f})")

    return L1, L2, C, R3


L1, L2, C, R3 = LCL_filter_design_function(
    Vg_ll_RMS=400, S_rated=1e6, fsw=5e3, fo=50, Udc_rated=800,
    inverter_phases=3, current_ripple_limit=0.3, ripple_base="rms",
    delta=0.2, num_C_values=500, C_selection="target", C_target_fraction=0.5,
    L_grid=0.0)