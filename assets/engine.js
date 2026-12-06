/* WasteFlow AI — browser engine.
 *
 * A line-for-line mirror of backend/app/{safety,routing,impact,ledger,engine}.py.
 * The static build has no server, no build step and no network; this file is the
 * engine. scripts/check_web_parity.py proves it against Python on every scenario.
 */

export const HOT_MIN_C = 57;
export const COLD_MAX_C = 5;
export const STAFF_HOT_MIN = 360;
export const STAFF_CAPACITY_KG = 20;
export const STAFF_PICKUP_MIN = 15;
export const GENESIS = "0".repeat(64);
export const MEALS_KG_PER_MEAL = 0.45;

export const WINDOW_MIN = {
  cooked_protein: 240,
  cooked_plant: 240,
  soup: 240,
  grain: 240,
  fried: 120,
  raw_seafood: 120,
  cut_produce: 120,
  bakery: 1440,
  dessert: 1440,
  fermented: 480,
};

export const REPURPOSE_CATEGORIES = ["bakery", "grain", "cooked_plant", "cooked_protein"];

export function q(value, digits = 3) {
  const scale = Math.pow(10, digits);
  return Math.floor(value * scale + 0.5) / scale;
}

function pad(n) {
  return String(n).padStart(2, "0");
}

export function parseNowMinutes(iso) {
  const hh = Number(iso.slice(11, 13));
  const mm = Number(iso.slice(14, 16));
  return hh * 60 + mm;
}

export function prepMinutes(hhmm, nowMin) {
  const [h, m] = hhmm.split(":").map(Number);
  let value = h * 60 + m;
  if (value > nowMin + 5 && nowMin < 180) value -= 1440;
  return value;
}

export function fmtMinutes(value) {
  const days = Math.floor(value / 1440);
  const rem = value - days * 1440;
  const hh = Math.floor(rem / 60);
  const mm = rem - hh * 60;
  const suffix = days ? String(days) : "";
  return `${pad(hh)}:${pad(mm)}${suffix}`;
}

function signed(x) {
  return (x >= 0 ? "+" : "") + x.toFixed(1);
}

/* ------------------------------------------------------------------ safety */
export function evaluate(item, nowMin) {
  const checks = [];
  const blockers = [];
  const windowMin = WINDOW_MIN[item.category] || 240;
  const prep = prepMinutes(item.prepared_at, nowMin);
  const safeUntil = prep + windowMin;
  const staffUntil = prep + (item.storage === "hot" ? STAFF_HOT_MIN : windowMin);

  if (item.qty_kg <= 0) {
    checks.push({ rule: "S1.intake", title: "Intake validation", status: "block",
      detail: `Quantity ${item.qty_kg} kg is not positive.` });
    blockers.push("S1.intake");
  } else {
    checks.push({ rule: "S1.intake", title: "Intake validation", status: "pass",
      detail: `${item.qty_kg.toFixed(1)} kg logged, prepared ${fmtMinutes(prep)}.` });
  }

  if (item.storage === "hot") {
    if (item.temp_c < HOT_MIN_C) {
      checks.push({ rule: "S2.temp", title: "Temperature control", status: "block",
        detail: `Hot hold ${item.temp_c.toFixed(1)} C is below the ${HOT_MIN_C.toFixed(0)} C limit ` +
                `(${signed(item.temp_c - HOT_MIN_C)} C). Danger zone.` });
      blockers.push("S2.temp");
    } else {
      checks.push({ rule: "S2.temp", title: "Temperature control", status: "pass",
        detail: `Hot hold ${item.temp_c.toFixed(1)} C >= ${HOT_MIN_C.toFixed(0)} C ` +
                `(${signed(item.temp_c - HOT_MIN_C)} C margin).` });
    }
  } else if (item.storage === "cold") {
    if (item.temp_c > COLD_MAX_C) {
      checks.push({ rule: "S2.temp", title: "Temperature control", status: "block",
        detail: `Cold hold ${item.temp_c.toFixed(1)} C is above the ${COLD_MAX_C.toFixed(0)} C limit ` +
                `(${signed(item.temp_c - COLD_MAX_C)} C). Danger zone.` });
      blockers.push("S2.temp");
    } else {
      checks.push({ rule: "S2.temp", title: "Temperature control", status: "pass",
        detail: `Cold hold ${item.temp_c.toFixed(1)} C <= ${COLD_MAX_C.toFixed(0)} C ` +
                `(${signed(item.temp_c - COLD_MAX_C)} C margin).` });
    }
  } else {
    checks.push({ rule: "S2.temp", title: "Temperature control", status: "pass",
      detail: `Ambient storage at ${item.temp_c.toFixed(1)} C; shelf-stable handling applies.` });
  }

  if (item.service_style === "returned_plate") {
    checks.push({ rule: "S3.returned", title: "No plate returns", status: "block",
      detail: "Collected from guest plates; excluded from all human destinations." });
    blockers.push("S3.returned");
  } else {
    checks.push({ rule: "S3.returned", title: "No plate returns", status: "pass",
      detail: "Kitchen surplus, never served to a guest." });
  }

  if (item.category === "raw_seafood") {
    const age = nowMin - prep;
    if (age > 120) {
      checks.push({ rule: "S4.raw", title: "Raw animal window", status: "block",
        detail: `Raw item is ${age} min old; the 2 h window closed at ${fmtMinutes(prep + 120)}.` });
      blockers.push("S4.raw");
    } else {
      checks.push({ rule: "S4.raw", title: "Raw animal window", status: "pass",
        detail: `${age} min of the 120 min raw window used; closes ${fmtMinutes(prep + 120)}.` });
    }
  } else {
    checks.push({ rule: "S4.raw", title: "Raw animal window", status: "pass",
      detail: "Not a raw animal product." });
  }

  if (nowMin > safeUntil) {
    checks.push({ rule: "S5.window", title: "Hold window", status: "fail",
      detail: `${windowMin / 60} h window closed at ${fmtMinutes(safeUntil)} ` +
              `(${nowMin - safeUntil} min ago). Donation ends here.` });
    if (item.storage !== "hot") blockers.push("S5.window");
  } else {
    checks.push({ rule: "S5.window", title: "Hold window", status: "pass",
      detail: `${windowMin / 60} h window closes ${fmtMinutes(safeUntil)} ` +
              `(${safeUntil - nowMin} min left).` });
  }

  if (item.container === "open") {
    checks.push({ rule: "S6.container", title: "Closed container", status: "fail",
      detail: "Open pan: cannot be sealed and labelled for transport." });
  } else {
    checks.push({ rule: "S6.container", title: "Closed container", status: "pass",
      detail: `${item.container.charAt(0).toUpperCase() + item.container.slice(1)} pan, transportable.` });
  }

  if (item.service_style === "open_buffet") {
    checks.push({ rule: "S7.service", title: "Self-service exclusion", status: "fail",
      detail: "Open self-service line; exposed to guests, not donatable." });
  } else {
    checks.push({ rule: "S7.service", title: "Self-service exclusion", status: "pass",
      detail: "Back-of-house kitchen item." });
  }

  if (item.allergens.length && !item.sealed_label) {
    checks.push({ rule: "S8.allergen", title: "Allergen labelling", status: "warn",
      detail: `Allergens ${item.allergens.join(", ")} without a sealed label; ` +
              "only an allergen-capable recipient may take it." });
  } else {
    const label = item.allergens.length ? item.allergens.join(", ") : "none";
    checks.push({ rule: "S8.allergen", title: "Allergen labelling", status: "pass",
      detail: `Allergen label: ${label}.` });
  }

  if (item.storage === "cold") {
    checks.push({ rule: "S9.cold_chain", title: "Cold chain", status: "warn",
      detail: "Cold item; recipient must have refrigeration." });
  } else {
    checks.push({ rule: "S9.cold_chain", title: "Cold chain", status: "pass",
      detail: "No refrigeration needed in transit." });
  }

  checks.push({ rule: "S10.transport", title: "Arrival before the window", status: "warn",
    detail: `Assignment requires arrival before ${fmtMinutes(safeUntil)}.` });

  const humanSafe = blockers.length === 0 && nowMin <= staffUntil;
  const donationOk = humanSafe && nowMin <= safeUntil &&
    item.container !== "open" && item.service_style !== "open_buffet";
  return { item, prepMin: prep, safeUntil, staffUntil, humanSafe, donationOk, checks, blockers };
}

/* ----------------------------------------------------------------- routing */
function reasonDonate(v, a, nowMin) {
  const margin = v.safeUntil - a.arriveMin;
  return `${v.item.qty_kg.toFixed(1)} kg is still edible: window to ${fmtMinutes(v.safeUntil)} ` +
    `(${v.safeUntil - nowMin} min left). ${a.recipient.name} takes it, ` +
    `${a.transitMin} min away, arrival ${fmtMinutes(a.arriveMin)} ` +
    `(${margin} min to spare).`;
}

function reasonStaff(v, nowMin) {
  if (!v.donationOk) {
    const failed = v.checks.filter((c) => c.status === "fail" || c.status === "block");
    const why = failed.length ? failed[0].detail : "no donation path";
    return `Edible but not donatable: ${why} ` +
      `Staff meal at ${fmtMinutes(nowMin + STAFF_PICKUP_MIN)} instead of the bin.`;
  }
  if (nowMin > v.safeUntil) {
    return `Donation window closed at ${fmtMinutes(v.safeUntil)}. ` +
      `Still above 57 C, so it becomes a staff meal at ${fmtMinutes(nowMin + STAFF_PICKUP_MIN)}.`;
  }
  return `Edible, but no partner with capacity and a route can arrive before ` +
    `${fmtMinutes(v.safeUntil)}. Assigned to the on-site staff meal.`;
}

function reasonCompost(v) {
  const hard = v.checks.filter((c) => c.status === "block");
  const failed = hard.length ? hard : v.checks.filter((c) => c.status === "fail");
  if (!failed.length) return "No human path applies; sent to the licensed processor.";
  return "No human path: " + failed[0].detail.trim();
}

export function plan(input) {
  const { items, recipients, pickups, nowMin } = input;
  const recById = {};
  recipients.forEach((r) => { recById[r.id] = r; });
  const pwById = {};
  pickups.forEach((p) => { if (recById[p.recipient_id]) pwById[p.recipient_id] = p; });

  const verdicts = {};
  items.forEach((item) => { verdicts[item.id] = evaluate(item, nowMin); });

  const remaining = {};
  recipients.forEach((r) => { if (r.kind !== "processor") remaining[r.id] = r.capacity_kg; });
  const assignments = {};

  const ordered = Object.values(verdicts)
    .filter((v) => v.donationOk)
    .sort((a, b) => (a.safeUntil - b.safeUntil) || a.item.id.localeCompare(b.item.id));

  ordered.forEach((v) => {
    const feasible = [];
    Object.keys(pwById).forEach((rid) => {
      const rec = recById[rid];
      const pw = pwById[rid];
      if (rec.kind === "processor") return;
      if (!rec.accepts.includes(v.item.category)) return;
      if (remaining[rid] + 1e-9 < v.item.qty_kg) return;
      if (v.item.storage === "cold" && !rec.cold_chain) return;
      if (v.item.allergens.length && !v.item.sealed_label && !rec.allergen_capable) return;
      const pickup = nowMin + pw.open_in_min;
      const arrive = pickup + pw.transit_min;
      if (pickup > nowMin + pw.close_in_min) return;
      if (arrive > v.safeUntil) return;
      feasible.push({ transit: pw.transit_min, need: -rec.need_servings, rid, rec, pickup, arrive });
    });
    if (!feasible.length) return;
    feasible.sort((a, b) => (a.transit - b.transit) || (a.need - b.need) || a.rid.localeCompare(b.rid));
    const best = feasible[0];
    remaining[best.rid] = q(remaining[best.rid] - v.item.qty_kg, 6);
    assignments[v.item.id] = { recipient: best.rec, pickupMin: best.pickup, arriveMin: best.arrive, transitMin: best.transit };
  });

  let staffLeft = STAFF_CAPACITY_KG;
  const staffAssigned = new Set();
  Object.values(verdicts)
    .filter((v) => v.humanSafe && !assignments[v.item.id])
    .sort((a, b) => (a.staffUntil - b.staffUntil) || (a.safeUntil - b.safeUntil) || a.item.id.localeCompare(b.item.id))
    .forEach((v) => {
      if (staffLeft + 1e-9 >= v.item.qty_kg) {
        staffLeft = q(staffLeft - v.item.qty_kg, 6);
        staffAssigned.add(v.item.id);
      }
    });

  const decisions = [];
  items.forEach((item) => {
    const v = verdicts[item.id];
    const a = assignments[item.id];
    let dest, recipient = null, pickup = null, arrive = null, reasons;
    if (a) {
      dest = "DONATE"; recipient = a.recipient; pickup = a.pickupMin; arrive = a.arriveMin;
      reasons = [reasonDonate(v, a, nowMin)];
    } else if (staffAssigned.has(item.id)) {
      dest = "STAFF_MEAL"; pickup = nowMin + STAFF_PICKUP_MIN; arrive = pickup;
      reasons = [reasonStaff(v, nowMin)];
    } else if (REPURPOSE_CATEGORIES.includes(item.category) && item.container !== "open" &&
               v.humanSafe && nowMin <= v.prepMin + 1440) {
      dest = "REPURPOSE";
      reasons = [`Surplus ${item.category.replace(/_/g, " ")} stays in the kitchen: ` +
                 `reprocessed before its ${fmtMinutes(v.safeUntil)} window.`];
    } else if (item.qty_kg > 0) {
      dest = "COMPOST";
      reasons = [reasonCompost(v)];
    } else {
      dest = "DISPOSE";
      reasons = ["Invalid intake line; excluded from diversion accounting."];
    }
    decisions.push({
      item_id: item.id, name: item.name, category: item.category, qty_kg: item.qty_kg,
      destination: dest,
      recipient_id: recipient ? recipient.id : null,
      recipient_name: recipient ? recipient.name : null,
      pickup_at: pickup === null ? null : fmtMinutes(pickup),
      arrive_by: arrive === null ? null : fmtMinutes(arrive),
      safe_until: fmtMinutes(v.safeUntil), staff_until: fmtMinutes(v.staffUntil),
      human_safe: v.humanSafe, donation_ok: v.donationOk,
      checks: v.checks, reasons,
      co2e_kg: 0, meals: 0, cost_delta_krw: 0, value_krw: 0,
      co2e_factor: item.co2e_factor, value_krw_per_kg: item.value_krw_per_kg,
      note: item.note || null,
    });
  });

  const routes = buildRoutes(decisions, assignments, recById, pwById, nowMin);
  const totalAssigned = decisions.filter((d) => d.destination === "DONATE")
    .reduce((sum, d) => sum + d.qty_kg, 0);
  const capacity = recipients.filter((r) => r.kind !== "processor")
    .reduce((sum, r) => sum + r.capacity_kg, 0);
  return {
    decisions, routes,
    verdicts,
    unassigned_kg: q(Math.max(capacity - totalAssigned, 0), 3),
    capacity_kg: capacity,
  };
}

function buildRoutes(decisions, assignments, recById, pwById, nowMin) {
  const routes = [];
  const grouped = {};
  decisions.forEach((d) => {
    if (d.destination === "DONATE" && d.recipient_id) {
      (grouped[d.recipient_id] = grouped[d.recipient_id] || []).push(d);
    }
  });
  Object.keys(grouped).sort().forEach((rid) => {
    const rec = recById[rid];
    const pw = pwById[rid];
    const list = grouped[rid];
    const first = assignments[list[0].item_id];
    const total = q(list.reduce((s, d) => s + d.qty_kg, 0), 3);
    routes.push({
      id: `route-${rid}`, kind: "donate", recipient_id: rid, recipient_name: rec.name,
      contact: rec.contact, vehicle: rec.vehicle, cold_chain: rec.cold_chain,
      total_kg: total, meals: q(total / MEALS_KG_PER_MEAL, 2),
      pickup_at: fmtMinutes(first.pickupMin), arrive_by: fmtMinutes(first.arriveMin),
      capacity_kg: rec.capacity_kg, capacity_used_pct: q(total / rec.capacity_kg * 100, 1),
      stops: list.slice().sort((a, b) => a.item_id.localeCompare(b.item_id))
        .map((d) => ({ item_id: d.item_id, name: d.name, qty_kg: d.qty_kg, destination: "DONATE" })),
    });
  });

  const staff = decisions.filter((d) => d.destination === "STAFF_MEAL");
  if (staff.length) {
    const total = q(staff.reduce((s, d) => s + d.qty_kg, 0), 3);
    routes.push({
      id: "route-staff-meal", kind: "staff_meal", recipient_id: null,
      recipient_name: "On-site staff meal", contact: "Kitchen team, 21:40 briefing",
      vehicle: "tray, no transport", cold_chain: false, total_kg: total,
      meals: q(total / MEALS_KG_PER_MEAL, 2),
      pickup_at: fmtMinutes(nowMin + STAFF_PICKUP_MIN), arrive_by: fmtMinutes(nowMin + STAFF_PICKUP_MIN),
      capacity_kg: null, capacity_used_pct: null,
      stops: staff.slice().sort((a, b) => a.item_id.localeCompare(b.item_id))
        .map((d) => ({ item_id: d.item_id, name: d.name, qty_kg: d.qty_kg, destination: "STAFF_MEAL" })),
    });
  }

  const repurposed = decisions.filter((d) => d.destination === "REPURPOSE");
  if (repurposed.length) {
    const total = q(repurposed.reduce((s, d) => s + d.qty_kg, 0), 3);
    routes.push({
      id: "route-repurpose", kind: "repurpose", recipient_id: null,
      recipient_name: "Next-day kitchen prep", contact: "Chef de partie, cold room",
      vehicle: "in-house", cold_chain: false, total_kg: total,
      meals: q(total / MEALS_KG_PER_MEAL, 2),
      stops: repurposed.slice().sort((a, b) => a.item_id.localeCompare(b.item_id))
        .map((d) => ({ item_id: d.item_id, name: d.name, qty_kg: d.qty_kg, destination: "REPURPOSE" })),
    });
  }

  const compost = decisions.filter((d) => d.destination === "COMPOST" || d.destination === "DISPOSE");
  if (compost.length) {
    const total = q(compost.reduce((s, d) => s + d.qty_kg, 0), 3);
    const compPw = Object.values(pwById).find((p) => recById[p.recipient_id].kind === "processor");
    const rec = compPw ? recById[compPw.recipient_id] : null;
    routes.push({
      id: "route-compost", kind: "compost", recipient_id: rec ? rec.id : null,
      recipient_name: rec ? rec.name : "Licensed processor",
      contact: rec ? rec.contact : "", vehicle: rec ? rec.vehicle : "", cold_chain: false,
      total_kg: total, meals: 0,
      pickup_at: compPw ? fmtMinutes(nowMin + compPw.open_in_min) : null,
      arrive_by: compPw ? fmtMinutes(nowMin + compPw.open_in_min + compPw.transit_min) : null,
      capacity_kg: null, capacity_used_pct: null,
      stops: compost.slice().sort((a, b) => a.item_id.localeCompare(b.item_id))
        .map((d) => ({ item_id: d.item_id, name: d.name, qty_kg: d.qty_kg, destination: "COMPOST" })),
    });
  }
  return routes;
}

/* ------------------------------------------------------------------ impact */
export function itemImpact(d, factors) {
  const kg = d.qty_kg;
  const production = d.co2e_factor;
  let co2 = 0, cost = 0, meals = 0, value = 0;
  switch (d.destination) {
    case "DONATE":
      co2 = kg * (production + factors.processing_co2e_kg_per_kg - factors.donation_transport_co2e_kg_per_kg);
      cost = kg * (factors.processing_cost_krw_per_kg - factors.donation_logistics_krw_per_kg);
      meals = kg / factors.meals_kg_per_meal;
      value = kg * d.value_krw_per_kg;
      break;
    case "STAFF_MEAL":
      co2 = kg * (production + factors.processing_co2e_kg_per_kg);
      cost = kg * factors.processing_cost_krw_per_kg;
      meals = kg / factors.meals_kg_per_meal;
      value = kg * d.value_krw_per_kg;
      break;
    case "REPURPOSE":
      co2 = kg * (production * 0.8 + factors.processing_co2e_kg_per_kg * 0.7);
      cost = kg * factors.processing_cost_krw_per_kg * 0.7;
      value = kg * d.value_krw_per_kg * 0.6;
      break;
    case "COMPOST":
      co2 = kg * (factors.processing_co2e_kg_per_kg - factors.compost_co2e_kg_per_kg);
      cost = kg * (factors.processing_cost_krw_per_kg - factors.compost_cost_krw_per_kg);
      break;
    default:
      break;
  }
  return { co2, meals, cost, value };
}

export function summarise(decisions, factors) {
  const totals = { DONATE: 0, STAFF_MEAL: 0, REPURPOSE: 0, COMPOST: 0, DISPOSE: 0 };
  let co2 = 0, meals = 0, cost = 0, value = 0;
  decisions.forEach((d) => {
    totals[d.destination] += d.qty_kg;
    co2 += d.co2e_kg;
    meals += d.meals;
    cost += d.cost_delta_krw;
    value += d.value_krw;
  });
  const surplus = decisions.reduce((s, d) => s + d.qty_kg, 0);
  const rescued = totals.DONATE + totals.STAFF_MEAL + totals.REPURPOSE;
  const donated = totals.DONATE;
  return {
    surplus_kg: q(surplus, 3),
    rescued_kg: q(rescued, 3),
    donated_kg: q(donated, 3),
    staff_meal_kg: q(totals.STAFF_MEAL, 3),
    repurpose_kg: q(totals.REPURPOSE, 3),
    compost_kg: q(totals.COMPOST, 3),
    dispose_kg: q(totals.DISPOSE, 3),
    diversion_rate: surplus ? q(rescued / surplus * 100, 1) : 0,
    donation_rate: surplus ? q(donated / surplus * 100, 1) : 0,
    meals_rescued: Math.round(q(meals, 0)),
    meals_donated: Math.round(q(donated / factors.meals_kg_per_meal, 0)),
    co2e_kg: q(co2, 1),
    disposal_cost_avoided_krw: Math.round(q(cost, 0)),
    food_value_krw: Math.round(q(value, 0)),
    factors_version: factors.version,
    by_destination: {
      donate_kg: q(totals.DONATE, 3),
      staff_meal_kg: q(totals.STAFF_MEAL, 3),
      repurpose_kg: q(totals.REPURPOSE, 3),
      compost_kg: q(totals.COMPOST, 3),
      dispose_kg: q(totals.DISPOSE, 3),
    },
  };
}

/* ------------------------------------------------------------------ sha256 */
const K = [
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
];

function utf8Bytes(text) {
  const bytes = [];
  for (let i = 0; i < text.length; i++) {
    let code = text.codePointAt(i);
    if (code > 0xffff) i++;
    if (code < 0x80) bytes.push(code);
    else if (code < 0x800) bytes.push(0xc0 | (code >> 6), 0x80 | (code & 63));
    else if (code < 0x10000) bytes.push(0xe0 | (code >> 12), 0x80 | ((code >> 6) & 63), 0x80 | (code & 63));
    else bytes.push(0xf0 | (code >> 18), 0x80 | ((code >> 12) & 63), 0x80 | ((code >> 6) & 63), 0x80 | (code & 63));
  }
  return bytes;
}

export function sha256(text) {
  const bytes = utf8Bytes(text);
  const bitLen = bytes.length * 8;
  bytes.push(0x80);
  while (bytes.length % 64 !== 56) bytes.push(0);
  const hi = Math.floor(bitLen / 0x100000000);
  const lo = bitLen >>> 0;
  bytes.push((hi >>> 24) & 255, (hi >>> 16) & 255, (hi >>> 8) & 255, hi & 255);
  bytes.push((lo >>> 24) & 255, (lo >>> 16) & 255, (lo >>> 8) & 255, lo & 255);

  const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
  const w = new Array(64);
  const rotr = (x, n) => (x >>> n) | (x << (32 - n));

  for (let offset = 0; offset < bytes.length; offset += 64) {
    for (let i = 0; i < 16; i++) {
      const j = offset + i * 4;
      w[i] = ((bytes[j] << 24) | (bytes[j + 1] << 16) | (bytes[j + 2] << 8) | bytes[j + 3]) >>> 0;
    }
    for (let i = 16; i < 64; i++) {
      const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
      const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
      w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
    }
    let [a, b, c, d, e, f, g, h] = H;
    for (let i = 0; i < 64; i++) {
      const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
      const ch = (e & f) ^ (~e & g);
      const t1 = (h + S1 + ch + K[i] + w[i]) >>> 0;
      const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
      const maj = (a & b) ^ (a & c) ^ (b & c);
      const t2 = (S0 + maj) >>> 0;
      h = g; g = f; f = e; e = (d + t1) >>> 0;
      d = c; c = b; b = a; a = (t1 + t2) >>> 0;
    }
    H[0] = (H[0] + a) >>> 0; H[1] = (H[1] + b) >>> 0; H[2] = (H[2] + c) >>> 0; H[3] = (H[3] + d) >>> 0;
    H[4] = (H[4] + e) >>> 0; H[5] = (H[5] + f) >>> 0; H[6] = (H[6] + g) >>> 0; H[7] = (H[7] + h) >>> 0;
  }
  return H.map((x) => x.toString(16).padStart(8, "0")).join("");
}

export function ledgerPayload(seq, kind, itemId, destination, qtyKg, recipientId, ts) {
  return `${seq}|${kind}|${itemId}|${destination}|${q(qtyKg, 3).toFixed(3)}|` +
    `${recipientId || "-"}|${ts}`;
}

export function ledgerDigest(prevHash, body) {
  return sha256(`${prevHash}|${body}`);
}

export function buildLedger(decisions, ts) {
  const entries = [];
  let prev = GENESIS;
  decisions.forEach((d) => {
    const seq = entries.length + 1;
    const body = ledgerPayload(seq, "disposition", d.item_id, d.destination, d.qty_kg,
      d.recipient_id || "", ts);
    const hash = ledgerDigest(prev, body);
    entries.push({
      seq, kind: "disposition", item_id: d.item_id, destination: d.destination,
      qty_kg: q(d.qty_kg, 3), recipient_id: d.recipient_id || "",
      payload_hash: body, prev_hash: prev, hash, ts,
    });
    prev = hash;
  });
  const total = q(decisions.reduce((s, d) => s + d.qty_kg, 0), 3);
  const seq = entries.length + 1;
  const body = ledgerPayload(seq, "plan.seal", "PLAN", "SEAL", total, "", ts);
  const hash = ledgerDigest(prev, body);
  entries.push({
    seq, kind: "plan.seal", item_id: "PLAN", destination: "SEAL", qty_kg: total,
    recipient_id: "", payload_hash: body, prev_hash: prev, hash, ts,
  });
  return { algorithm: "sha256", entries, root: hash, verified: true };
}

export function verifyLedger(ledger) {
  let prev = GENESIS;
  for (const entry of ledger.entries) {
    const body = ledgerPayload(entry.seq, entry.kind, entry.item_id, entry.destination,
      entry.qty_kg, entry.recipient_id, entry.ts);
    if (body !== entry.payload_hash || entry.prev_hash !== prev) return false;
    if (ledgerDigest(prev, body) !== entry.hash) return false;
    prev = entry.hash;
  }
  return prev === ledger.root;
}

/* -------------------------------------------------------------- full plan */
export function runScenario(scenario, recipients, factors) {
  const nowMin = parseNowMinutes(scenario.now);
  const bundle = plan({ items: scenario.items, recipients, pickups: scenario.pickup_plan, nowMin });
  bundle.decisions.forEach((d) => {
    const impact = itemImpact(d, factors);
    d.co2e_kg = q(impact.co2, 3);
    d.meals = q(impact.meals, 2);
    d.cost_delta_krw = Math.round(q(impact.cost, 0));
    d.value_krw = Math.round(q(impact.value, 0));
  });
  const impact = summarise(bundle.decisions, factors);
  const ledger = buildLedger(bundle.decisions, scenario.now);
  const planId = "wf-" + sha256(`${scenario.id}|${scenario.now}`).slice(0, 10);
  const stats = {
    items: scenario.items.length,
    edible: bundle.decisions.filter((d) => d.human_safe).length,
    blocked: bundle.decisions.filter((d) => !d.human_safe).length,
    rules_evaluated: bundle.decisions.reduce((s, d) => s + d.checks.length, 0),
    recipients_used: bundle.routes.filter((r) => r.kind === "donate").length,
    capacity_kg: bundle.capacity_kg,
    unassigned_kg: bundle.unassigned_kg,
  };
  return {
    plan_id: planId, scenario_id: scenario.id, title: scenario.title,
    venue: scenario.venue, city: scenario.city, service: scenario.service,
    now: scenario.now, note: scenario.note, impact,
    decisions: bundle.decisions, routes: bundle.routes, ledger, stats,
  };
}
