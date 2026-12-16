* 04_FCO  folded-cascode CMOS OTA, Sedra/Smith Fig. 13.10 (+ wide-swing cascode mirror, Fig. 13.13b / Sec. 13.2.7)
* PINS  : vdd vss vinn vinp vout
* ROLES : vdd=supply_pos  vss=supply_neg  vinn=input_neg (Q2 gate, inverting)  vinp=input_pos (Q1 gate, non-inverting)
*         vout=output (single-ended, drains of Q4/Q6)
* BIAS  : single ideal ibias (20 uA, inside the subckt) -> all VBIAS1..4 generated on chip (diode/mirror network)
* SOURCE: Sedra/Smith Microelectronic Circuits, Fig 13.10 numbering: Q1,Q2 NMOS input pair; Q11 tail (I);
*         Q9,Q10 PMOS folding current sources (IB); Q3,Q4 PMOS cascodes (VBIAS1);
*         Q5,Q6 NMOS cascodes (VBIAS4 = Vt+2Vov, wide-swing), Q7,Q8 NMOS mirror bottom devices (gates on Q5 drain).
* TECH  : SAED90 n12/p12, corner TT_12
.subckt fco_sedra vdd vss vinn vinp vout
* ideal reference current (declared ideal element)
ibias vdd vb0 20u
* bias network
mb0  vb0  vb0  vss vss n12 w=2u l=0.3u nf=2
mn1  vbp2 vb0  vss vss n12 w=2u l=0.3u nf=2
mp0  vbp2 vbp2 vdd vdd p12 w=12u l=0.3u nf=2
mn2  vbp1 vb0  vss vss n12 w=2u l=0.3u nf=2
mpd  vbp1 vbp1 vdd vdd p12 w=1.1u l=0.3u nf=2
mp4  vb4  vbp2 vdd vdd p12 w=12u l=0.3u nf=2
mn3  vb4  vb4  vss vss n12 w=0.3u l=0.3u nf=2
* tail
mq11  ns   vb0  vss vss n12 w=2u l=0.3u nf=2 m=6
* input pair
mq1   n1   vinp ns  vss n12 w=4u l=0.3u nf=2
mq2   n2   vinn ns  vss n12 w=4u l=0.3u nf=2
* folding current sources
mq9   n1   vbp2 vdd vdd p12 w=12u l=0.3u nf=2 m=5
mq10  n2   vbp2 vdd vdd p12 w=12u l=0.3u nf=2 m=5
* PMOS cascodes
mq3   n3   vbp1 n1  vdd p12 w=12u l=0.3u nf=2
mq4   vout vbp1 n2  vdd p12 w=12u l=0.3u nf=2
* wide-swing NMOS cascode mirror
mq5   n3   vb4  n5  vss n12 w=4u l=0.3u nf=2
mq6   vout vb4  n6  vss n12 w=4u l=0.3u nf=2
mq7   n5   n3   vss vss n12 w=4u l=0.3u nf=2
mq8   n6   n3   vss vss n12 w=4u l=0.3u nf=2
.ends fco_sedra
