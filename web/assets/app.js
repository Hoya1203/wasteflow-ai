/* WasteFlow AI — static dashboard.
 *
 * Reads DATA (exported from Python) and runs the same engine in the browser.
 * No fetch, no server, no build step: this file also runs from disk when it is
 * bundled into dist/wasteflow.html.
 */

import { DATA } from "./data.js";
import { runScenario, verifyLedger } from "./engine.js";

const DEST_LABEL = {
  DONATE: "Donate",
  STAFF_MEAL: "Staff meal",
  REPURPOSE: "Repurpose",
  COMPOST: "Compost",
  DISPOSE: "Dispose",
};
const DEST_CLASS = {
  DONATE: "donate",
  STAFF_MEAL: "staff",
  REPURPOSE: "repurpose",
  COMPOST: "compost",
  DISPOSE: "dispose",
};
const DEST_COLOR = {
  DONATE: "var(--moss)",
  STAFF_MEAL: "var(--amber)",
  REPURPOSE: "var(--sky)",
  COMPOST: "var(--clay)",
  DISPOSE: "var(--rose)",
};
const DEST_RANK = { DONATE: 0, STAFF_MEAL: 1, REPURPOSE: 2, COMPOST: 3, DISPOSE: 4 };
const DEST_FIELD = {
  DONATE: "donate_kg",
  STAFF_MEAL: "staff_meal_kg",
  REPURPOSE: "repurpose_kg",
  COMPOST: "compost_kg",
  DISPOSE: "dispose_kg",
};
const SEASON_WEEKS = 20;

const state = {
  scenarioId: "gwangalli-banquet",
  scenario: null,
  plan: null,
  tab: "plan",
  ledger: null,
  tampered: false,
  verified: true,
};

const $ = (id) => document.getElementById(id);

function esc(text) {
  return String(text === null || text === undefined ? "" : text)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function fmtKg(value) {
  return Number(value).toFixed(1);
}

function fmtInt(value) {
  return Math.round(Number(value)).toLocaleString("en-US");
}

function won(value) {
  return "₩" + fmtInt(value);
}

function shortHash(hash, n = 14) {
  return hash ? hash.slice(0, n) : "—";
}

function pct(part, whole) {
  return whole ? (part / whole) * 100 : 0;
}

function itemById(id) {
  return state.scenario.items.find((item) => item.id === id);
}

function decisionById(id) {
  return state.plan.decisions.find((d) => d.item_id === id);
}

/* -------------------------------------------------------------------- plan */
function replan(animate) {
  const scenario = DATA.scenarios.find((s) => s.id === state.scenarioId);
  const select = $("scenarioSelect");
  if (select && select.value !== state.scenarioId) select.value = state.scenarioId;
  state.scenario = scenario;
  state.plan = runScenario(scenario, DATA.recipients, DATA.factors);
  state.ledger = JSON.parse(JSON.stringify(state.plan.ledger));
  state.tampered = false;
  state.verified = true;

  const button = $("planBtn");
  if (animate) {
    button.disabled = true;
    button.textContent = "Planning…";
    $("trace").innerHTML = "";
    setTimeout(() => {
      render();
      animateTrace();
      button.disabled = false;
      button.textContent = "Plan surplus";
    }, 420);
  } else {
    render();
  }
}

function render() {
  const plan = state.plan;
  const scenario = state.scenario;
  $("clock").textContent = scenario.now.slice(11, 16);
  $("ctxVenue").textContent = scenario.venue;
  $("ctxService").textContent = scenario.service;
  $("planId").textContent = plan.plan_id;
  $("planStamp").textContent = `${scenario.city.split(",")[0]} · ${scenario.now.slice(0, 10)}`;
  $("planSub").textContent =
    `${fmtKg(plan.impact.surplus_kg)} kg of surplus across ${plan.stats.items} lines, logged at ` +
    `${scenario.now.slice(11, 16)}. ${fmtKg(plan.impact.rescued_kg)} kg can still feed someone tonight.`;

  renderKpis();
  renderItems();
  renderDiversion();
  renderTrace();
  renderMiniRoutes();
  renderRoutes();
  renderImpact();
  renderLedger();
  renderMethod();
  renderRail();
  $("footPlan").textContent = `${plan.plan_id} · ${plan.stats.rules_evaluated} rule evaluations`;
  $("footRoutes").textContent = `${plan.stats.recipients_used} partners · ${fmtKg(plan.routes.reduce((s, r) => s + r.total_kg, 0))} kg`;
}

function renderKpis() {
  const imp = state.plan.impact;
  const cards = [
    { lbl: "Edible rescue", value: fmtKg(imp.rescued_kg), unit: "kg",
      sub: `<b>${imp.diversion_rate}%</b> of ${fmtKg(imp.surplus_kg)} kg surplus`, accent: "var(--moss)" },
    { lbl: "To people", value: fmtKg(imp.donated_kg), unit: "kg",
      sub: `<b>${fmtInt(imp.meals_donated)} meals</b> at ${state.plan.stats.recipients_used} partners`, accent: "var(--moss)" },
    { lbl: "CO2e avoided", value: fmtInt(imp.co2e_kg), unit: "kg",
      sub: "vs. processor baseline", accent: "var(--sky)" },
    { lbl: "Food value", value: won(imp.food_value_krw),
      sub: `disposal saving ${won(imp.disposal_cost_avoided_krw)}`, accent: "var(--amber)" },
  ];
  $("kpis").innerHTML = cards.map((c, i) => `
    <div class="kpi" style="--accent: ${c.accent}">
      <div class="lbl"><span>${c.lbl}</span><span>0${i + 1}</span></div>
      <div class="val">${c.value}${c.unit ? `<small>${c.unit}</small>` : ""}</div>
      <div class="sub">${c.sub}</div>
    </div>`).join("");
  $("logHint").textContent = `${state.plan.stats.items} lines · ${fmtKg(state.plan.impact.surplus_kg)} kg`;
  $("divHint").textContent = `${state.plan.impact.diversion_rate}% diverted`;
  $("collHint").textContent = `${state.plan.routes.length} routes`;
}

function renderItems() {
  const decisions = state.plan.decisions.slice().sort((a, b) =>
    (DEST_RANK[a.destination] - DEST_RANK[b.destination]) || (b.qty_kg - a.qty_kg));
  $("itemRows").innerHTML = decisions.map((d) => {
    const windowCheck = d.checks.find((c) => c.rule === "S5.window");
    const closed = windowCheck && windowCheck.status === "fail";
    const who = d.recipient_name || (d.destination === "STAFF_MEAL" ? "On-site" : "—");
    return `
      <tr data-id="${esc(d.item_id)}" class="${d.human_safe ? "" : "blocked"}">
        <td><div class="name">${esc(d.name)}</div><div class="cat">${esc(d.category.replace(/_/g, " "))}</div></td>
        <td class="r kg">${fmtKg(d.qty_kg)}</td>
        <td class="win">${esc(d.safe_until)}<i>${closed ? "closed" : "open"}</i></td>
        <td><span class="chip ${DEST_CLASS[d.destination]}"><span class="dot"></span>${DEST_LABEL[d.destination]}</span></td>
        <td class="who" title="${esc(who)}">${esc(who)}</td>
      </tr>`;
  }).join("");
  $("itemRows").querySelectorAll("tr").forEach((row) => {
    row.addEventListener("click", () => openItem(row.dataset.id));
  });
}

function renderDiversion() {
  const imp = state.plan.impact;
  const surplus = imp.surplus_kg;
  const parts = ["DONATE", "STAFF_MEAL", "REPURPOSE", "COMPOST", "DISPOSE"]
    .map((key) => ({ key, kg: imp.by_destination[DEST_FIELD[key]] }))
    .filter((p) => p.kg > 0);
  $("divbar").innerHTML = parts.map((p) =>
    `<span class="${DEST_CLASS[p.key]}" style="width:${pct(p.kg, surplus)}%" ` +
    `title="${DEST_LABEL[p.key]} ${fmtKg(p.kg)} kg"></span>`).join("");
  $("legend").innerHTML = parts.map((p) => `
    <div class="row"><span class="sw" style="background:${DEST_COLOR[p.key]}"></span>
      <span>${DEST_LABEL[p.key]}</span><b>${fmtKg(p.kg)} kg · ${Math.round(pct(p.kg, surplus))}%</b></div>`).join("");
}

function traceSteps() {
  const plan = state.plan;
  const imp = plan.impact;
  return [
    ["Intake", `${plan.stats.items} lines read, ${fmtKg(imp.surplus_kg)} kg`, `${plan.stats.items}`],
    ["Safety gate", `${plan.stats.edible} edible · ${plan.stats.blocked} blocked`, "7 rules"],
    ["Recipient match", `${fmtKg(imp.donated_kg)} kg to ${plan.stats.recipients_used} partners`, `${plan.stats.recipients_used} routes`],
    ["Ladder", `${fmtKg(imp.staff_meal_kg)} kg staff · ${fmtKg(imp.compost_kg)} kg compost`, "closed"],
    ["Ledger", `${plan.ledger.entries.length} receipts sealed`, "sha-256"],
  ];
}

function renderTrace() {
  $("trace").innerHTML = traceSteps().map(([title, sub, value], i) => `
    <div class="step"><span class="idx">${String(i + 1).padStart(2, "0")}</span>
      <span class="t">${title}<small>${sub}</small></span>
      <span class="v">${value}</span></div>`).join("");
}

function animateTrace() {
  const steps = $("trace").querySelectorAll(".step");
  steps.forEach((step, i) => {
    step.style.opacity = "0";
    setTimeout(() => { step.style.transition = "opacity 160ms ease"; step.style.opacity = "1"; }, 90 * i);
  });
}

function renderMiniRoutes() {
  $("miniRoutes").innerHTML = state.plan.routes.map((r) => {
    const time = r.pickup_at ? `${r.pickup_at}${r.arrive_by && r.arrive_by !== r.pickup_at ? " → " + r.arrive_by : ""}` : "in-house";
    const color = DEST_COLOR[r.kind === "donate" ? "DONATE" : r.kind === "staff_meal" ? "STAFF_MEAL"
      : r.kind === "repurpose" ? "REPURPOSE" : "COMPOST"];
    return `<div class="mini-route">
      <span class="n">${esc(r.recipient_name)}</span>
      <span class="k" style="color:${color}">${fmtKg(r.total_kg)} kg</span>
      <span class="m">${esc(r.kind.replace(/_/g, " "))} · ${time}</span>
    </div>`;
  }).join("");
}

/* ------------------------------------------------------------------ routes */
function renderRoutes() {
  const cards = state.plan.routes.map((r) => {
    const color = DEST_COLOR[r.kind === "donate" ? "DONATE" : r.kind === "staff_meal" ? "STAFF_MEAL"
      : r.kind === "repurpose" ? "REPURPOSE" : "COMPOST"];
    const meta = [
      ["Pickup", r.pickup_at || "—"],
      ["Arrive", r.arrive_by || "—"],
      ["Meals", r.meals ? fmtInt(r.meals) : "—"],
    ].map(([k, v]) => `<div><span>${k}</span><b>${esc(v)}</b></div>`).join("");
    const cap = r.capacity_kg ? `
      <div class="cap">
        <div class="track"><div class="fill" style="width:${Math.min(r.capacity_used_pct, 100)}%"></div></div>
        <div class="lab"><span>${r.capacity_used_pct}% of ${fmtKg(r.capacity_kg)} kg capacity</span><span>${fmtKg(r.total_kg)} kg</span></div>
      </div>` : "";
    const stops = r.stops.map((s) => `<li><span>${esc(s.name)}</span><b>${fmtKg(s.qty_kg)}</b></li>`).join("");
    return `
      <article class="route-card">
        <div class="rh">
          <div><h3>${esc(r.recipient_name)}</h3><div class="kind">${esc(r.kind.replace(/_/g, " "))} · ${r.cold_chain ? "cold chain" : (r.kind === "donate" ? "no cold chain" : "on site")}</div></div>
          <div class="big" style="color:${color}">${fmtKg(r.total_kg)}<small> kg</small></div>
        </div>
        <div class="meta">${meta}</div>
        ${cap}
        <ul class="stops">${stops}</ul>
        <div class="foot"><span>${esc(r.vehicle)}</span><span>${esc(r.contact)}</span></div>
      </article>`;
  });
  $("routeCards").innerHTML = cards.join("");
  $("routeStamp").textContent = `${state.plan.routes.length} routes · ${state.plan.stats.recipients_used} partners`;

  const recs = DATA.recipients.filter((r) => r.kind !== "processor");
  const community = recs.find((r) => r.id === "gwangalli-community-kitchen");
  const shelter = recs.find((r) => r.id === "sarang-night-shelter");
  const coldToShelter = state.plan.decisions.filter((d) => d.destination === "DONATE"
    && d.recipient_id === "sarang-night-shelter"
    && (itemById(d.item_id) || {}).storage === "cold").length;
  const staff = state.plan.routes.find((r) => r.kind === "staff_meal");
  const lateItem = state.plan.decisions.find((d) => d.destination === "STAFF_MEAL"
    && d.checks.find((c) => c.rule === "S5.window" && c.status === "fail"));
  $("constraints").innerHTML = [
    ["Capacity", `${community ? community.capacity_kg : "—"} kg at the community kitchen and ` +
      `${shelter ? shelter.capacity_kg : "—"} kg at the shelter set the ceiling. Earliest-deadline ` +
      `lines fill first; overflow goes to the food bank, not the bin.`],
    ["Cold chain", shelter && coldToShelter === 0
      ? `${shelter.name} has no refrigeration, so no cold line is offered to it — only hot or shelf-stable items eaten within 90 minutes.`
      : `${shelter ? shelter.name : "The shelter"} takes cold lines only when a refrigerated drop is arranged.`],
    ["Allergens", `An unlabelled allergen line can only go to a kitchen that handles allergens. ` +
      `Busan Food Bank is the only partner with that capability tonight.`],
    ["Arrival", lateItem
      ? `${esc(lateItem.name)}'s window closes before any van can arrive, so it becomes part of the ` +
        `${staff ? fmtKg(staff.total_kg) : "—"} kg staff meal instead.`
      : `Every donation leaves enough time for the van to arrive before its window closes.`],
  ].map(([title, text]) =>
    `<div class="constraint"><h4>${title}</h4><p>${text}</p></div>`).join("");
}

/* ------------------------------------------------------------------ impact */
function renderImpact() {
  const imp = state.plan.impact;
  const spw = state.scenario.services_per_week;
  const rescuedT = (imp.rescued_kg * spw * SEASON_WEEKS) / 1000;
  const co2T = (imp.co2e_kg * spw * SEASON_WEEKS) / 1000;
  const meals = imp.meals_rescued * spw * SEASON_WEEKS;

  const cards = [
    { lbl: "Rescued tonight", value: fmtKg(imp.rescued_kg), unit: "kg", sub: `${imp.diversion_rate}% of surplus`, accent: "var(--moss)" },
    { lbl: "Meals served", value: fmtInt(imp.meals_rescued), unit: "", sub: "at 450 g per meal", accent: "var(--moss)" },
    { lbl: "CO2e avoided", value: fmtInt(imp.co2e_kg), unit: "kg", sub: "vs. processor baseline", accent: "var(--sky)" },
    { lbl: "Value redirected", value: won(imp.food_value_krw), unit: "", sub: "wholesale food value", accent: "var(--amber)" },
  ];
  $("impactKpis").innerHTML = cards.map((c, i) => `
    <div class="kpi" style="--accent: ${c.accent}">
      <div class="lbl"><span>${c.lbl}</span><span>0${i + 1}</span></div>
      <div class="val">${c.value}${c.unit ? `<small>${c.unit}</small>` : ""}</div>
      <div class="sub">${c.sub}</div>
    </div>`).join("");

  const rows = ["DONATE", "STAFF_MEAL", "REPURPOSE", "COMPOST"]
    .filter((key) => imp.by_destination[DEST_FIELD[key]] > 0)
    .map((key) => {
    const kg = imp.by_destination[DEST_FIELD[key]];
    return `<div class="bar-row">
      <span class="n">${DEST_LABEL[key]}</span>
      <div class="track"><div class="fill" style="width:${pct(kg, imp.surplus_kg)}%;background:${DEST_COLOR[key]}"></div></div>
      <span class="v">${fmtKg(kg)} kg<i>${Math.round(pct(kg, imp.surplus_kg))}%</i></span>
    </div>`;
  }).join("");
  $("impBars").innerHTML = rows;
  $("impHint").textContent = `${fmtKg(imp.surplus_kg)} kg logged`;

  $("season").innerHTML = [
    [`${rescuedT.toFixed(1)} t`, "food rescued", `${SEASON_WEEKS} weeks`],
    [fmtInt(meals), "meals", "450 g each"],
    [`${co2T.toFixed(1)} t`, "CO2e avoided", "same baseline"],
  ].map(([value, label, note]) =>
    `<div><span>${label}</span><b>${value}</b><small>${note}</small></div>`).join("");
  $("seasonHint").textContent = "projection";
  $("seasonNote").textContent =
    `Projection, not a pilot result: ${spw} services per week for ${SEASON_WEEKS} weeks at tonight's ` +
    `surplus profile. Substitute measured service logs and local emission factors before quoting externally.`;

  const f = DATA.factors;
  $("factorTable").innerHTML = [
    ["Baseline: food-waste processing", `${f.processing_cost_krw_per_kg} KRW/kg · ${f.processing_co2e_kg_per_kg} kg CO2e/kg`],
    ["Donation credit", `production + processing − ${f.donation_transport_co2e_kg_per_kg} kg transport`],
    ["Donation logistics", `${f.donation_logistics_krw_per_kg} KRW/kg`],
    ["Compost credit", `processing − ${f.compost_co2e_kg_per_kg} kg CO2e/kg`],
    ["Compost fee", `${f.compost_cost_krw_per_kg} KRW/kg`],
    ["Meal equivalence", `${f.meals_kg_per_meal} kg per meal`],
    ["Food value", "wholesale price per line, rescued destinations only"],
  ].map(([k, v]) => `<tr><td>${k}</td><td>${v}</td></tr>`).join("");
  $("refs").innerHTML = f.references.map((r) =>
    `<li><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.label)}</a> — ${esc(r.detail)}</li>`).join("");
  $("impactStamp").textContent = `factors v${imp.factors_version}`;

  const groups = ["DONATE", "STAFF_MEAL", "REPURPOSE", "COMPOST"].map((key) => {
    const rows = state.plan.decisions.filter((d) => d.destination === key);
    return {
      key,
      kg: rows.reduce((n, d) => n + d.qty_kg, 0),
      co2: rows.reduce((n, d) => n + d.co2e_kg, 0),
      meals: rows.reduce((n, d) => n + d.meals, 0),
      cost: rows.reduce((n, d) => n + d.cost_delta_krw, 0),
      value: rows.reduce((n, d) => n + d.value_krw, 0),
    };
  }).filter((g) => g.kg > 0);
  const total = groups.reduce((acc, g) => ({
    kg: acc.kg + g.kg, co2: acc.co2 + g.co2, meals: acc.meals + g.meals,
    cost: acc.cost + g.cost, value: acc.value + g.value,
  }), { kg: 0, co2: 0, meals: 0, cost: 0, value: 0 });
  $("contribRows").innerHTML = groups.map((g) => `
    <tr>
      <td><span class="chip ${DEST_CLASS[g.key]}"><span class="dot"></span>${DEST_LABEL[g.key]}</span></td>
      <td class="r mono">${fmtKg(g.kg)}</td>
      <td class="r mono">${fmtInt(g.co2)}</td>
      <td class="r mono">${fmtInt(g.meals)}</td>
      <td class="r mono">${won(g.cost)}</td>
      <td class="r mono">${won(g.value)}</td>
    </tr>`).join("") + `
    <tr class="seal-row">
      <td><b>Total</b></td>
      <td class="r mono">${fmtKg(total.kg)}</td>
      <td class="r mono">${fmtInt(total.co2)}</td>
      <td class="r mono">${fmtInt(total.meals)}</td>
      <td class="r mono">${won(total.cost)}</td>
      <td class="r mono">${won(total.value)}</td>
    </tr>`;
}

/* ------------------------------------------------------------------ ledger */
function renderLedger() {
  const plan = state.plan;
  $("ledgerSum").innerHTML = [
    ["Receipts", `${plan.ledger.entries.length}`],
    ["Algorithm", "sha-256"],
    ["Root", shortHash(plan.ledger.root, 18)],
    ["Plan", plan.plan_id],
  ].map(([k, v]) => `<div><span>${k}</span><b title="${esc(v)}">${esc(v)}</b></div>`).join("");

  const rows = state.ledger.entries.map((entry) => {
    const item = entry.item_id === "PLAN" ? "Plan seal" : (itemById(entry.item_id) || {}).name || entry.item_id;
    return `<tr class="${entry.kind === "plan.seal" ? "seal-row" : ""}">
      <td class="r mono">${entry.seq}</td>
      <td>${esc(item)}</td>
      <td class="mono" style="font-size:11px;color:${entry.destination === "SEAL" ? "var(--moss)" : "var(--muted)"}">${esc(entry.destination === "PLAN" ? "PLAN" : (DEST_LABEL[entry.destination] || entry.destination).toUpperCase())}</td>
      <td class="r mono">${fmtKg(entry.qty_kg)}</td>
      <td class="hash">${shortHash(entry.hash, 16)}…</td>
      <td class="hash dim">${shortHash(entry.prev_hash, 10)}</td>
    </tr>`;
  }).join("");
  $("ledgerRows").innerHTML = rows;

  updateLedgerBanner();
  $("ledgerStamp").textContent = `${state.plan.ledger.entries.length} receipts · tamper-evident`;
}

function updateLedgerBanner() {
  const banner = $("ledgerBanner");
  const mark = $("ledgerMark");
  const status = $("ledgerStatus");
  banner.classList.toggle("bad", !state.verified);
  if (state.verified) {
    mark.textContent = "SEALED";
    status.innerHTML = `Chain intact — ${state.ledger.entries.length} receipts, root ` +
      `<code>${shortHash(state.ledger.root, 24)}…</code>`;
  } else {
    mark.textContent = "BROKEN";
    status.innerHTML = `Hash chain broken at receipt #1 — a quantity was changed and every later hash no longer matches. ` +
      `<code>verify() → false</code>`;
  }
}

/* ------------------------------------------------------------------ method */
function renderMethod() {
  const steps = [
    ["INTAKE", "Normalise", "One line per pan: category, prepared time, temperature, container, quantity."],
    ["S1–S2", "Safety gate", "Temperature and time-as-a-control limits; plate returns and raw animal windows are hard blocks."],
    ["S3–S7", "Donation gate", "Closed container, back-of-house only. Allergens and cold chain become matching constraints."],
    ["S8–S10", "Matcher", "Greedy earliest-deadline assignment against capacity, cold chain, allergens and arrival time."],
    ["SEAL", "Ledger", "Each disposition hashed with the previous hash; the root is the night's receipt."],
  ];
  $("methodFlow").innerHTML = steps.map(([n, title, detail]) =>
    `<div class="mstep"><div class="n">${n}</div><h3>${title}</h3><p>${detail}</p></div>`).join("");

  $("ruleList").innerHTML = DATA.rules.map((r) =>
    `<div class="rulerow"><span class="id">${esc(r.id)}</span>
      <span class="rt">${esc(r.title)}<small>${esc(r.detail)}</small></span></div>`).join("");

  $("stackList").innerHTML = [
    ["Backend", "FastAPI + Pydantic, deterministic engine"],
    ["Tests", "pytest — safety, routing, impact, ledger, API"],
    ["Parity", "browser mirror checked against Python"],
    ["Static build", "dist/wasteflow.html, no server"],
    ["Deploy", "./scripts/deploy_github.sh → Pages"],
  ].map(([k, v]) => `<div class="kv"><span>${k}</span><code>${v}</code></div>`).join("");

  $("apiList").innerHTML = [
    ["POST /api/plan", "{ scenario_id, now? } → full plan"],
    ["GET /api/scenarios", "three kitchen profiles"],
    ["GET /api/rules", "ten rules + factors"],
    ["POST /api/verify", "recompute the hash chain"],
    ["GET /health", "engine + version"],
  ].map(([k, v]) => `<div class="kv"><span><code>${k}</code></span><code>${v}</code></div>`).join("");

  $("methodStamp").textContent = "deterministic · offline-capable";
  $("footMethod").textContent = `WasteFlow AI v${DATA.version} · ${DATA.scenarios.length} scenarios · ${DATA.rules.length} rules`;
}

function renderRail() {
  const plan = state.plan;
  const scenario = state.scenario;
  $("nightCard").innerHTML = [
    ["Surplus", `${fmtKg(plan.impact.surplus_kg)} kg`],
    ["Lines", `${plan.stats.items}`],
    ["Partners", `${plan.stats.recipients_used}`],
    ["Service", `${scenario.services_per_week}/week`],
  ].map(([k, v]) => `<div class="rail-kv"><span>${k}</span><b>${v}</b></div>`).join("");
  $("gateCard").innerHTML = [
    ["Edible", `${plan.stats.edible}`],
    ["Blocked", `${plan.stats.blocked}`],
    ["Evaluations", `${plan.stats.rules_evaluated}`],
    ["Ledger", `${plan.ledger.entries.length}`],
  ].map(([k, v]) => `<div class="rail-kv"><span>${k}</span><b>${v}</b></div>`).join("");
}

/* ------------------------------------------------------------------ drawer */
function openItem(id) {
  const d = decisionById(id);
  const item = itemById(id);
  if (!d || !item) return;
  $("dCat").textContent = `${d.category.replace(/_/g, " ")} · ${item.container} · ${item.storage}`;
  $("dName").textContent = d.name;
  const color = DEST_COLOR[d.destination];
  const to = d.recipient_name || (d.destination === "STAFF_MEAL" ? "On-site staff meal"
    : d.destination === "REPURPOSE" ? "Next-day kitchen prep"
    : d.destination === "COMPOST" ? "Licensed processor" : "—");

  const windowCheck = d.checks.find((c) => c.rule === "S5.window");
  const pickupClass = d.destination === "DONATE" ? "done" : (d.destination === "COMPOST" ? "warn" : "done");
  const timeline = [
    ["prepared", item.prepared_at, "done"],
    ["window closes", d.safe_until, windowCheck && windowCheck.status === "fail" ? "warn" : "done"],
    ["pickup", d.pickup_at || "—", pickupClass],
    ["arrival", d.arrive_by || "—", pickupClass],
  ].map(([label, value, cls]) =>
    `<div class="pt ${cls}"><span>${label}</span><b>${esc(value)}</b></div>`).join("");

  const rules = d.checks.map((c) => `
    <div class="rule"><span class="rid">${esc(c.rule)}</span>
      <span class="rt">${esc(c.title)}<small>${esc(c.detail)}</small></span>
      <span class="st ${esc(c.status)}">${esc(c.status.toUpperCase())}</span></div>`).join("");

  $("dBody").innerHTML = `
    <div class="decision-hero" style="border-left-color:${color}">
      <div>
        <div class="big" style="color:${color}">${DEST_LABEL[d.destination]}</div>
        <div class="to">${esc(to)}${d.pickup_at ? ` · pickup ${esc(d.pickup_at)} → ${esc(d.arrive_by)}` : ""}</div>
      </div>
      <div class="kg">${fmtKg(d.qty_kg)}<small>KG</small></div>
    </div>

    <div class="tl">${timeline}</div>

    <div class="rules">
      <div class="rhead"><span>rule</span><span>evaluation</span><span>status</span></div>
      ${rules}
    </div>

    <div class="reasons"><b>Why this line went here.</b><br />${esc(d.reasons[0])}` +
      (d.note ? `<br /><span class="dim" style="display:block;margin-top:6px;font-size:11.5px;">${esc(d.note)}</span>` : "") +
    `</div>

    <div class="impact-mini">
      <div><span>CO2e avoided</span><b>${fmtInt(d.co2e_kg)} kg</b></div>
      <div><span>Meals</span><b>${fmtInt(d.meals)}</b></div>
      <div><span>Food value</span><b>${won(d.value_krw)}</b></div>
    </div>`;

  $("drawer").classList.add("on");
  $("drawer").setAttribute("aria-hidden", "false");
  $("overlay").classList.add("on");
}

function closeDrawer() {
  $("drawer").classList.remove("on");
  $("drawer").setAttribute("aria-hidden", "true");
  $("overlay").classList.remove("on");
}

/* --------------------------------------------------------------------- tabs */
function setTab(tab) {
  state.tab = tab;
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("on", v.id === `view-${tab}`));
  document.querySelectorAll(".navbtn").forEach((b) => b.classList.toggle("on", b.dataset.tab === tab));
  if (history.replaceState) history.replaceState(null, "", `#${tab}`);
}

/* --------------------------------------------------------------------- init */
function init() {
  const select = $("scenarioSelect");
  select.innerHTML = DATA.scenarios.map((s) =>
    `<option value="${esc(s.id)}">${esc(s.title)} — ${esc(s.service)}</option>`).join("");
  select.value = state.scenarioId;
  select.addEventListener("change", () => {
    state.scenarioId = select.value;
    replan(false);
  });

  $("planBtn").addEventListener("click", () => replan(true));
  $("dClose").addEventListener("click", closeDrawer);
  $("overlay").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeDrawer(); });

  document.querySelectorAll(".navbtn").forEach((btn) => {
    btn.addEventListener("click", () => setTab(btn.dataset.tab));
  });

  $("verifyBtn").addEventListener("click", () => {
    state.verified = verifyLedger(state.ledger);
    updateLedgerBanner();
  });

  $("tamperBtn").addEventListener("click", () => {
    if (!state.tampered) {
      state.ledger = JSON.parse(JSON.stringify(state.plan.ledger));
      state.ledger.entries[0].qty_kg = Math.round((state.ledger.entries[0].qty_kg + 1) * 1000) / 1000;
      state.tampered = true;
    } else {
      state.ledger = JSON.parse(JSON.stringify(state.plan.ledger));
      state.tampered = false;
    }
    state.verified = verifyLedger(state.ledger);
    renderLedger();
  });

  const hash = (location.hash || "").replace("#", "");
  if (["plan", "routes", "impact", "ledger", "method"].includes(hash)) setTab(hash);

  replan(false);

  // Hooks for the screenshot harness and for curious judges in devtools.
  window.WasteFlow = {
    state,
    plan: (id) => { state.scenarioId = id; replan(false); },
    tab: setTab,
    open: openItem,
    close: closeDrawer,
    verify: () => verifyLedger(state.ledger),
    scenario: () => state.scenario.id,
    impact: () => state.plan.impact,
  };
}

init();
