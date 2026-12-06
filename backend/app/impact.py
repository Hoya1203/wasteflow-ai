"""Impact accounting: kilograms, meals, CO2e and money, from explicit factors.

The baseline is "every surplus kilogram goes to the licensed food-waste
processor". A donation therefore earns the production emissions of the food plus
the processing emissions it avoided, minus the van. Compost earns only the
difference between processing and composting. Nothing is double counted.
"""

from __future__ import annotations

import math

from pydantic import BaseModel

from .models import ByDestination, Decision, Impact


class Factors(BaseModel):
    version: str = "1.0.0"
    processing_co2e_kg_per_kg: float = 0.72
    processing_cost_krw_per_kg: float = 150.0
    donation_transport_co2e_kg_per_kg: float = 0.05
    donation_logistics_krw_per_kg: float = 45.0
    compost_co2e_kg_per_kg: float = 0.18
    compost_cost_krw_per_kg: float = 60.0
    meals_kg_per_meal: float = 0.45


def q(value: float, digits: int = 3) -> float:
    """Round half away from zero, identical in Python and JavaScript."""
    scale = 10 ** digits
    return math.floor(value * scale + 0.5) / scale


def item_impact(decision: Decision, factors: Factors) -> tuple[float, float, float, float]:
    """(co2e avoided kg, meals, cost avoided krw, food value krw) for one line."""
    kg = decision.qty_kg
    dest = decision.destination
    production = decision.co2e_factor
    if dest == "DONATE":
        co2 = kg * (production + factors.processing_co2e_kg_per_kg
                    - factors.donation_transport_co2e_kg_per_kg)
        cost = kg * (factors.processing_cost_krw_per_kg - factors.donation_logistics_krw_per_kg)
        meals = kg / factors.meals_kg_per_meal
    elif dest == "STAFF_MEAL":
        co2 = kg * (production + factors.processing_co2e_kg_per_kg)
        cost = kg * factors.processing_cost_krw_per_kg
        meals = kg / factors.meals_kg_per_meal
    elif dest == "REPURPOSE":
        co2 = kg * (production * 0.8 + factors.processing_co2e_kg_per_kg * 0.7)
        cost = kg * factors.processing_cost_krw_per_kg * 0.7
        meals = 0.0
    elif dest == "COMPOST":
        co2 = kg * (factors.processing_co2e_kg_per_kg - factors.compost_co2e_kg_per_kg)
        cost = kg * (factors.processing_cost_krw_per_kg - factors.compost_cost_krw_per_kg)
        meals = 0.0
    else:  # DISPOSE
        co2 = 0.0
        cost = 0.0
        meals = 0.0

    value = kg * decision.value_krw_per_kg if dest in ("DONATE", "STAFF_MEAL", "REPURPOSE") else 0.0
    if dest == "REPURPOSE":
        value *= 0.6
    return co2, meals, cost, value


def attach(decisions: list[Decision], items_by_id: dict, factors: Factors) -> None:
    """Copy the catalog factors onto each decision, then attach its impact."""
    for d in decisions:
        item = items_by_id[d.item_id]
        d.co2e_factor = item.co2e_factor
        d.value_krw_per_kg = item.value_krw_per_kg
        co2, meals, cost, value = item_impact(d, factors)
        d.co2e_kg = q(co2, 3)
        d.meals = q(meals, 2)
        d.cost_delta_krw = int(q(cost, 0))
        d.value_krw = int(q(value, 0))


def summarise(decisions: list[Decision], factors: Factors) -> Impact:
    totals = {"DONATE": 0.0, "STAFF_MEAL": 0.0, "REPURPOSE": 0.0, "COMPOST": 0.0, "DISPOSE": 0.0}
    co2 = 0.0
    meals = 0.0
    cost = 0.0
    value = 0.0
    for d in decisions:
        totals[d.destination] += d.qty_kg
        co2 += d.co2e_kg
        meals += d.meals
        cost += d.cost_delta_krw
        value += d.value_krw

    surplus = sum(d.qty_kg for d in decisions)
    rescued = totals["DONATE"] + totals["STAFF_MEAL"] + totals["REPURPOSE"]
    donated = totals["DONATE"]

    return Impact(
        surplus_kg=q(surplus, 3),
        rescued_kg=q(rescued, 3),
        donated_kg=q(donated, 3),
        staff_meal_kg=q(totals["STAFF_MEAL"], 3),
        repurpose_kg=q(totals["REPURPOSE"], 3),
        compost_kg=q(totals["COMPOST"], 3),
        dispose_kg=q(totals["DISPOSE"], 3),
        diversion_rate=q(rescued / surplus * 100, 1) if surplus else 0.0,
        donation_rate=q(donated / surplus * 100, 1) if surplus else 0.0,
        meals_rescued=int(q(meals, 0)),
        meals_donated=int(q(donated / factors.meals_kg_per_meal, 0)),
        co2e_kg=q(co2, 1),
        disposal_cost_avoided_krw=int(q(cost, 0)),
        food_value_krw=int(q(value, 0)),
        by_destination=ByDestination(
            donate_kg=q(totals["DONATE"], 3),
            staff_meal_kg=q(totals["STAFF_MEAL"], 3),
            repurpose_kg=q(totals["REPURPOSE"], 3),
            compost_kg=q(totals["COMPOST"], 3),
            dispose_kg=q(totals["DISPOSE"], 3),
        ),
        factors_version=factors.version,
    )
