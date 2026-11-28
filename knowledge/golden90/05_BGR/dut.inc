* 05_BGR  bgr_banba : Banba current-mode bandgap (sub-1 V output), VPNP x1 / x8, PMOS-input 5T op-amp, startup
* PINS  : vdd vss vbias vref        (X line order MUST follow this)
* ROLES : vdd=supply_pos  vss=supply_neg  vbias=bias_input (op-amp PMOS tail gate, declared ideal bias ~0.6 V)  vref=reference_output
* BIAS  : vbias = 0.6 V ideal source (declared spec pin). R1,R2,R3 are IDEAL resistors (TC = 0, documented; poly TC would add to Vref TC)
* TECH  : SAED90 n12/p12, BJT_12 VPNP (collector = substrate = vss)
* WHY LOCAL OP-AMP: ../01_DA diffamp_basic has an NMOS input pair; it needs VCM >~0.65 V while VBE(125C) is well below that
*         (see NOTES.md), so a PMOS-input 5T (ICMR down to 0 V) is used.
* Topology: M1/M2/M3 = PMOS current sources (same vg driven by amp). A: Q1 || R2 ; B: R1 + Q2(x8) || R2 ; amp: vinp=B, vinn=A
.subckt bgr_ota5 vdd vss vbias vinp vinn vout
* PMOS-input diff pair, NMOS mirror load, PMOS tail. Diode side (net_d) carries vinp's device -> vinp rise => vout rise
mt  tail vbias vdd vdd p12 w=10u l=0.5u
mpa net_d vinp tail vdd p12 w=60u l=1u
mpb vout  vinn tail vdd p12 w=60u l=1u
mna net_d net_d vss vss n12 w=8u l=2u
mnb vout  net_d vss vss n12 w=8u l=2u
.ends bgr_ota5

.subckt bgr_banba vdd vss vbias vref
.param r1v=7.5k r2v=100k r3v=50k su_m=1
xea vdd vss vbias nb na vgo bgr_ota5
vbrk vgo vg 0
m1 na vg vdd vdd p12 w=6u l=2u
m2 nb vg vdd vdd p12 w=6u l=2u
m3 vref vg vdd vdd p12 w=6u l=2u
q1 vss vss na VPNP area=1
q2 vss vss ne VPNP area=8
r1 nb ne 'r1v'
r2a na vss 'r2v'
r2b nb vss 'r2v'
r3 vref vss 'r3v'
* startup: weak long PMOS pulls vs high; m4 (1/5 mirror copy) -> rs senses branch current, vsn drives mn which pulls vs low once current flows; msu pulls vg low only while vs is high
mpu vs vss vdd vdd p12 w=0.2u l=5u
m4  vsn vg vdd vdd p12 w=2u l=1u
rs  vsn vss 250k
mn  vs vsn vss vss n12 w=4u l=0.1u
msu vg vs vss vss n12 w=1u l=0.5u m='su_m'
.ends bgr_banba
