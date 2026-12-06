"""The safety gate: can this item still be given to a person, and can it travel?

Rules are intentionally conservative and cite their real-world anchors (FDA
Food Code hot/cold holding, 2 h and 4 h time-as-a-control limits). A failed
donation rule does not have to mean the bin: staff meal and repurposing are
separate, safer exits, and the ladder in `routing.py` decides.
"""

from __future__ import annotations

from dataclasses import dataclass

from .models import Check, Item

HOT_MIN_C = 57.0
COLD_MAX_C = 5.0

WINDOW_MIN = {
    "cooked_protein": 240,
    "cooked_plant": 240,
    "soup": 240,
    "grain": 240,
    "fried": 120,
    "raw_seafood": 120,
    "cut_produce": 120,
    "bakery": 1440,
    "dessert": 1440,
    "fermented": 480,
}

# Hot food may stay on the line being eaten, but once it leaves hot holding it
# has to be cooled and transported. Six hours from cook time is the outer bound
# this model will defend for an on-site staff meal.
STAFF_HOT_MIN = 360

RULE_DOCS = [
    ("S1.intake", "Intake validation", "The line exists at all", "intake",
     "Quantity is positive, the prepared time parses, and it is not in the future."),
    ("S2.temp", "Temperature control", "Hot >= 57 C, cold <= 5 C", "safety",
     "FDA Food Code 2022 hot-holding and cold-holding limits. A hot item below 57 C or a cold item above 5 C has been in the danger zone and cannot be served to anyone."),
    ("S3.returned", "No plate returns", "Guest plates never re-enter the food supply", "safety",
     "Food scraped from guest plates is excluded from every human destination, by policy and by law."),
    ("S4.raw", "Raw animal window", "2 hours from preparation", "safety",
     "Raw seafood, raw meat and raw egg items are held to a 2-hour absolute window; afterwards they go to a licensed processor."),
    ("S5.window", "Hold window", "4 h cooked, 2 h cut/raw, 24 h bakery and dessert", "safety",
     "Time-as-a-control limit per category. Passing the window ends donation; a hot item can still feed on-site staff while it stays above 57 C."),
    ("S6.container", "Closed container", "Sealed or covered, not open", "safety",
     "Only sealed or covered pans can be labelled and transported. An open pan on a line has an unknown history."),
    ("S7.service", "Self-service exclusion", "Open buffet is not donatable", "safety",
     "Open self-service food has been exposed to guests and cannot be donated; it can still become a staff meal while it is safe."),
    ("S8.allergen", "Allergen labelling", "Declared allergens or a capable recipient", "routing",
     "An item carrying an undeclared allergen can only go to a recipient that handles allergens in its own kitchen."),
    ("S9.cold_chain", "Cold chain", "Cold items need a refrigerated recipient", "routing",
     "A recipient without refrigeration only accepts hot or shelf-stable food that will be eaten within 90 minutes."),
    ("S10.transport", "Arrival before the window", "Pickup + transit <= safe-until", "routing",
     "The plan only assigns a recipient if the van can physically arrive before the item's window closes."),
]


def parse_iso_minutes(iso: str) -> int:
    """Minutes since local midnight for an ISO-8601 timestamp (offset kept as-is)."""
    from datetime import datetime

    dt = datetime.fromisoformat(iso)
    return dt.hour * 60 + dt.minute


def prep_minutes(hhmm: str, now_min: int) -> int:
    hh, mm = (int(part) for part in hhmm.split(":"))
    value = hh * 60 + mm
    if value > now_min + 5 and now_min < 180:
        # Logged just after midnight for a service that started the day before.
        value -= 1440
    return value


def fmt_minutes(value: int) -> str:
    days, rem = divmod(value, 1440)
    hh, mm = divmod(rem, 60)
    suffix = f"+{days}" if days else ""
    return f"{hh:02d}:{mm:02d}{suffix}"


def window_for(category: str) -> int:
    return WINDOW_MIN.get(category, 240)


@dataclass
class Verdict:
    item: Item
    prep_min: int
    safe_until: int
    staff_until: int
    human_safe: bool
    donation_ok: bool
    checks: list[Check]
    blockers: list[str]


def evaluate(item: Item, now_min: int) -> Verdict:
    checks: list[Check] = []
    blockers: list[str] = []
    window = window_for(item.category)
    prep = prep_minutes(item.prepared_at, now_min)
    safe_until = prep + window
    staff_until = prep + (STAFF_HOT_MIN if item.storage == "hot" else window)

    # S1 — intake
    if item.qty_kg <= 0:
        checks.append(Check(rule="S1.intake", title="Intake validation", status="block",
                            detail=f"Quantity {item.qty_kg} kg is not positive."))
        blockers.append("S1.intake")
    else:
        checks.append(Check(rule="S1.intake", title="Intake validation", status="pass",
                            detail=f"{item.qty_kg:.1f} kg logged, prepared {fmt_minutes(prep)}."))

    # S2 — temperature
    if item.storage == "hot":
        if item.temp_c < HOT_MIN_C:
            checks.append(Check(
                rule="S2.temp", title="Temperature control", status="block",
                detail=f"Hot hold {item.temp_c:.1f} C is below the {HOT_MIN_C:.0f} C limit "
                       f"({item.temp_c - HOT_MIN_C:+.1f} C). Danger zone."))
            blockers.append("S2.temp")
        else:
            checks.append(Check(
                rule="S2.temp", title="Temperature control", status="pass",
                detail=f"Hot hold {item.temp_c:.1f} C >= {HOT_MIN_C:.0f} C "
                       f"(+{item.temp_c - HOT_MIN_C:.1f} C margin)."))
    elif item.storage == "cold":
        if item.temp_c > COLD_MAX_C:
            checks.append(Check(
                rule="S2.temp", title="Temperature control", status="block",
                detail=f"Cold hold {item.temp_c:.1f} C is above the {COLD_MAX_C:.0f} C limit "
                       f"({item.temp_c - COLD_MAX_C:+.1f} C). Danger zone."))
            blockers.append("S2.temp")
        else:
            checks.append(Check(
                rule="S2.temp", title="Temperature control", status="pass",
                detail=f"Cold hold {item.temp_c:.1f} C <= {COLD_MAX_C:.0f} C "
                       f"({item.temp_c - COLD_MAX_C:+.1f} C margin)."))
    else:
        checks.append(Check(rule="S2.temp", title="Temperature control", status="pass",
                            detail=f"Ambient storage at {item.temp_c:.1f} C; shelf-stable handling applies."))

    # S3 — returned plates
    if item.service_style == "returned_plate":
        checks.append(Check(rule="S3.returned", title="No plate returns", status="block",
                            detail="Collected from guest plates; excluded from all human destinations."))
        blockers.append("S3.returned")
    else:
        checks.append(Check(rule="S3.returned", title="No plate returns", status="pass",
                            detail="Kitchen surplus, never served to a guest."))

    # S4 — raw animal window
    if item.category == "raw_seafood":
        age = now_min - prep
        if age > 120:
            checks.append(Check(
                rule="S4.raw", title="Raw animal window", status="block",
                detail=f"Raw item is {age} min old; the 2 h window closed at {fmt_minutes(prep + 120)}."))
            blockers.append("S4.raw")
        else:
            checks.append(Check(
                rule="S4.raw", title="Raw animal window", status="pass",
                detail=f"{age} min of the 120 min raw window used; closes {fmt_minutes(prep + 120)}."))
    else:
        checks.append(Check(rule="S4.raw", title="Raw animal window", status="pass",
                            detail="Not a raw animal product."))

    # S5 — hold window
    if now_min > safe_until:
        checks.append(Check(
            rule="S5.window", title="Hold window", status="fail",
            detail=f"{window // 60} h window closed at {fmt_minutes(safe_until)} "
                   f"({now_min - safe_until} min ago). Donation ends here."))
        if item.storage != "hot":
            blockers.append("S5.window")
    else:
        checks.append(Check(
            rule="S5.window", title="Hold window", status="pass",
            detail=f"{window // 60} h window closes {fmt_minutes(safe_until)} "
                   f"({safe_until - now_min} min left)."))

    # S6 — container
    if item.container == "open":
        checks.append(Check(rule="S6.container", title="Closed container", status="fail",
                            detail="Open pan: cannot be sealed and labelled for transport."))
    else:
        checks.append(Check(rule="S6.container", title="Closed container", status="pass",
                            detail=f"{item.container.capitalize()} pan, transportable."))

    # S7 — self-service
    if item.service_style == "open_buffet":
        checks.append(Check(rule="S7.service", title="Self-service exclusion", status="fail",
                            detail="Open self-service line; exposed to guests, not donatable."))
    else:
        checks.append(Check(rule="S7.service", title="Self-service exclusion", status="pass",
                            detail="Back-of-house kitchen item."))

    # S8 — allergen labelling (routing constraint, not a block)
    if item.allergens and not item.sealed_label:
        checks.append(Check(
            rule="S8.allergen", title="Allergen labelling", status="warn",
            detail=f"Allergens {', '.join(item.allergens)} without a sealed label; "
                   "only an allergen-capable recipient may take it."))
    else:
        label = ", ".join(item.allergens) if item.allergens else "none"
        checks.append(Check(rule="S8.allergen", title="Allergen labelling", status="pass",
                            detail=f"Allergen label: {label}."))

    # S9 — cold chain (routing chooses the recipient)
    if item.storage == "cold":
        checks.append(Check(rule="S9.cold_chain", title="Cold chain", status="warn",
                            detail="Cold item; recipient must have refrigeration."))
    else:
        checks.append(Check(rule="S9.cold_chain", title="Cold chain", status="pass",
                            detail="No refrigeration needed in transit."))

    # S10 — transport feasibility (routing proves it)
    checks.append(Check(rule="S10.transport", title="Arrival before the window", status="warn",
                        detail=f"Assignment requires arrival before {fmt_minutes(safe_until)}."))

    human_safe = not blockers and now_min <= staff_until
    donation_ok = (human_safe and now_min <= safe_until
                   and item.container != "open"
                   and item.service_style != "open_buffet")
    return Verdict(item=item, prep_min=prep, safe_until=safe_until, staff_until=staff_until,
                   human_safe=human_safe, donation_ok=donation_ok, checks=checks,
                   blockers=blockers)
