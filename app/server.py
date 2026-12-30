#!/usr/bin/env python3
"""tMAGE arayüz sunucusu: yalnızca standart kütüphane, kurulum gerektirmez."""
import fcntl
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "engine"))
sys.path.insert(0, str(ROOT / "app"))
import flatwrap  # noqa: E402
import handoff  # noqa: E402
import pipeline  # noqa: E402
import sim  # noqa: E402
from log import glog  # noqa: E402
import subprocess  # noqa: E402
STATIC = Path(__file__).resolve().parent / "static"
CONFIG = ROOT / "config"
RUNS = ROOT / "runs"
STATE = CONFIG / "ui_state.json"
HOST = os.environ.get("TMAGE_HOST", "127.0.0.1")
PORT = int(os.environ.get("TMAGE_PORT", "8865"))

# Dosya tarayıcısının görebileceği kökler
FS_ROOTS = [Path.home(), Path("/run/media"), Path("/data"), Path("/opt/synopsys")]
TEXT_EXT = {".sp", ".cir", ".spice", ".scs", ".net", ".txt", ".inc", ".lib", ".md", ".json", ".py", ".lis", ".ma0", ".mt0", ".ms0", ".sch", ".sym"}
MAX_FILE = 2 * 1024 * 1024


def watch_run(proc, status_file):
    rc = proc.wait()
    from provenance import atomic_json
    state = json.loads(status_file.read_text()) if status_file.exists() else {}
    if state.get('pid') == proc.pid and state.get('state') == 'running':
        state.update(state='failed', stage='finished', error=f'Pipeline exited with code {rc} before publishing completion')
        atomic_json(status_file, state)


def cancel_run(d):
    from provenance import atomic_json
    status_file = d / 'logs' / 'status.json'
    if not status_file.exists():
        return {'ok': False, 'error': 'Run has not started'}
    with (d / '.launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = json.loads(status_file.read_text())
        if state.get('state') != 'running':
            return {'ok': True, 'state': state.get('state')}
        pid = int(state['pid'])
        try:
            command = (Path('/proc') / str(pid) / 'cmdline').read_bytes().split(b'\0')
            expected = [os.fsencode(ROOT / 'engine' / 'pipeline.py'), os.fsencode(d.resolve())]
            if command[1:3] != expected or os.getpgid(pid) != pid:
                return {'ok': False, 'error': 'Process identity does not match this run'}
            os.killpg(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        except FileNotFoundError:
            pass
        state.update(state='cancelled', stage='finished')
        atomic_json(status_file, state)
        return {'ok': True, 'state': 'cancelled'}


def start_run(d, resume=False):
    """Serialize launches and explicitly preserve completed work for resume."""
    with (d / '.launch.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        sf = d / 'logs' / 'status.json'
        if sf.exists():
            st = json.loads(sf.read_text())
            if st.get('state') == 'running' and st.get('pid'):
                try:
                    os.kill(int(st['pid']), 0)
                    return {'ok': False, 'error': 'Run is already active'}
                except OSError:
                    pass
        if not resume:
            for old in ('logs', 'stages', 'work', 'report.md', 'diagnostics.json'):
                target = d / old
                if target.is_dir():
                    shutil.rmtree(target)
                elif target.exists():
                    target.unlink()
            handoff.init_run(d, json.loads((d / 'job.json').read_text()), load_catalog())
        env = dict(os.environ, TMAGE_IMPROVED=os.environ.get('TMAGE_IMPROVED', '1'), TMAGE_NONINTERACTIVE='1')   # v5.7: the UI run has no terminal to ask on
        with (d / 'pipeline.err').open('a' if resume else 'w') as err:
            proc = subprocess.Popen([sys.executable, str(ROOT / 'engine' / 'pipeline.py'), str(d)],
                                    start_new_session=True, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=err)
        # Publish ownership before releasing the launch lock.
        from provenance import atomic_json
        atomic_json(sf, {'state': 'running', 'stage': 'starting', 'pid': proc.pid, 'resume': resume})
        threading.Thread(target=watch_run, args=(proc, sf), daemon=True).start()
        glog(f'run {"resumed" if resume else "started"}: {d.name}')
        return {'ok': True, 'resume': resume}


def read_env_file():
    env = {}
    f = CONFIG / "jetson.env"
    if f.exists():
        for line in f.read_text().splitlines():
            m = re.match(r'\s*export\s+(\w+)=(.*)', line)
            if m:
                env[m.group(1)] = m.group(2).strip().strip('"').strip("'")
    return env


def allowed(path: Path) -> bool:
    p = path.resolve()
    return any(p == r or r in p.parents for r in FS_ROOTS)


def host_is_private(url: str) -> bool:
    """Model listesi proxy'si yalnızca yerel/özel ağ/Tailscale adreslerine gider."""
    u = urllib.parse.urlparse(url)
    if u.scheme not in ("http", "https") or not u.hostname:
        return False
    try:
        for info in socket.getaddrinfo(u.hostname, None):
            ip = ipaddress.ip_address(info[4][0])
            if not (ip.is_private or ip.is_loopback or ip in ipaddress.ip_network("100.64.0.0/10")):
                return False
        return True
    except OSError:
        return False


def parse_netlist(text: str):
    """.subckt, .param, .inc ve mevcut analiz satırlarını çıkarır (+ devam satırları birleşik)."""
    lines = []
    for raw in text.splitlines():
        if raw.startswith("+") and lines:
            lines[-1] += " " + raw[1:].strip()
        else:
            lines.append(raw.rstrip())
    subckts, params, incs, analyses = [], [], [], []
    for ln in lines:
        s = ln.strip()
        low = s.lower()
        m = re.match(r"\.subckt\s+(\S+)\s*(.*)", s, re.I)
        if m:
            ports = [t for t in m.group(2).split() if "=" not in t]
            subckts.append({"name": m.group(1), "ports": ports})
        elif low.startswith(".param"):
            for k, v in re.findall(r"([A-Za-z_]\w*)\s*=\s*(\S+)", s):
                params.append({"name": k, "value": v})
        elif low.startswith((".inc", ".include", ".lib")):
            incs.append(s)
        elif re.match(r"\.(ac|dc|tran|noise|op|temp|tf|pz)\b", low):
            analyses.append(s.split()[0].lower())
    return {"subckts": subckts, "params": params, "includes": incs,
            "analyses": sorted(set(analyses)), "lines": len(lines),
            "flat": flatwrap.is_flat(text), "nets": flatwrap.top_nets(text) if not subckts else []}


def guess_topology(text: str, name: str = ""):
    """Önce dosya adı ve subckt adlarına, bulunamazsa netlist metnine bakar."""
    rules = [("BGR", ["bandgap", "bgr", "vref"]), ("FCO", ["foldedcascode", "fcascode", "fco", "folded"]),
             ("TSO", ["twostage", "two-stage", "miller", "tso"]), ("DA", ["diffamp", "diff_amp", "diff amp", "amp", "da"])]
    subs = " ".join(s["name"] for s in parse_netlist(text)["subckts"])
    for hay in ((name + " " + subs).lower(), text[:4000].lower()):
        tokens = set(re.split(r"[^a-z0-9]+", hay))
        for topo, keys in rules:
            if any(k in hay if len(k) > 3 else k in tokens for k in keys):
                return topo
    return None


def load_catalog():
    return json.loads((CONFIG / "catalog.json").read_text())


def tech_list():
    """Laneb: every record of config/tech/*.json for the technology step (the user must pick one; there is no default).
    Display extras (temperatures, parameter defaults) come from the catalog entry of the same id when it exists."""
    cat = {t["id"]: t for t in load_catalog().get("technologies", [])}
    out = []
    for f in sorted((CONFIG / "tech").glob("*.json")):
        try:
            r = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        c = cat.get(r.get("id"), {})
        sims = [r.get("simulator") or "hspice"] + [x for x in (c.get("simulators") or []) if x != r.get("simulator")]
        out.append({"id": r["id"], "label": r.get("label") or r["id"], "vdd": r.get("vdd"), "vss": r.get("vss", 0),
                    "corners": list((r.get("lib_lines") or {}).keys()) or ["TT"], "pdk": r.get("pdk", ""), "simulators": sims,
                    "temp": c.get("temp") or [-40, 27, 125], "param_defaults": c.get("param_defaults", {}),
                    "model_note": r.get("scale_note") or "", "device_style": r.get("device_style")})
    return out


def job_missing(job: dict):
    """Turkish stop text for a value the user must give (technology, DUT subckt, pin map consistency); None when complete."""
    if not (job.get("technology") or {}).get("id"):
        return ("Problem: no technology (PDK) was selected. Cause: the user selects the technology; the tool does not guess it from the netlist and has no default. "
                "What to do: choose a PDK from the technology list and save again.")
    pm = job.get("pin_map")
    if pm is not None and not str(pm.get("subckt") or "").strip():
        return ("Problem: no DUT subckt was selected. Cause: the user selects the DUT in the pin panel; the tool does not assume the first subckt. "
                "What to do: choose the subcircuit from the DUT list in the pin panel.")
    if job.get("wrap") and not (job["wrap"].get("name") and job["wrap"].get("ports") and job["wrap"].get("source")):
        return "Problem: the wrapper name or the port nets are missing for the flat netlist. What to do: type the name and select the ports in the 'Wrap as subckt' step."
    return None


def _model_evidence(text: str):
    """(model names used by M/X elements and .model cards, lines of .lib/.inc/.include) of a SPICE text, comments and continuation joined.
    N6a (S3fix): only these count as evidence of a technology; a word such as `name=p12` in an xschem .sch is not a model card."""
    models, libs = set(), []
    lines = []
    for raw in text.splitlines():
        if raw.startswith("+") and lines:
            lines[-1] += " " + raw[1:].strip()
        else:
            lines.append(raw.strip())
    for ln in lines:
        if not ln or ln[0] in "*$;":
            continue
        t = ln.split("$")[0].split()
        if not t:
            continue
        h = t[0].lower()
        if h in (".model", ".lib", ".inc", ".include"):
            if h == ".model" and len(t) > 1:
                models.add(t[1].lower())
            else:
                libs.append(ln.lower())
        elif h[0] in "mx" and re.match(r"^[mx][\w.$#]*$", h):
            pos = [x for x in t[1:] if "=" not in x]
            if h[0] == "m" and len(pos) >= 5:
                models.add(pos[4].lower())
            elif h[0] == "x" and pos:
                models.add(pos[-1].lower())
    return models, libs


NO_TECH_MSG = ("No technology (PDK) was given. Problem: the technology id comes from the user, the tool never chooses it from the netlist. "
               "Cause: the request carries no technology id. What to do: select the technology in the technology list (or put its id in the job) and repeat.")


def detect_tech(text: str):
    """Evidence of the technology a netlist was written for (model-card / .lib evidence), else None. It is a hint for a consistency check
    (tech_check) and for the adaptation helper; it never selects the technology of a run (the user gives it)."""
    models, libs = _model_evidence(text)
    lib = " ".join(libs)
    if any(m.startswith("sky130_fd_pr__") for m in models) or "sky130_fd_pr__" in lib:
        return "sky130"
    if models & {"nfet", "pfet"} or "130nm" in lib:
        return "gtu130"
    if models & {"n12", "p12", "n12_lvt", "p12_lvt", "n12_hvt", "p12_hvt"} or "saed90" in lib:
        return "saed90"
    return None


def tech_check(text: str, tech_id):
    """{"ok", "error", "warning"}: the user's technology id against the netlist's model/.lib evidence. No id -> error (NO_TECH_MSG), no fallback;
    evidence that names another technology -> warning text (the run is not stopped, the user decides); no evidence or the same id -> no warning."""
    if not tech_id or not str(tech_id).strip():
        return {"ok": False, "error": NO_TECH_MSG, "warning": None}
    found = detect_tech(text)
    if found and found != tech_id:
        return {"ok": True, "error": None,
                "warning": f"The netlist's model names / .lib lines look like technology '{found}', but technology '{tech_id}' was selected. "
                           f"The selected technology is used; check that the netlist belongs to it."}
    return {"ok": True, "error": None, "warning": None}


def adapt_netlist(text: str, dst_id: str, pdk: str = "", corner: str = "TT"):
    """Netlisti kaynak teknolojiden hedef teknolojiye çevirir. Yaptığı ve yapamadığı şeyleri raporlar."""
    techs = {t["id"]: t for t in load_catalog()["technologies"]}
    src_id, dst = detect_tech(text), techs[dst_id]
    if src_id is None:
        return {"ok": False, "error": "The source technology could not be determined (no model name found)."}
    if src_id == dst_id:
        return {"ok": True, "text": text, "source": src_id, "report": ["Netlist zaten bu teknolojide."], "changed": 0}
    src, report, changed, xfix = techs[src_id], [], 0, 0
    pairs = []
    sd, dd = src.get("devices", {}), dst.get("devices", {})
    for role in ("nmos", "pmos", "pnp"):
        if role in sd and role in dd:
            pairs.append((sd[role], dd[role]))
    out = []
    for ln in text.splitlines():
        s_ = ln.strip().lower()
        if s_.startswith(("*", ".model")):
            out.append(ln)
            continue
        new, hit = ln, 0
        for a, b in pairs:
            new, n = re.subn(r"(?<![\w.])" + re.escape(a) + r"(?![\w])", b, new, flags=re.I)
            changed += n
            hit += n
        if hit and src_id == "sky130":
            # SKY130 modelleri alt devredir (XM...); SAED90 HSPICE modelleri doğrudan MOSFET'tir (M...)
            fixed = re.sub(r"^(\s*)X(M\w*)", r"\1\2", new, flags=re.I)
            xfix += fixed != new
            new = fixed
        out.append(new)
    res = "\n".join(out)
    # Eski model include satırlarını tek bir .lib ile değiştir
    inc_re = re.compile(r"^\s*\.(inc|include)\s+[\"']?([^\"'\s]*(nfet|pfet|pnp|130nm)[^\"'\s]*)[\"']?.*$", re.I | re.M)
    removed = inc_re.findall(res)
    res = inc_re.sub("", res)
    if dst_id == "saed90":
        lib = (pdk or dst["pdk"]).rstrip("/") + "/" + dst["lib_file"]
        sec = dst["lib_section"].format(corner=corner.upper())
        header = f"* tMAGE: {src_id} -> saed90 adaptation\n.lib '{lib}' {sec}\n"
        if corner.upper() != "TT" and re.search(r"(?im)^\s*q\w*\s", res):
            header += f".lib '{lib}' BJT_12\n"
            report.append("The corner is not TT and there is a BJT: BJT_12 was added separately (it only comes ready inside TT_12).")
        res = header + res
        report.append(f"Model library: .lib '{lib}' {sec}")
    else:
        res = f"* tMAGE: {src_id} -> {dst_id} adaptation (add the model file by hand)\n" + res
        report.append("The model file of the target technology was not added automatically.")
    report.insert(0, f"{changed} model name(s) changed: " + ", ".join(f"{a} → {b}" for a, b in pairs))
    if removed:
        report.append(f"{len(removed)} old .inc line(s) removed.")
    if xfix:
        report.append(f"{xfix} transistor line(s) changed XM... → M... (SKY130 subcircuit, SAED90 direct model).")
    ssup, dsup = src.get("supply", {}), dst.get("supply", {})
    if ssup.get("mode") != dsup.get("mode") or ssup.get("vss") != dsup.get("vss"):
        report.append(f"WARNING: the supply scheme differs ({ssup.get('mode')} VSS={ssup.get('vss')} → {dsup.get('mode')} VSS={dsup.get('vss')}). "
                      "review the pVSS/pVDD .param and source lines.")
    if re.search(r"(?i)\.param\s+lcm\w*\s*=", res):
        report.append(f"WARNING: the .param Lcmd/Lcm value is about {src.get('lmin')}; the target Lmin is {dst.get('lmin')}. The sizes must be adjusted.")
    report.append("WARNING: the W/L and the .param size files (param_*.cir) are for the old technology; the testbench measurements run, but the values must be resized.")
    return {"ok": True, "text": res, "source": src_id, "report": report, "changed": changed}


WAVE_EXT = {".tr0", ".ac0", ".sw0", ".sw1", ".tr1", ".ac1"}      # HSPICE waveform files WaveView can open
TEXT_EXT = {".sp", ".lis", ".ms0", ".mt0", ".ma0", ".st0", ".json", ".log", ".md"}


def run_dir(name):
    d = RUNS / Path(name or "").name
    return d if (d / "job.json").exists() else None


def safe_run_file(d, rel):
    """Resolves rel inside run dir d; None if it escapes the run or is missing."""
    f = (d / rel).resolve()
    return f if f.is_file() and d.resolve() in f.parents else None


def run_files(d):
    out = []
    for f in sorted((d / "work").glob("cand*/*")):
        ext = f.suffix.lower()
        if ext in WAVE_EXT or ext in (".sp", ".lis", ".json", ".ms0", ".mt0", ".ma0"):
            out.append({"cand": f.parent.name, "name": f.name, "rel": str(f.relative_to(d)), "kind": "wave" if ext in WAVE_EXT else ("netlist" if ext == ".sp" else "measure"),
                        "size": f.stat().st_size})
    for name in ('manifest.json', 'diagnostics.json'):
        f = d / name
        if f.is_file():
            out.append({'cand': 'Run', 'name': name, 'rel': name, 'kind': 'diagnostic', 'size': f.stat().st_size})
    return out


def llm_trace(d, since):
    """LLM exchanges (prompt + reply) of a run, files after index `since`."""
    files = sorted((d / "logs" / "llm").glob("*.json"))
    items = []
    for f in files[since:]:
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        msgs = j.get("messages") or []
        items.append({"file": f.name, "stage": j.get("stage"), "model": j.get("model"), "attempt": j.get("attempt"), "ms": j.get("ms"),
                      "prompt_tokens": j.get("prompt_tokens"), "output_tokens": j.get("output_tokens"), "errors": j.get("errors"),
                      "system": next((m.get("content", "") for m in msgs if m.get("role") == "system"), "")[:6000],
                      "user": "\n\n".join(m.get("content", "") for m in msgs if m.get("role") == "user")[:12000],
                      "diagnostics": j.get("diagnostics", {}), "response": str(j.get("response", ""))[:30000]})
    return {"items": items, "total": len(files)}


def make_wave(sp):
    """Copies a testbench to wave_<name>.sp with .option post + .probe, runs HSPICE, returns the waveform file (or None)."""
    lines = sp.read_text(errors="replace").splitlines()
    low = "\n".join(lines).lower()
    probes = [f".probe {k} v(*)" for k in ("ac", "tran", "dc") if re.search(rf"^\s*\.{k}\b", low, re.M)]
    wsp = sp.with_name("wave_" + sp.name)
    wsp.write_text("\n".join(lines[:1] + [".option post=2 probe"] + probes + lines[1:]) + "\n")
    sim.run_hspice(sp.parent, wsp.name)
    for ext in (".tr0", ".ac0", ".sw0"):
        w = wsp.with_suffix(ext)
        if w.exists():
            return w
    return None


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):  # sessiz
        pass

    def _json(self, obj, code=200):
        data = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > 8 * 1024 * 1024:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path in ("/", "/index.html"):
                data = (STATIC / "index.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif u.path == "/demo":   # demo page (additive; linked from nowhere else)
                data = (STATIC / "demo.html").read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            elif u.path.startswith("/api/demo/"):
                if str(Path(__file__).resolve().parent) not in sys.path:   # python -I drops the script dir
                    sys.path.insert(0, str(Path(__file__).resolve().parent))
                import demo_support
                sid = q.get("id", [""])[0]
                if u.path == "/api/demo/scenarios":
                    self._json({"scenarios": demo_support.listing()})
                elif u.path == "/api/demo/job":     # job body the page posts to /api/jobs
                    env = read_env_file()
                    llm = re.sub(r"/v1/?$", "", env.get("OLLAMA_URL", "http://127.0.0.1:11434/v1"))
                    self._json({"job": demo_support.build_job(sid, q.get("llm", [llm])[0], q.get("model", ["qwen3:8b"])[0], srv=sys.modules[__name__])})
                elif u.path == "/api/demo/asset":
                    f = demo_support.asset(sid, q.get("name", ["circuit"])[0])
                    if not f:
                        return self._json({"error": "no schematic"}, 404)
                    data = f.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/svg+xml")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif u.path == "/api/demo/report":     # report.md of a live run as plain text
                    f = RUNS / Path(q.get("dir", [""])[0]).name / "report.md"
                    if not f.is_file():
                        return self._json({"error": "no report"}, 404)
                    data = f.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif u.path == "/api/demo/saved":
                    s = demo_support.saved(sid)
                    if s and q.get("file", [""])[0] == "report":   # plain-text report.md link
                        data = s["report"].encode()
                        self.send_response(200)
                        self.send_header("Content-Type", "text/plain; charset=utf-8")
                        self.send_header("Content-Length", str(len(data)))
                        self.end_headers()
                        return self.wfile.write(data)
                    self._json(s if s else {"error": "no saved result"}, 200 if s else 404)
                else:
                    self._json({"error": "not found"}, 404)
            elif u.path == "/api/config":
                cat = load_catalog()
                cat["technologies"] = tech_list()   # laneb: every config/tech record, no default
                env = read_env_file()
                base = env.get("OLLAMA_URL", "http://127.0.0.1:11434/v1")
                cat["env"] = {"ollama_url": re.sub(r"/v1/?$", "", base), "ollama_model": env.get("OLLAMA_MODEL", ""),
                              "ollama_models": env.get("OLLAMA_MODELS", "").split()}
                cat["roots"] = [str(r) for r in FS_ROOTS if r.exists()]
                cat["usb_tb"] = next((str(p) for p in Path("/run/media").glob("*/*/*/tb")), "")
                cat["home"] = str(Path.home())
                self._json(cat)
            elif u.path == "/api/state":
                self._json(json.loads(STATE.read_text()) if STATE.exists() else {})
            elif u.path == "/api/fs":
                p = Path(q.get("path", [str(Path.home())])[0]).expanduser()
                if not allowed(p) or not p.is_dir():
                    return self._json({"error": "Folder not accessible"}, 403)
                items = []
                for e in sorted(p.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower())):
                    if e.name.startswith("."):
                        continue
                    try:
                        isdir = e.is_dir()
                        items.append({"name": e.name, "dir": isdir, "size": 0 if isdir else e.stat().st_size})
                    except OSError:
                        pass
                self._json({"path": str(p.resolve()), "parent": str(p.resolve().parent), "items": items[:800]})
            elif u.path == "/api/file":
                p = Path(q.get("path", [""])[0]).expanduser()
                if not allowed(p) or not p.is_file() or p.suffix.lower() not in TEXT_EXT:
                    return self._json({"error": "Dosya okunamaz"}, 403)
                if p.stat().st_size > MAX_FILE:
                    return self._json({"error": "File larger than 2 MB"}, 413)
                text = p.read_text(errors="replace")
                bad = flatwrap.check_spice(text, p.name)
                if bad:
                    return self._json({"error": bad}, 422)
                self._json({"path": str(p.resolve()), "name": p.name, "text": text, "tech": detect_tech(text),
                            "parsed": parse_netlist(text), "guess": guess_topology(text, p.name)})
            elif u.path == "/api/models":
                url = q.get("url", [""])[0].rstrip("/")
                url = re.sub(r"/v1$", "", url)
                if not host_is_private(url):
                    return self._json({"ok": False, "error": "Only local/private-network/Tailscale addresses"}, 400)
                t0 = time.time()
                try:
                    with urllib.request.urlopen(url + "/api/tags", timeout=5) as r:
                        d = json.load(r)
                    def pb(t):  # "4.2B" / "494.03M" -> milyar
                        t = (t or "").upper()
                        try:
                            return float(t[:-1]) / (1000 if t.endswith("M") else 1)
                        except ValueError:
                            return 0.0
                    models = []
                    for m in d.get("models", []):
                        det, gb = m.get("details", {}), round(m.get("size", 0) / 1e9, 1)
                        # 4B altı model kullanılmaz; ~9 GB üstü Orin Nano belleğine sığmaz (Ollama çöker)
                        why = "under 4B" if pb(det.get("parameter_size")) < 3.9 else ("not enough memory" if gb > 9 else "")
                        models.append({"name": m["name"], "size_gb": gb, "params": det.get("parameter_size", ""),
                                       "quant": det.get("quantization_level", ""), "ok": not why, "why": why})
                    self._json({"ok": True, "ms": int((time.time() - t0) * 1000), "models": models})
                except Exception as e:
                    self._json({"ok": False, "error": f"Could not connect: {e}"})
            elif u.path == "/api/run/log":
                d = RUNS / Path(q.get("dir", [""])[0]).name
                logf = d / "logs" / "run.log"
                lines = logf.read_text(errors="replace").splitlines() if logf.exists() else []
                since = int(q.get("since", ["0"])[0])
                sf = d / "logs" / "status.json"
                self._json({"lines": lines[since:], "total": len(lines), "status": json.loads(sf.read_text()) if sf.exists() else {"state": "hazir"},
                            "stages": handoff.status(d) if (d / "context.json").exists() else [],
                            "report": (d / "report.md").read_text() if (d / "report.md").exists() else "",
                            "diagnostics": json.loads((d / "diagnostics.json").read_text()) if (d / "diagnostics.json").exists() else {}})
            elif u.path == "/api/run":
                d = RUNS / Path(q.get("dir", [""])[0]).name
                if not (d / "context.json").exists():
                    return self._json({"error": "run not found"}, 404)
                self._json({"dir": d.name, "context": json.loads((d / "context.json").read_text()), "stages": handoff.status(d)})
            elif u.path == "/api/run/trace":
                d = run_dir(q.get("dir", [""])[0])
                if not d:
                    return self._json({"error": "run not found"}, 404)
                self._json(llm_trace(d, int(q.get("since", ["0"])[0])))
            elif u.path == "/api/run/diagnostics":
                d = run_dir(q.get("dir", [""])[0])
                if not d:
                    return self._json({"error": "run not found"}, 404)
                f = d / "diagnostics.json"
                self._json(json.loads(f.read_text()) if f.exists() else {"analyses": [], "candidates": []})
            elif u.path == "/api/run/files":
                d = run_dir(q.get("dir", [""])[0])
                if not d:
                    return self._json({"error": "run not found"}, 404)
                self._json({"files": run_files(d), "wv": bool(shutil.which("wv"))})
            elif u.path == "/api/run/filetext":
                d = run_dir(q.get("dir", [""])[0])
                f = safe_run_file(d, q.get("rel", [""])[0]) if d else None
                if not f or f.suffix.lower() not in TEXT_EXT:
                    return self._json({"error": "file not available"}, 404)
                self._json({"name": f.name, "text": f.read_text(errors="replace")[:200000]})
            elif u.path == "/api/jobs":
                jobs = []
                for d in sorted(RUNS.glob("*/job.json"), reverse=True)[:30]:
                    try:
                        j = json.loads(d.read_text())
                        jobs.append({"dir": d.parent.name, "name": j.get("name"), "topology": j.get("topology"),
                                     "created": j.get("created"), "analyses": len(j.get("analyses", []))})
                    except Exception:
                        pass
                self._json({"jobs": jobs})
            else:
                self._json({"error": "not found"}, 404)
        except Exception as e:
            self._json({"error": str(e)}, 500)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            body = self._body()
            if u.path == "/api/run/start":
                d = RUNS / Path(body.get("dir", "")).name
                if not (d / "context.json").exists():
                    return self._json({"ok": False, "error": "run not found"}, 404)
                self._json(start_run(d, resume=body.get("resume") is True))
            elif u.path == "/api/run/cancel":
                d = run_dir(body.get("dir"))
                self._json(cancel_run(d) if d else {"ok": False, "error": "run not found"})
            elif u.path == "/api/run/open":
                d = run_dir(body.get("dir"))
                f = safe_run_file(d, body.get("rel", "")) if d else None
                if not f or f.suffix.lower() not in WAVE_EXT | {".sp"}:
                    return self._json({"ok": False, "error": "only a testbench (.sp) or an HSPICE waveform file can be opened in WaveView"}, 400)
                env = sim.hspice_env()
                wv = shutil.which("wv", path=env.get("PATH"))
                if not wv:
                    return self._json({"ok": False, "error": "wv (WaveView) not found in the tool PATH from config/env.sh"})
                if not env.get("DISPLAY"):
                    return self._json({"ok": False, "error": "no DISPLAY: start the server from a graphical session or with X11 forwarding"})
                if f.suffix.lower() == ".sp":      # re-simulate a copy with waveform output (the run itself writes none)
                    if not pipeline.license_reachable():
                        return self._json({"ok": False, "error": "HSPICE license unreachable (VPN?)"})
                    f = make_wave(f)
                    if not f:
                        return self._json({"ok": False, "error": "no waveform produced; see the .lis file of the wave_ copy"})
                subprocess.Popen([wv, str(f)], cwd=str(f.parent), start_new_session=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                glog(f"WaveView opened: {d.name}/{f.name}")
                self._json({"ok": True, "file": f.name})
            elif u.path == "/api/parse":
                text = body.get("text", "")
                bad = flatwrap.check_spice(text, body.get("file_name", ""))
                if bad:
                    return self._json({"error": bad})
                out = {"parsed": parse_netlist(text), "tech": detect_tech(text),
                       "guess": guess_topology(text, body.get("name", ""))}
                if body.get("tech"):   # N6a: the user's id against the evidence; no id given here is not an error (parse only)
                    out["tech_warning"] = tech_check(text, body["tech"])["warning"]
                self._json(out)
            elif u.path == "/api/wrap":
                # flat netlist -> wrapper subckt text (preview; the job save rebuilds it server-side from the original text)
                ports = body.get("ports") or list(((body.get("pin_map") or {}).get("pins") or {}).values())
                self._json(flatwrap.wrap_flat(body.get("text", ""), body.get("name", ""), ports))
            elif u.path == "/api/adapt":
                chk = tech_check(body.get("text", ""), body.get("tech"))   # S3fix: no silent saed90 target
                if not chk["ok"]:
                    return self._json({"ok": False, "error": chk["error"]})
                r = adapt_netlist(body.get("text", ""), body["tech"], body.get("pdk", ""), body.get("corner", "TT"))
                r["parsed"] = parse_netlist(r["text"]) if r.get("ok") else None
                self._json(r)
            elif u.path == "/api/state":
                STATE.write_text(json.dumps(body, ensure_ascii=False, indent=1))
                self._json({"ok": True})
            elif u.path == "/api/jobs":
                miss = job_missing(body)
                if miss:
                    return self._json({"ok": False, "error": miss})
                name = re.sub(r"[^\w\-]+", "_", body.get("name") or "devre").strip("_") or "devre"
                stamp = time.strftime("%Y%m%d_%H%M%S")
                d = RUNS / f"{stamp}_{name}"
                d.mkdir(parents=True, exist_ok=True)
                body["created"] = time.strftime("%Y-%m-%d %H:%M:%S")
                body["status"] = "hazir"
                (d / "job.json").write_text(json.dumps(body, ensure_ascii=False, indent=2))
                # Devre netliste kopyalanır, böylece iş tek başına yeniden üretilebilir
                if body.get("wrap"):     # flat netlist: the wrapper is built here from the untouched original, circuit_original.sp keeps it
                    w = flatwrap.wrap_flat(body["wrap"].get("source") or body.get("netlist_original") or "", body["wrap"].get("name"), body["wrap"].get("ports"))
                    if not w["ok"]:
                        shutil.rmtree(d, ignore_errors=True)
                        return self._json({"ok": False, "error": w["error"]})
                    (d / "circuit_original.sp").write_text(body["wrap"].get("source") or body.get("netlist_original") or "")
                    body["netlist_text"] = w["text"]
                    body["circuit"] = dict(body.get("circuit") or {}, parsed=parse_netlist(w["text"]))
                    (d / "wrap_report.json").write_text(json.dumps({k: w[k] for k in ("subckt", "ports", "dropped", "kept_sources")}, ensure_ascii=False, indent=1))
                    (d / "job.json").write_text(json.dumps(body, ensure_ascii=False, indent=2))
                if body.get("netlist_text"):
                    (d / "circuit.sp").write_text(body["netlist_text"])
                handoff.init_run(d, body, load_catalog())
                glog(f"job saved: {d.name} ({body.get('topology')}, {len(body.get('analyses', []))} analyses)")
                self._json({"ok": True, "dir": str(d), "stages": handoff.status(d)})
            else:
                self._json({"error": "not found"}, 404)
        except (Exception, sim.LicenseError) as e:
            self._json({"error": str(e)}, 500)


if __name__ == "__main__":
    RUNS.mkdir(exist_ok=True)
    srv = ThreadingHTTPServer((HOST, PORT), H)
    print(f"tMAGE UI: http://{HOST}:{PORT}  (stop with Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
