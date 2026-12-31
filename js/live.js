"use strict";
/* "Watch it work": a drawn mouse uses the drawing page of the demo. The mouse and the timing are staged; every value comes from the recorded runs in data/runs.js. */
(function () {
const S = window.TMAGE_SITE, host = document.getElementById("livewin"); if (!S || !host) return;
const run = id => S.runs.find(r => r.id === id), A = run("baseline_saed90"), B = run("cc_off_saed90");
if (!A || !B) { document.getElementById("live").remove(); return; }
const still = matchMedia("(prefers-reduced-motion:reduce)").matches, NS = "http://www.w3.org/2000/svg";
const esc = s => String(s).replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));

/* ---------- the circuit: parts and wires on a 600 x 440 sheet ---------- */
const mos = (x, y, p, g) => `<path d="M${x} ${y - 28}V${y - 14}H${x + 11 * g}V${y + 14}H${x}V${y + 28}M${x + 17 * g} ${y - 13}V${y + 13}"/>` +
  (p ? `<circle cx="${x + 21 * g}" cy="${y}" r="3.5"/><path d="M${x + 25 * g} ${y}H${x + 30 * g}"/>` : `<path d="M${x + 17 * g} ${y}H${x + 30 * g}"/>`);
const tx = (x, y, s, a) => `<text x="${x}" y="${y}" text-anchor="${a || "start"}">${s}</text>`;
const PARTS = [
  ["m8", "P", 70, 98, mos(70, 98, 1, 1) + tx(48, 103, "M8", "end")], ["m5", "P", 235, 98, mos(235, 98, 1, -1) + tx(244, 80, "M5")], ["m7", "P", 490, 98, mos(490, 98, 1, -1) + tx(500, 103, "M7")],
  ["m1", "P", 180, 194, mos(180, 194, 1, -1) + tx(188, 181, "M1") + tx(144, 199, "vinn", "end")], ["m2", "P", 290, 194, mos(290, 194, 1, 1) + tx(282, 181, "M2", "end") + tx(325, 199, "vinp")],
  ["m3", "N", 180, 350, mos(180, 350, 0, 1) + tx(158, 355, "M3", "end")], ["m4", "N", 290, 350, mos(290, 350, 0, -1) + tx(299, 338, "M4")], ["m6", "N", 490, 350, mos(490, 350, 0, -1) + tx(500, 340, "M6")],
  ["rz", "R", 367, 210, `<path d="M345 210l4-8 7 16 7-16 7 16 7-16 7 16 5-8"/>` + tx(367, 236, "Rz", "middle")],
  ["cc", "C", 433, 210, `<path d="M418 210H428M428 196V224M438 196V224M438 210H448"/>` + tx(433, 186, "Cc", "middle")],
  ["cl", "C", 545, 281, `<path d="M545 252V276M530 276H560M530 286H560M545 286V308"/>` + tx(566, 286, "CL")],
  ["ib", "I", 70, 322, `<circle cx="70" cy="322" r="22"/><path d="M70 252V300M70 344V390M70 308V334M64 326l6 10 6-10"/>` + tx(100, 327, "Ibias")]];
const WIRES = [["M70 70V36", "M235 70V36", "M490 70V36"], ["M100 98H205", "M70 140H100V98M70 126V252", "M205 98V116H460V98"], ["M180 150H290", "M235 126V150", "M180 150V166", "M290 150V166"],
  ["M180 222V322", "M290 222V322", "M232 350V290H180", "M210 350H260"], ["M290 270H330V350H460", "M330 270V210H345"], ["M389 210H418", "M448 210H490"],
  ["M490 126V322", "M490 210H545V252"], ["M70 412H490", "M180 378V412", "M290 378V412", "M490 378V412", "M70 390V412", "M545 308V412"]];
const COMP = new Set(["rz", "cc"]), TOOLS = [["P", "PMOS"], ["N", "NMOS"], ["R", "Resistor"], ["C", "Capacitor"], ["I", "Current"]];
const ICON = {P: mos(16, 24, 1, 1), N: mos(16, 24, 0, 1), R: `<path d="M4 24h6l3-8 7 16 7-16 7 16 3-8h6"/>`, C: `<path d="M4 24H20M20 10V38M28 10V38M28 24H44"/>`, I: `<circle cx="24" cy="24" r="16"/><path d="M24 14V33M18 27l6 7 6-7"/>`};
const STEPS = ["Pin roles", "Bias", "Testbenches", "HSPICE", "Checks", "Report"];
const VAL = [["Gain", "gain_db", "dB", 2], ["Unity-gain freq.", "ugf_mhz", "MHz", 2], ["Phase margin", "pm_deg", "°", 1], ["CMRR", "cmrr_db", "dB", 1], ["PSRR", "psrr_db", "dB", 1], ["Slew, rising", "sr_rise_vus", "V/µs", 2], ["Offset", "vos_mv", "mV", 2], ["Power", "power_uw", "µW", 1]];
const TEST = {gain_db: "ac_loop", ugf_mhz: "ac_loop", pm_deg: "ac_loop", cmrr_db: "cmrr", psrr_db: "psrr", sr_rise_vus: "tran_slew", vos_mv: "offset", power_uw: "power_area"};

host.innerHTML = `<div class="lw-bar"><i></i><i></i><i></i><b>tMAGE</b><span>Draw your own</span></div>
<div class="lw-tools">${TOOLS.map(([k, n]) => `<span class="lw-tool t${k}" data-t="${k}"><svg viewBox="0 0 48 48">${ICON[k]}</svg><em>${n}</em></span>`).join("")}</div>
<div class="lw-sheet"><svg viewBox="0 0 640 440"><g class="rails"><path d="M40 36H560M40 412H560"/>${tx(40, 24, "VDD " + A.canvas.vdd + " V")}${tx(40, 433, "VSS")}</g><g class="wires"></g><g class="parts"></g></svg></div>
<div class="lw-side"><div class="lw-net"><h4>SPICE netlist</h4><pre></pre></div>
<div class="lw-res"><h4>Results</h4><p class="lw-flag"></p><dl>${VAL.map(v => `<div data-k="${v[1]}"><dt>${v[0]}</dt><dd></dd></div>`).join("")}</dl><svg class="lw-bode" viewBox="0 0 320 130"></svg></div></div>
<div class="lw-foot"><span class="lw-run">▶ Run tMAGE</span><ol class="lw-steps">${STEPS.map(s => `<li>${s}</li>`).join("")}</ol><p class="lw-log"></p></div>
<svg class="lw-mouse" viewBox="0 0 24 32"><path d="M3 2V25L9 19.5L13 29L17 27.3L13 18H21Z"/></svg>`;
const q = s => host.querySelector(s), qa = s => [...host.querySelectorAll(s)], mouse = q(".lw-mouse"), svg = q(".lw-sheet svg");
const btn = document.getElementById("livebtn"), acts = [...document.querySelectorAll("#liveacts li")];
const lines = A.netlist.trim().split("\n"), lineOf = id => lines.find(l => l.startsWith(id + " "));

/* ---------- clock that can be paused ---------- */
let token = 0, playing = false, seen = false, over = false, pos = [0, 0];
const active = () => playing && seen;
const tween = (ms, fn, my) => new Promise((ok, no) => { let left = 0, last = performance.now();
  const f = now => { if (my !== token) return no("stop"); if (active()) left += Math.min(60, now - last); last = now; const k = ms ? Math.min(1, left / ms) : 1; fn(k); k < 1 ? requestAnimationFrame(f) : ok(); }; requestAnimationFrame(f); });
const ease = k => k < .5 ? 2 * k * k : 1 - (2 - 2 * k) ** 2 / 2;
const put = (x, y) => { pos = [x, y]; mouse.style.transform = `translate(${x}px,${y}px)`; };
const mid = (el, fx = .5, fy = .5) => { const a = el.getBoundingClientRect(), b = host.getBoundingClientRect(); return [a.left - b.left + a.width * fx, a.top - b.top + a.height * fy]; };
const sheet = (x, y) => { const p = svg.createSVGPoint(); p.x = x; p.y = y; const s = p.matrixTransform(svg.getScreenCTM()), b = host.getBoundingClientRect(); return [s.x - b.left, s.y - b.top]; };

/* ---------- pieces of the picture ---------- */
const addPart = p => { const g = document.createElementNS(NS, "g"); g.setAttribute("class", "part t" + p[1]); g.dataset.id = p[0]; g.style.transformOrigin = `${p[2]}px ${p[3]}px`; g.innerHTML = p[4]; q(".parts").append(g); return g; };
const addWire = d => { const e = document.createElementNS(NS, "path"); e.setAttribute("d", d); if (/^M(389|448) 210|^M330 270V/.test(d)) e.setAttribute("class", "comp"); q(".wires").append(e); return e; };
const net = () => { q("pre").innerHTML = [lines[1], ...PARTS.filter(p => q(`.part[data-id="${p[0]}"]`)).map(p => lineOf(p[0]) && `<span data-l="${p[0]}">${esc(lineOf(p[0]))}</span>`).filter(Boolean)].join("\n").replace(lines[1], esc(lines[1])); q("pre").scrollTop = 1e4; };
const ok = (r, k) => ((r.summary.tests || {})[TEST[k]] || {}).status === "measured" && r.summary[k] != null;
const show = (r, v, k) => { const row = q(`.lw-res [data-k="${v[1]}"]`), n = r.summary[v[1]], good = ok(r, v[1]); row.className = "in" + (good ? "" : " no");
  row.lastElementChild.textContent = n == null ? "not valid" : `${(n * k).toFixed(v[3]).replace("-", "−")}${v[2] === "°" ? "" : " "}${v[2]}`; };
const G = r => r.bode.filter(p => p[0] >= 1), X = f => 10 + Math.log10(f) / 9.5 * 300, Y = d => 14 + (110 - d) / 170 * 104;
const bode = r => { q(".lw-bode").innerHTML = `<path class="zero" d="M10 ${Y(0)}H310"/><text x="310" y="${Y(0) - 5}" text-anchor="end">0 dB</text><polyline class="crv" points="${G(r).map(p => X(p[0]).toFixed(1) + "," + Y(p[1]).toFixed(1)).join(" ")}"/><path class="hair" d=""/><circle class="pt" r="0"/><text class="read" x="12" y="126"></text>`; };
const hz = f => f >= 1e6 ? (f / 1e6).toPrecision(3) + " MHz" : f >= 1e3 ? (f / 1e3).toPrecision(3) + " kHz" : f.toPrecision(3) + " Hz";
const flag = r => { const bad = r.summary.pm_deg < 0, f = q(".lw-flag"); f.textContent = bad ? "✕ Unstable: tMAGE rejects this result" : `✓ ${Object.values(r.summary.tests).filter(t => t.status === "measured").length} of ${Object.keys(r.summary.tests).length} tests measured`; f.className = "lw-flag in" + (bad ? " bad" : ""); };
const act = i => acts.forEach((a, k) => { a.classList.toggle("now", k === i); a.classList.toggle("done", k < i); });
const steps = i => qa(".lw-steps li").forEach((e, k) => { e.className = k < i ? "done" : k === i ? "now" : ""; });
const log = s => { q(".lw-log").textContent = s; };
const cut = () => { COMP.forEach(id => q(`.part[data-id="${id}"]`)?.classList.add("gone")); qa(".wires .comp").forEach(e => e.classList.add("gone")); COMP.forEach(id => q(`[data-l="${id}"]`)?.classList.add("gone")); };
const side = res => host.classList.toggle("results", res);
const clear = () => { q(".wires").innerHTML = q(".parts").innerHTML = q("pre").innerHTML = q(".lw-bode").innerHTML = ""; qa(".lw-res dl>div").forEach(e => { e.className = ""; e.lastElementChild.textContent = ""; }); q(".lw-flag").className = "lw-flag"; q(".lw-flag").textContent = ""; steps(-1); log(""); side(false); act(0); qa(".lw-tool").forEach(e => e.classList.remove("on")); };

/* what the log line says; the picks are those of the recorded run */
const vcm = A.bias.vcm, LOG = [["Pin roles come from the user and are checked in HSPICE", ""], [`Input common mode: ${vcm} V`, "Faramid"], ["Test parameters for 6 tests", "Arabench"], ["HSPICE runs the testbenches", ""], ["Script checks every value", ""], ["Report written", "Bilbode"]];

async function play() {
  const my = ++token; over = false; clear(); label();
  const wait = ms => tween(ms, () => {}, my);
  const go = async (to, ms) => { const a = pos; await tween(ms, k => { const e = ease(k); put(a[0] + (to[0] - a[0]) * e, a[1] + (to[1] - a[1]) * e - Math.sin(Math.PI * k) * 10); }, my); };
  const click = async el => { mouse.classList.add("down"); el?.classList.add("press"); await wait(130); mouse.classList.remove("down"); el?.classList.remove("press"); };
  const measure = async (r, quick) => {
    await go(mid(q(".lw-run")), 650); await click(q(".lw-run"));
    if (quick) side(true);
    for (let i = 0; i < STEPS.length; i++) { steps(i); log(LOG[i][0] + (LOG[i][1] && !quick ? ` · ${LOG[i][1]}` : "")); await wait(quick ? 260 : i === 3 ? 1100 : 720); }
    steps(STEPS.length); side(true); act(quick ? 3 : 2); bode(r);
    const c = q(".crv"), n = c.getTotalLength(); c.style.strokeDasharray = n;
    const curve = tween(1500, k => { c.style.strokeDashoffset = n * (1 - ease(k)); }, my);
    for (const v of VAL) await tween(210, k => show(r, v, ease(k)), my);
    await curve; flag(r); log(`Recorded run of ${r.date.slice(0, 10)}, ${r.seconds} s in real time`);
  };
  try {
    put(...sheet(560, 400)); await wait(500);
    let tool = "";
    for (const p of PARTS) {
      if (p[1] !== tool) { tool = p[1]; const t = q(`.lw-tool[data-t="${tool}"]`); await go(mid(t), 420); await click(t); qa(".lw-tool").forEach(e => e.classList.toggle("on", e === t)); }
      await go(sheet(p[2], p[3]), 330); mouse.classList.add("down"); addPart(p); net(); await wait(90); mouse.classList.remove("down");
    }
    qa(".lw-tool").forEach(e => e.classList.remove("on"));
    for (const g of WIRES) {
      const el = g.map(addWire), len = el.map(e => e.getTotalLength()); el.forEach((e, i) => { e.style.strokeDasharray = len[i]; e.style.strokeDashoffset = len[i]; });
      const s = el[0].getPointAtLength(0); await go(sheet(s.x, s.y), 230); mouse.classList.add("down");
      await tween(380, k => { el.forEach((e, i) => { e.style.strokeDashoffset = len[i] * (1 - k); }); const o = el[0].getPointAtLength(len[0] * k); put(...sheet(o.x, o.y)); }, my); mouse.classList.remove("down");
      el.forEach(e => { e.style.strokeDasharray = ""; });
    }
    act(1); await measure(A, false);
    /* read two points of the curve with the mouse */
    const pts = G(A), box = q(".lw-bode"), at = f => pts.reduce((a, b) => Math.abs(Math.log(b[0] / f)) < Math.abs(Math.log(a[0] / f)) ? b : a);
    const onB = p => mid(box, X(p[0]) / 320, Y(p[1]) / 130), read = p => { q(".hair").setAttribute("d", `M${X(p[0])} 8V112`); const c = q(".pt"); c.setAttribute("r", 4.5); c.setAttribute("cx", X(p[0])); c.setAttribute("cy", Y(p[1])); q(".read").textContent = `${hz(p[0])}: ${p[1].toFixed(1).replace("-", "−")} dB`; };
    const u = A.summary.ugf_mhz * 1e6; await go(onB(at(100)), 600);
    await tween(1900, k => { const p = at(10 ** (2 + (Math.log10(u) - 2) * ease(k))); read(p); put(...onB(p)); }, my); await wait(900);
    /* break it on purpose */
    act(3); log("Now remove the compensation capacitor"); await go(sheet(433, 210), 800); await click(q('.part[data-id="cc"]')); cut(); await wait(700);
    qa(".lw-res dl>div").forEach(e => { e.className = ""; e.lastElementChild.textContent = ""; }); q(".lw-flag").className = "lw-flag";
    await measure(B, true); await go(mid(q('[data-k="pm_deg"]'), .62, .7), 600); q('[data-k="pm_deg"]').classList.add("look");
    act(4); over = true; playing = false; label();
  } catch (e) { if (e !== "stop") throw e; }
}
function final() { clear(); PARTS.forEach(addPart); WIRES.flat().forEach(addWire); net(); side(true); steps(STEPS.length); bode(A); VAL.forEach(v => show(A, v, 1)); flag(A); act(2); log("Recorded run of " + A.date.slice(0, 10)); mouse.style.display = "none"; }
function label() { btn.textContent = over ? "↻ Play again" : playing ? "❚❚ Pause" : "▶ Play"; }
let begun = false;
btn.onclick = () => { mouse.style.display = ""; if (over || !begun) { begun = playing = true; play(); } else playing = !playing; label(); };
if (still || !("IntersectionObserver" in window)) { seen = true; final(); label(); }
else { clear(); label(); new IntersectionObserver(es => { seen = es[es.length - 1].isIntersecting; if (seen && !begun) { begun = playing = true; play(); } }, {threshold: .35}).observe(host); }
})();
