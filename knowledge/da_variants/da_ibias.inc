* DA variant 2: NMOS-input 5T diff amp biased by a current pin (diode-connected mirror, tail = 2 x Ibias). Pins in yet another order.
* PINS: vout vinn vinp ibias vss vdd    (ibias: sink the bias current from this pin to vss)
.subckt da_ibias vout vinn vinp ibias vss vdd
m8 ibias ibias vss vss n12 w=4u l=0.3u nf=2 m=1
mt tail ibias vss vss n12 w=8u l=0.3u nf=2 m=1
m1 d1 vinp tail vss n12 w=4u l=0.3u nf=2 m=1
m2 vout vinn tail vss n12 w=4u l=0.3u nf=2 m=1
m3 d1 d1 vdd vdd p12 w=8u l=0.3u nf=2 m=1
m4 vout d1 vdd vdd p12 w=8u l=0.3u nf=2 m=1
.ends da_ibias
