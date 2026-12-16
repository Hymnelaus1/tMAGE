* fcpm_90: folded-cascode OTA ported from 130 nm foldedcascode_pm*.sp (ported by worker)
* PINS: vinp vinn vout vdd vss
* TECH: SAED90 n12/p12 TT_12, VDD 1.2 V, VSS 0
.subckt fcpm_90 vinp vinn vout vdd vss
* input pair (m1 gate = vinp non-inverting, m2 gate = vinn); output = drain of m16/m8
m1   n1    vinp  ns    vss  n12 w=3u l=0.5u nf=2
m2   n2    vinn  ns    vss  n12 w=3u l=0.5u nf=2
* tail: m3 diode -> m4
m3   nb    nb    vss   vss  n12 w=8u l=0.5u nf=2
m4   ns    nb    vss   vss  n12 w=8u l=0.5u nf=2
* NMOS cascode mirror: m5/m6 gates on nx (diode side), m7/m8 cascodes on vcm2
m5   s7    nx    vss   vss  n12 w=4u l=0.5u nf=2
m6   s8    nx    vss   vss  n12 w=4u l=0.5u nf=2
m7   nx    vcm2  s7    vss  n12 w=4u l=0.5u nf=2
m8   vout  vcm2  s8    vss  n12 w=4u l=0.5u nf=2
* PMOS folding sources m9,m10 (gate = n2g)
m9   n1    n2g   vdd   vdd  p12 w=36u l=0.5u nf=2
m10  n2    n2g   vdd   vdd  p12 w=36u l=0.5u nf=2
* self-biased reference: m11 diode, m12 mirror, m13 into m3 diode, m14 diode, rb to vss
m11  n2g   n2g   vdd   vdd  p12 w=36u l=0.5u nf=2
m12  nr    n2g   vdd   vdd  p12 w=36u l=0.5u nf=2
m13  nb    n14   n2g   vdd  p12 w=36u l=0.5u nf=2
m14  n14   n14   nr    vdd  p12 w=36u l=0.5u nf=2
rb   n14   vss   10000
* PMOS cascodes (gate vcm1)
m15  nx    vcm1  n1    vdd  p12 w=36u l=0.5u nf=2
m16  vout  vcm1  n2    vdd  p12 w=36u l=0.5u nf=2
* on-chip cascode gate voltages (mirror of m11 current into an NMOS diode)
m17  vcm1  n2g   vdd   vdd  p12 w=2u l=0.5u nf=2
mn17 vcm1  vcm1  vss   vss  n12 w=0.4u l=2.2u nf=2
m18  vcm2  n2g   vdd   vdd  p12 w=2u l=0.5u nf=2
mn18 vcm2  vcm2  vss   vss  n12 w=0.3u l=2.5u nf=2
.ends fcpm_90
