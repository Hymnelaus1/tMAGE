"use strict";
/* Scroll story. Normal scrolling only: each scene is tall, its stage is sticky. One eased progress per visible scene drives opacity and transforms;
   no layout is read inside the frame loop. Without this script (or with reduced motion, or a very short window) every end state is shown. */
(function () {
if (!document.getElementById("story")) return;
const {tests, sparks, llmState, runLabel, asked, evidence, options, answer, recheck, get, unwrap, ticks, hz, schematic, pdkName, esc, still, vcm, vcmBy} = window.TM;
const $ = id => document.getElementById(id);
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const smooth = v => v * v * (3 - 2 * v);
const base = get("saed90", "baseline"), cut = get("saed90", "cc_off");
const TECH = ["saed90", "sky130", "ptm130", "gf180"].map(p => get(p, "baseline")).filter(Boolean);
if (!base || !cut || TECH.length < 4) { $("story").hidden = true; return; }
const root = document.documentElement;
const animOn = () => !still.matches && innerHeight >= 520;
const val = (r, k, d) => r.summary[k].toFixed(d);
const file = r => r.id;
const n_ = (k, word) => `${k} ${word}${k === 1 ? "" : "s"}`;
const quote = t => `<blockquote class="llmtext"><span class="tag llm">LLM</span> ${esc(t)}</blockquote>`;

/* ---------- content from the recorded data ---------- */
const lines = base.netlist.trim().split("\n");
$("nl1").innerHTML = lines.map(l => `<span>${esc(l)}</span>`).join("");
$("nl2").innerHTML = $("nl1").innerHTML;
$("topo").textContent = `Recognised as: ${String(base.topology).replace(/^auto:/, "").replace(/_/g, " ").replace("two stage OTA miller", "two-stage Miller OTA").replace("two stage OTA", "two-stage OTA")}.`;
const roleName = {input_pos: "non-inverting input", input_neg: "inverting input", output: "output", supply_pos: "positive supply", supply_neg: "negative supply", bias_current: "bias current"};
$("roles").innerHTML = `<span class="rolelist">${Object.entries(base.roles).map(([k, v]) => `<span><code>${esc(k)}</code> ${esc(roleName[v] || v)}</span>`).join("")}</span>`;
const PINS = [["vinn", 153, 194], ["vinp", 317, 194], ["vout", 490, 210], ["VDD", 40, 36], ["VSS", 40, 412], ["ibias", 70, 140]];
$("schbox").innerHTML = schematic(base, base);
$("schbox").querySelector("svg").insertAdjacentHTML("beforeend", `<g class="pinmarks">${PINS.map(([, x, y]) => `<circle cx="${x}" cy="${y}" r="7"/>`).join("")}</g>`);
const srcLine = r => `${runLabel(r)} ${pdkName(r.pdk)}, VCM ${vcm(r)} V ${vcmBy(r)}.`;
$("ressrc").textContent = srcLine(base);
$("ressame").textContent = base.llm && base.same_as_off ? "The same circuit run with the LLM off gave the same numbers, with the reasoning added here: the agent explains, HSPICE measures." : "";
$("failsrc").textContent = srcLine(cut) + (base.llm === cut.llm ? "" : ` The baseline curve is from a run with the ${llmState(base)}.`);
const stat = (at, label, v) => `<li data-at="${at}"><span>${label}</span><b data-count>${v}</b></li>`;
$("resstats").innerHTML = stat(1, "Gain", val(base, "gain_db", 2) + " dB") + stat(1, "Unity gain", val(base, "ugf_mhz", 2) + " MHz") + stat(2, "Phase margin", val(base, "pm_deg", 1) + "°") +
  stat(3, "CMRR", val(base, "cmrr_db", 1) + " dB") + stat(3, "PSRR", val(base, "psrr_db", 1) + " dB") + stat(3, "Slew ↑ / ↓", val(base, "sr_rise_vus", 1) + " / " + val(base, "sr_fall_vus", 1) + " V/µs") +
  stat(3, "Offset", val(base, "vos_mv", 3) + " mV") + stat(3, "Power", val(base, "power_uw", 1) + " µW");
const slew = cut.summary.tests.tran_slew, ratios = ((slew.errors || []).join(" ").match(/is ([\d.]+)x the tail-current limit/g) || []).map(t => t.match(/[\d.]+/)[0]);
const osc = (cut.diagnoses || []).find(g => (g.tests || []).includes("tran_slew") && /oscillat/.test(g.text || ""));
$("failpm").textContent = `Phase margin reads ${val(cut, "pm_deg", 1)}°: the loop is unstable in unity feedback.`;
$("failwhy").textContent = osc ? "The slew test cannot be measured: the output keeps oscillating. tMAGE reports no slew value." : "The slew readings are faster than the tail current can physically deliver, so tMAGE does not report them as results.";
const rej = [["Phase margin", val(cut, "pm_deg", 1) + "°", "✕ rejected: not positive"],
  ...(osc ? [["Slew rate", "no value", "✕ not measurable: " + osc.text.replace(/^.*?\((.*)\).*$/, "$1")]]
    : [["Slew, rising", val(cut, "sr_rise_vus", 1) + " V/µs", "✕ rejected: " + ratios[0] + "× the current limit"], ["Slew, falling", val(cut, "sr_fall_vus", 1) + " V/µs", "✕ rejected: " + ratios[1] + "× the current limit"]])];
$("rejects").innerHTML = rej.map(([a, b, c]) => `<li><span>${a}</span>${b === "no value" ? `<span>${b}</span>` : `<s>${b}</s>`}<em>${esc(c)}</em></li>`).join("");
const NODE = {saed90: "90 nm", sky130: "130 nm", ptm130: "130 nm", gf180: "180 nm"};
$("techsteps").innerHTML = TECH.map(r => `<li><b>${pdkName(r.pdk)}</b>${TECH.some(x => x.llm) ? ` <small>${llmState(r)}</small>` : ""} <span>supply ${r.bias.vdd} V. Gain ${val(r, "gain_db", 1)} dB, unity gain ${val(r, "ugf_mhz", 1)} MHz, phase margin ${val(r, "pm_deg", 1)}°, power ${val(r, "power_uw", 1)} µW.</span></li>`).join("");
const techStats = r => [["Node", NODE[r.pdk]], ["Supply", r.bias.vdd + " V"], ["Gain", val(r, "gain_db", 1) + " dB"], ["Unity gain", val(r, "ugf_mhz", 1) + " MHz"], ["Phase margin", val(r, "pm_deg", 1) + "°"], ["Power", val(r, "power_uw", 1) + " µW"], ["Tests measured", tests(Object.values(r.summary.tests).filter(t => t.status === "measured").length, Object.keys(r.summary.tests).length)], ["LLM", r.llm ? "on" : "off"]]
  .map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join("");

/* ---------- the ten roles, with what the shown record says about each ---------- */
const shown = [base, cut, ...TECH].find(r => r.llm);
const logHas = (r, re) => (r.log || []).some(l => re.test(l));
const dec = (r, re) => (r.decisions || []).filter(d => re.test(d.decision));
const on = text => ["on", text || "active in this run"], only = ["def", "script default here, only one option"], given = ["given", "not needed: given by the user"], idle = t => ["idle", t];
const bySkill = d => (d.skill_calls || []).filter(c => !c.upfront);
function decided(r, re, none) { const d = dec(r, re); return !d.length ? none : d.some(asked) ? on() : only; }
const ROLES = [
  ["Netlist reader", "Chooses the pin roles and the circuit type, or asks.", "Tests the hypothesis by DC simulation.", r => dec(r, /^(N1|D1)/).some(asked) ? on() : logHas(r, /pin map/) ? given : idle("not asked in this run")],
  ["Technology brief", "Writes a summary of the technology, and questions.", "Extracts and filters the facts.", r => r.brief_llm?.length ? on() : idle("no LLM brief in this run")],
  ["Bias", "Picks a bias value from at most 3 candidates.", "Finds the candidates and measures saturation.", r => decided(r, /^D2/, given)],
  ["Common mode", "Picks the input common-mode voltage from measured points.", "Rejects points that are not saturated.", r => decided(r, /^D5/, given)],
  ["Slew step", "Picks the step of the slew test from the computed steps.", "Re-checks it with the full measurement.", r => decided(r, /^D3/, idle("not asked in this run"))],
  ["Evidence", "Calls skills for facts (10 are available).", "Computes every number a skill returns.", r => (r.decisions || []).some(d => bySkill(d).length) ? on(`active: called ${[...new Set((r.decisions || []).flatMap(d => bySkill(d).map(c => c.name)))].join(", ")}`) : idle("the script ran the skills up front")],
  ["Test planner", "Writes the test parameters and revises them after results.", "Builds and runs the testbench.", r => logHas(r, /LLM call: agent_plan/) ? on() : idle("not asked in this run")],
  ["Debugger", "Classifies a failure and picks a fallback.", "Refuses a deviation without evidence.", r => decided(r, /^D4/, idle("not needed: no test asked for a fallback"))],
  ["Advisor", "Picks up to 3 fixes, with reasons.", "Builds the list of fixes and checks the numbers.", r => decided(r, /^R1/, idle("nothing to fix in this run"))],
  ["Report writer", "Writes comments and questions.", "Checks every sentence against the data.", r => r.comments ? on() : idle("no comments in this run")]];
/* nicknames and drawings of the ten roles, in the order of ROLES; the role name stays next to them */
const NICK = [
  ["Elrohm", "M12 8H34L38 12V40H12ZM18 17H32M18 24H32M18 31H26"],                                                       // scroll of the netlist
  ["SaruMOS", "M18 44V18M30 44V18M18 18L12 6M30 18L36 6M18 18L24 8L30 18M12 44H36M21 28H27"],                            // tower
  ["Sambias", "M10 22H38L34 40H14ZM10 22Q24 2 38 22M7 22H41M20 29V34M28 29V34"],                                        // cooking pot
  ["Faramid", "M24 6V42M10 14H38M10 14L4 30H16ZM38 14L32 30H44ZM16 42H32"],                                             // balance
  ["Slewgolas", "M14 6Q42 24 14 42M14 6V42M6 24H42M35 18L42 24L35 30"],                                                 // bow and arrow
  ["Galadiode", "M24 4A14 17 0 1 0 24.1 4M18 15L30 21L18 27ZM30 15V27M24 38V45M16 45H32"],                              // mirror with a diode
  ["Arabench", "M24 4L28 10V30H20V10ZM12 30H36M24 30V42M21 44H27"],                                                     // sword
  ["Radagate", "M24 44V24M24 34Q12 34 10 22Q22 22 24 34M24 28Q24 14 38 10Q40 26 24 28"],                                // healing leaf
  ["Gaindalf", "M6 38H42M12 38Q20 24 21 12L12 15Q18 2 29 5Q34 18 37 38M15 31H35"],                                      // wizard hat
  ["Bilbode", "M24 12Q14 6 5 10V38Q14 34 24 40Q34 34 43 38V10Q34 6 24 12V40M10 18H15L20 26"]];                          // open book with a Bode curve
function teamScene() {
  if (!shown) { $("sc-team").remove(); document.querySelector('nav a[href="#sc-team"]')?.remove(); return; }
  $("teamsrc").textContent = `Marks are from the record ${file(shown)}. ${runLabel(shown)}`;
  const state = ROLES.map(x => x[3](shown));
  $("team").innerHTML = ROLES.map(([name, agent, script], i) => `<li class="role ${state[i][0]}"><div class="nick"><svg viewBox="0 0 48 48" aria-hidden="true"><path d="${NICK[i][1]}"/></svg><h3><b>${NICK[i][0]}</b><span><span class="no">${i + 1}</span> ${name}</span></h3></div>` +
    `<div class="who"><div><span class="tag llm">The agent</span><p>${agent}</p></div><div><span class="tag script">The script</span><p>${script}</p></div></div>` +
    `<p class="state">${state[i][0] === "on" ? "● " : "○ "}${esc(state[i][1])}</p></li>`).join("");
  $("teamdots").innerHTML = state.map((s, i) => `<span class="${s[0]}">${i + 1}</span>`).join("");
}

/* ---------- what it understood, what it caught, what the script stopped ---------- */
function caughtSection() {
  const recs = [base, cut].filter(r => r.llm);
  if (!recs.length) { $("sc-caught").remove(); return; }
  const card = (r, title, body) => `<article class="card"><p class="src">Record ${esc(file(r))}: ${esc(r.scenario === "cc_off" ? "capacitor Cc removed" : "baseline circuit")}</p><h3>${title}</h3>${body}</article>`;
  const out = [];
  for (const r of recs) {
    const d5 = dec(r, /^D5/).find(d => asked(d) && d.why);
    if (d5) out.push(card(r, "It chose the operating point",
      `<p>${esc(d5.question)} ${n_(d5.menu.length, "option")}. Skills: ${esc([...new Set((d5.skill_calls || []).map(c => c.name))].join(", ") || "none")}.</p>${answer(d5)}${recheck(d5)}`));
    const d4 = dec(r, /^D4/).filter(d => asked(d) && d.why), lead = d4.find(d => /tran_slew:class/.test(d.decision)) || d4[0];
    if (lead) out.push(card(r, "It looked at the failures",
      `<p>${n_(d4.length, "failure decision")} (a class and a fallback for each failed or warned test). ${d4.filter(d => d.llm_pick_id === d.default_id).length} of them equal the script's default. One of them (${esc(lead.decision.split(":")[1] || "")}):</p><p>${esc(lead.question)}</p>${answer(lead)}${recheck(lead)}`));
    const r1 = dec(r, /^R1/)[0];
    for (const x of (r.recommendations || []).filter(x => x.rationale && r !== cut)) {
      const flag = (r.diagnoses || []).find(g => (g.tests || []).join() === (x.tests || []).join() && g.text);
      out.push(card(r, "It chose a fix, and said why",
        `<p><b>Measured by HSPICE, flagged by the script</b> (item ${esc(x.item_id)}): ${esc(flag ? `${flag.problem}. ${flag.text}` : "see the diagnosis of the run")}</p>` +
        `<p><b>The agent's choice:</b> ${esc(x.text)}${x.choice_text ? " (" + esc(x.choice_text) + ")" : ""} <span class="dimt">${r1 && r1.llm_pick_id === r1.default_id ? "The script's default was the same." : "The script's default was different."}</span></p>${quote(x.rationale)}`));
    }
  }
  /* first: the fix chosen for the circuit we had broken on purpose */
  const osc = (cut.llm ? cut.diagnoses || [] : []).find(g => (g.tests || []).includes("tran_slew") && /oscillat/.test(g.text || ""));
  const fix = osc && (cut.recommendations || []).find(x => (x.tests || []).includes("tran_slew") && x.rationale);
  const r1 = osc && dec(cut, /^R1/)[0];
  if (fix) out.unshift(`<article class="card catch" id="catch-cc" tabindex="-1"><p class="src">Record ${esc(file(cut))}: we had removed the compensation capacitor</p><h3>The catch: an oscillating circuit</h3>` +
    `<p><b>Measured by HSPICE, flagged by the script:</b> ${esc(osc.text)}</p><p><b>The agent's choice from the fixes the script offered:</b> ${esc(fix.text)} <span class="dimt">${r1 && r1.llm_pick_id === r1.default_id ? "It is the script's default too." : "The script's default was different."}</span></p>` +
    `<p><b>In its own words</b> <small>(unedited)</small></p>${quote(fix.rationale)}</article>`);
  else $("catchlink").remove();
  $("caughtcards").innerHTML = out.join("");
  const stopped = [base, cut, ...TECH.filter(r => r !== base)].filter((r, i, a) => r.llm && a.indexOf(r) === i).map(r => {
    const rej = (r.decisions || []).filter(d => d.provenance === "llm_rejected").length, c = r.comments?.dropped || 0;
    const picks = +((r.rec_reason || "").match(/(\d+) dropped/) || [0, 0])[1] || (() => { const m = (r.rec_reason || "").match(/(\d+) of (\d+) pick/); return m ? m[2] - m[1] : 0; })();
    return `<li><b>${esc(file(r))}</b>: ${n_(c, "comment sentence")} dropped, ${n_(picks, "recommendation pick")} dropped, ${n_(rej, "decision pick")} rejected.</li>`;
  }).join("");
  $("stopped").innerHTML = stopped;
}

/* ---------- plots sized to their box ---------- */
const morphers = {};
function bode(el, series, chain) {
  const W = Math.max(260, el.clientWidth), H = Math.max(150, el.clientHeight - (el.dataset.head || 0)), L = 40, R = 8, gap = 18, top = 16, bot = 18, h = (H - top - bot - gap) / 2;
  const all = series.map(s => ({s, ph: unwrap(s.run.bode)}));
  const xs = all.flatMap(a => a.s.run.bode.map(p => Math.log10(p[0]))), x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = f => L + (W - L - R) * (Math.log10(f) - x0) / (x1 - x0);
  const panel = (y0, title, pick) => {
    const ys = all.flatMap(a => a.s.run.bode.map((p, i) => pick(a, p, i))), t = ticks(Math.min(...ys), Math.max(...ys), h > 140 ? 4 : 2), lo = t[0], hi = t[t.length - 1];
    const Y = v => y0 + h * (hi - v) / (hi - lo);
    return {Y, pick, axes: `<text x="${L}" y="${y0 - 5}">${title}</text>` + t.map(v => `<path class="grid" d="M${L} ${Y(v)}H${W - R}"/><text class="dim" x="${L - 4}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join(""),
      lines: all.map(a => `<polyline class="line ${a.s.cls}" data-s="${a.s.key}" points="${a.s.run.bode.map((p, i) => X(p[0]).toFixed(1) + "," + Y(pick(a, p, i)).toFixed(1)).join(" ")}"/>`).join("")};
  };
  const panels = [panel(top, "Gain (dB)", (a, p) => p[1]), panel(top + h + gap, "Phase (°)", (a, p, i) => a.ph[i])];
  let ax = "";
  for (let e = Math.ceil(x0); e <= x1; e += W < 520 ? 4 : 2) ax += `<text class="dim" x="${X(10 ** e)}" y="${H - 4}" text-anchor="middle">${hz(10 ** e)}</text>`;
  const id = el.id + "clip";
  el.querySelector("svg")?.remove();
  el.insertAdjacentHTML("beforeend", `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Open-loop gain and phase against frequency"><defs><clipPath id="${id}"><rect class="reveal" x="${L}" y="0" width="${W - L}" height="${H}"/></clipPath></defs>` +
    `<g class="axes">${ax}${panels.map(p => p.axes).join("")}</g><g clip-path="url(#${id})">${panels.map(p => p.lines).join("")}${chain ? '<polyline class="line morph"/><polyline class="line morph"/>' : ""}</g></svg>`);
  el.querySelector(".reveal").style.transformOrigin = `${L}px 0`;
  if (!chain) return;
  /* morph: every run of the chain is sampled on one frequency grid, in pixels */
  const N = 140, grid = Array.from({length: N}, (_, i) => x0 + (x1 - x0) * i / (N - 1));
  const sample = (a, pn) => { const d = a.s.run.bode; let j = 1; return grid.map(lx => { while (j < d.length - 1 && Math.log10(d[j][0]) < lx) j++; const u = Math.log10(d[j - 1][0]), k = clamp((lx - u) / (Math.log10(d[j][0]) - u || 1));
    return pn.Y(pn.pick(a, d[j - 1], j - 1) * (1 - k) + pn.pick(a, d[j], j) * k); }); };
  const px = grid.map(lx => X(10 ** lx).toFixed(1));
  const data = panels.map(pn => chain.map(i => sample(all[i], pn))), el2 = [...el.querySelectorAll("polyline.morph")];
  let was = null;
  morphers[el.id] = f => {                       // f: position along the chain, 0 .. chain.length - 1
    f = +f.toFixed(3); if (f === was) return; was = f;
    const i = Math.min(chain.length - 2, Math.floor(f)), k = smooth(f - i);
    el2.forEach((line, p) => line.setAttribute("points", data[p][i].map((y, j) => px[j] + "," + (y + (data[p][i + 1][j] - y) * k).toFixed(1)).join(" ")));
  };
  morphers[el.id](0);
}
const legend = (el, html) => { el.querySelector(".charthead")?.remove(); el.insertAdjacentHTML("afterbegin", `<div class="charthead">${html}</div>`); el.dataset.head = el.firstElementChild.offsetHeight; };
function drawPlots() {
  legend($("p-fail"), `<span><i class="key base"></i>with Cc (baseline)</span><span class="k-b"><i class="key"></i>without Cc</span>`);
  legend($("p-tech"), TECH.map((r, i) => `<span data-k="${i}"><i class="key t${i}"></i>${pdkName(r.pdk)}</span>`).join(""));
  bode($("p-res"), [{run: base, cls: "", key: "a"}]);
  bode($("p-fail"), [{run: base, cls: "ghost", key: "a"}, {run: cut, cls: "broken", key: "b"}], [0, 1]);
  $("p-fail").querySelectorAll('[data-s="b"]').forEach(l => l.remove());      // the morphing curve takes its place
  $("p-fail").querySelectorAll("polyline.morph").forEach(l => l.classList.add("broken"));
  bode($("p-tech"), TECH.map((r, i) => ({run: r, cls: "tech t" + i, key: i})), [0, 1, 2, 3]);
}

/* ---------- one real decision, revealed step by step ---------- */
const real = [cut, base].flatMap(r => r.llm ? (r.decisions || []).filter(x => /^D/.test(x.decision) && asked(x) && x.why && x.llm_pick_id != null).map(x => ({r, x})) : []);
const one = real.find(d => d.x.provenance === "llm_pick") || real.find(d => d.x.decision === "D5") || real[0];
function decisionScene() {
  if (!one) { $("sc-agent").remove(); return; }
  const {r, x} = one, c = r.comments || {}, rec = (r.recommendations || []).find(y => y.rationale);
  const parts = [
    `<p class="src">${esc(runLabel(r))} ${esc(r.scenario === "cc_off" ? "Capacitor Cc removed." : "Baseline circuit.")}</p><h3>${esc(x.question)}</h3>`,
    evidence(x), options(x), answer(x), recheck(x),
    `<p><b>After the decisions:</b> ${n_((r.diagnoses || []).length, "diagnosis record")}, ${n_((r.recommendations || []).length, "recommendation")} and its comments${c.dropped ? `; ${n_(c.dropped, "sentence")} dropped by the script check` : ""}.</p>` +
      (rec ? quote(rec.rationale) : "") + `<p><a href="#runs" data-run="${r.pdk}.${r.scenario}">See everything it did in this run</a></p>`];
  $("decision").innerHTML = parts.map((h, i) => `<div class="part" data-at="${i}">${h}</div>`).join("");
}

/* ---------- small effects ---------- */
function set(el, prop, v) { const c = el._c || (el._c = {}); if (c[prop] !== v) { c[prop] = v; el.style[prop] = v; } }
function show(el, w) { set(el, "opacity", String(+w.toFixed(3))); set(el, "visibility", w > .001 ? "visible" : "hidden"); }
const weight = (x, i) => clamp((.75 - Math.abs(x - i)) / .5);
const counting = new Map();
/* numbers count over briefly and end on the exact recorded text */
function count(el, from) { el.dataset.v ??= el.textContent; counting.set(el, {from: (from || "").match(/\d+(\.\d+)?/g) || [], t0: null}); }
function tickCounts(now) {
  counting.forEach((c, el) => {
    c.t0 ??= now; const k = Math.min(1, (now - c.t0) / 450), e = 1 - (1 - k) ** 3, to = el.dataset.v; let i = 0;
    el.textContent = k === 1 ? to : to.replace(/\d+(\.\d+)?/g, m => { const a = +(c.from[i++] || 0); return (a + (+m - a) * e).toFixed((m.split(".")[1] || "").length); });
    if (k === 1) counting.delete(el);
  });
}
function once(el, on_, fn) { if (on_ && !el._done) { el._done = true; fn(); } else if (!on_) el._done = false; }

/* ---------- scenes: q = eased progress 0..1, x = eased step position 0..n-1 ---------- */
const mage = document.querySelector("#sc-chip .mage"), nl = $("nl1");
const EFFECT = {
  "sc-chip": (s, q) => {
    const legs = clamp(q / .22), hat = smooth(clamp((q - .2) / .16)), flick = clamp((q - .38) / .12), open = smooth(clamp((q - .5) / .18));
    mage.querySelectorAll(".leg").forEach(l => set(l, "transform", `translateX(${((1 - smooth(legs)) * (l.classList.contains("lf") ? -14 : 14)).toFixed(2)}px)`));
    set(mage.querySelector(".cross"), "transform", `translateY(${((1 - legs) * -5).toFixed(2)}px)`);
    const h = mage.querySelector(".hatg"); set(h, "transform", `translateY(${((1 - hat) * -16).toFixed(2)}px)`); set(h, "opacity", String(hat));
    set(mage.querySelector(".wandg"), "transform", `rotate(${(Math.sin(flick * Math.PI) * 22).toFixed(2)}deg)`);
    const star = mage.querySelector(".star"); set(star, "opacity", String(flick * (1 - open))); set(star, "transform", `translate(${(-open * 30).toFixed(1)}px,${(open * 40).toFixed(1)}px) scale(${(1 + Math.sin(flick * Math.PI) * .6).toFixed(2)})`);
    once(mage, flick > .5 && flick < 1.01 && open < .3, () => sparks(mage, true));
    set(mage, "transform", `translateY(${(-open * 8).toFixed(2)}%) scale(${(1 - .35 * open).toFixed(3)})`);
    set(nl, "opacity", String(open));
    [...nl.children].forEach((l, i) => { const a = clamp((q - .55 - i * .022) / .08); set(l, "opacity", String(a)); set(l, "transform", `translateX(${((1 - a) * 14).toFixed(1)}px)`); });
    nl.firstElementChild.classList.toggle("spark", q > .55);
  },
  "sc-sch": (s, q, x) => {
    const w = clamp((x - .25) / .5);
    set($("nl2"), "opacity", String(1 - w)); set($("schbox"), "opacity", String(w));
    set($("schbox").querySelector(".pinmarks"), "opacity", String(clamp((x - 1.25) / .5)));
  },
  "sc-team": (s, q, x) => {
    const k = Math.round(x);
    if (s._k !== k) { s._k = k; [...$("teamdots").children].forEach((d, i) => { d.classList.toggle("cur", i === k); d.classList.toggle("past", i < k); }); }
  },
  "sc-agent": (s, q, x) => {
    s.querySelectorAll(".part[data-at]").forEach(e => { const i = +e.dataset.at; if (i) show(e, weight(Math.max(x, 1), i) * clamp((x - .25) / .5)); });
    const v = s.querySelector('.part[data-at="4"] .verdict');
    if (v) once(v, Math.round(x) === 4 && one.x.provenance !== "llm_rejected", () => sparks(v));
  },
  "sc-result": (s, q, x) => {
    set(s.querySelector(".reveal"), "transform", `scaleX(${clamp(.4 + q * 2.6).toFixed(3)})`);
    s.querySelectorAll("#resstats li").forEach(li => { const a = clamp((x - +li.dataset.at + .75) / .5); set(li, "opacity", String(a)); once(li, a > .3, () => count(li.querySelector("b"))); });
  },
  "sc-fail": (s, q, x) => {
    const t = clamp((x - .15) / .7);
    morphers["p-fail"](t);
    s.querySelectorAll("polyline.morph, .k-b").forEach(e => set(e, "opacity", String(clamp(t * 4))));
    set($("rejects"), "opacity", String(clamp((x - 1.25) / .5)));
  },
  "sc-tech": (s, q, x) => {
    const i = Math.floor(x), f = i + smooth(clamp((x - i - .25) / .5)), k = Math.round(f);
    morphers["p-tech"](f);
    if (s._k !== k) {
      const old = [...$("techstats").querySelectorAll("dd")].map(d => d.dataset.v || d.textContent);
      s._k = k; $("techstats").innerHTML = techStats(TECH[k]);
      $("techstats").querySelectorAll("dd").forEach((d, j) => { if (old[j] && j < 6) count(d, old[j]); });
      s.querySelectorAll("[data-k]").forEach(e => e.classList.toggle("cur", +e.dataset.k === k));
      s.querySelectorAll("polyline.morph").forEach(l => l.setAttribute("stroke-dasharray", ["none", "8 4", "2 3", "12 3 3 3"][k]));
    }
    set(s.querySelector(".sparkle"), "opacity", String(clamp((q - .9) / .08)));
  },
  "sc-ach": (s, q, x) => {
    s.querySelectorAll(".nums > li").forEach((li, i) => { const w = weight(x, i); show(li, w); set(li, "transform", `translateY(${((i - x) * 28).toFixed(1)}px)`); once(li, w > .5, () => count(li.querySelector(".huge"))); });
  }
};

decisionScene(); teamScene(); caughtSection();
const scenes = [...document.querySelectorAll(".scene")];
const state = scenes.map(el => ({el, n: +el.dataset.steps, top: 0, span: 1, v: -1, near: false, items: [...el.querySelectorAll(".cross > *")], rail: el.querySelector(".rail i")}));
scenes.forEach(s => s.style.setProperty("--steps", s.dataset.steps));
let y = scrollY, running = false, last = 0, current = -2, cost = [];
const target = s => clamp((y - s.top) / s.span);
function measure() {
  y = scrollY;
  state.forEach(s => { const r = s.el.getBoundingClientRect(); s.top = r.top + y; s.height = r.height; s.span = Math.max(1, r.height - s.el.firstElementChild.offsetHeight); });
}
function render(s) {
  const x = clamp(s.v * s.n - .5, 0, s.n - 1);
  s.items.forEach((e, i) => show(e, weight(x, i)));
  if (s.rail) set(s.rail, "transform", `translateX(${(x / Math.max(1, s.n - 1) * 25).toFixed(2)}%)`);
  EFFECT[s.el.id]?.(s.el, s.v, x);
}
function frame(now) {
  const t0 = performance.now(), dt = Math.min(50, now - last || 16), a = 1 - Math.exp(-dt / 120);
  last = now;
  let busy = false;
  for (const s of state) {
    if (!s.near) continue;
    const t = target(s); let v = s.v < 0 ? t : s.v + (t - s.v) * a;
    if (Math.abs(t - v) < .0008) v = t; else busy = true;
    if (v !== s.v) { s.v = v; render(s); }
  }
  tickCounts(now);
  cost.push(performance.now() - t0); if (cost.length > 4000) cost.shift();
  if (busy || counting.size) requestAnimationFrame(frame); else running = false;
}
function wake() { if (!running && root.classList.contains("anim")) { running = true; last = 0; requestAnimationFrame(frame); } }
function dots() {
  const mid = y + innerHeight / 2, k = state.findIndex(s => s.top <= mid && s.top + s.height > mid);
  if (k === current) return;
  current = k;
  const d = $("dots");
  d.classList.toggle("show", k >= 0);
  if (k >= 0) $("dotname").textContent = scenes[k].dataset.name;
  d.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-current", i === k ? "step" : "false"));
}
$("dots").querySelector("ol").innerHTML = scenes.map(s => `<li><button type="button" aria-current="false"><span>${s.dataset.name}</span></button></li>`).join("");
$("dots").onclick = e => {
  const b = e.target.closest("button"); if (!b) return;
  const i = [...$("dots").querySelectorAll("button")].indexOf(b);
  scenes[i].scrollIntoView({behavior: still.matches ? "auto" : "smooth"});
};
const io = new IntersectionObserver(es => {
  es.forEach(e => { const s = state.find(s => s.el === e.target); if (!s) return;
    if (s.near && !e.isIntersecting && root.classList.contains("anim")) { s.v = target(s); render(s); }      // settle what leaves the view
    if (!s.near && e.isIntersecting) s.v = -1;
    s.near = e.isIntersecting; });
  wake();
}, {rootMargin: "80px"});
function setup() {
  const anim = animOn();
  root.classList.toggle("anim", anim);
  if (!anim) document.querySelectorAll("#story .scene *").forEach(e => { if (e._c) { Object.keys(e._c).forEach(p => e.style[p] = ""); e._c = null; } });
  $("techstats").innerHTML = anim ? techStats(TECH[0]) : "";
  drawPlots(); measure();
  state.forEach(s => { s.v = -1; s.el._k = null; });
  if (!anim) {                                   // every end state
    morphers["p-fail"](1);
    $("p-tech").querySelectorAll("polyline.morph").forEach(l => l.remove());
  } else { state.forEach(s => { s.v = target(s); render(s); }); dots(); wake(); }
}
scenes.forEach(s => io.observe(s));
addEventListener("scroll", () => { y = scrollY; dots(); wake(); }, {passive: true});
let w = innerWidth, h = innerHeight, timer;
addEventListener("resize", () => { clearTimeout(timer); timer = setTimeout(() => { if (innerWidth !== w || Math.abs(innerHeight - h) > 120) { w = innerWidth; h = innerHeight; setup(); } else measure(); }, 200); });
if ("ResizeObserver" in window) new ResizeObserver(() => { clearTimeout(measure.t); measure.t = setTimeout(measure, 150); }).observe($("main"));
addEventListener("load", measure);
still.addEventListener("change", setup);
setup();
window.TMcost = cost;
const hero = document.querySelector(".hero-logo");
if (!still.matches && hero.animate) setTimeout(() => {
  const wand = hero.querySelector(".wandg");
  wand.animate([{transform: "rotate(0deg)"}, {transform: "rotate(20deg)", offset: .4}, {transform: "rotate(0deg)"}], {duration: 700, easing: "ease-in-out"});
  setTimeout(() => sparks(hero, true), 260);
}, 600);
if (location.hash && location.hash !== "#main") document.getElementById(location.hash.slice(1).split("=")[0])?.scrollIntoView();
})();
