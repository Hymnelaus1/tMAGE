"use strict";
/* Charts and pictures added on top of the page text. Every value comes from data/runs.js; without this script the text and tables still say everything. */
(function () {
const S = window.TMAGE_SITE; if (!S) return;
const $ = id => document.getElementById(id), sc = S.scores, still = matchMedia("(prefers-reduced-motion:reduce)").matches;
const pc = (a, b) => Math.round(100 * a / b);
const add = (el, where, cls, html, label) => { if (!el) return null; const d = document.createElement("div"); d.className = "viz " + cls; d.innerHTML = html; if (label) { d.setAttribute("role", "img"); d.setAttribute("aria-label", label); } el.insertAdjacentElement(where, d); return d; };

/* ring made of parts: [value, class]; the rest of the circle stays as track */
const ring = (parts, all, big, small) => { let at = 0;
  return `<svg class="ring" viewBox="0 0 120 120" aria-hidden="true"><circle class="track" cx="60" cy="60" r="48"/>` +
    parts.map(([v, c]) => { const s = `<circle class="arc ${c}" cx="60" cy="60" r="48" pathLength="100" stroke-dasharray="${(100 * v / all).toFixed(2)} 100" stroke-dashoffset="${(-100 * at / all).toFixed(2)}"/>`; at += v; return v ? s : ""; }).join("") +
    `<text x="60" y="${small ? 64 : 69}" text-anchor="middle" class="rb">${big}</text>${small ? `<text x="60" y="81" text-anchor="middle" class="rs">${small}</text>` : ""}</svg>`; };

/* ---------- hero: the four recorded gain curves behind the mage ---------- */
const hero = document.querySelector(".hero"), run = id => S.runs.find(r => r.id === id);
if (hero) {
  const w = 1200, h = 520, line = r => "M" + r.bode.filter(p => p[0] >= 1 && p[0] <= 3e9).map(p => (Math.log10(p[0]) / 9.48 * w).toFixed(1) + " " + ((105 - p[1]) / 155 * h).toFixed(1)).join("L");
  const ids = ["baseline_saed90", "baseline_sky130", "tso_ptm130", "tso_gf180"].map(run).filter(Boolean);
  const d = add(hero, "afterbegin", "herocurves", `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none">${ids.map((r, i) => `<path class="c${i + 1}" pathLength="1" d="${line(r)}"/>`).join("")}</svg>`);
  if (d) d.setAttribute("aria-hidden", "true");
}

/* ---------- example runs: phase margin of each changed circuit ---------- */
const names = {baseline: "Baseline", cl_x4: "CL × 4", w_half: "Half width", low_vdd: "Low VDD", rz_off: "No Rz", cc_quarter: "Cc × 0.25", cc_off: "No Cc"};
const sces = Object.keys(names).map(k => [names[k], run(k + "_saed90")]).filter(x => x[1] && x[1].summary.pm_deg != null).sort((a, b) => b[1].summary.pm_deg - a[1].summary.pm_deg);
if (sces.length) {
  const lo = -30, span = 120, z = -lo / span * 100;
  add($("pdksw"), "beforebegin", "panel pmbars", `<h3>One change, and the phase margin moves</h3><div class="rows">` + sces.map(([n, r]) => { const v = r.summary.pm_deg, a = Math.min(0, v), b = Math.abs(v);
    return `<div class="row"><span>${n}</span><div class="lane"><i class="zero" style="left:${z}%"></i><i class="fill ${v < 0 ? "bad" : v < 45 ? "low" : ""}" style="left:${(a - lo) / span * 100}%;width:${b / span * 100}%"></i></div><b>${v.toFixed(1).replace("-", "−")}°</b></div>`; }).join("") +
    `</div><p class="dimt small">Recorded SAED90 runs. Below 0° the loop is unstable and tMAGE rejects the result.</p>`);
}

/* ---------- reference check: how far each value is from the hand-written testbench ---------- */
const rows = S.golden && S.golden.rows;
if (rows && rows.length) {
  const w = 900, h = 230, x = i => 60 + i * (w - 80) / (rows.length - 1), y = d => h / 2 - 8 - d * 82;
  const groups = [...new Set(rows.map(r => r.circuit))];
  add($("golden"), "beforebegin", "panel", `<h3>Distance from the hand-written testbench</h3><div class="wide"><svg class="dots" viewBox="0 0 ${w} ${h}"><rect class="zone" x="40" y="${y(1)}" width="${w - 45}" height="${y(-1) - y(1)}" rx="10"/><path class="mid" d="M40 ${y(0)}H${w - 5}"/>` +
    `<text x="34" y="${y(1) + 5}" text-anchor="end">+1</text><text x="34" y="${y(0) + 5}" text-anchor="end">0</text><text x="34" y="${y(-1) + 5}" text-anchor="end">−1</text>` +
    rows.map((r, i) => { const d = (r.tmage - r.reference) / r.tolerance, g = groups.indexOf(r.circuit); return `<g class="pt g${g + 1}"><path d="M${x(i)} ${y(0)}V${y(d)}"/><circle cx="${x(i)}" cy="${y(d)}" r="8"/></g>`; }).join("") +
    groups.map((g, k) => { const ix = rows.map((r, i) => r.circuit === g ? i : -1).filter(i => i >= 0); return `<text class="gl g${k + 1}" text-anchor="middle" x="${(x(ix[0]) + x(ix[ix.length - 1])) / 2}" y="${h - 8}">${g.replace("_golden", "")}</text>`; }).join("") +
    `</svg></div><p class="dimt small">Each dot is one value, designer's VCM given. The band is the tolerance, from −1 to +1; the centre line is an exact match.</p>`);
}

/* ---------- results: rings ---------- */
const head = document.querySelector("#results .headline");
if (head) { head.classList.add("withrings"); add(head, "beforeend", "duo", ring([[sc.held3m[0], "a1"]], sc.held3m[1], pc(...sc.held3m) + "%", "measured") + ring([[sc.held3a[0], "a2"]], sc.held3a[1], pc(...sc.held3a) + "%", "all values"), "Two rings with the two percentages of the text"); }
const tests = [["First", "v5.6", 1], ["Second", "v5.7", 2], ["Third", "v5.8", 3], ["Fourth", "v5.9", 4]];
add($("heldout"), "beforebegin", "heldrings", `<div class="four">` + tests.map(([n, v, k]) => { const [ok, m] = sc[`held${k}m`], all = sc[`held${k}a`][1];
  return `<div>${ring([[ok, "a1"], [m - ok, "bad"], [all - m, "none"]], all, pc(ok, all) + "%", "of " + all)}<b>${n}</b><span class="dimt">${v}</span></div>`; }).join("") +
  `</div><p class="legend"><span><i class="k a1"></i>In tolerance</span><span><i class="k bad"></i>Out of tolerance</span><span><i class="k none"></i>Not measured</span></p>`, "Rings of the four held-out tests; the numbers are in the table below");
document.querySelectorAll("#results .tile").forEach((t, i) => { const k = [null, "golden", "golden_novcm"][i]; t.classList.add("tint" + (i + 1)); if (k) add(t, "beforeend", "meter", `<i style="width:${pc(...sc[k])}%"></i>`, pc(...sc[k]) + " percent"); });

/* ---------- small drawings ---------- */
const ic = {
  bandgap: '<path d="M6 40Q40 8 74 40"/><path d="M6 22H74" stroke-dasharray="3 6"/>', lna: '<path d="M4 25q5-9 10 0t10 0M28 8V42L54 25ZM56 25q4-19 9 0t9 0"/>',
  ldo: '<path d="M4 16H28M28 6H52V28H28ZM52 16H76M40 28V42M30 42H50"/>', comparator: '<path d="M22 6V44L58 25ZM6 16H22M6 34H22M58 25H76"/>',
  amp: '<path d="M22 6V44L58 25ZM6 16H22M6 34H22M58 25H76M28 16H34M31 13V19M28 34H34"/>', bode: '<path d="M8 4V44H76M10 12H34L70 40"/>', chip: '<path d="M22 10H58V40H22ZM30 10V3M40 10V3M50 10V3M30 47V40M40 47V40M50 47V40"/>', stop: '<path d="M30 6H50L64 18V32L50 44H30L16 32V18ZM31 16L49 34M49 16L31 34"/>'};
const draw = k => `<svg viewBox="0 0 80 50" aria-hidden="true">${ic[k]}</svg>`;
document.querySelectorAll("#scope .grid2>.card").forEach((c, i) => { c.classList.add("pic", "tint" + (i + 1)); c.insertAdjacentHTML("afterbegin", draw(["amp", "bode", "chip", "stop"][i])); });
document.querySelectorAll("#scope .next>li").forEach((c, i) => { c.classList.add("tint" + (i + 1)); c.insertAdjacentHTML("afterbegin", draw(["bandgap", "lna", "ldo", "comparator"][i])); });

/* under the hood page: the test counts as bars */
const t = $("tests"), bar = (n, k, c) => `<div class="row"><span>${n}</span><div class="lane"><i class="fill ${c}" style="left:0;width:${pc(...sc[k])}%"></i></div><b>${pc(...sc[k])}%</b></div>`;
if (t) add(t.querySelector("h2"), "afterend", "panel", `<div class="rows">${bar("Diagnosis, agent", "diag_agent", "")}${bar("Diagnosis, script alone", "diag_script", "low")}${bar("Later set, both", "diag23", "")}${bar("Same numbers, LLM on or off", "onoff", "")}</div>`, "Bars of the values listed below");

/* charts draw themselves once, when they come into view */
if (!still && "IntersectionObserver" in window) {
  const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.remove("pre"); io.unobserve(e.target); } }), {threshold: .25});
  document.querySelectorAll(".viz").forEach(v => { v.classList.add("pre", "live"); io.observe(v); });
}
})();
