* 06_LNA  inductively-degenerated cascode CS LNA @ 2.4 GHz (Razavi RF-style / Lee: Re{Zin} = gm*Ls/Cgs = wT*Ls)
* PINS  : vdd vss rfin rfout
* ROLES : vdd=supply_pos (1.2 V)  vss=supply_neg (0)  rfin=RF input (AC coupled, 50 ohm source)  rfout=RF output (AC coupled, 50 ohm load)
* BIAS  : ideal reference current iref (330 uA, inside the subckt) -> diode M3 -> mirror to M1 through rb (10 kohm RF choke)
* IDEAL : rd+cdmp (100 ohm AC-coupled tank damping resistor sets Zout ~ 80 ohm for S22; DC-blocked so it burns no current), lg, ls, ld (ideal L with series R giving Q = 10 at 2.4 GHz: R = w*L/Q), cin/cout DC-block caps, cd tank cap, rb, iref
* TECH  : SAED90 n12 (1.2 V), TT_12
.subckt lna_cs_casc vdd vss rfin rfout
* input network: DC block, gate inductor Lg (+series R), source degeneration Ls (+series R)
cin   rfin  nin   10p
lg    nin   nlg   11.5n
rlg   nlg   g1    17.3
m1    d1    g1    nls   vss n12 w=240u l=0.1u nf=120
ls    nls   nlsr  0.2n
rls   nlsr  vss   0.3
* cascode, gate to VDD
m2    vo    vdd   d1    vss n12 w=240u l=0.1u nf=120
* bias: Iref -> diode M3 (1/20 of M1) -> rb -> gate of M1
iref  vdd   gb    330u
m3    gb    gb    vss   vss n12 w=12u l=0.1u nf=6
rb    gb    g1    10k
* load tank: Ld (+series R) to VDD, Cd in parallel (tank resonates with drain capacitance of M2), output DC block
ld    vdd   nld   3n
rld   nld   vo    4.5
cd    vo    vss   0.9p
cdmp  vo    ndmp  10p
rd    ndmp  vss   100
cout  vo    rfout 10p
.ends lna_cs_casc
