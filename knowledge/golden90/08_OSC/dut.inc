* 08_OSC DUT: ring oscillators built from the user's HW2 inverter (../common/inverter_hw2.inc)
* PINS  : out vdd vss
* ROLES : out = output of last stage (also fed back to stage-1 input); vdd = supply; vss = ground
* BIAS  : none (no bias pins). Nodes n1..n4 (osc5) / n1..n10 (osc11) are internal stage outputs.
* SOURCE: 5 (osc) and 11 (osc11) identical 'inverter' cells, p12 W=1u / n12 W=0.5u / L=0.1u, no AD/AS/PD/PS
.include '../common/inverter_hw2.inc'
.subckt osc out vdd vss
x1 vdd out n1  vss inverter
x2 vdd n1  n2  vss inverter
x3 vdd n2  n3  vss inverter
x4 vdd n3  n4  vss inverter
x5 vdd n4  out vss inverter
.ends osc
.subckt osc11 out vdd vss
x1  vdd out n1  vss inverter
x2  vdd n1  n2  vss inverter
x3  vdd n2  n3  vss inverter
x4  vdd n3  n4  vss inverter
x5  vdd n4  n5  vss inverter
x6  vdd n5  n6  vss inverter
x7  vdd n6  n7  vss inverter
x8  vdd n7  n8  vss inverter
x9  vdd n8  n9  vss inverter
x10 vdd n9  n10 vss inverter
x11 vdd n10 out vss inverter
.ends osc11
