# ported by worker
def dut(name, P, bias_pins, header):
    L=P['L']; W=P['W']
    def m(n,d,g,s,b,ty,w,l,mm=1):
        return f"{n:<5}{d:<6}{g:<6}{s:<6}{b:<5}{ty} w={w}u l={l}u nf=2" + (f" m={mm}" if mm!=1 else "")
    o=[header]
    o.append(f".subckt {name} vinp vinn vout vdd vss"+(" vcm1 vcm2" if bias_pins else ""))
    o.append("* input pair (m1 gate = vinp non-inverting, m2 gate = vinn); output = drain of m16/m8")
    o.append(m('m1','n1','vinp','ns','vss','n12',W[1],L[1]))
    o.append(m('m2','n2','vinn','ns','vss','n12',W[1],L[1]))
    o.append("* tail: m3 diode -> m4")
    o.append(m('m3','nb','nb','vss','vss','n12',W[2],L[2],P.get('mtail',1)))
    o.append(m('m4','ns','nb','vss','vss','n12',W[2],L[2],P.get('mtail',1)))
    o.append("* NMOS cascode mirror: m5/m6 gates on nx (diode side), m7/m8 cascodes on vcm2")
    o.append(m('m5','s7','nx','vss','vss','n12',W[3],L[3]))
    o.append(m('m6','s8','nx','vss','vss','n12',W[3],L[3]))
    o.append(m('m7','nx','vcm2','s7','vss','n12',W[4],L[4]))
    o.append(m('m8','vout','vcm2','s8','vss','n12',W[4],L[4]))
    o.append("* PMOS folding sources m9,m10 (gate = n2g)")
    o.append(m('m9','n1','n2g','vdd','vdd','p12',W[5],L[5]))
    o.append(m('m10','n2','n2g','vdd','vdd','p12',W[5],L[5]))
    o.append("* self-biased reference: m11 diode, m12 mirror, m13 into m3 diode, m14 diode, rb to vss")
    o.append(m('m11','n2g','n2g','vdd','vdd','p12',W[6],L[6]))
    o.append(m('m12','nr','n2g','vdd','vdd','p12',W[6],L[6]))
    o.append(m('m13','nb','n14','n2g','vdd','p12',W[7],L[7]))
    o.append(m('m14','n14','n14','nr','vdd','p12',W[7],L[7]))
    o.append(f"rb   n14   vss   {P['Rb']}")
    o.append("* PMOS cascodes (gate vcm1)")
    o.append(m('m15','nx','vcm1','n1','vdd','p12',W[8],L[8]))
    o.append(m('m16','vout','vcm1','n2','vdd','p12',W[8],L[8]))
    if not bias_pins:
        B=P['B']
        o.append("* on-chip cascode gate voltages (mirror of m11 current into an NMOS diode)")
        o.append(m('m17','vcm1','n2g','vdd','vdd','p12',*B['m17']))
        o.append(m('mn17','vcm1','vcm1','vss','vss','n12',*B['mn17']))
        o.append(m('m18','vcm2','n2g','vdd','vdd','p12',*B['m18']))
        o.append(m('mn18','vcm2','vcm2','vss','vss','n12',*B['mn18']))
    o.append(f".ends {name}")
    return "\n".join(o)+"\n"

PDK="/home/hym/tmagev3/knowledge/golden90/common/saed90_tt12.inc"
def tb_op(vcm, bias_pins, bias_vals, dutf='dut.inc', name='xota', cl='1p'):
    s=f""".option post=2 measdgt=7 nomod
.temp 25
.include '{PDK}'
.include '{dutf}'
vdd vdd 0 1.2
vcm vinp 0 {vcm}
lfb vout vinn 1g
"""
    if bias_pins: s+=f"vb1 vcm1 0 {bias_vals[0]}\nvb2 vcm2 0 {bias_vals[1]}\n"
    s+=f"xota vinp vinn vout vdd 0 {'vcm1 vcm2 ' if bias_pins else ''}{NAME}\ncl vout 0 {cl}\n.op\n.end\n"
    return s
