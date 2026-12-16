import math,json,re
from dev import devs
pi=math.pi
def meas(f):
    t=open(f).read(); out={}
    for m in re.finditer(r"\b([a-z0-9_]+)=\s*([-+]?[0-9.]+(?:e[-+]?\d+)?)([fpnumkxg]?)(?=\s|$)",t):
        out[m.group(1)]=float(m.group(2))*{'f':1e-15,'p':1e-12,'n':1e-9,'u':1e-6,'m':1e-3,'k':1e3,'x':1e6,'g':1e9,'':1}[m.group(3)]
    return out
db=lambda x:20*math.log10(x)
rows=[]
def R(name,meas_,pred,kind,note=""):
    if kind=='db': r=meas_-pred; ok=abs(r)<=3; rs=f"{r:+.2f} dB"
    elif kind=='deg': r=meas_-pred; ok=abs(r)<=10; rs=f"{r:+.1f} deg"
    else: r=meas_/pred; ok=0.7<=r<=1.3; rs=f"{r:.3f}"
    rows.append((name,meas_,pred,rs,"ok" if ok else "OUT",note))
# ---- TSO
d=devs('TSO90/tb_ac_loop.lis')['xota']; m=meas('TSO90/tb_ac_loop.lis')
g=lambda n,k:abs(d[n][k])
print("TSO margins (|vds|-|vdsat|, mV):",{n:round((abs(d[n]['vds'])-abs(d[n]['vdsat']))*1e3,1) for n in d})
gm1=g('m1','gm');A1=gm1/(g('m2','gds')+g('m4','gds'));A2=g('m6','gm')/(g('m6','gds')+g('m7','gds'))
Cc=1e-12;CL=1e-12;Rz=1.5e3
A=db(A1*A2)
R("TSO A0 (dB)",m['a0_db'],A,'db',f"A1={A1:.1f} A2={A2:.1f}")
ugf=gm1/(2*pi*Cc); R("TSO UGF (Hz)",m['ugf_hz'],ugf,'ratio',"gm1/(2pi Cc)")
fp1=ugf/(A1*A2); R("TSO BW3dB (Hz)",m['bw3db_hz'],fp1,'ratio',"UGF/A0")
gm6=g('m6','gm')
p2_simple=gm6/(2*pi*CL)
C1=g('m6','cgs')+g('m2','cdtot')+g('m4','cdtot')+0  # node n1 cap
CLt=CL+g('m6','cdtot')+g('m7','cdtot')
p2=gm6*Cc/(C1*CLt+Cc*(C1+CLt))/(2*pi)
z=1/(Cc*(1/gm6-Rz))/(2*pi)  # negative -> LHP
p3=1/(Rz*C1)/(2*pi)  # approx Rz-C1 pole
print("p2 simple",p2_simple/1e6,"p2 refined",p2/1e6,"zero(LHP) MHz",z/1e6,"C1",C1,"CLt",CLt,"p3",p3/1e6)
pm_simple=90-math.degrees(math.atan(m['ugf_hz']/p2_simple))
pm_ref=90-math.degrees(math.atan(m['ugf_hz']/p2))+math.degrees(math.atan(m['ugf_hz']/abs(z)))-math.degrees(math.atan(m['ugf_hz']/p3))
pm_nozero=90-math.degrees(math.atan(m['ugf_hz']/p2))
st=meas('TSO90/tb_stb.lis')
R("TSO PM .lstb (deg) vs 90-atan(UGF/(gm6/CL))",st['pm_deg'],pm_simple,'deg',"Sedra Eq13.37 style, no zero")
R("TSO PM .lstb vs refined p2+LHP zero+Rz*C1 pole",st['pm_deg'],pm_ref,'deg',f"nozero {pm_nozero:.1f}")
I5=g('m5','id');I7=g('m7','id')
sl=meas('TSO90/tb_tran_slew.lis')
R("TSO SR+ (V/us)",sl['sr_pos_vus'],min(I5/Cc,I7/(CL+Cc))*1e-6,'ratio',f"I5/Cc={I5/Cc*1e-6:.1f}, I7/(CL+Cc)={I7/(CL+Cc)*1e-6:.1f}")
R("TSO SR- (V/us)",-sl['sr_neg_vus'],min(I5/Cc,I7/(CL+Cc))*1e-6,'ratio',"")
R("TSO SR+ 20-80 (V/us)",sl['sr_pos_2080_vus'],min(I5/Cc,I7/(CL+Cc))*1e-6,'ratio',"")
# CMRR first order: Ad1/Acm1 = gm1/(gds2+gds4) * 2 gm3/gds5
gm3=g('m3','gm');gds5=g('m5','gds')
cm=db(A1*2*gm3/gds5); cmm=meas('TSO90/tb_cmrr.lis')['cmrr_100hz_db']
R("TSO CMRR 100Hz (dB)",cmm,cm,'db',"A1*2gm3/gds5 (Sedra 9.138-style, mirror load)")
# PSRR+ (Sedra 13.43): vdd->vout ; first order Avdd ~ via m7 gds? Use (gds7/(gds6+gds7)) path for VDD ripple at output (m7 source on vdd, m5 on vdd)
Id=meas('TSO90/tb_power_area.lis'); 
Itot=sum(abs(d[n]['id']) for n in ('m8','m5','m7'))
R("TSO Itot (A)",Id.get('itot_a',float('nan')),Itot,'ratio',"I8+I5+I7 from .op")
R("TSO Power (W)",Id.get('ptot_w',float('nan')),1.2*Itot,'ratio',"")
# PSRR- Sedra 13.49 ~ A2 gain: Avss ~ gds6/(gds6+gds7) *(...)=> PSRR- ~ A1*A2*... approx gm6/gds6... skip
# ---- FCO
d=devs('FCO90/tb_ac_loop.lis')['xota']; m=meas('FCO90/tb_ac_loop.lis'); g=lambda n,k:abs(d[n][k])
print("FCO margins (|vds|-|vdsat|, mV):",{n:round((abs(d[n]['vds'])-abs(d[n]['vdsat']))*1e3,1) for n in d if n.startswith('mq')})
gm1=g('mq1','gm')
Rup=g('mq4','gm')/(g('mq4','gds')*(g('mq2','gds')+g('mq10','gds')))
Rdn=g('mq6','gm')/(g('mq6','gds')*g('mq8','gds'))
Ro=Rup*Rdn/(Rup+Rdn)
RupB=(g('mq4','gm')+g('mq4','gmb'))/(g('mq4','gds')*(g('mq2','gds')+g('mq10','gds')))
RdnB=(g('mq6','gm')+g('mq6','gmb'))/(g('mq6','gds')*g('mq8','gds'))
RoB=RupB*RdnB/(RupB+RdnB)
R("FCO A0 (dB) no body",m['a0_db'],db(gm1*Ro),'db',f"Ro={Ro/1e6:.2f}M Rup={Rup/1e6:.2f}M Rdn={Rdn/1e6:.2f}M")
R("FCO A0 (dB) with gmb",m['a0_db'],db(gm1*RoB),'db',f"Ro={RoB/1e6:.2f}M")
CL=1e-12;CLt=CL+g('mq4','cdtot')+g('mq6','cdtot')
R("FCO UGF (Hz) gm1/(2pi CL)",m['ugf_hz'],gm1/(2*pi*CL),'ratio',"")
R("FCO UGF (Hz) gm1/(2pi CLtot)",m['ugf_hz'],gm1/(2*pi*CLt),'ratio',f"CLtot={CLt*1e12:.3f} pF")
R("FCO BW3dB (Hz)",m['bw3db_hz'],gm1/(2*pi*CL)/(gm1*Ro),'ratio',"UGF/A0")
Cf=g('mq2','cdtot')+g('mq10','cdtot')+g('mq4','cstot')
pf=(g('mq4','gm')+g('mq4','gmb'))/Cf/(2*pi)
Cm=g('mq5','cstot')+g('mq3','cdtot')*0+g('mq7','cdtot')+g('mq5','cgs')*0+ g('mq5','cgtot')*0+g('mq6','cgs')*0
# mirror node n3: Cgs of Q7,Q8 + cdtot Q3 + cstot... (Q5 source-> n5 separate). n3 cap = cgtot(q7)+cgtot(q8)+cdtot(q3)+cdtot(q5)
Cn3=g('mq7','cgtot')+g('mq8','cgtot')+g('mq3','cdtot')+g('mq5','cdtot')
pm3=(1/ (1/g('mq7','gm')))/(Cn3)/(2*pi)  # diode-connected Q7||... approx gm7/Cn3
ug=meas('FCO90/tb_stb.lis')
ugfm=m['ugf_hz']
pm_f=90-math.degrees(math.atan(ugfm/pf))-math.degrees(math.atan(ugfm/pm3*0.5))
pm_f1=90-math.degrees(math.atan(ugfm/pf))
print("FCO fold pole GHz",pf/1e9,"mirror pole(approx gm7/Cn3, doublet ignored) GHz",pm3/1e9,"Cf fF",Cf*1e15,"Cn3 fF",Cn3*1e15)
R("FCO PM .lstb (deg) fold pole only",ug['pm_deg'],pm_f1,'deg',f"pf={pf/1e6:.0f} MHz")
R("FCO PM .lstb with mirror pole (+zero ignored)",ug['pm_deg'],90-math.degrees(math.atan(ugfm/pf))-math.degrees(math.atan(ugfm/pm3)),'deg',f"pm3={pm3/1e6:.0f} MHz")
sl=meas('FCO90/tb_tran_slew.lis')
Itail=g('mq11','id');IB=g('mq9','id')
R("FCO SR+ (V/us)",sl['sr_pos_vus'],IB/CL*1e-6,'ratio',f"IB/CL (IB={IB*1e6:.1f}u)")
R("FCO SR- (V/us)",-sl['sr_neg_vus'],IB/CL*1e-6,'ratio',"")
R("FCO SR+ vs Itail/CL (Eq 13.70)",sl['sr_pos_vus'],Itail/CL*1e-6,'ratio',f"Itail={Itail*1e6:.1f}u")
R("FCO SR+ vs IB/CLtot",sl['sr_pos_vus'],IB/CLt*1e-6,'ratio',"")
# CMRR Sedra 9.3-like: Acm ~ -(Delta_gm_mismatch)... first order: Acm = gm1*Ro*? use mismatch 1% -> CMRR = 2 gm Rss / (dgm/gm)  -- Rss=1/gds11
Rss=1/g('mq11','gds')
cmrr1=db(2*gm1*Rss/0.01/ (1) *1)  # CMRR ~ gm1*Rss*2/mismatch? in dB for 1% -> reported as upper bound
cm=meas('FCO90/tb_cmrr.lis')['cmrr_1k_db']
R("FCO CMRR 1k (dB) @1% mismatch (Sedra 9.3 form)",cm,db(2*gm1*Rss/0.01),'db',"mismatch-driven; no systematic term; see note")
mm=cm
imp=2*gm1*Rss/10**(cm/20)
print("FCO implied mismatch",imp*100,"%  2gm1Rss=",db(2*gm1*Rss))
pw=meas('FCO90/tb_power_area.lis')
Ifc=sum(abs(d[n]['id']) for n in ('mb0','mn1','mn2','mn3','mq11'))  # not supply, skip
Isup=abs(d['mq9']['id'])+abs(d['mq10']['id'])+abs(d['mp0']['id'])+abs(d['mpd']['id'])+abs(d['mp4']['id'])+20e-6
R("FCO Idd (A) = 2IB+bias branches",pw['idd_a'],Isup,'ratio',"IQ9+IQ10+mp0+mpd+mp4+Ibias")
R("FCO P (W)",pw['power_w'],1.2*Isup,'ratio',"")
R("FCO P (W) book 2*IB only",pw['power_w'],1.2*2*IB,'ratio',"Sedra Ex.13.2 style ignores bias net")
print()
print("| metric | measured | predicted | ratio/diff | ok | note |\n|---|---|---|---|---|---|")
for r in rows: print(f"| {r[0]} | {r[1]:.4g} | {r[2]:.4g} | {r[3]} | {r[4]} | {r[5]} |")
