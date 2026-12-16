* 02_CM  NMOS current mirrors, SAED90 n12 (1.2 V thin oxide), 1:1
* SOURCE: textbook topologies (Sedra/Smith 8e Fig 8.? basic MOS mirror, p.534-537 PDF; Fig 8.36 basic cascode mirror, PDF p.~582) re-built in SAED90
* PINS  : iref iout vss  (both subckts)
* ROLES : iref = input node, drive with an IDEAL current source INTO this pin (bias spec: Iref = 20 uA); it is the diode-connected node
*         iout = output node, hold at the test voltage; the mirror SINKS Iout from it
*         vss  = ground / bulk
* BIAS  : Iref = 20 uA ideal (tb element). cm_basic: W=1u L=0.5u (Vov 0.15 V). cm_cascode: m1,m2 W=3u, m3,m4 W=4u, L=0.5u (Vov 0.06/0.05 V) so that the diode stack node = VGS1+VGS3 = 0.997 V <= VDD-0.2 V (headroom for a real PMOS Iref source)
.subckt cm_basic iref iout vss
m1 iref iref vss vss n12 w=1u l=0.5u nf=1
m2 iout iref vss vss n12 w=1u l=0.5u nf=1
.ends cm_basic
* basic cascode mirror: m1/m2 = bottom mirror pair, m3/m4 = cascode pair (m3 diode in the reference branch, m4 at the output)
.subckt cm_cascode iref iout vss
m3 iref iref n1 vss n12 w=4u l=0.5u nf=1
m1 n1 n1 vss vss n12 w=3u l=0.5u nf=1
m4 iout iref n2 vss n12 w=4u l=0.5u nf=1
m2 n2 n1 vss vss n12 w=3u l=0.5u nf=1
.ends cm_cascode
