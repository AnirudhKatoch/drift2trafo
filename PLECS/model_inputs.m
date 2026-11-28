% Written by run_plecs_controller.py before each simulation.
% Read by the model initialisation commands via run(...).

use_trafo = 1.0;
Vg_ll = 400.0;
fac = 50.0;
S_rated = 1000000.0;
S = 1000000.0;
pf = 0.0;
Q_mode = -1.0;
Kphi = 3.0;
KV = 1000.0;
t_sync = 0.02;
t_on = 0.04;
Vdc = 800.0;
fs = 5000.0;
L1 = 4.355e-05;
R1 = 0.0005;
C_nom = 0.0008;
Capacitor_rating = 1.0;
R3 = 0.008301;
L2 = 7.38e-06;
R2 = 0.0005;
St = 1000000.0;
Vmv = 20000.0;
Vlv = 400.0;
uk = 0.06;
Pk = 7600.0;
P0 = 693.0;
lag = 150.0;
i0 = 0.01;
hyst_band = 0.2;
