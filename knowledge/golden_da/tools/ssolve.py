import re
def parse_dut(path):
    devs = []; sub = None
    for ln in open(path):
        ln = ln.strip()
        if not ln or ln.startswith('*'): continue
        t = ln.split()
        if t[0].lower() == '.subckt': sub = t[1]; pins = t[2:]
        elif t[0][0].lower() == 'm': devs.append(('m', t[0], t[1], t[2], t[3], t[4], t[5]))
        elif t[0][0].lower() == 'r':
            v = t[3]; v = float(re.sub('k', 'e3', v.lower())); devs.append(('r', t[0], t[1], t[2], v))
    return sub, pins, devs
def solve(path, op, drive, prefix='xi0.'):
    """DC small-signal solve at the op. drive: dict pin->ac value for vinp/vinn/vdd; other pins ground. returns v(vout)"""
    sub, pins, devs = parse_dut(path)
    nodes = []
    for d in devs:
        for n in (d[2:6] if d[0] == 'm' else d[2:4]):
            if n not in nodes: nodes.append(n)
    fixed = {p: drive.get(p, 0.0) for p in pins if p != 'vout'}
    for p in pins:
        if p not in nodes: nodes.append(p)
    unk = [n for n in nodes if n not in fixed]
    idx = {n: i for i, n in enumerate(unk)}
    n_ = len(unk); G = [[0.0]*n_ for _ in range(n_)]; b = [0.0]*n_
    def stamp(n, coef_nodes, sign=1.0):
        # current leaving node n (into device) = sum coef*v
        if n not in idx: return
        for m, c in coef_nodes:
            if m in idx: G[idx[n]][idx[m]] += sign * c
            else: b[idx[n]] -= sign * c * fixed[m]
    for d in devs:
        if d[0] == 'r':
            g = 1.0 / d[4]
            for a, o in ((d[2], d[3]), (d[3], d[2])): stamp(a, [(a, g), (o, -g)])
        else:
            _, nm, nd, ng, ns, nb, mod = d
            o = op[prefix + nm]; gm, gds, gmb = abs(o['gm']), abs(o['gds']), abs(o['gmb'])
            # i_D (into drain) = gm(vg-vs)+gmb(vb-vs)+gds(vd-vs); source gets -i_D
            co = [(ng, gm), (nb, gmb), (nd, gds), (ns, -(gm + gmb + gds))]
            stamp(nd, co, 1.0); stamp(ns, co, -1.0)
    v = gauss(G, b)
    return v[idx['vout']]

def gauss(A, b):
    n = len(b); M = [A[i][:] + [b[i]] for i in range(n)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i])); M[i], M[p] = M[p], M[i]
        for r in range(i + 1, n):
            f = M[r][i] / M[i][i]
            for c in range(i, n + 1): M[r][c] -= f * M[i][c]
    x = [0.0] * n
    for i in range(n - 1, -1, -1):
        x[i] = (M[i][n] - sum(M[i][c] * x[c] for c in range(i + 1, n))) / M[i][i]
    return x
