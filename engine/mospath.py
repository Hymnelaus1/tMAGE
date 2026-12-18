"""Element path of a DUT transistor, read from the HSPICE `.op` MOSFET table (S2 of docs/59, audit item A1).

SAED90: every transistor is a bare M element inside the DUT sub-circuit, so DUT device `m2` is `xdut.m2`.
Open PDKs (GF180, SKY130, IHP, PTM wrappers): the DUT instantiates an X wrapper and the real MOSFET is one level lower,
so DUT device `xm2` is `xdut.xm2.m0` (GF180), `xdut.xm2.msky130_fd_pr__nfet_01v8`, `xdut.xm2.msg13_lv_nmos`.

`mos_path(dev, table, rec)` resolves the path of one DUT device from the table of a `.op` run (`table(lis_text)`):
  1. a table entry whose path is `xdut.<dev>`                        -> bare M element (path `xdut.<dev>`);
  2. table entries whose instance is `xdut.<dev>` (X wrapper)       -> `xdut.<dev>.<element>`; with several MOSFETs inside the wrapper
     (ambiguous) the technology record's `inner_element` regex picks the main one, else MosPathError;
  3. a table entry whose name is a truncated prefix of <dev> (HSPICE cuts long element names in the table) -> unique prefix match.
The table cuts long element names too (`msg13_lv` for `msg13_lv_nmos`); the full inner name is then taken from the wrapper sub-circuit
in the record's model files (unique prefix match), because `.print lx3(...)` needs the full name.

The card of a technology with wrapper devices carries `mos_paths` = {device: path below the DUT instance} (`xm2` -> `xm2.m0`). Every consumer
(cardgen probe prints, methods i1(), guards, textbook) goes through `rel(card, dev)` / `dev_key(...)`. A card without `mos_paths` (SAED90)
behaves exactly as before: the path is `xdut.<dev>` and the table key is the element name.
Standard library only, plus the .lis table parser of scripts/score_golden.py (read-only use, as in guards.py).
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from score_golden import parse_op, num  # noqa: E402

import tech as techmod  # noqa: E402

DUT = "xdut"


class MosPathError(ValueError):
    pass


def rows(lis_text):
    """Every column of the first `.op` MOSFET table, in table order, duplicates kept: [{inst, element, params}] (lower case).
    Same reading as score_golden.parse_op, but not collapsed into a dict: HSPICE cuts instance names at 10 and element names at 8
    characters, so different devices of a hierarchical DUT can show the same (inst, element) pair."""
    out = []
    lines = (lis_text or "").splitlines()
    i = 0
    while i < len(lines) and "**** mosfets" not in lines[i]:
        i += 1
    i += 1
    insts, cur, seen = [], [], set()
    skip = False
    while i < len(lines):
        st = lines[i].strip()
        i += 1
        if st.startswith("*") and "mosfets" not in st:
            break
        if not st:
            continue
        m = re.match(r"^(gam eff|\w+)\s*(.*)$", st)
        if not m:
            continue
        label, rest = m.group(1), m.group(2).split()
        # N1 (S3fix): same rule as score_golden.parse_op: block 1 of every column group only (PSP prints a second block after each group with its own vds/vth/gm)
        if label == "subckt":
            skip = False
        if st.lower().startswith("psp official") or (label not in ("subckt", "element") and label in seen):
            skip = True   # second block of the same column group: ignored up to the next `subckt` row (the next column group of the first table)
        if skip:
            continue
        if label in ("subckt", "element"):
            seen = set()
        else:
            seen.add(label)
        if label == "subckt":
            insts, cur = rest, []
        elif label == "element":
            names = [t.split(":", 1)[-1] for t in rest]
            ir = insts + [""] * (len(names) - len(insts)) if len(insts) < len(names) else insts
            cur = [{"inst": str(ir[k]).lower(), "element": names[k].lower(), "params": {}} for k in range(len(names))]
            out += cur
        elif cur and len(rest) == len(cur):
            for row, tok in zip(cur, rest):
                if label == "region":
                    row["params"]["region"] = tok
                elif label == "model":
                    row["params"]["model"] = tok
                else:
                    v = num(tok)
                    if v is not None:
                        row["params"][label.replace(" ", "_")] = v
    return out


def table(lis_text, inst=DUT):
    """Entries of the first `.op` MOSFET table that belong to DUT instance `inst` (name `xdut`, or `xdut.<sub>`):
    [{inst, element, path, rel, params}] in table order. rel = path below the DUT instance (`xm2.m0`, or `m2`)."""
    out = []
    inst = inst.lower()
    for r in rows(lis_text):
        i, e = r["inst"], r["element"]
        if i == inst:
            out.append({"inst": i, "element": e, "path": f"{i}.{e}", "rel": e, "params": r["params"]})
        elif i.startswith(inst + "."):
            out.append({"inst": i, "element": e, "path": f"{i}.{e}", "rel": f"{i[len(inst) + 1:]}.{e}", "params": r["params"]})
    return out


def keyed(lis_text, mos_paths):
    """[(DUT copy name, device key, params)] of the whole `.op` table for a card with mos_paths (wrapper technologies).
    Device key = DUT-level device name (`xm2` for `xdut.xm2.m0`). Raises MosPathError when two rows get the same key: the table names are cut
    (hierarchical DUT) and the rows cannot be told apart (read those devices with .print by path instead)."""
    out, seen = [], set()
    for r in rows(lis_text):
        copy = r["inst"].split(".")[0]
        key = dev_key(r["inst"], r["element"], mos_paths)
        if (copy, key) in seen:
            raise MosPathError(f"the .op table cannot be read per device: {copy}.{key} appears twice (cut names such as {r['inst']}.{r['element']}); "
                               "the DUT hierarchy is too deep for HSPICE's table, use .print with the full element path")
        seen.add((copy, key))
        out.append((copy, key, r["params"]))
    return out


# ---- full inner element names of a wrapper sub-circuit, from the record's model files (the .op table cuts long names)
def _read(p):
    try:
        return Path(p).read_text(errors="ignore")
    except OSError:
        return ""


def _model_files(rec, corner, pdk, limit=40):
    todo = [Path(f) for f in techmod.lib_files(rec, corner, pdk)]
    seen, out = set(), []
    while todo and len(out) < limit:
        f = todo.pop(0)
        if str(f) in seen or not f.exists():
            continue
        seen.add(str(f))
        out.append(f)
        for m in re.finditer(r"(?im)^\s*\.(?:include|inc|lib)\s+['\"]?([^'\"\s]+)", _read(f)):
            g = Path(m.group(1))
            todo.append(g if g.is_absolute() else f.parent / g)
    return out


def wrapper_elements(rec, model, pdk=None, corner="TT"):
    """Lower-case names of the M elements inside `.subckt <model>` of the record's model files ([] when not found)."""
    if not model:
        return []
    names = []
    for f in _model_files(rec, corner, pdk):
        txt = _read(f)
        for m in re.finditer(r"(?ims)^\s*\.subckt\s+" + re.escape(model) + r"\b(.*?)^\s*\.ends\b", txt):
            for ln in m.group(1).splitlines():
                t = ln.split()
                if t and t[0][0].lower() == "m" and not ln.lstrip().startswith("*"):
                    n = t[0].lower()
                    if n not in names:
                        names.append(n)
    return names


def _inner_ok(rec, name):
    rx = (rec or {}).get("inner_element")
    return bool(rx) and bool(re.search(rx, name, re.I))


def _full_name(element, rec, model, pdk, corner):
    """The table may show a truncated inner element name; return the full name when the wrapper's definition gives exactly one."""
    if _inner_ok(rec, element):
        return element
    cands = wrapper_elements(rec, model, pdk, corner)
    if element in cands:
        return element
    pre = [c for c in cands if c.startswith(element)]
    if len(pre) == 1:
        return pre[0]
    return element


def _find(dev, tab, rec, model, pdk, corner, inst):
    dev = str(dev).lower()
    inst = inst.lower()
    bare = [e for e in tab if e["rel"] == dev]
    if len(bare) == 1:
        return bare[0]["path"], bare[0]
    wrapped = [e for e in tab if e["inst"] == f"{inst}.{dev}"]
    if wrapped:
        if len(wrapped) > 1:
            pick = [e for e in wrapped if _inner_ok(rec, e["element"])]
            if len(pick) != 1:
                raise MosPathError(f"device {dev}: the .op table lists {len(wrapped)} MOSFETs inside it "
                                   f"({', '.join(e['element'] for e in wrapped)}) and the technology record's inner_element "
                                   f"({(rec or {}).get('inner_element')}) does not single one out")
            wrapped = pick
        name = _full_name(wrapped[0]["element"], rec, model, pdk, corner)
        return f"{wrapped[0]['inst']}.{name}", wrapped[0]
    pre = [e for e in tab if e["inst"] == inst and dev.startswith(e["element"]) and len(e["element"]) < len(dev)]
    if len(pre) == 1:
        return f"{inst}.{dev}", pre[0]   # element name only cut by the table; the netlist name is the full one
    raise MosPathError(f"device {dev}: not found in the .op table (searched {inst}.{dev} and {inst}.{dev}.<inner>)")


def mos_path(dev, tab, rec=None, model=None, pdk=None, corner="TT", inst=DUT):
    """Full element path (`xdut.m2`, `xdut.xm2.m0`) of DUT device `dev` from the .op table `tab` (see table()).
    model: the wrapper sub-circuit name of the device (for the full inner name); rec: technology record (inner_element fallback).
    Raises MosPathError when the table does not single the device out (use resolve() for hierarchical DUTs with cut names)."""
    return _find(dev, tab, rec, model, pdk, corner, inst)[0]


def _cut(table_text, full_name):
    """True when `table_text` is `full_name` or its first characters (HSPICE cuts instance names at 10 and element names at 8 characters)."""
    return full_name == table_text or (len(table_text) < len(full_name) and full_name.startswith(table_text))


def _static(d, models, rec, pdk, corner, inst):
    """Path below the DUT from the netlist hierarchy alone: bare M `<dev>`, wrapper `<dev>.<inner element>`; the inner element name is the one
    M element of the wrapper sub-circuit (model files of the record), chosen by the record's inner_element when there are several."""
    if d not in models:
        return d
    names = wrapper_elements(rec, models[d], pdk, corner)
    pick = [n for n in names if _inner_ok(rec, n)] or names
    if len(pick) != 1:
        raise MosPathError(f"device {d}: the inner MOSFET name of {models[d]} is not unique in the model files ({', '.join(names) or 'not found'}); "
                           f"technology record inner_element: {(rec or {}).get('inner_element')}")
    return f"{d}.{pick[0]}"


def _resolve(devs, tab, rec, models, pdk, corner, inst):
    """{dev: (path below the DUT, table row or None)}, [errors]. Unique table entries give the path and the row. Devices whose table names are cut
    (hierarchical DUT: `xdut.xbg.x` for every device of a sub-circuit, elements cut to `msky130_`; HSPICE does not list them in netlist order, so
    the row of a device is NOT known) get the path built from the netlist and the record's inner_element, row None. That fallback is only
    accepted when the cut names of all built paths are the same multiset as the table's rows (same number of devices, same cut names)."""
    out, pending, errs = {}, [], []
    models = {str(k).lower(): v for k, v in (models or {}).items()}
    for d in devs:
        d = str(d).lower()
        try:
            p, row = _find(d, tab, rec, models.get(d), pdk, corner, inst)
            out[d] = (p[len(inst) + 1:], row)
        except MosPathError as e:
            pending.append((d, str(e)))
    if not pending:
        return out, []
    from collections import Counter
    for d, why in pending:
        try:
            out[d] = (_static(d, models, rec, pdk, corner, inst), None)
        except MosPathError as e:
            errs.append(str(e))
    if errs:
        return {k: v for k, v in out.items() if v[1] is not None}, errs
    li = max([len(r["inst"]) for r in tab] or [0])
    le = max([len(r["element"]) for r in tab] or [0])
    want = Counter((r["inst"], r["element"]) for r in tab)
    have = Counter()
    for d in devs:
        pth = f"{inst}.{out[str(d).lower()][0]}"
        head, _, elem = pth.rpartition(".")
        have[(head[:li], elem[:le])] += 1
    if want != have:
        return {k: v for k, v in out.items() if v[1] is not None}, [
            f"the .op table has {sum(want.values())} MOSFET rows under {inst} ({len(want)} different cut names), the netlist paths give "
            f"{sum(have.values())} ({len(have)} different cut names): " + "; ".join(f"{k[0]}.{k[1]} x{want[k]} vs x{have[k]}" for k in sorted(set(want) | set(have)) if want[k] != have[k])[:300]]
    return out, []


def resolve(devs, tab, rec=None, models=None, pdk=None, corner="TT", inst=DUT):
    """({dev: path below the DUT instance} for every device, [error text per unresolved device]). Full path = `<inst>.<value>`.
    models: {dev: wrapper subckt name} for the devices that are X wrappers (others are bare M elements).
    Unique table entries are used directly (mos_path); when some device is ambiguous (cut instance names of a hierarchical DUT) the whole
    list is matched in table order with the cut names as check (_ordered)."""
    out, errs = _resolve(devs, tab, rec, models, pdk, corner, inst)
    return {d: v[0] for d, v in out.items()}, errs


def rel(mos_paths, dev):
    """Path of `dev` below the DUT instance: the entry of the card's `mos_paths` ({dev: path}), else the device name itself (bare M)."""
    mp = mos_paths or {}
    return mp.get(str(dev).lower(), mp.get(dev, dev))


def full(mos_paths, dev, inst=DUT):
    return f"{inst}.{rel(mos_paths, dev)}"


def dev_key(inst, element, mos_paths=None, dut_inst=None):
    """DUT-level device name of a table entry (inst, element). With mos_paths (wrapper technologies): the part of `inst` below the DUT
    instance when it is a mapped device; else the element name (the historical key, SAED90)."""
    if mos_paths:
        parts = str(inst).lower().split(".")[1:]
        rest = ".".join(parts)
        if rest in mos_paths:
            return rest
        r2 = ".".join(parts + [str(element).lower()])
        for d, p in mos_paths.items():
            if p == r2:
                return d
    return str(element).lower()


def read_devices(lis_text, devs, rec=None, models=None, pdk=None, corner="TT", inst=DUT):
    """{dev: {path, vds, vdsat, vth, gm, id, region, model}} of the DUT devices `devs` from the `.op` table of `lis_text`.
    Devices that cannot be resolved are left out (resolve() gives the reasons). Values are as in the table (signed, PMOS negative)."""
    res, _ = _resolve(devs, table(lis_text, inst), rec, models, pdk, corner, inst)
    out = {}
    for d, (rel_path, row) in res.items():
        v = row["params"] if row else {}   # row None: cut table names, the device cannot be told apart in the table (read it with .print by path)
        out[d] = {"path": f"{inst}.{rel_path}", "vds": v.get("vds"), "vdsat": v.get("vdsat"), "vth": v.get("vth"), "gm": v.get("gm"),
                  "id": v.get("id"), "region": v.get("region"), "model": v.get("model"), "in_table": row is not None}
    return out
