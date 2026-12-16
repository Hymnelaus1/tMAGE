import sys,json,math; from lib import *
dut,sub,base,kind,vcm,vlo,vhi=sys.argv[1:8]; vcm=float(vcm);vlo=float(vlo);vhi=float(vhi)
fd = kind=='fdiff'
INC=f"* \n{HDR}.include '/home/hym/tmagev3/circuits/da130/{dut}.inc'\n"
CL=1e-12
def copy(i,ip,nn,vd,vs):
    # ip: ac on vinp, nn: ac on vinn (relative to snode), vd/vs ac on supplies
    s=f"vdd{i} vdd{i} 0 dc 1.2 ac {vd}\nvss{i} vss{i} 0 dc 0 ac {vs}\nvp{i} vinp{i} 0 dc {vcm} ac {ip}\n"
    if fd: s+=f"vs{i} s{i} 0 dc {vcm}\n"
    else: s+=f"lfb{i} vout{i} s{i} 1g\ncfb{i} s{i} 0 1g\n"
    s+=f"vn{i} vinn{i} s{i} dc 0 ac {nn}\nx{i} vinp{i} vinn{i} vout{i} vdd{i} vss{i} {sub}\ncl{i} vout{i} 0 {CL}\n"
    return s
dm = "par('vdb(vout1)')" 
def f(sig): return sig
# ---- AC deck: copy1 diff, copy2 CM, copy3 PSRR+, copy4 PSRR-
ac=INC+copy(1,0.5,-0.5,0,0)+copy(2,1,1,0,0)+copy(3,0,0,1,0)+copy(4,0,0,0,1)
ac+=".op\n.ac dec 20 1 10g\n"
if fd:
    vo="par('20*log10(vm(vout1,x1.dn))')"; ad_sig="vm(vout1,x1.dn)"
ac+=""".meas ac ad_db find vdb(vout1) at=1
.meas ac acm_db find vdb(vout2) at=1
.meas ac apsp_db find vdb(vout3) at=1
.meas ac apsn_db find vdb(vout4) at=1
.meas ac bw_hz when vdb(vout1)='ad_db-3.0103' cross=1
.meas ac ugf_hz when vdb(vout1)=0 cross=1
.meas ac pm_ol_deg find vp(vout1) when vdb(vout1)=0 cross=1
.meas ac acm_1k find vdb(vout2) at=1k
.meas ac ad_1k find vdb(vout1) at=1k
.meas ac apsp_1k find vdb(vout3) at=1k
.meas ac apsn_1k find vdb(vout4) at=1k
.meas ac acm_1m find vdb(vout2) at=1meg
.meas ac ad_1m find vdb(vout1) at=1meg
.meas ac apsp_1m find vdb(vout3) at=1meg
"""
if fd: ac+=""".meas ac addiff_db find par('20*log10(vm(vout1,x1.dn))') at=1
.meas ac bwdiff_hz when par('20*log10(vm(vout1,x1.dn))')='addiff_db-3.0103' cross=1
.meas ac ugfdiff_hz when par('20*log10(vm(vout1,x1.dn))')=0 cross=1
.meas ac dn_db find vdb(x1.dn) at=1
"""
ac+=".end\n"
lisac=run("ac",ac,base)
op=parse_op(lisac)
# ---- follower op + lstb
fol=INC+f"vdd vdd 0 1.2\nvss vss 0 0\nvcm vinp 0 {vcm}\nvprobe vfb vout dc 0 ac 1\nxdut vinp vfb vout vdd vss {sub}\ncl vout 0 {CL}\n.op\n.ac dec 20 10 10g\n.lstb mode=single vsource=vprobe\n.probe ac lstb(db) lstb(ph)\n.meas ac loop_db find par('lstb(db)') at=10\n.meas ac ugf_f when par('lstb(db)')=0 cross=1\n.meas ac pm_f find par('lstb(ph)') when par('lstb(db)')=0 cross=1\n.meas dc dummy param=0\n.end\n"
fol=fol.replace(".meas dc dummy param=0\n","")
lisf=run("fol",fol,base)
mf=meas(lisf); mf_op=parse_op(lisf)
# follower DC offset + power
fdc=INC+f"vdd vdd 0 1.2\nvss vss 0 0\nvcm vinp 0 {vcm}\nxdut vinp vout vout vdd vss {sub}\ncl vout 0 {CL}\n.op\n.dc vcm {vcm} {vcm} 0.1\n.meas dc vout_v find v(vout) at={vcm}\n.meas dc idd_a find par('abs(i(vdd))') at={vcm}\n.end\n"
if fd: fdc=INC+f"vdd vdd 0 1.2\nvss vss 0 0\nvcm vinp 0 {vcm}\nvn vinn 0 {vcm}\nxdut vinp vinn vout vdd vss {sub}\ncl vout 0 {CL}\n.op\n.dc vcm {vcm} {vcm} 0.1\n.meas dc vout_v find v(vout) at={vcm}\n.meas dc vdn_v find v(xdut.dn) at={vcm}\n.meas dc idd_a find par('abs(i(vdd))') at={vcm}\n.end\n"
lisd=run("dc",fdc,base); md=meas(lisd); opd=parse_op(lisd)
# ---- slew follower
def tran(name,mode):
    pw="200n";per="500n"
    if mode=='fol':
        src=f"vin vinp 0 pulse {vlo} {vhi} 20n 100p 100p {pw} {per}\nxdut vinp vout vout vdd vss {sub}\n"
    else:
        # open-loop diff step: vinp up, vinn down around vcm
        src=f"vin vinp 0 pulse {vlo} {vhi} 20n 100p 100p {pw} {per}\nvin2 vinn 0 pulse {vhi} {vlo} 20n 100p 100p {pw} {per}\nxdut vinp vinn vout vdd vss {sub}\n"
    d=INC+f"vdd vdd 0 1.2\nvss vss 0 0\n{src}cl vout 0 {CL}\ncder vout dsn 1e-15\nvder dsn 0 0\n.tran 5p 450n\n"
    d+=""".meas tran vstart find v(vout) at=15n
.meas tran vend_r find v(vout) at=215n
.meas tran vend_f find v(vout) at=445n
.meas tran v20r param='vstart+0.2*(vend_r-vstart)'
.meas tran v80r param='vstart+0.8*(vend_r-vstart)'
.meas tran t20r when v(vout)=v20r rise=1 td=20n
.meas tran t80r when v(vout)=v80r rise=1 td=20n
.meas tran sr_pos_pk max par('i(vder)/1e-15') from=t20r to=t80r
.meas tran sr_pos_avg param='(v80r-v20r)/(t80r-t20r)'
.meas tran t80f when v(vout)=v80r fall=1 td=220n
.meas tran t20f when v(vout)=v20r fall=1 td=220n
.meas tran sr_neg_pk min par('i(vder)/1e-15') from=t80f to=t20f
.meas tran sr_neg_avg param='(v80r-v20r)/(t20f-t80f)'
.meas tran itail_r max par('abs(i(vss))') from=20n to=100n
.meas tran itail_f max par('abs(i(vss))') from=220n to=300n
.meas tran itail_0 find par('abs(i(vss))') at=15n
.end
"""
    return meas(run(name,d,base)),d
tf,_=tran("tran_fol",'fol')
td,_=tran("tran_diff",'diff')
res={'ac':meas(lisac),'fol':mf,'dc':md,'tran_fol':tf,'tran_diff':td,'op':{k:v for k,v in opd.items()},'vcm':vcm,'vlo':vlo,'vhi':vhi}
json.dump(res,open(base+"/results.json","w"),indent=1)
print(json.dumps({k:v for k,v in res.items() if k!='op'},indent=1))
