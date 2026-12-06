"""The disposition ladder and the route matcher.

Donate what can travel. Feed staff what cannot. Repurpose what the kitchen can
still use. Compost the rest. Every step is a rule, not a preference.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .impact import q
from .models import (
    Decision,
    Item,
    PickupWindow,
    Recipient,
    Route,
    RouteStop,
)
from .safety import Verdict, evaluate, fmt_minutes

REPURPOSE_CATEGORIES = {"bakery", "grain", "cooked_plant", "cooked_protein"}
STAFF_PICKUP_MIN = 15
# A staff dining room can absorb about 20 kg before it becomes the new bin.
# Beyond that the ladder moves on, so "feed it to staff" is not a free escape.
STAFF_CAPACITY_KG = 20.0


@dataclass
class Assignment:
    recipient: Recipient
    pickup_min: int
    arrive_min: int
    transit_min: int


@dataclass
class PlanBundle:
    decisions: list[Decision] = field(default_factory=list)
    routes: list[Route] = field(default_factory=list)
    verdicts: dict[str, Verdict] = field(default_factory=dict)
    unassigned_kg: float = 0.0
    capacity_kg: float = 0.0


def _reason_donate(v: Verdict, a: Assignment, now_min: int) -> str:
    margin = v.safe_until - a.arrive_min
    return (f"{v.item.qty_kg:.1f} kg is still edible: window to {fmt_minutes(v.safe_until)} "
            f"({v.safe_until - now_min} min left). {a.recipient.name} takes it, "
            f"{a.transit_min} min away, arrival {fmt_minutes(a.arrive_min)} "
            f"({margin} min to spare).")


def _reason_staff(v: Verdict, now_min: int) -> str:
    if not v.donation_ok:
        failed = [c for c in v.checks if c.status in ("fail", "block")]
        why = failed[0].detail if failed else "no donation path"
        return (f"Edible but not donatable: {why} "
                f"Staff meal at {fmt_minutes(now_min + STAFF_PICKUP_MIN)} instead of the bin.")
    if now_min > v.safe_until:
        return (f"Donation window closed at {fmt_minutes(v.safe_until)}. "
                f"Still above 57 C, so it becomes a staff meal at {fmt_minutes(now_min + STAFF_PICKUP_MIN)}.")
    return (f"Edible, but no partner with capacity and a route can arrive before "
            f"{fmt_minutes(v.safe_until)}. Assigned to the on-site staff meal.")


def _reason_repurpose(v: Verdict) -> str:
    return (f"Surplus {v.item.category.replace('_', ' ')} stays in the kitchen: "
            f"reprocessed before its {fmt_minutes(v.safe_until)} window.")


def _reason_compost(v: Verdict) -> str:
    hard = [c for c in v.checks if c.status == "block"]
    failed = hard or [c for c in v.checks if c.status == "fail"]
    if not failed:
        return "No human path applies; sent to the licensed processor."
    return "No human path: " + failed[0].detail.strip()


def plan(items: list[Item], recipients: list[Recipient], pickups: list[PickupWindow],
         now_min: int) -> PlanBundle:
    rec_by_id = {r.id: r for r in recipients}
    pw_by_id = {p.recipient_id: p for p in pickups if p.recipient_id in rec_by_id}
    verdicts = {item.id: evaluate(item, now_min) for item in items}
    remaining = {r.id: r.capacity_kg for r in recipients if r.kind != "processor"}
    assignments: dict[str, Assignment] = {}

    ordered = sorted(
        (v for v in verdicts.values() if v.donation_ok),
        key=lambda v: (v.safe_until, v.item.id),
    )

    for v in ordered:
        item = v.item
        feasible: list[tuple[float, int, str, Recipient, PickupWindow, int, int]] = []
        for rid, pw in pw_by_id.items():
            rec = rec_by_id[rid]
            if rec.kind == "processor":
                continue
            if item.category not in rec.accepts:
                continue
            if remaining[rid] + 1e-9 < item.qty_kg:
                continue
            if item.storage == "cold" and not rec.cold_chain:
                continue
            if item.allergens and not item.sealed_label and not rec.allergen_capable:
                continue
            pickup = now_min + pw.open_in_min
            arrive = pickup + pw.transit_min
            if pickup > now_min + pw.close_in_min:
                continue
            if arrive > v.safe_until:
                continue
            feasible.append((pw.transit_min, -rec.need_servings, rec.id, rec, pw, pickup, arrive))

        if not feasible:
            continue
        transit, _need, _rid, rec, pw, pickup, arrive = min(feasible, key=lambda row: row[:3])
        remaining[rec.id] = q(remaining[rec.id] - item.qty_kg, 6)
        assignments[item.id] = Assignment(rec, pickup, arrive, transit)

    # Staff meal is bounded: it is a real destination, not an infinite sink.
    staff_left = STAFF_CAPACITY_KG
    staff_assigned: set[str] = set()
    staff_order = sorted(
        (v for v in verdicts.values() if v.human_safe and v.item.id not in assignments),
        key=lambda v: (v.staff_until, v.safe_until, v.item.id),
    )
    for v in staff_order:
        if staff_left + 1e-9 >= v.item.qty_kg:
            staff_left = q(staff_left - v.item.qty_kg, 6)
            staff_assigned.add(v.item.id)

    decisions: list[Decision] = []
    for v in verdicts.values():
        item = v.item
        a = assignments.get(item.id)
        reasons: list[str]
        if a is not None:
            dest, recipient, pickup, arrive = "DONATE", a.recipient, a.pickup_min, a.arrive_min
            reasons = [_reason_donate(v, a, now_min)]
        elif item.id in staff_assigned:
            dest, recipient, pickup, arrive = "STAFF_MEAL", None, now_min + STAFF_PICKUP_MIN, now_min + STAFF_PICKUP_MIN
            reasons = [_reason_staff(v, now_min)]
        elif (item.category in REPURPOSE_CATEGORIES
              and item.container != "open"
              and v.human_safe
              and now_min <= v.prep_min + 1440):
            dest, recipient, pickup, arrive = "REPURPOSE", None, None, None
            reasons = [_reason_repurpose(v)]
        elif item.qty_kg > 0:
            dest, recipient, pickup, arrive = "COMPOST", None, None, None
            reasons = [_reason_compost(v)]
        else:
            dest, recipient, pickup, arrive = "DISPOSE", None, None, None
            reasons = ["Invalid intake line; excluded from diversion accounting."]

        decision = Decision(
            item_id=item.id,
            name=item.name,
            category=item.category,
            qty_kg=item.qty_kg,
            destination=dest,
            recipient_id=recipient.id if recipient else None,
            recipient_name=recipient.name if recipient else None,
            pickup_at=fmt_minutes(pickup) if pickup is not None else None,
            arrive_by=fmt_minutes(arrive) if arrive is not None else None,
            safe_until=fmt_minutes(v.safe_until),
            staff_until=fmt_minutes(v.staff_until),
            human_safe=v.human_safe,
            donation_ok=v.donation_ok,
            checks=v.checks,
            reasons=reasons,
            co2e_kg=0.0,
            meals=0.0,
            cost_delta_krw=0.0,
            value_krw=0.0,
            note=item.note,
        )
        decisions.append(decision)

    routes = _build_routes(decisions, assignments, rec_by_id, pw_by_id, now_min)
    total_assigned = sum(d.qty_kg for d in decisions if d.destination == "DONATE")
    capacity = sum(r.capacity_kg for r in recipients if r.kind != "processor")
    return PlanBundle(decisions=decisions, routes=routes, verdicts=verdicts,
                      unassigned_kg=q(max(capacity - total_assigned, 0.0), 3),
                      capacity_kg=capacity)


def _build_routes(decisions: list[Decision], assignments: dict[str, Assignment],
                  rec_by_id: dict[str, Recipient], pw_by_id: dict[str, PickupWindow],
                  now_min: int) -> list[Route]:
    routes: list[Route] = []
    grouped: dict[str, list[Decision]] = {}
    for d in decisions:
        if d.destination == "DONATE" and d.recipient_id:
            grouped.setdefault(d.recipient_id, []).append(d)

    for rid, items in sorted(grouped.items(), key=lambda kv: kv[0]):
        rec = rec_by_id[rid]
        first = assignments[items[0].item_id]
        total = q(sum(d.qty_kg for d in items), 3)
        routes.append(Route(
            id=f"route-{rid}",
            kind="donate",
            recipient_id=rid,
            recipient_name=rec.name,
            contact=rec.contact,
            vehicle=rec.vehicle,
            cold_chain=rec.cold_chain,
            total_kg=total,
            meals=q(total / 0.45, 2),
            pickup_at=fmt_minutes(first.pickup_min),
            arrive_by=fmt_minutes(first.arrive_min),
            capacity_kg=rec.capacity_kg,
            capacity_used_pct=q(total / rec.capacity_kg * 100, 1),
            stops=[RouteStop(item_id=d.item_id, name=d.name, qty_kg=d.qty_kg,
                             destination="DONATE") for d in sorted(items, key=lambda d: d.item_id)],
        ))

    staff = [d for d in decisions if d.destination == "STAFF_MEAL"]
    if staff:
        total = q(sum(d.qty_kg for d in staff), 3)
        routes.append(Route(
            id="route-staff-meal",
            kind="staff_meal",
            recipient_name="On-site staff meal",
            contact="Kitchen team, 21:40 briefing",
            vehicle="tray, no transport",
            total_kg=total,
            meals=q(total / 0.45, 2),
            pickup_at=fmt_minutes(now_min + STAFF_PICKUP_MIN),
            arrive_by=fmt_minutes(now_min + STAFF_PICKUP_MIN),
            stops=[RouteStop(item_id=d.item_id, name=d.name, qty_kg=d.qty_kg,
                             destination="STAFF_MEAL") for d in sorted(staff, key=lambda d: d.item_id)],
        ))

    repurposed = [d for d in decisions if d.destination == "REPURPOSE"]
    if repurposed:
        total = q(sum(d.qty_kg for d in repurposed), 3)
        routes.append(Route(
            id="route-repurpose",
            kind="repurpose",
            recipient_name="Next-day kitchen prep",
            contact="Chef de partie, cold room",
            vehicle="in-house",
            total_kg=total,
            meals=q(total / 0.45, 2),
            stops=[RouteStop(item_id=d.item_id, name=d.name, qty_kg=d.qty_kg,
                             destination="REPURPOSE") for d in sorted(repurposed, key=lambda d: d.item_id)],
        ))

    compost = [d for d in decisions if d.destination in ("COMPOST", "DISPOSE")]
    if compost:
        total = q(sum(d.qty_kg for d in compost), 3)
        comp_pw = next((p for p in pw_by_id.values()
                        if rec_by_id.get(p.recipient_id) and rec_by_id[p.recipient_id].kind == "processor"),
                       None)
        rec = rec_by_id.get(comp_pw.recipient_id) if comp_pw else None
        routes.append(Route(
            id="route-compost",
            kind="compost",
            recipient_id=rec.id if rec else None,
            recipient_name=rec.name if rec else "Licensed processor",
            contact=rec.contact if rec else "",
            vehicle=rec.vehicle if rec else "",
            total_kg=total,
            meals=0.0,
            pickup_at=fmt_minutes(now_min + comp_pw.open_in_min) if comp_pw else None,
            arrive_by=fmt_minutes(now_min + comp_pw.open_in_min + comp_pw.transit_min) if comp_pw else None,
            stops=[RouteStop(item_id=d.item_id, name=d.name, qty_kg=d.qty_kg,
                             destination="COMPOST") for d in sorted(compost, key=lambda d: d.item_id)],
        ))
    return routes
