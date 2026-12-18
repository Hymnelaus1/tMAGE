"""Netlist reader (MOS + R/C), parallel merge, dummy detection, role classification via engine/topo.py (read-only)."""
import re, sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.dont_write_bytecode = True
sys.path.insert(0, str(ROOT / "engine"))
import topo  # noqa: E402  (read-only use of classify)

SI = {"t": 1e12, "g": 1e9, "meg": 1e6, "k": 1e3, "m": 1e-3, "u": 1e-6, "n": 1e-9, "p": 1e-12, "f": 1e-15}


def num(s, params=None):
    s = str(s).strip().strip("'\"{}")
    if params and s in params:
        return float(params[s])
    if params and re.fullmatch(r"[\w\s\.\*\+\-/()]+", s) and re.search(r"[A-Za-z_]", s):
        try:
            return float(eval(s, {"__builtins__": {}}, dict(params)))
        except Exception:
            pass
    m = re.fullmatch(r"([+-]?[\d.]+(?:e[+-]?\d+)?)\s*(meg|[tgkmunpf])?[a-z]*", s.lower())
    if not m:
        return None
    return float(m.group(1)) * SI.get(m.group(2) or "", 1.0)


def eng(v, unit=""):
    if v is None:
        return "?"
    for sc, suf in ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""), (1e-3, "m"), (1e-6, "u"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f")):
        if abs(v) >= sc * 0.9999:
            x = v / sc
            return ("%.3g" % x) + suf + unit
    return "0" + unit


def tokens(line):
    return re.findall(r"""[^\s=]+=(?:'[^']*'|"[^"]*"|\S+)|'[^']*'|\S+""", line)


def read_lines(path, subckt=None):
    raw = []
    for l in open(path, errors="replace").read().splitlines():
        if l.startswith("+") and raw:
            raw[-1] += " " + l[1:]
        else:
            raw.append(l)
    out, cur, want = [], None, subckt
    for l in raw:
        t = l.strip()
        if not t or t.startswith("*") or t.startswith("**"):
            continue
        low = t.lower()
        if low.startswith(".subckt"):
            cur = tokens(t)[1]
            if want and cur != want:
                cur = "~skip"
            continue
        if low.startswith(".ends"):
            cur = None
            continue
        if cur == "~skip" or (want and cur is None):
            continue
        out.append(t)
    return out


def is_p(model):
    m = model.lower()
    return m[0] == "p" or "pmos" in m or "pfet" in m


def parse(path, subckt=None, params=None, unit_default=1.0):
    devs, pas = [], []
    for t in read_lines(path, subckt):
        tk = tokens(t)
        nm = tk[0]
        k = nm[0].lower()
        if k in "mx" and len(tk) >= 6 and re.search(r"fet|mos|^[np]\d|^[np]12", tk[5].lower()):
            kv = {a.lower(): b for a, b in (x.split("=", 1) for x in tk[6:] if "=" in x)}
            w = num(kv.get("w"), params); l = num(kv.get("l"), params)
            if w is not None and unit_default != 1.0 and not re.search(r"[a-z]", kv["w"].lower()):
                w *= unit_default; l = (l or 0) * unit_default
            nf = num(kv.get("nf") or kv.get("ng") or kv.get("fingers"), params) or 1
            m = num(kv.get("m"), params) or 1
            devs.append(dict(name=nm, d=tk[1], g=tk[2], s=tk[3], b=tk[4], model=tk[5], type="p" if is_p(tk[5]) else "n",
                             w=w, l=l, nf=nf, m=m))
        elif k in "rc" and len(tk) >= 4:
            pas.append(dict(name=nm, nodes=tk[1:3], value=str(num(tk[3], params) if num(tk[3], params) is not None else tk[3])))
    return devs, pas


def lc(devs):
    return [{**d, **{k: d[k].lower() for k in "dgsb"}, "name": d["name"].lower(), "orig": d["name"]} for d in devs]


def normalize(devs, rails_pos, rails_neg, inputs):
    """Fix drain/source orientation: rail terminal = source; input pair: common node = source."""
    for d in devs:
        rs = rails_pos if d["type"] == "p" else rails_neg
        if d["d"] in rs and d["s"] not in rs:
            d["d"], d["s"] = d["s"], d["d"]
    orient_bfs(devs, rails_pos, rails_neg)
    pair = [d for d in devs if d["g"] in inputs]
    if len(pair) >= 2:
        cnt = {}
        for d in pair:
            for n in (d["d"], d["s"]):
                cnt[n] = cnt.get(n, 0) + 1
        com = [n for n, c in cnt.items() if c == len(pair)]
        if com:
            for d in pair:
                if d["d"] == com[0]:
                    d["d"], d["s"] = d["s"], d["d"]


def orient_bfs(devs, rails_pos, rails_neg):
    """Non-rail devices: source = channel terminal nearer to its own supply rail (BFS over same-type channels)."""
    for typ, rs in (("p", rails_pos), ("n", rails_neg)):
        ds = [d for d in devs if d["type"] == typ]
        dist = {r: 0 for r in rs}
        ch = True
        while ch:
            ch = False
            for d in ds:
                for a, b in ((d["d"], d["s"]), (d["s"], d["d"])):
                    if a in dist and dist[a] + 1 < dist.get(b, 99):
                        dist[b] = dist[a] + 1; ch = True
        for d in ds:
            if d["d"] in rs or d["s"] in rs:
                continue
            if dist.get(d["d"], 99) < dist.get(d["s"], 99):
                d["d"], d["s"] = d["s"], d["d"]


def dummy_reason(d, pos, neg):
    if d["d"] == d["s"]:
        return "drain = source"
    if d["type"] == "n" and d["g"] in neg:
        return "gate tied off (rail)"
    if d["type"] == "p" and d["g"] in pos:
        return "gate tied off (rail)"
    return None


def merge(devs):
    groups, idx = [], {}
    for d in devs:
        key = (d["type"], d["model"], d["g"], d["b"], frozenset((d["d"], d["s"])) if d["d"] != d["s"] else (d["d"],), d["w"], d["l"], d["nf"], d["m"])
        if key in idx:
            groups[idx[key]]["members"].append(d["orig"])
        else:
            idx[key] = len(groups)
            groups.append({**d, "members": [d["orig"]]})
    return groups


def analyse(path, subckt, pins_roles, params=None, unit_default=1.0, cl=None, mos_only_names=None):
    """pins_roles: {pin: role}. Returns dict(groups, dummies, passives, topo, rails...)."""
    devs, pas = parse(path, subckt, params, unit_default)
    devs_l = lc(devs)
    roles = {p.lower(): r for p, r in pins_roles.items()}
    rp = {p for p, r in roles.items() if r == "supply_pos"}; rn = {p for p, r in roles.items() if r == "supply_neg"} | {"0", "gnd"}
    ins = {p for p, r in roles.items() if r in ("input_pos", "input_neg")}
    normalize(devs_l, rp, rn, ins)
    dummies, live = [], []
    for d in devs_l:
        r = dummy_reason(d, rp, rn)
        (dummies.append((d, r)) if r else live.append(d))
    groups = merge(live)
    card = {"roles": roles, "auto": {"devices": [dict(g, name=g["name"]) for g in groups],
                                     "passives": [dict(name=p["name"], nodes=p["nodes"], value=p["value"]) for p in pas]}}
    t = topo.classify(card)
    return dict(groups=groups, dummies=dummies, passives=pas, topo=t, roles=roles, rp=rp, rn=rn, card=card)
