* StrongARM-like comparator: clocked tail, input pair, cross-coupled latch, reset devices
.subckt t11 clk vdd vinn vinp outn outp vss
mt tail clk vss vss n12 w=8u l=0.1u nf=2
mi1 x vinp tail vss n12 w=4u l=0.1u nf=2
mi2 y vinn tail vss n12 w=4u l=0.1u nf=2
mn1 outp outn x vss n12 w=2u l=0.1u nf=1
mn2 outn outp y vss n12 w=2u l=0.1u nf=1
mp1 outp outn vdd vdd p12 w=2u l=0.1u nf=1
mp2 outn outp vdd vdd p12 w=2u l=0.1u nf=1
mr1 outp clk vdd vdd p12 w=1u l=0.1u nf=1
mr2 outn clk vdd vdd p12 w=1u l=0.1u nf=1
.ends t11
