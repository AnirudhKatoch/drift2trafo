"""
plecs_inputs.py

All inputs for the PLECS model 'three_phase_voltage_source_inverter'.
  1. PLECS connection and file paths
  2. Simulation and output settings
  3. Outport order (must match the model)
  4. Inputs to the initialisation script (written to model_inputs.m)
  5. Inputs to the controller block
  6. Cases to run

References
  [4]      Siemens, FITformer 4HB6067-4DA05, 1000 kVA, 20 kV/400 V, Dyn5, datasheet
  [Han19]  Han, Y. et al. (2019) 'Modeling and stability analysis of LCL-type grid-connected
           inverters: a comprehensive overview', IEEE Access, 7, pp. 114975-115001.
           doi: 10.1109/ACCESS.2019.2935806
  [B3237X] TDK Electronics, FilterCap MKD-AC single phase, B3237X series, 2019-12-02
"""

# =====================================================================
# 1. PLECS connection and file paths
# =====================================================================
MODEL_DIR        = r"D:\drift2trafo\PLECS"
MODEL_NAME       = "three_phase_voltage_source_inverter"
INIT_INPUTS_FILE = r"D:\drift2trafo\PLECS\model_inputs.m"   # read by the init script
RESULT_DIR       = r"D:\drift2trafo\results"
DATAFRAME_DIR    = r"D:\drift2trafo\Dataframes"
PORT             = 1080

# =====================================================================
# 2. Simulation and output settings
# =====================================================================
T_SPAN = 0.5                 # Simulation length (s)
DT_OUT = 5e-6                # Output sample step (s), must divide one grid period evenly

# --- Setpoint at the PCC (20 kV side) ---------------------------------
# The init script traces the setpoint S, pf back to the inverter (open loop). After each
# simulation run_plecs.py measures P and Q at the PCC from vg_HV_a and ig_HV_a and, if the
# error |S_PCC - S_set| (complex, relative to S_set) exceeds PCC_TOL, adds the missing
# P and Q as P_corr and Q_corr and simulates again, at most PCC_MAX_ITER times in total.
PCC_CORRECTION = True        # False = one simulation per case (open loop only)
PCC_TOL        = 5e-4        # Allowed setpoint error at the PCC (-), 5e-4 = 0.05 %
PCC_MAX_ITER   = 4           # Simulations per case at most (1 = no correction)

# =====================================================================
# 3. Outport order in the model (outport 1 = first entry)
#    The position in this list = the outport number in PLECS.
# =====================================================================
OUTPORTS = [
    "vg_HV_a",   #  1  HV grid voltage, phase A (V)
    "ig_HV_a",   #  2  HV grid current, phase A (A)
    "vg_LV_a",   #  3  LV voltage at transformer, phase A (V)
    "ig_LV_a",   #  4  LV grid current, phase A (A)
    "P_HV",      #  5  Active power, HV side (W)
    "Q_HV",      #  6  Reactive power, HV side (var)
    "P_LV",      #  7  Active power, LV side (W)
    "Q_LV",      #  8  Reactive power, LV side (var)
    "VCa",       #  9  Filter capacitor voltage, phase A (V)
    "ic_a",      # 10  Filter capacitor current, phase A (A)
    "is_a",      # 11  Inverter-side current, phase A (A)
    "VL1a",      # 12  Voltage across L1, phase A (V)
    "VL2a",      # 13  Voltage across L2, phase A (V)
    "THD",       # 14  PLECS THD of ig_LV, phase A (%)
    "iL1_a",     # 15  Current through L1, phase A (A)
    "iL2_a",     # 16  Current through L2, phase A (A)
]

# =====================================================================
# 4. Inputs to the initialisation script
#    Every primary input of the model. Derived quantities are
#    calculated in the init script and must not be listed here.
# =====================================================================
INIT_INPUTS = {
    # --- Model switch -------------------------------------------------
    "use_trafo":        1,          # 0 = no transformer, 1 = 20 kV source behind Dyn5

    # --- Grid (LV side) -----------------------------------------------
    "Vg_ll":            400.0,      # Grid line-to-line voltage, LV side (Vrms)
    "fac":              50.0,       # Grid frequency (Hz)

    # --- Operating point ----------------------------------------------
    "S_rated":          1e6,        # Inverter rating (VA)
    "S":                1e6,        # Apparent power at the PCC (VA), 0 ... S_rated
    "pf":               1.0,        # Power factor magnitude at the PCC, 0 ... 1
    "Q_mode":           1,          # +1 capacitive (Q injected), -1 inductive (Q absorbed)
    "P_corr":           0.0,        # Correction added to P in the back-trace (W); set by run_plecs.py
    "Q_corr":           0.0,        # Correction added to Q in the back-trace (var); set by run_plecs.py

    # --- VSI ----------------------------------------------------------
    "Vdc":              800.0,      # DC-link voltage (V); M_rated = 0.816
    "fs":               5e3,        # Switching frequency (Hz)

    # --- LCL filter ---------------------------------------------------
    # Designed with LCL_filter_design_function [Han19] at Udc = 800 V:
    # 400 V, 1 MVA, fsw 5 kHz, ripple 30 % of rated rms current,
    # attenuation 0.2, C target 0.5*C_max, L_grid = 0.
    # Result: L1 43.55 uH, L2 7.38 uH, C 823.63 uF, R3 8.301 mOhm, fr 2207 Hz.
    # L1 is independent of Udc in this sizing (Udc*M_rated is fixed by the
    # grid voltage), so the 800 V design equals the earlier 700 V design.
    "L1":               43.55e-6,   # Inverter-side inductor (H)                [Han19]
    "R1":               0.5e-3,     # Series resistance of L1 (Ohm)             [ASSUMED]
    "C_nom":            800e-6,     # Filter capacitor per phase (F): realised bank of
                                    # 2 x TDK B32373A2407J050 (400 uF, 250 V_RMS, J = +/-5 %)
                                    # in parallel [B3237X] p.15. The design value 823.63 uF
                                    # lies +2.95 % above, inside the can tolerance.
                                    # With 800 uF: fr ~ 2240 Hz, attenuation ~ 0.207.
    "Capacitor_rating": 1.0,        # Capacitance factor: 1 = nominal, 0.8 = 20 % drift
    "R3":               8.301e-3,   # Damping resistor in series with C, PD-3 (Ohm) [Han19]
    "L2":               7.38e-6,    # Grid-side inductor (H)                    [Han19]
    "R2":               0.5e-3,     # Series resistance of L2 (Ohm)             [ASSUMED]

    # --- Transformer: Siemens FITformer 4HB6067-4DA05, 1000 kVA, Dyn5 [4]
    "St":               1e6,        # Rated power (VA)                          [4]
    "Vmv":              20e3,       # Rated voltage HV, line-to-line (V)        [4]
    "Vlv":              400.0,      # Rated voltage LV, line-to-line (V)        [4]
    "uk":               0.06,       # Rated short-circuit voltage (pu)          [4]
    "Pk":               7600.0,     # Load loss at rated current, 75 C (W)      [4]
    "P0":               693.0,      # No-load loss (W)                          [4]
    "lag":              150.0,      # Phase lag HV -> LV (deg), Dyn5            [4]
    "i0":               0.01,       # No-load current (pu)                      [ASSUMED]

    # --- Hysteresis controller ----------------------------------------
    "hyst_band":        0.2,        # Hysteresis band as fraction of current amplitude
}

# =====================================================================
# 5. Inputs to the controller block
#    Block parameters (fac, fs, Vref, phase_sine, ...) come from the
#    init script; only the configuration is set here. The name must
#    match the dropdown entry exactly: "Sine PWM", "SV PWM", "Hysteresis PWM".
# =====================================================================
CONTROLLER_PATH   = MODEL_NAME + "/Controller"
CONTROLLER_CONFIG = "Sine PWM"



# =====================================================================
# 6. Cases to run — power-factor sweep at the rated apparent power at the PCC
#    S = S_rated at the PCC; pf from 0 to 1 in steps of PF_STEP, both capacitive and inductive.
#    pf = 1 (no reactive power) is run only once.
#    Q > 0: capacitive (Q injected, Q_mode = +1); Q < 0: inductive (Q absorbed, Q_mode = -1).
#    PF_STEP = 0.1 -> 21 cases.
# =====================================================================
RUN_NAME = "Q_sweep"                                          # folder name of this run
S_RATED  = INIT_INPUTS["S_rated"]
PF_STEP  = 0.1                                                # step of the power factor [-]

CASES = []
for i in range(int(round(1.0 / PF_STEP)) + 1):
    pf = round(i * PF_STEP, 4)                                # power factor [-]
    for q_mode, tag in ((1, "cap"), (-1, "ind")):
        if pf == 1.0 and q_mode == -1:                        # pf = 1 only once
            continue
        name = (f"pf_{pf:.2f}" if pf == 1.0 else f"pf_{pf:.2f}_{tag}").replace(".", "p")
        CASES.append({
            "name":   name,                                   # e.g. pf_0p30_ind
            "inputs": {"S": S_RATED,                          # apparent power at the PCC [VA]
                       "pf": pf,
                       "Q_mode": q_mode,
                       "Capacitor_rating": 1.0},
        })