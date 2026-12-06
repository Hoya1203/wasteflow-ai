from __future__ import annotations

from app.models import Item, PickupWindow, Recipient
from app.routing import plan as route_plan

NOW = 21 * 60 + 10


def item(**overrides) -> Item:
    base = dict(
        id="x", name="Test item", category="cooked_protein", prepared_at="18:00",
        storage="hot", temp_c=62.0, container="sealed", service_style="kitchen",
        allergens=[], sealed_label=True, qty_kg=5.0, value_krw_per_kg=10000,
        co2e_factor=5.0,
    )
    base.update(overrides)
    return Item(**base)


def recipient(rid: str, **overrides) -> Recipient:
    base = dict(
        id=rid, name=rid.replace("-", " ").title(), kind="community_kitchen",
        contact="contact", accepts=["cooked_protein", "cooked_plant", "soup", "grain", "fried"],
        capacity_kg=50, cold_chain=True, allergen_capable=False, need_servings=50,
        vehicle="van",
    )
    base.update(overrides)
    return Recipient(**base)


def window(rid: str, open_in=10, close_in=40, transit=10) -> PickupWindow:
    return PickupWindow(recipient_id=rid, open_in_min=open_in, close_in_min=close_in,
                        transit_min=transit)


def run(items, recipients, windows, now=NOW):
    return route_plan(items, recipients, windows, now)


def test_banquet_destinations_are_stable(banquet):
    mapping = {d.item_id: d.destination for d in banquet.decisions}
    assert mapping == {
        "chicken-curry": "DONATE",
        "grilled-salmon": "DONATE",
        "sushi-platter": "COMPOST",
        "caesar-salad": "COMPOST",
        "beef-bulgogi": "DONATE",
        "tteokbokki": "DONATE",
        "steamed-rice": "STAFF_MEAL",
        "pork-suyuk": "DONATE",
        "dinner-rolls": "DONATE",
        "melon-platter": "COMPOST",
        "cream-cake": "DONATE",
        "kimchi": "COMPOST",
        "fried-chicken-returns": "COMPOST",
        "vegetable-soup": "STAFF_MEAL",
    }


def test_banquet_capacity_is_respected(banquet):
    totals = {r.recipient_id: r.total_kg for r in banquet.routes if r.kind == "donate"}
    assert totals["gwangalli-community-kitchen"] == 20.2
    assert totals["sarang-night-shelter"] == 10.7
    assert totals["busan-foodbank"] == 9.2
    assert totals["gwangalli-community-kitchen"] <= 22
    assert totals["sarang-night-shelter"] <= 12


def test_mass_is_conserved(banquet):
    total = sum(d.qty_kg for d in banquet.decisions)
    split = sum((banquet.impact.donated_kg, banquet.impact.staff_meal_kg,
                 banquet.impact.repurpose_kg, banquet.impact.compost_kg,
                 banquet.impact.dispose_kg))
    assert round(total, 3) == round(split, 3) == banquet.impact.surplus_kg


def test_soup_misses_the_pickup_window_and_feeds_staff(banquet):
    soup = next(d for d in banquet.decisions if d.item_id == "vegetable-soup")
    assert soup.destination == "STAFF_MEAL"
    assert "21:15" in soup.reasons[0]


def test_cold_item_is_not_offered_to_a_recipient_without_cold_chain():
    shelter = recipient("shelter", cold_chain=False, capacity_kg=50)
    bundle = run([item(storage="cold", temp_c=4.0)], [shelter], [window("shelter")])
    assert bundle.decisions[0].destination == "STAFF_MEAL"


def test_unlabelled_allergen_goes_only_to_a_capable_recipient():
    plain = recipient("plain", allergen_capable=False)
    capable = recipient("capable", allergen_capable=True)
    bundle = run(
        [item(allergens=["milk"], sealed_label=False)],
        [plain, capable],
        [window("plain"), window("capable")],
    )
    assert bundle.decisions[0].destination == "DONATE"
    assert bundle.decisions[0].recipient_id == "capable"


def test_capacity_spills_to_the_next_recipient():
    small = recipient("small", capacity_kg=8)
    big = recipient("big", capacity_kg=50)
    bundle = run(
        [item(id="a", qty_kg=6.0, prepared_at="18:00"),
         item(id="b", qty_kg=6.0, prepared_at="18:30")],
        [small, big],
        [window("small", transit=5), window("big", transit=15)],
    )
    got = {d.item_id: d.recipient_id for d in bundle.decisions}
    assert got == {"a": "small", "b": "big"}


def test_arrival_after_the_window_is_not_assigned():
    slow = recipient("slow")
    bundle = run([item(prepared_at="17:30")], [slow], [window("slow", open_in=20, transit=20)])
    # window closes 21:30, van arrives 21:50
    assert bundle.decisions[0].destination == "STAFF_MEAL"


def test_pickup_after_the_close_time_is_not_assigned():
    late = recipient("late")
    bundle = run([item(prepared_at="19:30")], [late], [window("late", open_in=80, close_in=70)])
    assert bundle.decisions[0].destination == "STAFF_MEAL"


def test_staff_meal_is_capped_and_the_rest_is_repurposed():
    bundle = run([item(category="cooked_protein", qty_kg=24.0)], [], [])
    assert bundle.decisions[0].destination == "REPURPOSE"


def test_staff_meal_absorbs_what_fits():
    bundle = run([item(id="a", qty_kg=18.0), item(id="b", qty_kg=6.0)], [], [])
    got = {d.item_id: d.destination for d in bundle.decisions}
    assert got == {"a": "STAFF_MEAL", "b": "REPURPOSE"}


def test_no_human_path_falls_back_to_compost():
    bundle = run([item(category="cut_produce", storage="cold", temp_c=4.0,
                       prepared_at="19:00", qty_kg=2.0, container="open")], [], [])
    assert bundle.decisions[0].destination == "COMPOST"


def test_routes_cover_every_decision(banquet):
    routed = [stop.item_id for r in banquet.routes for stop in r.stops]
    assert sorted(routed) == sorted(d.item_id for d in banquet.decisions)


def test_route_percentages_and_meals(banquet):
    community = next(r for r in banquet.routes if r.recipient_id == "gwangalli-community-kitchen")
    assert community.capacity_used_pct == round(20.2 / 22 * 100, 1)
    assert community.meals == round(20.2 / 0.45, 2)


def test_plans_are_deterministic(engine):
    a = engine.plan("gwangalli-banquet")
    b = engine.plan("gwangalli-banquet")
    assert a.model_dump() == b.model_dump()


def test_stats_agree_with_decisions(banquet):
    assert banquet.stats.items == len(banquet.decisions) == 14
    assert banquet.stats.edible + banquet.stats.blocked == 14
    assert banquet.stats.rules_evaluated == 140
    assert banquet.stats.recipients_used == 3


def test_empty_batch_is_safe(engine):
    from app.impact import summarise
    from app.routing import plan as rp

    bundle = rp([], engine.recipients, [], NOW)
    impact = summarise(bundle.decisions, engine.factors)
    assert impact.surplus_kg == 0
    assert impact.diversion_rate == 0
