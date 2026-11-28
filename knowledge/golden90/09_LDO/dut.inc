* 09_LDO  ldo_pmos : PMOS-pass LDO, error amplifier = user's diffamp_basic (01_DA), resistive feedback divider, output cap inside
* PINS  : vin vss vbias vref vout   (X line order MUST follow this)
* ROLES : vin=supply_pos (unregulated input)  vss=supply_neg  vbias=bias_input (EA tail gate, declared ideal 0.5 V)
*         vref=reference_input (declared ideal 0.75 V)  vout=regulated_output
* BIAS  : vbias=0.5 V, vref=0.75 V ideal sources (declared spec pins); divider/ESR/Cout are IDEAL R/C (TC=0)
* FEEDBACK: PMOS pass device inverts => feedback node fb -> EA vinp (non-inverting), vref -> EA vinn. Verified with .lstb (tb_stb).
* Vout = Vref*(1+R1/R2) = 0.75*(1+100k/300k) = 1.0 V
* rbleed = 15k: internal minimum-load bleeder (~67 uA) so the pass device never has to turn fully off and the EA output stays out of m4 triode
.include '../01_DA/dut.inc'
.subckt ldo_pmos vin vss vbias vref vout
.param rf1=20k rf2=60k cout=1u resr=0.2 wpass=70u rbleed=15k
xea vbias vin vref fb vgo vss diffamp_basic
vbrk vgo vg 0
mp vout vg vin vin p12 w='wpass' l=0.1u
r1 vout fb 'rf1'
r2 fb vss 'rf2'
rbl vout vss rbleed
cc vout nesr 'cout'
resr nesr vss 'resr'
.ends ldo_pmos
