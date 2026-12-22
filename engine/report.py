"""Report (docs/67): report_data.json is built from the run state, report.md is rendered from it by a deterministic template.
Every number, unit, threshold, status, cause text, option and observation sentence comes from the script. The LLM only writes the comment fields
(section 10 and the 'LLM yorumu' column); each sentence passes the docs/62 (b) check 2 against report_data.json, failed sentences are dropped and counted.
Same data -> same bytes. Values are formatted with SI prefixes; raw values stay in report_data.json (full precision, SI base units)."""
import json
import re
from pathlib import Path

SYSTEM_LABEL = "LLM kullanılmadı"
TEST_ORDER = ("ac_loop", "cmrr", "psrr", "tran_slew", "offset", "power_area")
STATUS_TR = {"not_run": "Uygulanmadı", "measured": "Ölçüldü", "failed": "Başarısız", "unmeasurable": "Ölçülemez (N)", "missing": "Eksik", "measured_warn": "Ölçüldü-uyarı"}
MAIN_METRIC = {"ac_loop": "gain", "cmrr": "cmrr", "psrr": "psrr", "tran_slew": "slewrate", "offset": "vos", "power_area": "power"}
# (code, Turkish name, unit, method/source text). Order of section 4.
METRICS = (("gain", "Kazanç", "dB", "ac_loop; .ac, düşük frekans kazancı"), ("ugf", "Birim kazanç frekansı", "Hz", "ac_loop; .ac, 0 dB geçişi"),
           ("phase_margin", "Faz payı", "deg", "ac_loop; UGF'de 180° - |faz| (A&H 2e Sec. 6.2 p.255: en az 45°, 60° tercih)"), ("bw", "Bant genişliği", "Hz", "ac_loop; -3 dB noktası"),
           ("cmrr", "CMRR", "dB", "cmrr; ortak mod / fark kazancı"), ("psrr", "PSRR", "dB", "psrr; besleme / fark kazancı"),
           ("sr_rise", "Slew hızı yükselen (SR+)", "V/s", "tran_slew; %20-%80 pencerede tepe dV/dt"), ("sr_fall", "Slew hızı düşen (SR-)", "V/s", "tran_slew; %20-%80 pencerede tepe dV/dt"),
           ("slewrate", "Slew hızı (min kenar)", "V/s", "tran_slew; iki kenarın küçüğü"), ("sr_ratio", "SR oranı (ölçülen / I/C sınırı)", "", "tran_slew; bant 0.90-1.20 (deneysel, docs/47); sınır A&H 2e Sec. 5.2 p.193 Eq. 5.2-36"),
           ("vos", "Giriş offseti", "V", "offset; DC çıkış / kazanç"), ("power", "Güç", "W", "power_area; VDD x akım"))
SYSTEMATIC = ("cmrr", "psrr", "vos")
CODE_TEST = {"gain": "ac_loop", "ugf": "ac_loop", "phase_margin": "ac_loop", "bw": "ac_loop", "cmrr": "cmrr", "psrr": "psrr", "sr_rise": "tran_slew", "sr_fall": "tran_slew",
             "slewrate": "tran_slew", "sr_ratio": "tran_slew", "vos": "offset", "power": "power_area"}
PREFIX = ((1e9, "G"), (1e6, "M"), (1e3, "k"), (1.0, ""), (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"), (1e-12, "p"), (1e-15, "f"))


def _plain(x, digits=4):
    """Number text without an exponent (the report never shows 2.176e+07)."""
    t = f"{x:.{digits}g}"
    return f"{x:.0f}" if "e" in t else t


def si(v, unit, digits=4):
    """SI-prefixed text of a raw SI value: 2.176e7 V/s -> '21.76 V/µs', 4.153e7 Hz -> '41.53 MHz', 1.728e-5 V -> '17.28 µV'. dB, deg, ratios are plain."""
    if v is None or isinstance(v, bool):
        return "—"
    if isinstance(v, str):
        return v
    if unit == "dB":
        return f"{v:.2f} dB"
    if unit == "deg":
        return f"{v:.1f} °"
    if unit == "":
        return f"{v:.3f}"
    if v == 0:
        return f"0 {unit}"
    base, per = (unit, None)
    if unit == "V/s":   # slew is shown per microsecond
        return _plain(v / 1e6, digits) + " V/µs"
    a = abs(v)
    for f, p in PREFIX:
        if a >= f * 0.9995:
            return _plain(v / f, digits) + f" {p}{base}"
    return _plain(v / 1e-15, digits) + f" f{base}"


EXP = re.compile(r"(?<![\w.])(-?\d+(?:\.\d+)?[eE][+-]?\d+)(?:(\s?)(V/s|Hz|F|A|W|V|s|Ω|ohm))?(?![\w.])")


def deexp(text):
    """No exponent notation in the report (docs/67 rule 5): '3.7e+07 V/s' -> '37 V/µs', '5e-13 F' -> '500 fF'; a bare '5e-13' -> '0.0000000000005'."""
    from decimal import Decimal

    def f(m):
        v, unit = float(m.group(1)), m.group(3)
        if unit in ("V/s", "Hz", "F", "A", "W", "V", "s"):
            return si(v, unit)
        t = format(Decimal(m.group(1)), "f")
        return t + (m.group(2) + unit if unit else "")
    return EXP.sub(f, text)


def cell(s):
    return str(s).replace("|", "/").replace("\n", " ")


# ================================================================== data
def build(inp):
    """inp: plain dict from the pipeline (see Pipeline.report_inputs). -> report_data dict (JSON-serialisable, deterministic)."""
    tests = inp.get("tests") or {}
    metrics = inp.get("metrics") or {}
    analyses = {r["test_id"]: r for r in (inp.get("analyses") or [])}
    rules = inp.get("rules") or {}
    spec = {x["name"]: x for x in (inp.get("spec") or [])}
    d = {"schema_version": 1, "meta": inp["meta"], "inputs": inp.get("inputs") or [], "card": inp.get("card") or {}, "decisions": inp.get("decisions") or [],
         "warnings": [], "diagnosis": inp.get("diagnosis") or [], "observations": inp.get("observations") or [], "files": inp.get("files") or [], "checks": inp.get("checks") or {},
         "second_run": inp.get("second_run"), "comments": None, "stopped": inp.get("stopped")}
    # measurements
    rows = []
    for code, name, unit, how in METRICS:
        raw = None
        if code in ("sr_rise", "sr_fall", "sr_ratio"):
            ts = (tests.get("tran_slew") or {}).get("measures") or {}
            raw = ts.get(code if code != "sr_ratio" else "sr_ratio")
            if code == "sr_ratio" and raw is None and ts.get("sr_ratio_rise") is not None:
                raw = min(ts["sr_ratio_rise"], ts.get("sr_ratio_fall", ts["sr_ratio_rise"]))
        else:
            raw = metrics.get(code)
        if raw is None:
            continue
        rng = rules.get(code)
        status = "bilgi" if code in SYSTEMATIC else ("—" if rng is None and code != "sr_ratio" else None)
        if code == "sr_ratio":
            status = "ok" if 0.90 <= raw <= 1.20 else "bant dışı"
            lim = "0.90 … 1.20"
        elif code in SYSTEMATIC:
            lim = "bilgi, notlanmaz (eşleşmesiz, " + inp["meta"].get("systematic_label", "") + ")"
        elif rng:
            status = "ok" if rng[0] <= raw <= rng[1] else "kontrol dışı"
            lim = f"{si(rng[0], unit) if unit else rng[0]} … {si(rng[1], unit) if unit else rng[1]} (makul aralık)"
        else:
            lim = "—"
        sp = next((x for x in spec.values() if code in x["name"].lower()), None)
        if sp:
            lim += f"; kullanıcı spesifikasyonu: {sp['detail']}"
        rows.append({"code": code, "name": name, "raw": raw, "text": si(raw, unit), "unit": unit, "limit": lim, "status": status, "method": how, "test": CODE_TEST[code]})
    d["measurements"] = rows
    # summary rows
    summ = []
    nm = nw = nf = 0
    for t in TEST_ORDER:
        a = analyses.get(t) or {}
        stt = a.get("status") or ("measured" if (tests.get(t) or {}).get("measures") else "missing")
        wr = (tests.get(t) or {}).get("warnings") or []
        key = "measured_warn" if stt == "measured" and wr else stt
        m = MAIN_METRIC[t]
        mv = (tests.get(t) or {}).get("measures", {}).get(m)
        if mv is None:
            mv = metrics.get(m)
        unit = next((u for c, _, u, _ in METRICS if c == m), "")
        if d["stopped"]:
            key = "not_run"
        summ.append({"test": t, "status": STATUS_TR.get(key, key), "main": f"{dict((c, n) for c, n, _, _ in METRICS).get(m, m)} = {si(mv, unit)}" if mv is not None else "—",
                     "note": "koşu durdu" if d["stopped"] else ("; ".join((tests.get(t) or {}).get("errors") or [])[:120] or (f"{len(wr)} uyarı" if wr else "—"))})
        nm += stt == "measured"
        nw += bool(wr and stt == "measured")
        nf += stt == "failed"
    d["summary"] = {"rows": summ, "measured": nm, "warned": nw, "failed": nf, "line": f"6 testten {nm}'i ölçüldü, {nw} uyarı, {nf} başarısız." if not d["stopped"] else "Koşu ölçüme ulaşmadan durdu: 6 testin hiçbiri uygulanmadı."}
    # warnings: script, never hidden
    W = []
    for f in inp.get("flags") or []:
        W.append({"text": f, "source": "script (doğrulayıcı)"})
    for line in inp.get("vcm_lines") or []:
        W.append({"text": line.lstrip("- ").strip(), "source": "script (M-20, A&H 2e Sec. 5.2 p.186)"})
    seen = set()
    for t in TEST_ORDER:
        for w in (tests.get(t) or {}).get("warnings") or []:
            key = re.sub(r"\d+(\.\d+)? mV", "# mV", w)
            if key not in seen:
                seen.add(key)
                W.append({"text": f"{t}: {w}", "source": "script (guards.py)"})
    for r in d["decisions"]:
        if r.get("provenance") in ("llm_rejected", "llm_ask_user"):
            W.append({"text": f"Karar {r['decision']}: {r['provenance']} ({str(r.get('reason') or '')[:120]})", "source": "script (decisions.json)"})
    for n, w in enumerate(W, 1):
        w["id"] = f"W{n}"
    d["warnings"] = W
    for n, o in enumerate(d["observations"], 1):
        o["id"] = f"O{n}"
    for n, g in enumerate(d["diagnosis"], 1):
        g["id"] = f"G{n}"
    if d.get("second_run"):
        d["second_run_id"] = "V1"
    return d


# ================================================================== render
def render(d):
    m = d["meta"]
    L = [f"# tMAGE raporu: {m['name']}", "", f"- Tarih: {m['time']}", f"- tMAGE sürümü: {m['version']}", f"- Koşu klasörü: {m['run']}", f"- LLM: {m['llm']}", ""]
    if d.get("stopped"):
        L += [f"## 0. Koşu durdu: {d['stopped']['kind']}", "", d["stopped"]["text"], ""]
    L += ["## 1. Özet", "", "| Test | Durum | Ana sonuç | Not |", "|---|---|---|---|"]
    L += [f"| {r['test']} | {r['status']} | {cell(r['main'])} | {cell(r['note'])} |" for r in d["summary"]["rows"]] + ["", d["summary"]["line"], ""]
    L += ["## 2. Girdiler ve kaynakları", "", "| Parametre | Değer | Kaynak |", "|---|---|---|"] + [f"| {cell(i['name'])} | {cell(i['value'])} | {cell(i['source'])} |" for i in d["inputs"]] + [""]
    c = d["card"]
    L += ["## 3. Devre kartı (script)", ""]
    for k, v in (c.get("lines") or []):
        L.append(f"- {k}: {v}")
    if not c.get("lines"):
        L.append("Uygulanmadı: devre kartı kurulmadı.")
    L.append("")
    if d.get("techbrief_md"):
        L += [d["techbrief_md"], ""]
    L += ["## 4. Ölçümler", ""]
    if not d["measurements"]:
        L += ["Uygulanmadı: ölçüm yok" + (" (koşu durdu)." if d.get("stopped") else "."), ""]
    L += ["| Ölçüm | Değer | Birim | Beklenen / sınır | Durum | Yöntem ve kaynak | LLM yorumu |", "|---|---|---|---|---|---|---|"]
    com = (d.get("comments") or {}).get("testler") or {}
    shown = set()
    for r in d["measurements"]:
        cm = com.get(r["test"], "") if r["test"] not in shown else ""
        shown.add(r["test"])
        L.append(f"| {r['name']} ({r['code']}) | {r['text'].split(' ')[0]} | {' '.join(r['text'].split(' ')[1:]) or '—'} | {cell(r['limit'])} | {r['status']} | {cell(r['method'])} | {cell(cm)} |")
    L.append("")
    if d.get("second_run"):
        L += ["### V1: Güvenli VCM'de ikinci ölçüm (bilgi)", ""] + [f"- {x}" for x in d["second_run"]] + [""]
    L += ["## 5. Kontroller (script)", ""]
    ck = d.get("checks") or {}
    if ck.get("margins"):
        L += ["Doyma payı VDS−VDSAT: 50 mV altı FAIL (deneysel), 100 mV altı WARN (Gray, Hurst, Lewis, Meyer 4e p.483). Yalnız sinyal yolu cihazları, en kötü 3.", "",
              "| Cihaz | VDS−VDSAT (mV) | Durum | Nerede |", "|---|---|---|---|"] + [f"| {x['device']} | {x['mV']:g} | {x['status']} | {x['where']} |" for x in ck["margins"]] + [""]
    if ck.get("slew"):
        s = ck["slew"]
        L += ["Slew kontrolü: " + s["formula"], ""] + [f"- {k}: {v}" for k, v in s["lines"]] + [""]
    for t in ck.get("other") or []:
        L.append(f"- {t}")
    if not (ck.get("margins") or ck.get("slew") or ck.get("other")):
        L.append("Uygulanmadı: kontrol yapılmadı" + (" (koşu durdu)." if d.get("stopped") else " (veri yok)."))
    L.append("")
    L += ["## 6. Uyarılar (script, gizlenemez)", ""] + ([f"- {w['id']}: {w['text']} (kaynak: {w['source']})" for w in d["warnings"]] or ["Uyarı yok."]) + [""]
    L += ["## 7. Başarısız ve ölçülemeyen testler: teşhis", ""]
    if not d["diagnosis"]:
        L += ["Başarısız ya da ölçülemeyen test yok.", ""]
    for g in d["diagnosis"]:
        L += [f"### {g['id']}: {g['title']} ({', '.join(g['tests'])}; {g['kind']})", "", f"- **Problem:** {g['problem']}", f"- **Neden (script sıralaması):** {g['cause']}", "- **Seçenekler:**"]
        L += [f"  {n}. {x}" for n, x in enumerate(g["options"], 1)]
        L += [f"- **Kaynak:** {g['source']}", f"- **Kanıt:** {g['evidence']}"]
        if g.get("llm_choice"):
            L.append(f"- LLM seçimi: {g['llm_choice']}")
        L.append("")
    L += ["## 8. Kararlar", ""]
    if d.get("script_mode"):
        L += [f"**Betik modu:** {d['script_mode']}. Karar alanı, teknoloji özeti ve LLM yorumları kapatıldı; tüm değerler betiğin varsayılanıdır.", ""]
    if not d["decisions"]:
        L += ["Karar alanı kapalı ya da karar yok.", ""]
    else:
        L += ["| Karar | Soru | Script varsayılanı | Seçilen | Köken | Çağrılan skill'ler | Gerekçe (LLM) |", "|---|---|---|---|---|---|---|"]
        for r in d["decisions"]:
            why = r.get("why") if r.get("provenance") in ("llm_pick", "llm_agree", "llm_ask_user") else None
            L.append(f"| {r['decision']} | {cell(str(r.get('question'))[:80])} | {r.get('default_id') or '—'} | {r.get('final_id') or '—'} | {r['provenance']}{' (LLM sorulmadı)' if r['provenance'] == 'user_given' else ''} | "
                     f"{', '.join(c['name'] for c in r.get('skill_calls') or []) or '—'} | {cell(why or '—')} |")
        L.append("")
    L += ["## 9. Tasarım gözlemleri (script)", "", "Ölçüm doğruysa zayıf tasarım tasarımcının sorunudur; bunlar FAIL değildir.", ""]
    if not d["observations"]:
        L += ["Gözlem yok.", ""]
    else:
        L += ["| # | Gözlem (script sabit metni) | Değer | Eşik | Kaynak |", "|---|---|---|---|---|"]
        L += [f"| {o['id']} | {cell(o['text'])} | {cell(o['value'])} | {cell(o['threshold'])} | {cell(o['source'])} |" for n, o in enumerate(d["observations"], 1)] + [""]
    L += ["## 10. LLM yorumu", "", "Bu bölümü LLM yazdı. Sayılar yukarıdaki tablolardan alınmıştır; script her cümleyi kontrol etti. Ölçüm ve karar değildir.", ""]
    cm = d.get("comments")
    if not cm:
        L += [SYSTEM_LABEL + ".", ""]
    else:
        if cm.get("genel"):
            L += [cm["genel"], ""]
        for t, x in (cm.get("testler") or {}).items():
            L.append(f"- {t}: {x}")
        if cm.get("gozlemler"):
            L += ["", cm["gozlemler"]]
        for q in cm.get("kullaniciya_sorular") or []:
            L.append(f"- Kullanıcıya soru: {q}")
        by = cm.get("dropped_by") or {}
        import commentcheck as CC
        detail = "; ".join(f"{CC.REASONS.get(k, k)}: {v}" for k, v in sorted(by.items()))
        L += ["", f"{cm['dropped']} cümle kontrolden geçmedi ve atıldı" + (f" ({detail})" if detail else "") + ". Türkçe, madde kimliği ve neden/sonuç denetimleri deneyseldir (engine/commentcheck.py).", ""]
    L += ["## 11. Dosyalar", ""] + [f"- {f}" for f in d["files"]] + [""]
    L += ["_Bu rapor script tarafından üretildi; sayılar doğrudan HSPICE çıktısından alındı. LLM yalnız Bölüm 10'u ve 'LLM yorumu'/'Gerekçe' alanlarını yazdı._", ""]
    return deexp("\n".join(L))


# ================================================================== LLM comments (only role of the LLM in the report)
COMMENT_SCHEMA = {"type": "object", "properties": {"genel": {"type": "string", "maxLength": 600}, "testler": {"type": "object", "additionalProperties": {"type": "string", "maxLength": 300}},
                                                   "gozlemler": {"type": "string", "maxLength": 450}, "kullaniciya_sorular": {"type": "array", "maxItems": 3, "items": {"type": "string", "maxLength": 200}}},
                  "required": ["genel", "testler", "gozlemler", "kullaniciya_sorular"]}
LIMITS = {"genel": 4, "testler": 2, "gozlemler": 3}


def items(d):
    """The items a comment may refer to (Task 2 rule a): {id: set of tests it touches ('*' = all tests)}. Ids: warnings W#, observations O#, diagnosis blocks G#, the VCM second run V1,
    a failed or unmeasurable test (its test id), a tech-brief check that is not ok (c#, tests from techbrief.CHECK_TESTS)."""
    import techbrief as TB
    out = {}
    for w in d.get("warnings") or []:
        m = re.match(r"(\w+):", w["text"])
        out[w["id"]] = {m.group(1)} if m and m.group(1) in TEST_ORDER else {"*"}
    for o in d.get("observations") or []:
        out[o["id"]] = {"*"}
    for g in d.get("diagnosis") or []:
        out[g["id"]] = set(g.get("tests") or []) or {"*"}
    if d.get("second_run"):
        out["V1"] = {"*"}
    for r in d["summary"]["rows"]:
        if r["status"] in (STATUS_TR["failed"], STATUS_TR["unmeasurable"]):
            out[r["test"]] = {r["test"]}
    for c in d.get("techbrief_checks") or []:
        if c.get("status") != "ok":
            out[c["id"]] = set(TB.CHECK_TESTS.get(c["id"], TEST_ORDER))
    return out


def compact(d):
    """The part of report_data.json the LLM sees (about 1.5k tokens): summary, measurements as shown, the citable items with ids, decisions."""
    it = items(d)
    return {"ozet": [{k: r[k] for k in ("test", "status", "main")} for r in d["summary"]["rows"]],
            "olcumler": [{"kod": r["code"], "deger": r["text"], "durum": r["status"]} for r in d["measurements"]],
            "maddeler": ([{"id": w["id"], "tur": "uyari", "metin": w["text"][:200]} for w in d["warnings"][:8]] + [{"id": o["id"], "tur": "gozlem", "metin": o["text"]} for o in d["observations"][:6]] +
                         [{"id": g["id"], "tur": "teshis", "testler": g["tests"], "problem": g["problem"][:160]} for g in d["diagnosis"][:4]] +
                         ([{"id": "V1", "tur": "ikinci_olcum", "metin": "; ".join(d["second_run"])[:200]}] if d.get("second_run") else []) +
                         [{"id": c["id"], "tur": "teknoloji_kontrolu", "durum": c["status"], "ayrinti": str(c.get("detail"))[:120]} for c in d.get("techbrief_checks") or [] if c.get("status") != "ok"]),
            "atif_yapilabilir_kimlikler": sorted(it),
            "kararlar": [{"karar": r["decision"], "koken": r["provenance"], "secilen": r.get("final_id")} for r in d["decisions"][:8]]}


def _sentences(t):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", t.strip()) if s.strip()]


def validate_comments(rep, d):
    """docs/62 (b) check 2 plus the Task 2 rules (engine/commentcheck.py, heuristics deneysel). Order of checks per sentence: number/identifier in the data, Turkish, cites an item id
    (a comment under a test must cite an item that touches that test: a comment on a plain ok metric has none and is dropped), cause or consequence word (not for questions).
    Sentences beyond the limit are dropped. -> {"genel","testler","gozlemler","kullaniciya_sorular","dropped","dropped_by": {reason: n}}."""
    import diagnose as D
    import commentcheck as CC
    nums = []
    D._flat(d, nums)
    blob = json.dumps(d, ensure_ascii=False)
    it = items(d)
    by = {}

    def drop(reason):
        by[reason] = by.get(reason, 0) + 1

    def why_not(s, test=None, question=False):
        good, _ = D.numbers_ok(s, nums)
        if not good:
            return "number"
        for ident in re.findall(r"\b[A-Za-z_][A-Za-z0-9_.]*[0-9_][A-Za-z0-9_.]*\b", s):
            if ident not in blob:
                return "number"
        if not CC.is_turkish(s):
            return "not_turkish"
        ids = CC.cited_ids(s, it)
        if not ids:
            return "no_item"
        if test is not None and not any("*" in it[i] or test in it[i] for i in ids):
            return "item_not_for_test"
        if not question and not CC.has_cause(s):
            return "restates_value"
        return None

    def keep(text, limit, test=None):
        out = []
        for s in _sentences(text if isinstance(text, str) else ""):
            if len(out) >= limit:
                drop("limit")
                continue
            r = why_not(s, test)
            if r:
                drop(r)
            else:
                out.append(s)
        return " ".join(out)

    rep = rep if isinstance(rep, dict) else {}
    res = {"genel": keep(rep.get("genel"), LIMITS["genel"]), "testler": {}, "gozlemler": keep(rep.get("gozlemler"), LIMITS["gozlemler"]), "kullaniciya_sorular": []}
    for t, x in (rep.get("testler") or {}).items() if isinstance(rep.get("testler"), dict) else []:
        if t in TEST_ORDER:
            k = keep(x, LIMITS["testler"], test=t)
            if k:
                res["testler"][t] = k
    for q in (rep.get("kullaniciya_sorular") or [])[:3]:
        r = why_not(q, question=True) if isinstance(q, str) else "number"
        if r:
            drop(r)
        else:
            res["kullaniciya_sorular"].append(q)
    res["dropped"] = sum(by.values())
    res["dropped_by"] = by
    return res


def llm_comments(d, url, model, chat=None):
    """-> comments dict or None (LLM absent / unreachable / unreadable: the report says 'LLM kullanılmadı')."""
    import llm
    import decisions as DC
    sysm = DC.FLOW + (" In the report your ONLY role is the comment fields: write TURKISH comments as JSON {\"genel\": <=4 sentences, \"testler\": {test id: <=2 sentences}, \"gozlemler\": <=3 sentences, \"kullaniciya_sorular\": [...]}. "
                      "A comment is allowed only about one item of data.maddeler (a warning, observation, diagnosis, the second VCM run, a technology check that is not ok) or a failed test, and the sentence must name that item's id (W1, O2, G1, V1, c4 or the test id) "
                      "and say its cause or consequence (why it matters, what it does to the result). Do NOT comment on metrics that are ok; do not restate a value. If there is no item, return empty strings. "
                      "Use only numbers and names that appear in the data; no derived numbers, no advice to change the PDK or user values.")
    user = json.dumps(compact(d), ensure_ascii=False, separators=(",", ":"))
    try:
        r = (chat or llm.chat_message)(url, model, [{"role": "system", "content": sysm}, {"role": "user", "content": user}], tools=None, fmt=COMMENT_SCHEMA, num_predict=700)
        return validate_comments(llm.parse_json(r["text"]), d)
    except Exception:
        return None
