import sys, json, math
sys.argv=[sys.argv[0]]+sys.argv[1:]
import run
from run import *
vlo,vhi=float(sys.argv[4]),float(sys.argv[5])   # ICMR bounds
SUB=NAME
R={}
# AC open loop + op at vcm
body=f"""vdd vdd 0 1.2
vss vss 0 0
vin vinp 0 {VCM} ac 1
xota vinp vinn vout vdd vss {SUB}
lfb vout vinn 1meg
cfb vinn 0 1meg
cl vout 0 {CL}
.op
.ac dec 40 1 10g
.meas ac a0_db find vdb(vout) at=10
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3.0103' fall=1
.meas ac phase_ugf find vp(vout) when vdb(vout)=0 fall=1
.meas ac phase_dc find vp(vout) at=10
.meas dc ivdd find i(vdd) at=0
.end
"""
lis=hs('ac',body); m=mres(lis); ops=optable(lis); m={k:v for k,v in m.items() if k in('a0_db','ugf_hz','bw3db_hz','phase_ugf','phase_dc')}; R['ac']=m; R['op']=ops
R['pm']=180+m['phase_ugf']-(m['phase_dc']-(-180 if m['phase_dc']<-90 else 0)) if False else 180+m['phase_ugf']
# power from op
mm=re.search(r'total voltage source power dissipation=\s*(\S+)',lis); R['power_w']=num(mm.group(1))
# follower offset
lis=hs('vos',f"vdd vdd 0 1.2\nvss vss 0 0\nvin vin 0 {VCM}\nxota vin vout vout vdd vss {SUB}\ncl vout 0 {CL}\n.op\n.dc vin {VCM} {VCM} 0.1\n.meas dc vos find par('v(vout)-v(vin)') at={VCM}\n.end\n")
R['vos_mv']=mres(lis)['vos']*1e3
# CMRR / PSRR three copies
body=f"""vdd vdd 0 1.2
vddp vddp 0 1.2 ac 1
vss vss 0 0
vind vipd 0 {VCM} ac 1
xd vipd vnd vod vdd vss {SUB}
ld vod vnd 1meg
cd vnd 0 1meg
cld vod 0 {CL}
vinc vipc 0 {VCM} ac 1
xc vipc vnc voc vdd vss {SUB}
lc voc vnc 1meg
cc vnc vca 1meg
vcx vca 0 0 ac 1
clc voc 0 {CL}
vinp vipp 0 {VCM} ac 0
xp vipp vnp vop vddp vss {SUB}
lp vop vnp 1meg
cp vnp 0 1meg
clp vop 0 {CL}
.ac dec 20 1 1g
.meas ac ad_db find vdb(vod) at=100
.meas ac acm_db find vdb(voc) at=100
.meas ac aps_db find vdb(vop) at=100
.meas ac ad1k find vdb(vod) at=1k
.meas ac acm1k find vdb(voc) at=1k
.meas ac aps1k find vdb(vop) at=1k
.meas ac ad100k find vdb(vod) at=100k
.meas ac acm100k find vdb(voc) at=100k
.meas ac aps100k find vdb(vop) at=100k
.end
"""
m=mres(hs('cmrr',body))
R['cmrr_100hz']=m['ad_db']-m['acm_db']; R['psrr_100hz']=m['ad_db']-m['aps_db']
R['cmrr_1k']=m['ad1k']-m['acm1k']; R['psrr_1k']=m['ad1k']-m['aps1k']
R['cmrr_100k']=m['ad100k']-m['acm100k']; R['psrr_100k']=m['ad100k']-m['aps100k']
# slew: follower step vlo->vhi and back
sw=vhi-vlo; v20=vlo+0.2*sw; v80=vlo+0.8*sw
body=f"""vdd vdd 0 1.2
vss vss 0 0
vin vin 0 pulse({vlo} {vhi} 20n 0.2n 0.2n 1u 2u)
xota vin vout vout vdd vss {SUB}
cl vout 0 {CL}
ebuf nb 0 vout 0 1
cdiff nb nz 1
vdiff nz 0 0
.tran 0.05n 2.1u
.meas tran t20r when v(vout)={v20} rise=1
.meas tran t80r when v(vout)={v80} rise=1
.meas tran srp max par('i(vdiff)*1e-6') from=t20r to=t80r
.meas tran t80f when v(vout)={v80} fall=1
.meas tran t20f when v(vout)={v20} fall=1
.meas tran srn min par('i(vdiff)*1e-6') from=t80f to=t20f
.meas tran srp2080 param='0.6*{sw}/(t80r-t20r)*1e-6'
.meas tran srn2080 param='-0.6*{sw}/(t20f-t80f)*1e-6'
.meas tran vfin find v(vout) at=1.0u
.end
"""
m=mres(hs('slew',body)); R['slew']={k:v for k,v in m.items() if k in('t20r','t80r','srp','srn','srp2080','srn2080','vfin')}
json.dump(R,open(f'{NAME}_results.json','w'),indent=1,default=str)
for k,v in R.items():
    if k!='op': print(k,v)

# textbook
o=R['op']; a=R['ac']; cl=CL
gm1=o['m1']['gm']; gm6=o['m6']['gm']
A=gm1/(o['m2']['gds']+o['m4']['gds'])*gm6/(o['m6']['gds']+o['m7']['gds'])
ugf=gm1/(2*math.pi*CC)
itail=abs(o['m5']['id']); i7=abs(o['m7']['id'])
sr=min(itail/CC,i7/(cl+CC))*1e-6
fp2=gm6/(2*math.pi*cl)
pm=90-math.degrees(math.atan(a['ugf_hz']/fp2))
T={'gain_db':(a['a0_db'],20*math.log10(A)),'ugf_hz':(a['ugf_hz'],ugf),'slew_vus':(min(R['slew']['srp'],-R['slew']['srn']),sr),'pm_deg':(R['pm'],pm),'fp2_hz':fp2}
R['textbook']=T
json.dump(R,open(f'{NAME}_results.json','w'),indent=1,default=str)
print(T)
