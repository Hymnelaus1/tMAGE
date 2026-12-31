"use strict";
(function () {
const S = window.TMAGE_SITE || {runs: [], golden: null, deck: null};
const $ = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
const still = matchMedia("(prefers-reduced-motion: reduce)");
const num = v => typeof v === "number" && isFinite(v);
const T = (x, y, t, cls = "", a = "start", size = 14) => `<text x="${x}" y="${y}" class="${cls}" text-anchor="${a}" font-size="${size}">${esc(t)}</text>`;
/* scores: always a percentage of counts kept in the data file */
const pct = k => { const [a, b] = (S.scores || {})[k] || []; return b ? Math.round(100 * a / b) + " %" : "n/a"; };
const total = k => ((S.scores || {})[k] || [])[1] ?? "n/a";
document.querySelectorAll("[data-pct]").forEach(e => e.textContent = pct(e.dataset.pct));
document.querySelectorAll("[data-total]").forEach(e => e.textContent = total(e.dataset.total));
const tests = (ok, all) => ok === all ? `all ${all}` : `${ok} of ${all}`;       // tests of one run: a count, not a score
const PDK = {saed90: "SAED90 (90 nm)", sky130: "SKY130 (130 nm)", ptm130: "PTM130 (130 nm)", gf180: "GF180 (180 nm)", ihp: "IHP SG13G2 (130 nm, partial)"};
const PDKS = Object.keys(PDK);   // display order, partial support last
const pdkName = p => PDK[p] || p;
const toSection = el => el.scrollIntoView({behavior: still.matches ? "auto" : "smooth"});

function once(el, fn) {
  if (!("IntersectionObserver" in window)) return fn();
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { io.disconnect(); fn(); } }, {threshold: .2});
  io.observe(el);
}

/* a few fine sparks, once: next to an element, or at the wand tip of a logo */
function sparks(host, svg) {
  if (still.matches || !host || !host.animate) return;
  let box = host;
  if (!svg) { box = document.createElement("span"); box.className = "sparks"; host.classList.add("sparkhost"); host.appendChild(box); }
  for (let i = 0; i < 7; i++) {
    const e = svg ? document.createElementNS("http://www.w3.org/2000/svg", "circle") : document.createElement("i");
    if (svg) { e.setAttribute("class", "spk"); e.setAttribute("cx", 62); e.setAttribute("cy", 17.5); e.setAttribute("r", i % 2 ? .7 : 1.1); }
    box.appendChild(e);
    const a = i * 0.9 + .4, d = (svg ? 9 : 24) + (i % 3) * (svg ? 3 : 8);
    e.animate([{transform: "translate(0px,0px)", opacity: 0}, {opacity: 1, offset: .2}, {transform: `translate(${Math.cos(a) * d}px,${Math.sin(a) * d}px)`, opacity: 0}],
      {duration: 800 + i * 40, easing: "cubic-bezier(.2,.7,.3,1)", fill: "forwards"}).onfinish = () => { e.remove(); if (!svg && !box.children.length) box.remove(); };
  }
}
/* run fn(0..1) over ms with an ease; used for short morphs */
function tween(ms, fn) {
  let t0;
  const f = now => { t0 ??= now; const k = Math.min(1, (now - t0) / ms); fn(1 - (1 - k) ** 3); if (k < 1) requestAnimationFrame(f); };
  requestAnimationFrame(f);
}

/* ---------- tables ---------- */
const TESTS = {ac_loop: "AC loop: gain, unity-gain frequency, phase margin", cmrr: "CMRR", psrr: "PSRR", tran_slew: "Transient: slew rate", offset: "Input offset", power_area: "Power"};
const METRICS = [["ac_loop", "gain_db", "Gain", "dB", 2, "abs"], ["ac_loop", "ugf_mhz", "Unity-gain frequency", "MHz", 2, "pct"], ["ac_loop", "pm_deg", "Phase margin", "°", 1, "abs"],
  ["cmrr", "cmrr_db", "CMRR", "dB", 2, "abs"], ["psrr", "psrr_db", "PSRR", "dB", 2, "abs"], ["tran_slew", "sr_rise_vus", "Slew rate, rising", "V/µs", 2, "pct"],
  ["tran_slew", "sr_fall_vus", "Slew rate, falling", "V/µs", 2, "pct"], ["offset", "vos_mv", "Input offset", "mV", 3, "abs"], ["power_area", "power_uw", "Power", "µW", 1, "pct"]];
function change(v, b, mode, unit, d) {
  if (!num(v) || !num(b)) return "no comparison";
  if (v.toFixed(d) === b.toFixed(d)) return "= same";
  const diff = v - b, a = diff > 0 ? "▲ +" : "▼ −";
  return mode === "pct" && b ? a + Math.abs(100 * diff / b).toFixed(1) + " %" : a + Math.abs(diff).toFixed(d) + " " + unit;
}
function status(r, test, key) {
  const x = ((r.summary || {}).tests || {})[test];
  if (!x) return {cls: "dimt", text: "not run", errors: []};
  if (x.status !== "measured") return {cls: "bad", text: x.status === "unmeasurable" ? "✕ NOT MEASURABLE" : "✕ FAILED", errors: x.errors || []};
  if (!num(r.summary[key])) return {cls: "dimt", text: "no value", errors: x.errors || []};
  return {cls: "ok", text: "✓ measured" + (x.warnings ? ` <span class="warn">▲ ${x.warnings} warning(s)</span>` : ""), errors: x.errors || []};
}
/* a failed test never shows its number as a result */
const value = (r, test, key, unit, d) => {
  const x = ((r.summary || {}).tests || {})[test] || {}, v = r.summary[key];
  return !num(v) ? "not measured" : x.status === "measured" ? v.toFixed(d) + " " + unit : `no valid result (raw reading ${v.toFixed(d)} ${unit})`;
};
const valid = (r, test, key) => ((r.summary.tests || {})[test] || {}).status === "measured" ? r.summary[key] : null;
function table(r, base) {
  const cmp = base && base !== r;
  const rows = METRICS.map(([test, key, name, unit, d, mode]) => {
    const st = status(r, test, key);
    return `<tr><th data-l="Measurement">${name}</th><td data-l="Value" class="num">${value(r, test, key, unit, d)}</td>` +
      (cmp ? `<td data-l="Against baseline" class="num">${change(valid(r, test, key), valid(base, test, key), mode, unit, d)}</td>` : "") +
      `<td data-l="Status" class="${st.cls}"><span>${st.text}${st.errors.length ? `<br><small>${esc(st.errors.join(" · "))}</small>` : ""}</span></td></tr>`;
  }).join("");
  return `<table class="stack"><thead><tr><th>Measurement</th><th>Value</th>${cmp ? `<th>Against baseline${base.llm === r.llm ? "" : ` (${llmState(base)})`}</th>` : ""}<th>Status</th></tr></thead><tbody>${rows}</tbody></table>`;
}
function sideBySide(runs) {
  const rows = METRICS.map(([test, key, name, unit, d]) => `<tr><th data-l="Measurement">${name}</th>` +
    runs.map(r => `<td data-l="${pdkName(r.pdk)}" class="num">${value(r, test, key, unit, d)}</td>`).join("") + `</tr>`).join("");
  const mixed = new Set(runs.map(llmState)).size > 1;
  return `<table class="stack"><thead><tr><th>Measurement</th>${runs.map(r => `<th>${pdkName(r.pdk)}${mixed ? `<br><small>${llmState(r)}</small>` : ""}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
}
function diagnoses(r) {
  const failed = Object.entries((r.summary || {}).tests || {}).filter(([, x]) => x.status !== "measured");
  const d = (r.diagnoses || []).map(x => `<div class="card ${x.kind === "warn" ? "cautionborder" : "warnborder"}"><strong>${x.kind === "warn" ? "▲ Warning" : "✕ Problem"}: ${esc(x.problem)}</strong> <small>(${esc((x.tests || []).map(t => TESTS[t] || t).join(", "))})</small>` +
    (x.trigger || []).map(t => `<div>Triggered by: ${esc(t)}</div>`).join("") + (x.cause ? `<div>Likely cause (${x.by === "llm_choice" ? "chosen by the agent, verified by the script" : "script ranking"}): ${esc(x.cause)}</div>` : "") + (x.text ? `<div class="dimt">${esc(x.text)}</div>` : "") +
    (x.remedies ? `<ul>${x.remedies.map(m => `<li>${esc(m)}</li>`).join("")}</ul>` : "") + `</div>`).join("") ||
    (failed.length ? `<p class="bad">✕ ${failed.length} test(s) failed; see the status column and the report.</p>` : `<p class="ok">✓ No failed test and no diagnosis.</p>`);
  const rec = (r.recommendations || []).map(x => `<li>${esc(x.text)}${x.choice_text ? " (" + esc(x.choice_text) + ")" : ""}<br><small>Source: ${esc(x.source)}</small></li>`).join("");
  const obs = (r.observations || []).map(o => `<li>${esc(typeof o === "string" ? o : o.text || "")}</li>`).join("");
  return d + (rec ? `<h4>Recommendations (from the script's catalogue)</h4><ul>${rec}</ul>` : "") + (obs ? `<h4>Design observations (not failures)</h4><ul>${obs}</ul>` : "");
}

/* ---------- what the agent did (LLM-on records) ---------- */
const llmState = r => r.llm ? "LLM on" : "LLM off";
const runLabel = r => r.llm ? `Recorded HSPICE run with the LLM on (${r.llm_label}): ${r.seconds} s run time, tMAGE ${r.version}, ${r.date}.`
  : `Recorded HSPICE run, LLM off: tMAGE ${r.version}, ${r.date}${r.seconds ? `, ${r.seconds} s run time` : ""}.`;
const EVID = {icmr_V: "input common-mode range", out_range_V: "output range", safe_range_V: "safe VCM range", topology: "topology", window_V: "allowed window", skills: "skill results"};
const SKILL = {vcm_candidates: "VCM candidates", fix_candidates: "fix candidates", similar_runs: "similar earlier runs", diagnose_rank: "cause ranking"};
const VKEY = {vcm: ["VCM", "V"], vl: ["low", "V"], vh: ["high", "V"], step_V: ["step", "V"], gain_db: ["gain", "dB"], worst_margin_mV: ["worst margin", "mV"], icmr_pos: ["place in range", ""],
  inside_safe_range: ["inside safe range", ""], saturated: ["saturated", ""], limit_V_per_us: ["slew limit", "V/µs"]};
const words = (map, k) => map[k] || String(k).replace(/_/g, " ");
const optText = o => Object.entries(o.values || {}).filter(([k]) => !(k === "vcm" && /VCM/.test(o.label))).map(([k, v]) => { const [n, u] = VKEY[k] || [words({}, k), ""]; return `${n} ${v === true ? "yes" : v === false ? "no" : v}${u ? " " + u : ""}`; }).join(", ");
const llmQuote = t => `<blockquote class="llmtext"><span class="tag llm">LLM</span> ${esc(t)}</blockquote>`;
/* the script re-check, from the recorded provenance */
function verdict(x) {
  const p = x.provenance;
  if (x.note && (p === "llm_pick" || p === "llm_agree")) return {cls: "warn", word: "▲ pick accepted, one stated reason wrong", text: p === "llm_agree" ? "the agent picked the script's default, and the pick passed the re-check" : "the pick passed the script's re-check"};
  const many = /^R/.test(x.decision);                              // the recommendation step picks several items
  if (p === "llm_agree" && many) return {cls: "ok", word: "✓ accepted", text: "the picks passed the script's re-check"};
  if (p === "llm_pick") return {cls: "ok", word: "✓ accepted", text: "the pick passed the script's re-check" + (many && x.reason ? ` (${x.reason})` : "")};
  if (p === "llm_agree") return {cls: "ok", word: "✓ accepted", text: "the agent picked the script's default, and it passed the re-check"};
  if (p === "llm_rejected") return {cls: "bad", word: "✕ rejected", text: `${x.reason || "the answer broke a rule"}; the script default is used`};
  if (p === "llm_ask_user") return {cls: "warn", word: "default used", text: "the agent asked for the user instead of picking"};
  return {cls: "dimt", word: "default used", text: `the LLM was not asked: ${x.reason || "no call was needed"}`};
}
const asked = x => ["llm_pick", "llm_agree", "llm_ask_user", "llm_rejected"].includes(x.provenance);
const opt = (x, id) => (x.menu || []).find(o => o.id === id);
/* a recommendation pick is "G1:shrink_step+W3:..." and its options are the items G1, W3 */
const has = (x, v, id) => /^R/.test(x.decision) ? String(v || "").split("+").some(p => p.split(":")[0] === id) : v === id;
const pickText = x => { const o = opt(x, x.llm_pick_id); return o ? o.label : /^R/.test(x.decision) && x.llm_pick_id ? String(x.llm_pick_id).split("+").map(p => { const [i, f] = p.split(":"); return `item ${i}: ${String(f || "").replace(/_/g, " ")}`; }).join("; ") : "none"; };
function evidence(x) {
  const calls = (x.skill_calls || []).map(c => `<li><code>${esc(c.name)}</code> ${esc(words(SKILL, c.name))}${Object.keys(c.args || {}).length ? ` <span class="args">${esc(JSON.stringify(c.args))}</span>` : ""}: ${c.upfront ? "run by the script before the question" : "called by the agent"}${c.ok ? "" : " (returned an error)"}</li>`).join("");
  return `<p><b>Evidence given:</b> ${esc((x.evidence_keys || []).map(k => words(EVID, k)).join(", ") || "none recorded")}.${(x.cites || []).length ? ` <span class="dimt">The answer cites: ${esc(x.cites.join(", "))}.</span>` : ""}</p>` +
    (calls ? `<p><b>Skills:</b></p><ul>${calls}</ul>` : "");
}
const options = x => `<p><b>Options offered:</b></p><ul class="opts">${(x.menu || []).map(o => `<li class="${has(x, x.llm_pick_id, o.id) ? "pick" : ""}"><code>${esc(o.id)}</code> ${esc(o.label)}${o.values ? ` <small>${esc(optText(o))}</small>` : ""}` +
  `${has(x, x.default_id, o.id) ? ` <span class="mark">script default</span>` : ""}${has(x, x.llm_pick_id, o.id) ? ` <span class="mark llm">agent's pick</span>` : ""}</li>`).join("")}</ul>`;
function answer(x) {
  return `<p><b>Pick:</b> ${esc(pickText(x))}</p>` + (x.why ? `<p><b>Reason, in its own words</b> <small>(unedited)</small></p>${llmQuote(x.why)}` : `<p class="dimt">No reason recorded.</p>`) + (x.note ? `<p class="checknote">▲ ${esc(x.note)}</p>` : "");
}
const recheck = x => { const v = verdict(x), f = opt(x, x.final_id); return `<p class="verdict"><b>Script re-check:</b> <strong class="${v.cls}">${v.word}</strong>: ${esc(v.text)}.${f ? ` Used: <b>${esc(f.label)}</b>.` : ""}</p>`; };
function decisionCard(x) {
  const head = `<h4>${esc(x.question)} <small>${esc(x.label || x.decision)}</small></h4>`;
  if (!asked(x)) return `<div class="decision quiet">${head}${recheck(x)}</div>`;
  return `<div class="decision">${head}${evidence(x)}${options(x)}${answer(x)}${recheck(x)}</div>`;
}
const DROP = {restates_value: "only restates a value", no_item: "names no item of the run"};
function written(r) {
  const c = r.comments || {}, tests = Object.entries(c.testler || {}).filter(([, t]) => t);
  const obs = [].concat(c.gozlemler || []).filter(Boolean), qs = [].concat(c.kullaniciya_sorular || []).filter(Boolean);
  const diags = (r.diagnoses || []).map(x => x.by === "llm_choice" ? `<li><b>${esc(x.problem)}</b>: the agent chose the cause "${esc(x.cause)}" and the script verified the choice.${x.explanation ? llmQuote(x.explanation) : ""}</li>`
    : `<li><b>${esc(x.problem)}</b>: ${x.by === "llm_rejected" ? "the agent's reply was rejected by the script check, so the script ranking is used" : "cause ranked by the script, the agent did not choose it"} (${esc(x.cause)}).</li>`).join("");
  const recs = (r.recommendations || []).filter(x => x.rationale).map(x => `<li>${esc(x.text)}${x.choice_text ? " (" + esc(x.choice_text) + ")" : ""} <small class="dimt">${/LLM/.test(x.origin || "") ? "picked by the agent from the script's catalogue, verified by the script" : esc(x.origin)}</small>${llmQuote(x.rationale)}</li>`).join("");
  const by = Object.entries(c.dropped_by || {}).map(([k, n]) => `${words(DROP, k)}: ${n}`).join("; ");
  const said = (c.genel ? llmQuote(c.genel) : "") + tests.map(([k, t]) => `<p><b>${esc(TESTS[k] || k)}</b></p>${llmQuote(t)}`).join("") + obs.map(llmQuote).join("") +
    (qs.length ? `<p><b>Questions it asks the user</b></p>${qs.map(llmQuote).join("")}` : "");
  return (diags ? `<h4>Diagnosis</h4><ul>${diags}</ul>` : "") + (recs ? `<h4>Recommendations</h4><ul>${recs}</ul>` : "") +
    (said ? `<h4>Comments</h4><p class="dimt">Written by the LLM and shown unedited. They can be wrong: the measured values above are what HSPICE produced.</p>${said}` : "") +
    (c.dropped ? `<p class="dropped"><strong>${c.dropped} sentence(s) dropped by the script check</strong>${by ? ` (${esc(by)})` : ""}. They are not shown.</p>` : "");
}
/* the failure decisions come in pairs per test and can be many: folded */
function decisionList(d) {
  const f = d.filter(x => /^D4/.test(x.decision)), rest = d.filter(x => !/^D4/.test(x.decision));
  const r1 = rest.filter(x => /^R/.test(x.decision)), head = rest.filter(x => !/^R/.test(x.decision));
  return head.map(decisionCard).join("") + (f.length ? `<details class="decision"><summary>${f.length} decisions about failed tests (class and fallback)</summary>${f.map(decisionCard).join("")}</details>` : "") + r1.map(decisionCard).join("");
}
function agentBlock(r) {
  if (!r.llm) return `<div class="card"><h3>What the agent did</h3><p class="dimt">This recorded run had the LLM off, so there is no agent record for it.</p></div>`;
  const d = r.decisions || [];
  return `<div class="card agent"><h3><span class="tag llm">LLM</span> What the agent did</h3><p class="dimt">${esc(r.llm_label)}, ${r.seconds} s for the whole run. The script computes every number and re-checks every pick.</p>` +
    (d.length ? decisionList(d) : `<p class="dimt">No decision point was recorded in this run.</p>`) + written(r) + `</div>`;
}

/* ---------- charts ---------- */
function ticks(lo, hi, n) {
  const span = hi - lo || 1, p = 10 ** Math.floor(Math.log10(span / n)), step = [1, 2, 2.5, 5, 10].map(k => k * p).find(s => span / s <= n);
  const out = [];
  for (let v = Math.floor(lo / step) * step; v < hi + step * .999; v += step) out.push(+v.toPrecision(10));
  return out;
}
function unwrap(d) {
  const ph = []; let off = 0;
  d.forEach((p, i) => { if (i) { const j = p[2] + off - ph[i - 1]; if (j > 180) off -= 360; else if (j < -180) off += 360; } ph.push(p[2] + off); });
  return ph;
}
const hz = f => f >= 1e9 ? +(f / 1e9).toPrecision(3) + " GHz" : f >= 1e6 ? +(f / 1e6).toPrecision(3) + " MHz" : f >= 1e3 ? +(f / 1e3).toPrecision(3) + " kHz" : f >= .999 ? +f.toPrecision(3) + " Hz" : +(f * 1e3).toPrecision(3) + " mHz";
/* series: [{name, pts:[[x,y]], base}], one y axis per chart */
function chart(box, {title, series, logx, xfmt, yunit, animate, marker, height = 210, from}) {
  series = series.filter(s => s.pts.length);
  const W = Math.max(260, box.clientWidth - 34 || 600), H = height, L = 46, R = 12, Tm = 10, B = 26;
  const tx = v => logx ? Math.log10(v) : v;
  const xs = series.flatMap(s => s.pts.map(p => tx(p[0]))), ys = series.flatMap(s => s.pts.map(p => p[1]));
  const x0 = Math.min(...xs), x1 = Math.max(...xs), yt = ticks(Math.min(...ys), Math.max(...ys), 4), y0 = yt[0], y1 = yt[yt.length - 1];
  const X = v => L + (W - L - R) * (tx(v) - x0) / (x1 - x0 || 1), Y = v => Tm + (H - Tm - B) * (y1 - v) / (y1 - y0 || 1);
  let o = yt.map(v => `<path class="grid" d="M${L} ${Y(v)}H${W - R}"/>` + T(L - 6, Y(v) + 4, v, "dim", "end", 11)).join("");
  if (logx) { const step = W < 520 ? 3 : 2; for (let e = Math.ceil(x0); e <= x1; e += step) o += T(X(10 ** e), H - 8, hz(10 ** e), "dim", "middle", 11); }
  else ticks(x0, x1, W < 520 ? 4 : 8).filter(v => v >= x0 && v <= x1).forEach(v => o += T(X(v), H - 8, xfmt(v), "dim", "middle", 11));
  o += `<path class="axis" d="M${L} ${H - B}H${W - R}"/>`;
  if (marker && tx(marker) >= x0 && tx(marker) <= x1) o += `<path class="ref" d="M${X(marker)} ${Tm}V${H - B}"/>` + T(X(marker) - 4, H - B - 6, "unity gain", "dim", "end", 11);
  series.slice().reverse().forEach(s => o += `<polyline class="line${s.base ? " base" : ""}" points="${s.pts.map(p => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join(" ")}"/>`);
  o += `<path class="cross" d=""/>`;
  box.innerHTML = `<div class="charthead"><strong>${esc(title)}</strong>${series.length > 1 ? series.map(s => `<span><i class="key${s.base ? " base" : ""}"></i>${esc(s.name)}</span>`).join("") : ""}</div>` +
    `<svg viewBox="0 0 ${W} ${H}" tabindex="0" role="img" aria-label="${esc(title)}. Use the left and right arrow keys to read values.">${o}</svg><div class="readout" aria-live="polite">Point at the curve or use the arrow keys to read values.</div>`;
  const svg = box.querySelector("svg"), cross = svg.querySelector(".cross"), out = box.querySelector(".readout");
  const main = series[0].pts; let at = Math.floor(main.length / 2);
  const read = i => {
    at = Math.max(0, Math.min(main.length - 1, i));
    const x = main[at][0];
    cross.setAttribute("d", `M${X(x)} ${Tm}V${H - B}`);
    out.textContent = `at ${xfmt(x)}: ` + series.map(s => {
      const p = s.pts.reduce((a, b) => Math.abs(tx(b[0]) - tx(x)) < Math.abs(tx(a[0]) - tx(x)) ? b : a);
      return `${series.length > 1 ? s.name + " " : ""}${p[1].toFixed(yunit === "V" ? 3 : 1)} ${yunit}`;
    }).join(", ");
  };
  svg.onpointermove = svg.onpointerdown = e => {
    const r = svg.getBoundingClientRect(), px = (e.clientX - r.left) * W / r.width;
    let best = 0; main.forEach((p, i) => { if (Math.abs(X(p[0]) - px) < Math.abs(X(main[best][0]) - px)) best = i; }); read(best);
  };
  svg.onkeydown = e => { const k = {ArrowLeft: -3, ArrowRight: 3}[e.key]; if (k) { e.preventDefault(); read(at + k); } };
  const lead = svg.querySelector("polyline:not(.base)");
  if (lead && animate && from && from.length > 1) {                 // morph from the curve shown before, on the new axes
    const at = x => { const v = tx(x); let i = 1; while (i < from.length - 1 && tx(from[i][0]) < v) i++; const [a, b] = [from[i - 1], from[i]], k = Math.max(0, Math.min(1, (v - tx(a[0])) / (tx(b[0]) - tx(a[0]) || 1))); return a[1] + (b[1] - a[1]) * k; };
    const old = main.map(p => Math.max(y0, Math.min(y1, at(p[0]))));
    tween(550, k => lead.setAttribute("points", main.map((p, i) => X(p[0]).toFixed(1) + "," + Y(old[i] + (p[1] - old[i]) * k).toFixed(1)).join(" ")));
  } else if (lead && animate) {
    const n = lead.getTotalLength();
    lead.style.strokeDasharray = n; lead.style.strokeDashoffset = n;
    lead.getBoundingClientRect();
    lead.style.transition = "stroke-dashoffset 1.2s ease"; lead.style.strokeDashoffset = 0;
    setTimeout(() => { lead.style.strokeDasharray = ""; lead.style.transition = ""; }, 1400);
  }
}
/* transient waveform: rows [t, v1, v2...] or {t: [...], name: [...]} */
function waves(tran) {
  if (!tran) return [];
  if (Array.isArray(tran)) return tran.length > 1 && Array.isArray(tran[0]) ? tran[0].slice(1).map((_, i) => ({name: i + 2 === tran[0].length ? "output" : "input", pts: tran.map(p => [p[0], p[i + 1]])})) : [];
  const t = tran.t || tran.time;
  return t ? Object.entries(tran).filter(([k, v]) => k !== "t" && k !== "time" && Array.isArray(v)).map(([k, v]) => ({name: words({vin: "input", vout: "output"}, k), pts: t.map((x, i) => [x, v[i]])})) : [];
}
const secs = t => t === 0 ? "0" : Math.abs(t) >= 1e-6 ? +(t * 1e6).toPrecision(3) + " µs" : +(t * 1e9).toPrecision(3) + " ns";
const hasBode = r => (r.bode || []).length > 1;
const chartCards = r => (hasBode(r) ? `<div class="grid2"><div class="card chart cg"></div><div class="card chart cp"></div></div>` : "") + (waves(r.tran).length ? `<div class="card chart ct"></div>` : "");
let lastCurves = null;
function charts(root, r, base, animate) {
  const ct = root.querySelector(".ct"), w = waves(r.tran);
  if (ct) chart(ct, {title: "Slew test: step response (V)", series: w.slice().reverse().map((x, i) => ({...x, base: i > 0})), xfmt: secs, yunit: "V", animate});
  const cg = root.querySelector(".cg"); if (!cg) return;
  const cmp = base && base !== r && hasBode(base);
  const mk = (run, idx) => { const d = run.bode, ph = unwrap(d); return d.map((p, i) => [p[0], idx === 1 ? p[1] : ph[i]]); };
  const ser = idx => [{name: "this run", pts: mk(r, idx)}, ...(cmp ? [{name: base.llm === r.llm ? "baseline" : `baseline (${llmState(base)})`, pts: mk(base, idx), base: true}] : [])];
  const marker = valid(r, "ac_loop", "ugf_mhz") ? r.summary.ugf_mhz * 1e6 : null;
  const g = ser(1), p = ser(2), prev = root.id === "out" ? lastCurves : null;
  chart(cg, {title: "Open-loop gain (dB)", series: g, logx: true, xfmt: hz, yunit: "dB", animate, marker, from: prev && prev[0]});
  chart(root.querySelector(".cp"), {title: "Open-loop phase (degrees)", series: p, logx: true, xfmt: hz, yunit: "°", animate, marker, from: prev && prev[1]});
  if (root.id === "out") lastCurves = [g[0].pts, p[0].pts];
}

/* ---------- schematic of the two-stage op-amp ---------- */
function schematic(r, base) {
  const c = r.canvas || {}, b = (base || r).canvas || {}, w = p => `<path class="w" d="${p}"/>`, d = (p, m) => `<path class="${m ? "mod" : "d"}" d="${p}"/>`;
  const dot = (x, y) => `<circle class="dot" cx="${x}" cy="${y}" r="3"/>`;
  const mos = (x, y, p, g, m) => d(`M${x} ${y - 28}V${y - 14}H${x + 11 * g}V${y + 14}H${x}V${y + 28}M${x + 17 * g} ${y - 13}V${y + 13}`, m) +
    (p ? `<circle class="${m ? "mod" : "d"}" cx="${x + 21 * g}" cy="${y}" r="3.5"/>` + d(`M${x + 25 * g} ${y}H${x + 30 * g}`, m) : d(`M${x + 17 * g} ${y}H${x + 30 * g}`, m));
  const inm = c.w_in !== b.w_in, m6m = c.w_m6 !== b.w_m6, ccm = c.cc_on !== b.cc_on || c.cc_pf !== b.cc_pf, rzm = c.rz_on !== b.rz_on,
    clm = c.cl_pf !== b.cl_pf, vm = c.vdd !== b.vdd;
  let o = w("M70 70V36M235 70V36M490 70V36M235 126V150M180 150H290M180 150V166M290 150V166M180 222V322M290 222V322M180 378V412M290 378V412M490 378V412M70 390V412");
  o += w("M100 98H205M100 98V140H70M70 126V252M205 98V116H460V98") + w("M210 350H260M232 350V290H180M290 270H330M330 270V210M330 270V350H460M490 126V322M490 210H545V252M545 308V340");
  o += dot(180, 290) + dot(235, 150) + dot(100, 98) + dot(70, 140) + dot(290, 270) + dot(330, 270) + dot(490, 210) + dot(232, 350) + dot(205, 98);
  o += d("M40 36H540", vm) + d("M40 412H565") + T(40, 24, `VDD ${c.vdd} V${vm ? " (changed)" : ""}`) + T(40, 432, "VSS");
  o += mos(70, 98, 1, 1) + T(48, 103, "M8", "", "end") + mos(235, 98, 1, -1) + T(244, 80, "M5") + mos(490, 98, 1, -1) + T(500, 103, "M7");
  o += `<circle class="d" cx="70" cy="322" r="22"/>` + d("M70 252V300M70 344V390M70 308V334M64 326l6 10 6-10") + T(100, 312, "Ibias", "dim") + T(100, 330, c.ibias_ua == null ? "searched" : c.ibias_ua + " µA");
  o += mos(180, 194, 1, -1, inm) + mos(290, 194, 1, 1, inm) + T(188, 181, "M1") + T(282, 181, "M2", "", "end") + T(146, 199, "vinn", "", "end") + T(324, 199, "vinp");
  if (inm) o += T(235, 242, `W × ${c.w_in} (changed)`, "", "middle", 13);
  o += mos(180, 350, 0, 1) + T(158, 355, "M3", "", "end") + mos(290, 350, 0, -1) + T(299, 340, "M4") + mos(490, 350, 0, -1, m6m) + T(500, 340, "M6");
  if (m6m) o += T(500, 370, `W × ${c.w_m6}`, "", "start", 13);
  o += T(337, 290, "n1", "dim") + T(498, 240, "vout") + T(78, 152, "ibias", "dim");
  if (!c.cc_on) o += w("M330 210H355M465 210H490") + d("M355 210h10M455 210h10", true) + T(410, 205, "Cc removed", "", "middle", 13);
  else {
    o += w("M330 210H345M389 210H418M448 210H490");
    o += c.rz_on ? d("M345 210l4-8 7 16 7-16 7 16 7-16 7 16 5-8", rzm) + T(367, 190, "Rz", "", "middle", 13) : d("M345 210H389", true) + T(367, 195, "no Rz", "", "middle", 13);
    o += d("M418 210H428M428 196V224M438 196V224M438 210H448", ccm) + T(435, 188, `Cc ${c.cc_pf} pF`, "", "middle", 13);
  }
  o += d("M545 252V276M530 276H560M530 286H560M545 286V308M535 340H555", clm) + T(590, 268, "CL", "", "end") + T(590, 326, `${c.cl_pf} pF`, "", "end", 13);
  return `<div class="schwrap"><svg class="sch" viewBox="0 0 600 440" role="img" aria-label="Schematic of the two-stage Miller op-amp with a PMOS input pair, ${c.cc_on ? "compensation capacitor " + c.cc_pf + " pF" : "no compensation capacitor"}, load ${c.cl_pf} pF, supply ${c.vdd} V.">${o}</svg></div>`;
}

/* ---------- shared result blocks ---------- */
const netlistCard = r => r.netlist ? `<div class="card"><details><summary>Netlist</summary><pre>${esc(r.netlist)}</pre></details></div>` : `<div class="card"><p class="dimt">The netlist of this circuit is not published here.</p></div>`;
const reportCard = r => r.report ? `<div class="card"><details><summary>Full report, as tMAGE wrote it</summary><pre>${esc(r.report)}</pre></details></div>` : "";
const counts = r => { const t = Object.values((r.summary || {}).tests || {}); return [t.filter(x => x.status === "measured").length, t.length]; };

/* ---------- example runs ---------- */
const SCEN = {baseline: ["Baseline", "The circuit as designed."], cc_off: ["No Cc", "A failure case on purpose: the Miller compensation capacitor and its series resistor are removed. tMAGE should detect that something is wrong."],
  cc_quarter: ["Cc × 0.25", "The compensation capacitor is a quarter of its size."], cl_x4: ["CL × 4", "The load capacitor is four times larger."],
  rz_off: ["No Rz", "The zero-nulling resistor is removed."], w_half: ["Half width", "Input pair and second-stage transistor at half width."],
  low_vdd: ["Low VDD", "The supply voltage is lowered."]};
const STEPS = ["Netlist and pin roles", "Bias", "Testbenches", "HSPICE", "Checks", "Report"];
const stepOf = line => /report written|Run finished/.test(line) ? 5 : /verify|diagnosis/.test(line) ? 4 : /Candidate|agent /.test(line) ? 3 : /scenario|spec \(/.test(line) ? 2 : /vcm_/i.test(line) ? 1 : 0;
/* the baseline circuit ported to PTM130 and GF180 is recorded as a gallery run; it is also the baseline of that technology */
function port(p) {
  const r = S.runs.find(x => x.id === "tso_" + p); if (!r) return undefined;
  const cc = (r.netlist || "").match(/^cc\s+\S+\s+\S+\s+(\S+)/m), pf = cc ? (cc[1].endsWith("p") ? parseFloat(cc[1]) : +(parseFloat(cc[1]) * 1e12).toPrecision(4)) : null;
  return Object.assign({}, r, {scenario: "baseline", canvas: {cc_on: true, rz_on: true, cc_pf: pf, cl_pf: +(r.bias.cl * 1e12).toPrecision(4), w_in: 1, w_m6: 1, vdd: r.bias.vdd, ibias_ua: +(r.bias.ibias * 1e6).toPrecision(4)}});
}
const PORTS = {ptm130: port("ptm130"), gf180: port("gf180")};
const get = (p, s) => S.runs.find(r => r.pdk === p && r.scenario === s) || (s === "baseline" ? PORTS[p] : undefined);
const vcmBy = r => /\| VCM \|[^|]*\| user/.test(r.report || "") ? "given by the user" : "chosen by tMAGE";
const byId = id => S.runs.find(r => r.id === id);
const vcm = r => (r.bias || {}).vcm;
/* the scenario baseline and the TSO90 reference run are the same circuit with a different VCM and engine */
function vcmNote() {
  const a = get("saed90", "baseline"), g = byId("TSO90");
  return a && g ? `The SAED90 baseline scenario (engine ${a.version}, ${llmState(a)}, VCM ${vcm(a)} V chosen by tMAGE) and the two-stage reference run (engine ${g.version}, ${llmState(g)}, designer's VCM ${vcm(g)} V) are the same two-stage circuit. Values such as CMRR therefore differ between the two.` : "";
}
let pdk = "saed90", scen = "baseline", timers = [];
const stopTimers = () => { timers.forEach(clearTimeout); timers = []; };
function selectors() {
  const pdks = PDKS.filter(p => Object.keys(SCEN).some(k => get(p, k)));
  if (!pdks.length) return false;
  if (!pdks.includes(pdk)) pdk = pdks[0];
  const have = Object.keys(SCEN).filter(k => get(pdk, k));
  if (!have.includes(scen)) scen = have[0];
  $("pdksw").innerHTML = "<legend>Technology</legend>" + pdks.map(p => `<button type="button" data-pdk="${p}" aria-pressed="${p === pdk}">${pdkName(p)}</button>`).join("");
  $("scsw").innerHTML = "<legend>Scenario</legend>" + have.map(k => `<button type="button" data-sc="${k}" aria-pressed="${k === scen}">${SCEN[k][0]}</button>`).join("");
  return true;
}
function chips(now, done) { $("chips").innerHTML = STEPS.map((s, i) => `<li class="${done || i < now ? "done" : i === now ? "now" : ""}"${i === now && !done ? ' aria-current="step"' : ""}>${s}</li>`).join(""); }
function view(animate) {
  stopTimers();
  const r = get(pdk, scen), base = get(pdk, "baseline"), [ok, all] = counts(r);
  $("runmeta").textContent = `${runLabel(r)} Input common-mode voltage (VCM): ${vcm(r)} V, ${vcmBy(r)}.${r.seconds ? " The replay is shortened." : ""}`;
  if (r.llm && r.same_as_off) $("runmeta").textContent += " The same circuit with the LLM off gave the same numbers: the agent explains, HSPICE measures.";
  $("runkind").textContent = r.llm ? "Recorded HSPICE run with the LLM on, replayed." : "Recorded HSPICE run (LLM off), replayed.";
  $("runview").innerHTML = `<h3>${pdkName(pdk)}: ${SCEN[scen][0]}</h3><p>${SCEN[scen][1]}</p><div class="card">${schematic(r, base)}</div>` +
    `<div class="card"><div class="stepnav"><button type="button" id="replay">Replay</button><button type="button" id="skip">Show result</button><span id="state" role="status"></span></div><ul class="chips" id="chips"></ul><pre class="log" id="log" tabindex="0" aria-label="Run log"></pre></div><div id="out"></div>`;
  $("replay").onclick = () => view(true);
  $("skip").onclick = () => view(false);
  const lines = r.log || [], log = $("log");
  const finish = () => {
    stopTimers(); log.textContent = lines.join("\n"); log.scrollTop = 1e6; chips(STEPS.length, true); $("state").textContent = `Finished: ${tests(ok, all)} tests measured.`;
    if (animate && ok === all && all) sparks($("state"));
    output(r, base, animate && !still.matches);
  };
  if (!animate || still.matches || !lines.length) return finish();
  chips(0, false); $("state").textContent = "Replaying…";
  const dt = Math.min(450, 6000 / lines.length);
  lines.forEach((line, i) => timers.push(setTimeout(() => { log.textContent += line + "\n"; log.scrollTop = 1e6; chips(stepOf(line), false); if (i === lines.length - 1) finish(); }, dt * (i + 1))));
}
function output(r, base, animate) {
  const cmp = base && base !== r, all4 = PDKS.map(p => get(p, r.scenario)).filter(Boolean), [ok, all] = counts(r);
  const diag = `<div class="card"><h3>Warnings and diagnosis</h3>${diagnoses(r)}</div>`;
  $("out").innerHTML = (ok < all ? `<div class="card warnborder"><p class="bad">✕ tMAGE detected a failure: ${all - ok} of ${all} tests did not give a valid result.</p></div>` + diag : "") +
    `<div class="card"><h3>Measured values</h3>${cmp ? "<p>The third column compares with the baseline of the same technology.</p>" : ""}${table(r, base)}${r.pdk === "saed90" && r.scenario === "baseline" && vcmNote() ? `<p class="dimt">${esc(vcmNote())}</p>` : ""}</div>` +
    (all4.length > 1 ? `<div class="card"><h3>Same circuit on ${all4.length} technologies</h3><p>The circuit is sized and biased for each technology, so this is not a ranking.</p>${sideBySide(all4)}</div>` : "") +
    chartCards(r) + agentBlock(r) + (ok < all ? "" : diag) + netlistCard(r) + reportCard(r);
  charts($("out"), r, base, animate);
}
function runsInit() {
  if (!selectors()) { $("runview").innerHTML = `<p class="notice">No recorded run is available.</p>`; return; }
  $("pdksw").onclick = $("scsw").onclick = e => {
    const b = e.target.closest("button"); if (!b) return;
    const key = b.dataset.pdk ? `[data-pdk="${b.dataset.pdk}"]` : `[data-sc="${b.dataset.sc}"]`;
    if (b.dataset.pdk) pdk = b.dataset.pdk; else scen = b.dataset.sc;
    selectors(); document.querySelector(key)?.focus(); view(true);
  };
  const m = location.hash.match(/^#run=(\w+?)\.(\w+)$/);   // index.html#run=saed90.cc_off opens one result directly
  if (m && get(m[1], m[2])) { pdk = m[1]; scen = m[2]; selectors(); view(false); return; }
  document.addEventListener("click", e => {                       // links elsewhere on the page that open one run
    const a = e.target.closest("a[data-run]"); if (!a) return;
    const [p, k] = a.dataset.run.split(".");
    if (get(p, k)) { e.preventDefault(); pdk = p; scen = k; selectors(); view(false); toSection($("runs")); $("runview").setAttribute("tabindex", "-1"); $("runview").focus({preventScroll: true}); }
  });
  view(false);
  if (!still.matches) once($("log"), () => view(true));
}

/* ---------- gallery ---------- */
let fam = "all", tech = "all", open = null;
const gal = () => S.runs.filter(r => !r.scenario);
function drawCards() {
  const seg = (el, legend, values, cur, name) => $(el).innerHTML = `<legend>${legend}</legend>` + ["all", ...values].map(v => `<button type="button" data-v="${esc(v)}" aria-pressed="${v === cur}">${v === "all" ? "All" : esc(name(v))}</button>`).join("");
  const uniq = k => [...new Set(gal().map(r => r[k]))].sort((a, b) => k === "pdk" ? PDKS.indexOf(a) - PDKS.indexOf(b) : a.localeCompare(b));
  seg("famsw", "Circuit family", uniq("family"), fam, v => v.replace(/-/g, " "));
  seg("techsw", "Technology", uniq("pdk"), tech, pdkName);
  const l = gal().filter(r => (fam === "all" || r.family === fam) && (tech === "all" || r.pdk === tech));
  $("galcount").textContent = `${tests(l.length, gal().length)} recorded results`;
  $("cards").innerHTML = l.map(r => {
    const [ok, all] = counts(r);
    return `<li><button type="button" data-id="${esc(r.id)}" aria-pressed="${r.id === open}"><b>${esc(r.title)}</b><small>${esc(pdkName(r.pdk))}${r.kind === "golden" ? " · reference circuit" : ""}</small>` +
      `<small class="${ok < all || !all ? "bad" : ""}">${all ? `${ok < all ? "✕ " : "✓ "}${tests(ok, all)} tests measured` : "no test measured"}</small><small>tMAGE ${esc(r.version)} · ${esc(r.date.slice(0, 10))} · ${llmState(r)}</small></button></li>`;
  }).join("");
}
function showCard(id) {
  open = id; drawCards();
  const r = byId(id), v = $("galview");
  v.innerHTML = `<h3>${esc(r.title)} (${esc(pdkName(r.pdk))})</h3><p class="dimt">${esc(runLabel(r))} VCM ${esc(vcm(r))} V.</p>` +
    (id === "TSO90" && vcmNote() ? `<p class="dimt">${esc(vcmNote())}</p>` : "") +
    (r.summary && r.summary.tests ? `<div class="card">${table(r, null)}</div>` : "") + chartCards(r) + (r.error ? `<p class="bad">${esc(r.error)}</p>` : "") +
    `<div class="card"><h3>Warnings and diagnosis</h3>${diagnoses(r)}</div>` + (r.llm ? agentBlock(r) : "") + netlistCard(r) + reportCard(r);
  charts(v, r, null, !still.matches);
}
function openCard(id) { showCard(id); $("galview").focus({preventScroll: true}); toSection($("galview")); }
function gallery() {
  $("famsw").onclick = e => { const b = e.target.closest("button"); if (b) { fam = b.dataset.v; drawCards(); $("famsw").querySelector("[aria-pressed=true]").focus(); } };
  $("techsw").onclick = e => { const b = e.target.closest("button"); if (b) { tech = b.dataset.v; drawCards(); $("techsw").querySelector("[aria-pressed=true]").focus(); } };
  $("cards").onclick = e => { const b = e.target.closest("button"); if (b) openCard(b.dataset.id); };
  drawCards();
  const m = location.hash.match(/^#card=(\w+)$/);
  if (m && byId(m[1])) showCard(m[1]);
}

/* ---------- reference check ---------- */
const GM = {gain: "Gain", bw: "Bandwidth", ugf: "Unity-gain frequency", phase_margin: "Phase margin", cmrr: "CMRR", psrr: "PSRR", slewrate: "Slew rate (smaller edge)", vos: "Input offset", power: "Power"};
/* SI value -> [factor, unit] chosen from the reference value, so one row uses one unit */
function scale(metric, unit, ref) {
  if (unit === "Hz") return Math.abs(ref) >= 1e6 ? [1e-6, "MHz"] : Math.abs(ref) >= 1e3 ? [1e-3, "kHz"] : [1, "Hz"];
  if (unit === "V") return [1e3, "mV"];
  if (unit === "W") return [1e6, "µW"];
  return [1, unit === "deg" ? "°" : unit === "V/us" ? "V/µs" : unit];
}
function goldenInit() {
  const g = S.golden;
  if (!g) { $("reference").hidden = true; document.querySelector('nav a[href="#reference"]').hidden = true; return; }
  const ids = [...new Set(g.rows.map(x => x.circuit))];
  $("golden").innerHTML = `<p><strong>${pct("golden")} of ${total("golden")} reference values in tolerance</strong> with the designer's VCM given (shown below); <strong>${pct("golden_novcm")} of ${total("golden_novcm")}</strong> when VCM is not given. ${esc(g.note || "")} Engine ${esc(g.engine)}, LLM off.</p>` +
    ids.map(id => {
      const r = byId(id);
      return `<div class="card"><table class="stack gold"><caption>${esc(r ? r.title : id)}</caption><thead><tr><th>Measurement</th><th>Hand-written testbench</th><th>tMAGE</th><th>Allowed difference</th><th>Result</th></tr></thead><tbody>` +
        g.rows.filter(x => x.circuit === id).map(x => {
          const [k, u] = scale(x.metric, x.unit, x.reference), f = v => +(v * k).toPrecision(4) + " " + u;
          return `<tr data-metric="${x.metric}"><th data-l="Measurement">${GM[x.metric] || x.metric}</th><td data-l="Hand-written" class="num">${f(x.reference)}</td><td data-l="tMAGE" class="num">${f(x.tmage)}</td><td data-l="Allowed difference" class="num">± ${+(x.tolerance * k).toPrecision(3)} ${u}</td>` +
            `<td data-l="Result" class="${x.in_tolerance ? "ok" : "bad"}">${x.in_tolerance ? "✓ in tolerance" : "✕ outside"}</td></tr>`;
        }).join("") + `</tbody></table>` + (r ? `<button type="button" data-open="${id}">Open the recorded run</button>` : "") + (id === "TSO90" && vcmNote() ? `<p class="dimt">${esc(vcmNote())}</p>` : "") + `</div>`;
    }).join("");
  if (ids.some(id => byId(id)?.llm)) $("golden").insertAdjacentHTML("afterbegin", `<p class="dimt">The values in these tables were measured with the LLM off. The recorded run a button opens is the LLM-on one, where it exists.</p>`);
  $("golden").onclick = e => { const b = e.target.closest("[data-open]"); if (b) { fam = tech = "all"; openCard(b.dataset.open); } };
}

/* ---------- worked example ---------- */
function example() {
  const c = [get("sky130", "baseline"), get("saed90", "baseline")].filter(Boolean), r = c.find(x => x.llm) || c[0];
  if (!r) { $("example").innerHTML = `<p class="notice">No recorded baseline run is available.</p>`; return; }
  const log = r.log || [], grep = re => log.filter(l => re.test(l)).join("\n");
  const eng = (k, v) => k === "ibias" ? +(v * 1e6).toPrecision(4) + " µA" : k === "cl" ? +(v * 1e12).toPrecision(4) + " pF" : k === "temp" ? v + " °C" : v + " V";
  const given = (r.canvas || {}).ibias_ua != null;
  const checks = ((r.report || "").match(/## 5\. Checks[\s\S]*?(?=\n## 7\.)/) || [""])[0].trim();
  const tests = Object.keys(r.summary.tests || {});
  const steps = [
    ["Netlist", `<p>The input: a two-stage Miller op-amp on ${pdkName(r.pdk)}.</p>${r.netlist ? `<pre>${esc(r.netlist)}</pre>` : "<p>The netlist is not published here.</p>"}`],
    ["Pin roles and topology", `<p>Topology found: <strong>${esc(String(r.topology || "").replace(/^auto:/, "").replace(/_/g, " "))}</strong>.</p><table><thead><tr><th>Pin</th><th>Role</th></tr></thead><tbody>${Object.entries(r.roles || {}).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(String(v).replace(/_/g, " "))}</td></tr>`).join("")}</tbody></table><pre>${esc(grep(/autocard/))}</pre>`],
    ["Bias", `<table><thead><tr><th>Setting</th><th>Value</th></tr></thead><tbody>${Object.entries(r.bias || {}).filter(([, v]) => v !== null).map(([k, v]) => `<tr><td>${esc(k)}</td><td>${esc(eng(k, v))}</td></tr>`).join("")}</tbody></table><p>VCM is the input common-mode voltage. ${given ? "In this run the user gave the bias current and the script chose VCM." : "In this run the script searched for the bias current and VCM."}</p>`],
    ["Testbenches", `<p>${tests.length} tests are built:</p><ul>${tests.map(t => `<li>${esc(TESTS[t] || t)}</li>`).join("")}</ul>` + (S.deck && r.pdk === "sky130" ? `<details open><summary>The AC testbench deck of this run</summary><pre>${esc(S.deck.text)}</pre></details>` : "")],
    ["Measured values", table(r, null)],
    ["Checks and warnings", checks ? `<pre>${esc(checks)}</pre>` : diagnoses(r)],
    ["What the agent did", agentBlock(r)],
    ["Report", `<p>The run ends with a report file. It lists values with their source and method. The full text:</p><pre>${esc(r.report)}</pre>`]];
  $("example").innerHTML = `<ol class="pipe" id="exsteps">${steps.map((s, i) => `<li><button type="button" data-i="${i}" aria-pressed="false">${i + 1}. ${s[0]}</button></li>`).join("")}</ol><div class="card" id="exbody"></div><div class="stepnav"><button type="button" id="exprev">Previous step</button><button type="button" id="exnext">Next step</button></div><p class="dimt">Recorded ${pdkName(r.pdk)} baseline run, ${esc(r.date)}, tMAGE ${esc(r.version)}.</p>`;
  let cur = 0;
  const show = i => {
    cur = (i + steps.length) % steps.length;
    $("exsteps").querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-pressed", j === cur));
    $("exbody").innerHTML = `<p class="dimt">${esc(runLabel(r))}</p><h3>${cur + 1}. ${steps[cur][0]}</h3>${steps[cur][1]}`;
  };
  $("exsteps").onclick = e => { const b = e.target.closest("button"); if (b) show(+b.dataset.i); };
  $("exprev").onclick = () => show(cur - 1);
  $("exnext").onclick = () => show(cur + 1);
  const m = location.hash.match(/^#step=(\d)$/);
  show(m ? +m[1] - 1 : 0);
}

/* sections after the story arrive softly */
if (!still.matches && "IntersectionObserver" in window) {
  document.documentElement.classList.add("motion");
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), {rootMargin: "0px 0px -8% 0px"});
  document.querySelectorAll("main > section:not(.hero)").forEach(x => { x.classList.add("enter"); io.observe(x); });
}

window.TM = {tests, verdict, sparks, llmState, runLabel, asked, evidence, options, answer, recheck, written, get, byId, unwrap, ticks, hz, schematic, pdkName, esc, still, vcm, vcmBy};
/* each page has only some of these; old links to the moved section go to its page */
if ($("story") && /^#(how|example|step=\d)$/.test(location.hash)) location.replace("under-the-hood/index.html" + (location.hash === "#how" ? "" : location.hash));
if ($("example")) example();
if ($("runview")) runsInit();
if ($("golden")) goldenInit();
if ($("cards")) gallery();
if (/^#(run=|card=|step=)/.test(location.hash)) $(location.hash.startsWith("#run") ? "runs" : location.hash.startsWith("#card") ? "galview" : "example")?.scrollIntoView();
let width = innerWidth, rt;
addEventListener("resize", () => {
  clearTimeout(rt);
  rt = setTimeout(() => {
    if (innerWidth === width) return;
    width = innerWidth;
    if ($("out")) charts($("out"), get(pdk, scen), get(pdk, "baseline"), false);
    if (open) charts($("galview"), byId(open), null, false);
  }, 200);
});
})();
