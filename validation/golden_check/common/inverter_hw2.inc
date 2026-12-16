* User's HW2 / Custom Compiler inverter (library inverter, cell inverter), SAED90 n12/p12, L=0.1u
* PINS: vdd vin vout vss
.subckt inverter vdd vin vout vss
m0 vout vin vdd vdd p12 w=1.0u l=0.1u nf=1.0 m=1
m1 vout vin vss vss n12 w=0.5u l=0.1u nf=1.0 m=1
.ends inverter
