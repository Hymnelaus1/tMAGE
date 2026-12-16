import json,re,shutil,sys
sys.path.insert(0,'.'); import cfg
for key in ['fcpm','fcpml']:
    v=cfg.V[key]; R=json.load(open(f'{key}/result.json')); n=v['name']
    shutil.copy(f'{key}/dut.inc',f'/home/hym/tmagev3/circuits/fco/{n}.inc')
    pins=["vinp","vinn","vout","vdd","vss"]+(["vcm1","vcm2"] if v['bias_pins'] else [])
    roles={"vdd":"supply_pos","vss":"supply_neg","vinp":"input_pos","vinn":"input_neg","vout":"output"}
    if v['bias_pins']: roles.update({"vcm1":"bias_voltage","vcm2":"bias_voltage"})
    devs=[]
    for l in open(f'{key}/dut.inc'):
        p=l.split()
        if p and p[0][0]=='m' and p[0]!='.ends':
            kv=dict(x.split('=') for x in p[6:] if '=' in x)
            devs.append(dict(name=p[0],type='n' if p[5]=='n12' else 'p',model=p[5],w=float(kv['w'].rstrip('u'))*1e-6,l=float(kv['l'].rstrip('u'))*1e-6,nf=float(kv['nf']),m=float(kv.get('m',1)),d=p[1],g=p[2],s=p[3],b=p[4]))
    bias={"vdd":1.2,"vss":0.0,"vcm":v['vcm'],"vbias":None,"ibias":None,"cl":1e-12,"temp":25}
    if v['bias_pins']: bias["vcm1"]=v['bias_vals'][0]; bias["vcm2"]=v['bias_vals'][1]
    how=("Supplies: 'vdd vdd 0 1.2', 'vss vss 0 0' (use node 0 for vss). "+
      ("Bias pins vcm1 (PMOS cascode gates m15/m16) and vcm2 (NMOS cascode gates m7/m8) must be driven by ideal DC sources: 'vb1 vcm1 0 %.2f', 'vb2 vcm2 0 %.2f'. The tail/folding currents are set on chip by the self-biased branch m11-m14 + rb (no external current). "%v['bias_vals'] if v['bias_pins'] else
       "No external bias pin: tail/folding currents come from the self-biased branch m11-m14 + rb, and the two cascode gate voltages (vcm1, vcm2 internal nodes) from m17/mn17 and m18/mn18. ")+
      f"Input common mode {v['vcm']} V: 'vin vinp 0 dc {v['vcm']}'; for open-loop AC tests hold vinn with a DC servo ('lfb vout vinn 1g', 'cfb vinn 0 1g') and drive vinp only. Load 'cl vout 0 1p'. Instance: 'xdut vinp vinn vout vdd vss "+("vcm1 vcm2 " if v['bias_pins'] else "")+f"{n}'.")
    card=dict(id=n,topology="folded_cascode_OTA_NMOS_input_self_biased",family="OTA",subckt=n,dut_file=f"circuits/fco/{n}.inc",pins=pins,roles=roles,bias=bias,bias_how=how,
      icmr=R['icmr'],
      notes=["Ported by worker from 130 nm foldedcascode_pm*.sp / foldedlcascode.sp (same topology in all four files) to SAED90 n12/p12 TT_12.",
             "NMOS input pair m1 (vinp, non-inverting) / m2 (vinn); tail m4 mirrored from m3; PMOS folding sources m9/m10; PMOS cascodes m15/m16; NMOS cascode mirror m5-m8 with m5/m6 gates on the diode-side output node; output = drain of m16/m8.",
             f"ICMR {R['icmr'][0]}-{R['icmr'][1]} V is the follower range where every MOSFET has Vds > Vdsat + 50 mV (10 mV steps at the edges); VCM {v['vcm']} V.",
             "pin order follows the porting request (vinp vinn vout vdd vss [bias]); this differs from golden FCO90 (vdd vss vinn vinp vout)."],
      metrics=dict(a0_db=R['a0_db'],ugf_hz=R['ugf_hz'],pm_deg=R['pm_deg'],cmrr_db=R['cmrr_1k_db'],power_w=R['p_w'],sr_vus=R['sr_min_vus']),
      auto=dict(technology="saed90",mos_count=len(devs),devices=devs,passives=[dict(name="rb",nodes=["n14","vss"],value=v['P']['Rb'])],internal_sources=[],source_netlist=f"/home/hym/tmagev3/circuits/fco/{n}.inc",
        adaptation=["130 nm -> SAED90 n12/p12, +-0.75 V supplies -> single 1.2 V, W/L rescaled, bias generated/exposed (see validation/port130/fco/REPORT.md)"]))
    json.dump(card,open(f'/home/hym/tmagev3/circuits/fco/{n}.card.json','w'),indent=1)
    print(n,len(devs))
