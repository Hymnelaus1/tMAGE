"use strict";
/* Scroll story. Normal scrolling only: each scene is tall, its stage is sticky, and progress through it picks the step.
   Without this script (or with reduced motion, or a very short window) the story is an ordinary page with every end state shown. */
(function () {
const {get, unwrap, ticks, hz, schematic, pdkName, esc, still, vcm, vcmBy} = window.TM;
const $ = id => document.getElementById(id);
const clamp = v => Math.max(0, Math.min(1, v));
const base = get("saed90", "baseline"), cut = get("saed90", "cc_off");
const TECH = ["saed90", "sky130", "ptm130", "gf180"].map(p => get(p, "baseline")).filter(Boolean);
if (!base || !cut || TECH.length < 4) { $("story").hidden = true; return; }
const root = document.documentElement;
const animOn = () => !still.matches && innerHeight >= 520;
const val = (r, k, d) => r.summary[k].toFixed(d);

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
const srcLine = r => `Recorded run: ${pdkName(r.pdk)}, tMAGE ${r.version}, ${r.date.slice(0, 10)}, VCM ${vcm(r)} V ${vcmBy(r)}, LLM off.`;
$("ressrc").textContent = srcLine(base);
$("failsrc").textContent = srcLine(cut);
const stat = (step, label, v) => `<li data-at="${step}"><span>${label}</span><b>${v}</b></li>`;
$("resstats").innerHTML = stat(1, "Gain", val(base, "gain_db", 2) + " dB") + stat(1, "Unity gain", val(base, "ugf_mhz", 2) + " MHz") + stat(2, "Phase margin", val(base, "pm_deg", 1) + "°") +
  stat(3, "CMRR", val(base, "cmrr_db", 1) + " dB") + stat(3, "PSRR", val(base, "psrr_db", 1) + " dB") + stat(3, "Slew ↑ / ↓", val(base, "sr_rise_vus", 1) + " / " + val(base, "sr_fall_vus", 1) + " V/µs") +
  stat(3, "Offset", val(base, "vos_mv", 3) + " mV") + stat(3, "Power", val(base, "power_uw", 1) + " µW");
const ratios = ((cut.summary.tests.tran_slew.errors || []).join(" ").match(/is ([\d.]+)x the tail-current limit/g) || []).map(s => s.match(/[\d.]+/)[0]);
$("failpm").textContent = `Phase margin reads ${val(cut, "pm_deg", 1)}°: the loop is unstable in unity feedback.`;
$("failwhy").textContent = `The slew readings are faster than the tail current can physically deliver, so tMAGE does not report them as results.`;
$("rejects").innerHTML = [["Phase margin", val(cut, "pm_deg", 1) + "°", "not positive"],
  ["Slew, rising", val(cut, "sr_rise_vus", 1) + " V/µs", ratios[0] + "× the current limit"],
  ["Slew, falling", val(cut, "sr_fall_vus", 1) + " V/µs", ratios[1] + "× the current limit"]]
  .map(([a, b, c]) => `<li><span>${a}</span><s>${b}</s><em>✕ rejected: ${c}</em></li>`).join("");
const NODE = {saed90: "90 nm", sky130: "130 nm", ptm130: "130 nm", gf180: "180 nm"};
$("techsteps").innerHTML = TECH.map(r => { const m = r.summary; return `<li><b>${pdkName(r.pdk)}</b> <span>supply ${r.bias.vdd} V. Gain ${val(r, "gain_db", 1)} dB, unity gain ${val(r, "ugf_mhz", 1)} MHz, phase margin ${val(r, "pm_deg", 1)}°, power ${val(r, "power_uw", 1)} µW, ${m.measured}/${m.n_tests} tests measured.</span></li>`; }).join("");
const techStats = r => [["Node", NODE[r.pdk]], ["Supply", r.bias.vdd + " V"], ["Gain", val(r, "gain_db", 1) + " dB"], ["Unity gain", val(r, "ugf_mhz", 1) + " MHz"], ["Phase margin", val(r, "pm_deg", 1) + "°"], ["Power", val(r, "power_uw", 1) + " µW"], ["Tests measured", `${r.summary.measured}/${r.summary.n_tests}`]]
  .map(([a, b]) => `<div><dt>${a}</dt><dd>${b}</dd></div>`).join("");

/* ---------- plots sized to their box ---------- */
function bode(el, series) {
  const W = Math.max(260, el.clientWidth), H = Math.max(150, el.clientHeight), L = 40, R = 8, gap = 18, top = 16, bot = 18, h = (H - top - bot - gap) / 2;
  const all = series.map(s => ({s, ph: unwrap(s.run.bode)}));
  const xs = all.flatMap(a => a.s.run.bode.map(p => Math.log10(p[0]))), x0 = Math.min(...xs), x1 = Math.max(...xs);
  const X = f => L + (W - L - R) * (Math.log10(f) - x0) / (x1 - x0);
  const panel = (y0, title, pick) => {
    const ys = all.flatMap(a => a.s.run.bode.map((p, i) => pick(a, p, i))), t = ticks(Math.min(...ys), Math.max(...ys), h > 140 ? 4 : 2), lo = t[0], hi = t[t.length - 1];
    const Y = v => y0 + h * (hi - v) / (hi - lo);
    return {axes: `<text x="${L}" y="${y0 - 5}">${title}</text>` + t.map(v => `<path class="grid" d="M${L} ${Y(v)}H${W - R}"/><text class="dim" x="${L - 4}" y="${Y(v) + 4}" text-anchor="end">${v}</text>`).join(""),
      lines: all.map(a => `<polyline class="line ${a.s.cls}" data-s="${a.s.key}" points="${a.s.run.bode.map((p, i) => X(p[0]).toFixed(1) + "," + Y(pick(a, p, i)).toFixed(1)).join(" ")}"/>`).join("")};
  };
  const gain = panel(top, "Gain (dB)", (a, p) => p[1]), phase = panel(top + h + gap, "Phase (°)", (a, p, i) => a.ph[i]);
  let ax = "";
  for (let e = Math.ceil(x0); e <= x1; e += W < 520 ? 4 : 2) ax += `<text class="dim" x="${X(10 ** e)}" y="${H - 4}" text-anchor="middle">${hz(10 ** e)}</text>`;
  const id = el.id + "clip";
  el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Open-loop gain and phase against frequency"><defs><clipPath id="${id}"><rect class="reveal" x="${L}" y="0" width="${W - L}" height="${H}"/></clipPath></defs>` +
    `<g class="axes">${ax}${gain.axes}${phase.axes}</g><g clip-path="url(#${id})">${gain.lines}${phase.lines}</g></svg>`;
  el.querySelector(".reveal").style.transformOrigin = `${L}px 0`;
}
const plots = () => {
  bode($("p-res"), [{run: base, cls: "", key: "a"}]);
  bode($("p-fail"), [{run: base, cls: "ghost", key: "a"}, {run: cut, cls: "broken", key: "b"}]);
  bode($("p-tech"), TECH.map((r, i) => ({run: r, cls: "tech t" + i, key: i})));
};
const legend = (el, html) => el.insertAdjacentHTML("afterbegin", `<div class="charthead">${html}</div>`);
function drawPlots() {
  plots();
  legend($("p-fail"), `<span><i class="key base"></i>with Cc (baseline)</span><span class="k-b"><i class="key"></i>without Cc</span>`);
  legend($("p-tech"), TECH.map((r, i) => `<span data-k="${i}"><i class="key t${i}"></i>${pdkName(r.pdk)}</span>`).join(""));
  plots2();
}
/* draw again once the legends take their height */
function plots2() {
  for (const id of ["p-res", "p-fail", "p-tech"]) {
    const el = $(id), head = el.querySelector(".charthead"), svg = el.querySelector("svg");
    if (head && svg) svg.style.height = `calc(100% - ${head.offsetHeight}px)`;
  }
}

/* ---------- agent flow ---------- */
const NODES = [["Understand", "script + agent"], ["Plan", "script + agent"], ["Build testbenches", "script"], ["Simulate", "HSPICE"], ["Check", "script"], ["Diagnose", "script + agent"], ["Report", "script + agent"]];
function flow() {
  const el = $("flow"), W = Math.max(280, Math.min(560, el.clientWidth || 360)), H = Math.max(300, el.clientHeight || 460), n = NODES.length, gap = 10, h = Math.min(58, (H - gap * (n - 1) - 4) / n), bw = W - 78;
  let o = "";
  NODES.forEach(([name, who], i) => {
    const y = 2 + i * (h + gap), agent = who.includes("agent");
    o += `<g class="node" data-i="${i}"><rect x="2" y="${y}" width="${bw}" height="${h}" rx="9"/><text x="16" y="${y + h / 2 + 5}" class="nn">${i + 1}. ${name}</text>` +
      (agent ? `<circle class="agentdot" cx="${bw - 14}" cy="${y + h / 2}" r="6"/>` : "") + (bw < 300 ? "" : `<text class="dim who" x="${bw - (agent ? 26 : 10)}" y="${y + h / 2 + 4}" text-anchor="end">${who}</text>`) + `</g>`;
    if (i < n - 1) o += `<path class="down" d="M24 ${y + h}v${gap}"/>`;
  });
  const yd = 2 + 5 * (h + gap) + h / 2, yb = 2 + 2 * (h + gap) + h / 2;
  o += `<g class="loop"><path d="M${bw + 2} ${yd}h26V${yb}h-24"/><path d="M${bw + 12} ${yb - 6}l-10 6 10 6"/><text transform="translate(${bw + 46} ${(yd + yb) / 2}) rotate(-90)" text-anchor="middle">failed check: retry</text></g>`;
  const HH = 2 + n * h + (n - 1) * gap + 2 + (bw < 300 ? 20 : 0);
  if (bw < 300) o += `<circle class="agentdot" cx="10" cy="${HH - 8}" r="5"/><text class="dim who" x="22" y="${HH - 4}">agent (LLM, off by default)</text>`;
  el.innerHTML = `<svg viewBox="0 0 ${W} ${HH}" role="img" aria-label="Seven steps: understand, plan, build testbenches, simulate in HSPICE, check, diagnose, report. A failed check goes to diagnosis and can loop back to a new testbench.">${o}</svg>`;
}

/* ---------- scroll ---------- */
const scenes = [...document.querySelectorAll(".scene")];
scenes.forEach(s => s.style.setProperty("--steps", s.dataset.steps));
const steps = s => [...s.querySelectorAll(".steps > li")];
const mage = document.querySelector("#sc-chip .mage"), nl = $("nl1");
const EFFECT = {
  "sc-chip": (s, p) => {
    const legs = clamp(p / .22), hat = clamp((p - .2) / .16), flick = clamp((p - .38) / .12), open = clamp((p - .5) / .18);
    mage.querySelectorAll(".leg").forEach(l => l.style.transform = `translateX(${(1 - legs) * (l.classList.contains("lf") ? -14 : 14)}px)`);
    mage.querySelector(".cross").style.transform = `translateY(${(1 - legs) * -5}px)`;
    const h = mage.querySelector(".hatg"); h.style.transform = `translateY(${(1 - hat) * -16}px)`; h.style.opacity = hat;
    mage.querySelector(".wandg").style.transform = `rotate(${Math.sin(flick * Math.PI) * 22}deg)`;
    const star = mage.querySelector(".star"); star.style.opacity = flick * (1 - open); star.style.transform = `translate(${-open * 30}px,${open * 40}px) scale(${1 + Math.sin(flick * Math.PI) * .6})`;
    mage.style.transform = `translateY(${-open * 8}%) scale(${1 - .35 * open})`;
    nl.style.opacity = open;
    [...nl.children].forEach((l, i) => { const q = clamp((p - .55 - i * .022) / .08); l.style.opacity = q; l.style.transform = `translateX(${(1 - q) * 14}px)`; l.classList.toggle("spark", i === 0 && p > .55); });
  },
  "sc-sch": (s, p, k) => {
    $("nl2").style.opacity = k === 0 ? 1 : 0;
    $("schbox").style.opacity = k === 0 ? 0 : 1;
    $("schbox").classList.toggle("pins", k === 2);
  },
  "sc-agent": (s, p, k) => {
    s.querySelectorAll(".node").forEach(n => { const i = +n.dataset.i; n.classList.toggle("lit", i < k); n.classList.toggle("cur", i === k); });
    s.querySelector(".loop")?.classList.toggle("cur", k === 5);
  },
  "sc-result": (s, p, k) => {
    s.querySelector(".reveal").style.transform = `scaleX(${clamp(.4 + p * 2.6)})`;
    s.querySelectorAll("#resstats li").forEach(li => li.style.opacity = k >= +li.dataset.at ? 1 : 0);
  },
  "sc-fail": (s, p, k) => {
    s.querySelectorAll('[data-s="b"], .k-b').forEach(e => e.style.opacity = k ? 1 : 0);
    $("rejects").style.opacity = k === 2 ? 1 : 0;
  },
  "sc-tech": (s, p, k) => {
    s.querySelectorAll("polyline.tech").forEach(l => { const cur = +l.dataset.s === k; l.style.opacity = cur ? 1 : .18; l.style.strokeWidth = cur ? 3 : 1.5; });
    s.querySelectorAll("[data-k]").forEach(e => e.classList.toggle("cur", +e.dataset.k === k));
    if ($("techstats").dataset.k !== String(k)) { $("techstats").dataset.k = k; $("techstats").innerHTML = techStats(TECH[k]); }
    s.querySelector(".sparkle").style.opacity = p > .93 ? 1 : 0;
  }
};
function update() {
  if (!root.classList.contains("anim")) return;
  let current = null;
  for (const s of scenes) {
    const r = s.getBoundingClientRect();
    if (r.top <= innerHeight * .5 && r.bottom > innerHeight * .5) current = s;
    if (r.bottom < -50 || r.top > innerHeight + 50) continue;
    const stage = s.firstElementChild.offsetHeight, p = clamp(-r.top / Math.max(1, r.height - stage)), n = +s.dataset.steps, k = Math.min(n - 1, Math.floor(p * n));
    steps(s).forEach((li, i) => li.classList.toggle("on", i === k));
    EFFECT[s.id]?.(s, p, k);
  }
  const dots = $("dots");
  dots.classList.toggle("show", !!current);
  if (current) $("dotname").textContent = current.dataset.name;
  dots.querySelectorAll("button").forEach((b, i) => b.setAttribute("aria-current", scenes[i] === current ? "step" : "false"));
}
$("dots").querySelector("ol").innerHTML = scenes.map(s => `<li><button type="button" aria-current="false"><span>${s.dataset.name}</span></button></li>`).join("");
$("dots").onclick = e => {
  const b = e.target.closest("button"); if (!b) return;
  const i = [...$("dots").querySelectorAll("button")].indexOf(b);
  scenes[i].scrollIntoView({behavior: still.matches ? "auto" : "smooth"});
};
function setup() {
  root.classList.toggle("anim", animOn());
  drawPlots(); flow();
  if (!root.classList.contains("anim")) {      // every end state
    document.querySelectorAll("#story [style]").forEach(e => { if (!e.matches(".scene, svg, .reveal")) e.removeAttribute("style"); });
    plots2();
    $("techstats").innerHTML = "";
    document.querySelectorAll(".node").forEach(n => n.classList.add("lit"));
  }
  update();
}
let ticking = false;
addEventListener("scroll", () => { if (!ticking) { ticking = true; requestAnimationFrame(() => { ticking = false; update(); }); } }, {passive: true});
let w = innerWidth, h = innerHeight, t;
addEventListener("resize", () => { clearTimeout(t); t = setTimeout(() => { if (innerWidth !== w || Math.abs(innerHeight - h) > 120) { w = innerWidth; h = innerHeight; setup(); } }, 200); });
still.addEventListener("change", setup);
setup();
if (location.hash && location.hash !== "#main") document.getElementById(location.hash.slice(1).split("=")[0])?.scrollIntoView();
})();
