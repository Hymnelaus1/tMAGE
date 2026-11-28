* two inverters in series: no differential pair, not a DA
.subckt t18 vdd vin vout vss
mp1 x vin vdd vdd p12 w=2u l=0.1u nf=1
mn1 x vin vss vss n12 w=1u l=0.1u nf=1
mp2 vout x vdd vdd p12 w=2u l=0.1u nf=1
mn2 vout x vss vss n12 w=1u l=0.1u nf=1
.ends t18
