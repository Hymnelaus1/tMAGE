* 10_BIO  bio : capacitive-feedback biopotential amplifier, Harrison & Charles (JSSC 2003) style, symmetric
* SOURCE: C1/C2 capacitive-feedback inverting amplifier (Sedra Z2/Z1 generalized inverting, Z = 1/sC) + MOS pseudo-resistors
*         around C2 (Harrison "MOS-bipolar" element); OTA = frozen ../03_TSO/dut.inc (subckt tso)
* PINS  : elecp elecn vout vdd vss vref ibias   (instance X lines MUST follow this order; optional subckt parameter mis=0: fractional C1 mismatch of the elecn branch, used ONLY by the labelled cmrr mismatch variant)
* ROLES : elecp=electrode_pos (-> C1 -> OTA vinn, inverting)  elecn=electrode_neg (-> C1 -> OTA vinp)
*         vout=output (single-ended, referenced to vref)  vdd/vss=supplies  vref=mid-rail reference (DC bias of OTA inputs, 0.4 V)
*         ibias=TSO bias pin (sink 20 uA to vss)
* BIAS  : ideal Ibias 20 uA, ideal VREF = 0.4 V (inside TSO ICMR 0.08..0.62 V)
* GAIN  : Vout - Vref = -(C1/C2) (Velecp - Velecn) = -100 (40 dB)
* Ideal elements: Ileak 2.18 pA sinks on both OTA input nodes (gate-leakage compensation, finding F9).
* Ideal passives: C1 = 20 pF, C2 = 200 fF (ideal capacitors); pseudo-resistor = 2 diode-connected PMOS in series
*         (head-to-head: a - M1(s=a,g=d=m) - m - M2(s=b,g=d=m) - b), bulk of each device tied to its own source terminal (a resp. b).
.include '../03_TSO/dut.inc'
.lib '/opt/synopsys/edk/SAED90nm_PDK_10222017/hspice/SAED90nm.lib' TT_12_HVT
.subckt pseudo_r a b vdd
* 2 series pairs of diode-connected HVT PMOS (W=0.12u, L=15u), bulk = own source; ~0.66 Tohm small-signal at Vds~0
mp1 m1 m1 a a p12_hvt w=0.12u l=15u
mp2 m1 m1 n1 n1 p12_hvt w=0.12u l=15u
mp3 m2 m2 n1 n1 p12_hvt w=0.12u l=15u
mp4 m2 m2 b b p12_hvt w=0.12u l=15u
.ends pseudo_r
.subckt bio elecp elecn vout vdd vss vref ibias mis=0 ileak=2.18p
xota ninp ninn vout vdd vss ibias tso
c1p elecp ninn 20p
c2p ninn vout 200f
xrp ninn vout vdd pseudo_r
c1n elecn ninp c='20p*(1+mis)'
c2n ninp vref 200f
xrn ninp vref vdd pseudo_r
* ideal gate-leakage compensation: the 90 nm PMOS input gates inject ~2.2 pA each into the (TOhm) input nodes (TSO i(vin) measurement);
* without it the DC point leaves the ICMR (ninn ~0.75 V, m5 triode). Ideal DC current sinks, value measured on the TSO at Vg = 0.4 V.
ilkp ninn vss dc ileak
ilkn ninp vss dc ileak
.ends bio
