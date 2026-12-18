"""Technology records: one JSON file per technology in config/tech/<id>.json (S1 of docs/59).

Fields: id, label, simulator, vdd, vss, temp_nom, pdk, lib_lines {corner: [HSPICE line with {pdk}]}, extra_libs {corner: [line]}
(+ extra_libs_if: regex on the DUT text that switches them on), devices {role: model-name regex}, device_style (m|x), inner_element
(regex, used by S2), scale_note, mismatch (optional, used by S4).
Loading prefers config/tech/<id>.json; a technology that only exists in config/catalog.json is converted (SAED90-style lib_file/lib_section
or a ready `inc` line), so the old catalog entries keep working."""
import json
import re
from pathlib import Path

CONFIG = Path(__file__).resolve().parent.parent / "config"
TECH_DIR = CONFIG / "tech"
DEFAULT_ID = "saed90"
_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+$")


class TechError(ValueError):
    pass


def _from_catalog(tid, catalog=None):
    if catalog is None:
        try:
            catalog = json.loads((CONFIG / "catalog.json").read_text())
        except OSError:
            return None
    t = next((x for x in catalog.get("technologies", []) if x.get("id") == tid), None)
    if not t:
        return None
    rec = {"id": tid, "label": t.get("label"), "simulator": (t.get("simulators") or ["hspice"])[0], "vdd": t.get("vdd"),
           "vss": (t.get("supply") or {}).get("vss", 0), "temp_nom": None, "pdk": t.get("pdk", ""), "lib_lines": {}, "extra_libs": {},
           "devices": t.get("devices", {}), "device_style": None, "inner_element": None, "scale_note": "", "mismatch": None}
    for c in t.get("corners") or ["TT"]:
        if t.get("lib_file") and t.get("lib_section"):
            rec["lib_lines"][c] = [".lib '{pdk}/%s' %s" % (t["lib_file"], t["lib_section"].format(corner=c.upper()))]
        elif t.get("inc"):
            rec["lib_lines"][c] = [t["inc"]]
    return rec


def load(tid, catalog=None):
    """The record of technology `tid`: config/tech/<id>.json first, else the catalog entry converted. None when unknown."""
    if not isinstance(tid, str) or not _ID_RE.match(tid) or ".." in tid:   # S3c: the id comes from the job/UI; it must name a file inside config/tech/
        return None
    f = (TECH_DIR / f"{tid}.json").resolve()
    if f.parent != TECH_DIR.resolve():
        return None
    if f.exists():
        return json.loads(f.read_text())
    return _from_catalog(tid, catalog)


def require(tid, catalog=None):
    if not tid:   # S3fix: the technology is given by the user; there is no default (DEFAULT_ID is not used)
        raise TechError("No technology (PDK) was given. Problem: the technology id comes from the user, the tool never chooses it. "
                        "Cause: the job carries no technology id. What to do: select the technology and repeat.")
    rec = load(tid, catalog)
    if rec is None:
        raise TechError(f"technology '{tid}' has no record (config/tech/{tid}.json) and no catalog entry")
    return rec


def ids():
    return sorted(p.stem for p in TECH_DIR.glob("*.json"))


def _key(lines_by_corner, corner):
    for k in lines_by_corner or {}:
        if k.upper() == str(corner).upper():
            return k
    return None


def lib_lines(rec, corner, pdk=None):
    """The model-library lines of one corner with {pdk} filled (pdk of the job/user, else the record's). [] when the corner is not defined."""
    k = _key(rec.get("lib_lines"), corner)
    if k is None:
        return []
    root = (pdk or rec.get("pdk") or "").rstrip("/")
    return [ln.replace("{pdk}", root) for ln in rec["lib_lines"][k]]


def extra_lines(rec, corner, dut_text="", pdk=None):
    """Extra library lines of a corner (e.g. SAED90 BJT_12), only when the DUT text matches extra_libs_if (if given)."""
    k = _key(rec.get("extra_libs"), corner)
    if k is None or not rec["extra_libs"][k]:
        return []
    rx = rec.get("extra_libs_if")
    if rx and not re.search(rx, dut_text or ""):
        return []
    root = (pdk or rec.get("pdk") or "").rstrip("/")
    return [ln.replace("{pdk}", root) for ln in rec["extra_libs"][k]]


def context_lib_line(rec, corner, pdk=None):
    """Value of context.technology.lib_lines[corner] (a string). A single `.lib 'path' SECTION` line keeps the short historical form
    'path SECTION'; several lines are joined with newlines."""
    lines = lib_lines(rec, corner, pdk)
    if len(lines) == 1:
        m = re.match(r"(?i)^\.lib\s+['\"]([^'\"]+)['\"]\s+(\S+)\s*$", lines[0])
        if m:
            return f"{m.group(1)} {m.group(2)}"
    return "\n".join(lines)


def lib_files(rec, corner, pdk=None):
    """Paths that the library lines of a corner point at (for hashing)."""
    out = []
    for ln in lib_lines(rec, corner, pdk):
        m = re.match(r"(?i)^\.(?:lib|inc|include)\s+['\"]?([^'\"\s]+)", ln)
        if m:
            out.append(m.group(1))
    return out


def deck_header(rec, corner, dut_text="", pdk=None, temp=None):
    """Header text for an assembled deck: library lines, extra libs, then .temp. Raises TechError when the corner has no library line."""
    lines = lib_lines(rec, corner, pdk)
    if not lines:
        raise TechError(f"technology '{rec.get('id')}' has no library line for corner '{corner}' (config/tech/{rec.get('id')}.json lib_lines)")
    t = temp if temp is not None else rec.get("temp_nom")
    if t is None:
        raise TechError(f"technology '{rec.get('id')}' has no nominal temperature (temp_nom)")
    return "\n".join(lines + extra_lines(rec, corner, dut_text, pdk)) + "\n" + f".temp {t:g}\n"


def temp_nom(rec):
    t = (rec or {}).get("temp_nom")
    if t is None:
        raise TechError(f"technology '{(rec or {}).get('id')}' has no nominal temperature (temp_nom)")
    return float(t)


def vdd_of(rec, user=None):
    """VDD: the user's value (job) first, else the record's. No default: raises TechError when neither exists."""
    for v in (user, (rec or {}).get("vdd")):
        try:
            if v not in (None, "", 0, "0"):
                return float(v)
        except (TypeError, ValueError):
            pass
    raise TechError("VDD is not given: set it in the job or in the technology record (vdd)")


def role_of_model(rec, model):
    """Role (nmos, pmos, nmos_lvt, ...) of a model name by the record's regexes, else None."""
    for role, rx in (rec.get("devices") or {}).items():
        try:
            if re.search(rx, model, re.I):
                return role
        except re.error:
            continue
    return None
