from __future__ import annotations

import pytest
from app.impact import Factors, attach, item_impact, q, summarise
from app.models import Decision, Item


def decision(dest, qty=10.0, factor=5.0, value=10000.0) -> Decision:
    return Decision(
        item_id="x", name="Test", category="cooked_protein", qty_kg=qty,
        destination=dest, safe_until="22:00", staff_until="23:00",
        human_safe=True, donation_ok=True, checks=[], reasons=[],
        co2e_kg=0, meals=0, cost_delta_krw=0, value_krw=0,
        co2e_factor=factor, value_krw_per_kg=value,
    )


F = Factors()


def test_donate_earns_production_plus_processing_minus_the_van():
    co2, meals, cost, value = item_impact(decision("DONATE"), F)
    assert co2 == pytest.approx(10 * (5.0 + 0.72 - 0.05))
    assert cost == pytest.approx(10 * (150 - 45))
    assert meals == pytest.approx(10 / 0.45)
    assert value == 100000


def test_staff_meal_earns_no_transport_credit():
    co2, meals, cost, _ = item_impact(decision("STAFF_MEAL"), F)
    assert co2 == pytest.approx(10 * 5.72)
    assert cost == pytest.approx(1500)
    assert meals == pytest.approx(10 / 0.45)


def test_compost_earns_only_the_processing_difference():
    co2, meals, cost, value = item_impact(decision("COMPOST"), F)
    assert co2 == pytest.approx(10 * (0.72 - 0.18))
    assert cost == pytest.approx(10 * (150 - 60))
    assert meals == 0
    assert value == 0


def test_repurpose_keeps_most_of_the_production_credit():
    co2, meals, cost, value = item_impact(decision("REPURPOSE"), F)
    assert co2 == pytest.approx(10 * (5.0 * 0.8 + 0.72 * 0.7))
    assert cost == pytest.approx(10 * 150 * 0.7)
    assert meals == 0
    assert value == 60000


def test_dispose_earns_nothing():
    assert item_impact(decision("DISPOSE"), F) == (0.0, 0.0, 0.0, 0.0)


def test_rounding_is_half_up_and_shared_with_the_browser():
    assert q(2.5, 0) == 3
    assert q(2.4, 0) == 2
    assert q(1.2345, 3) == 1.235


def test_attach_sets_item_factors():
    item = Item(id="x", name="Test", category="cooked_protein", prepared_at="18:00",
                storage="hot", temp_c=60.0, container="sealed", service_style="kitchen",
                qty_kg=10.0, value_krw_per_kg=10000, co2e_factor=5.0)
    d = decision("DONATE", factor=0)
    attach([d], {"x": item}, F)
    assert d.co2e_factor == 5.0
    assert d.co2e_kg == pytest.approx(56.7)
    assert d.cost_delta_krw == 1050


def test_banquet_totals(banquet):
    imp = banquet.impact
    assert imp.surplus_kg == 80.3
    assert imp.rescued_kg == 60.1
    assert imp.donated_kg == 40.1
    assert imp.staff_meal_kg == 20.0
    assert imp.compost_kg == 20.2
    assert imp.diversion_rate == 74.8
    assert imp.donation_rate == 49.9
    assert imp.meals_rescued == 134
    assert imp.meals_donated == 89
    assert imp.co2e_kg == 453.5
    assert imp.disposal_cost_avoided_krw == 9029
    assert imp.food_value_krw == 715400


def test_component_totals_match_decisions(banquet):
    co2 = sum(d.co2e_kg for d in banquet.decisions)
    value = sum(d.value_krw for d in banquet.decisions)
    assert co2 == pytest.approx(banquet.impact.co2e_kg, abs=0.05)
    assert value == banquet.impact.food_value_krw


def test_summary_of_nothing_is_zero(engine):
    imp = summarise([], engine.factors)
    assert (imp.surplus_kg, imp.rescued_kg, imp.co2e_kg, imp.diversion_rate) == (0, 0, 0.0, 0.0)
