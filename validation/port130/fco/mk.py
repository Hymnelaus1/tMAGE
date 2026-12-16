import sys,importlib
from gen import dut,PDK
import cfg; importlib.reload(cfg)
def hdr(v):
    return f"* {v['name']}: folded-cascode OTA ported from 130 nm foldedcascode_pm*.sp (ported by worker)\n* PINS: vinp vinn vout vdd vss"+(" vcm1 vcm2 (bias pins: pmos-cascode gate, nmos-cascode gate)" if v['bias_pins'] else "")+"\n* TECH: SAED90 n12/p12 TT_12, VDD 1.2 V, VSS 0"
def write(key):
    v=cfg.V[key]
    import os; os.makedirs(key,exist_ok=True)
    open(f"{key}/dut.inc","w").write(dut(v['name'],v['P'],v['bias_pins'],hdr(v)))
    return v
def inst(v,vp,vn,vo,vd='vdd',vs='0',pre='x'):
    return f"{pre} {vp} {vn} {vo} {vd} {vs} "+("vcm1 vcm2 " if v['bias_pins'] else "")+v['name']
def bias_src(v):
    return "vb1 vcm1 0 %s\nvb2 vcm2 0 %s\n"%tuple(v['bias_vals']) if v['bias_pins'] else ""
def head(v):
    return f".option post=2 measdgt=7 nomod\n.temp 25\n.include '{PDK}'\n.include 'dut.inc'\nvdd vdd 0 1.2\n"+bias_src(v)
def op(v):
    return head(v)+f"vcm vinp 0 {v['vcm']}\nlfb vout vinn 1g\n{inst(v,'vinp','vinn','vout','vdd','0','xota')}\ncl vout 0 1p\n.op\n.end\n"
if __name__=="__main__":
    k=sys.argv[1]; v=write(k)
    open(f"{k}/tb_op.sp","w").write(op(v))

def ac_loop(v):
    return head(v)+f"""vinp vinp 0 dc {v['vcm']} ac 1
lfb vout nx 1g
cfb nx 0 1g
{inst(v,'vinp','nx','vout','vdd','0','xota')}
cl vout 0 1p
.op
.ac dec 20 0.1 10g
.meas ac a0_db find vdb(vout) at=1
.meas ac bw3db_hz when vdb(vout)='a0_db-3' fall=1
.meas ac ugf_hz when vdb(vout)=0 fall=1
.meas ac ph_ugf_deg find vp(vout) at=ugf_hz
.meas ac pm_deg param='180+ph_ugf_deg'
.end
"""
def cmrr(v):
    b=bias_src(v)
    return head(v)+f"""vpd pd 0 dc {v['vcm']} ac 0.5
lfd vod nxd 1g
cfd nxd 0 1g
{inst(v,'pd','dnn','vod','vdd','0','xd')}
vsd dnn nxd dc 0 ac -0.5
cld vod 0 1p
vpc pc 0 dc {v['vcm']} ac 1
lfc voc nxc 1g
cfc nxc 0 1g
{inst(v,'pc','cnn','voc','vdd','0','xc')}
vsc cnn nxc dc 0 ac 1
clc voc 0 1p
.op
.ac dec 10 1 1g
.meas ac ad_1_db find vdb(vod) at=1
.meas ac acm_1_db find vdb(voc) at=1
.meas ac cmrr_dc_db param='ad_1_db-acm_1_db'
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac acm_1k_db find vdb(voc) at=1k
.meas ac cmrr_1k_db param='ad_1k_db-acm_1k_db'
.meas ac ad_1meg_db find vdb(vod) at=1meg
.meas ac acm_1meg_db find vdb(voc) at=1meg
.meas ac cmrr_1meg_db param='ad_1meg_db-acm_1meg_db'
.end
"""
def psrr(v):
    return head(v).replace("vdd vdd 0 1.2\n","vdd vdd 0 1.2\nvdd_ac vddp 0 dc 1.2 ac 1\nvss_ac vssn 0 dc 0 ac 1\n")+f"""vpd pd 0 dc {v['vcm']} ac 1
lfd vod nxd 1g
cfd nxd 0 1g
{inst(v,'pd','nxd','vod','vdd','0','xd')}
cld vod 0 1p
vpp pp 0 dc {v['vcm']}
lfp vop nxp 1g
cfp nxp 0 1g
{inst(v,'pp','nxp','vop','vddp','0','xp')}
clp vop 0 1p
vpn pn 0 dc {v['vcm']}
lfn von nxn 1g
cfn nxn 0 1g
{inst(v,'pn','nxn','von','vdd','vssn','xn')}
cln von 0 1p
.op
.ac dec 10 1 1g
.meas ac ad_1k_db find vdb(vod) at=1k
.meas ac aps_p_1k_db find vdb(vop) at=1k
.meas ac aps_n_1k_db find vdb(von) at=1k
.meas ac psrr_p_1k_db param='ad_1k_db-aps_p_1k_db'
.meas ac psrr_n_1k_db param='ad_1k_db-aps_n_1k_db'
.meas ac ad_1meg_db find vdb(vod) at=1meg
.meas ac aps_p_1meg_db find vdb(vop) at=1meg
.meas ac aps_n_1meg_db find vdb(von) at=1meg
.meas ac psrr_p_1meg_db param='ad_1meg_db-aps_p_1meg_db'
.meas ac psrr_n_1meg_db param='ad_1meg_db-aps_n_1meg_db'
.end
"""
def opm(v):
    return head(v)+f"""vcm vinp 0 {v['vcm']}
lfb vout vinn 1g
{inst(v,'vinp','vinn','vout','vdd','0','xota')}
cl vout 0 1p
.op
.dc vcm {v['vcm']} {v['vcm']} 0.1
.meas dc vout_v find v(vout) at={v['vcm']}
.meas dc vos_mv param='(vout_v-{v['vcm']})*1e3'
.meas dc idd_a find i(vdd) at={v['vcm']}
.meas dc p_w param='-idd_a*1.2'
.end
"""
def slew(v,lo,hi):
    return head(v)+f"""vinp vinp 0 pulse({lo} {hi} 20n 100p 100p 100n 200n)
{inst(v,'vinp','vout','vout','vdd','0','xota')}
cl vout 0 1p
.tran 20p 200n
.print tran v(vout) i(cl) v(vinp)
.end
"""
def icmr(v,vc):
    return head(v)+f"vcm vinp 0 {vc}\nlfb vout vinn 1g\n{inst(v,'vinp','vinn','vout','vdd','0','xota')}\ncl vout 0 1p\n.op\n.end\n"
def write_all(key):
    v=write(key)
    for n,f in [('tb_op',op),('tb_ac',ac_loop),('tb_cmrr',cmrr),('tb_psrr',psrr),('tb_opm',opm)]:
        open(f"{key}/{n}.sp","w").write(f(v))
    return v
