* DA variant 3: NMOS-input 5T diff amp drawn differently: other device names, node names and pin order, tail twice the pair width as in DA90,
* mirror of m=1 devices. The pin called `inp` is the gate of the device on the OUTPUT side, so physically it is the INVERTING
* input; the card says so (roles are read from the card, never from pin names).
* PINS: inb inp vdd out vss inn
.subckt da_swapped inb inp vdd out vss inn
mtail t0 inb vss vss n12 w=6u l=0.3u nf=2 m=1
ma mid inn t0 vss n12 w=3u l=0.3u nf=2 m=1
mb out inp t0 vss n12 w=3u l=0.3u nf=2 m=1
mld mid mid vdd vdd p12 w=6u l=0.3u nf=2 m=1
mlo out mid vdd vdd p12 w=6u l=0.3u nf=2 m=1
.ends da_swapped
