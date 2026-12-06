from __future__ import annotations

import pytest
from app.models import Item
from app.safety import evaluate, fmt_minutes, prep_minutes

NOW = 21 * 60 + 10  # 21:10


def item(**overrides) -> Item:
    base = dict(
        id="x", name="Test item", category="cooked_protein", prepared_at="18:00",
        storage="hot", temp_c=62.0, container="sealed", service_style="kitchen",
        allergens=[], sealed_label=True, qty_kg=5.0, value_krw_per_kg=10000,
        co2e_factor=5.0,
    )
    base.update(overrides)
    return Item(**base)


def by_rule(verdict, rule):
    return next(c for c in verdict.checks if c.rule == rule)


def test_hot_item_inside_window_is_donatable():
    v = evaluate(item(), NOW)
    assert v.human_safe and v.donation_ok
    assert v.safe_until == 22 * 60
    assert by_rule(v, "S2.temp").status == "pass"


def test_hot_item_below_limit_blocks_every_human_use():
    v = evaluate(item(temp_c=54.0), NOW)
    assert not v.human_safe and not v.donation_ok
    assert by_rule(v, "S2.temp").status == "block"
    assert "S2.temp" in v.blockers


def test_cold_item_above_limit_blocks_every_human_use():
    v = evaluate(item(storage="cold", temp_c=5.5), NOW)
    assert not v.human_safe
    assert by_rule(v, "S2.temp").status == "block"


def test_returned_plates_never_human():
    v = evaluate(item(service_style="returned_plate"), NOW)
    assert not v.human_safe
    assert "S3.returned" in v.blockers


def test_raw_seafood_past_two_hours_blocks():
    v = evaluate(item(category="raw_seafood", storage="cold", temp_c=4.0, prepared_at="17:20"), NOW)
    assert not v.human_safe
    assert "S4.raw" in v.blockers


def test_raw_seafood_within_window_passes():
    v = evaluate(item(category="raw_seafood", storage="cold", temp_c=4.0, prepared_at="19:45"), NOW)
    assert v.human_safe and v.donation_ok


def test_cooked_window_expired_still_feeds_staff_while_hot():
    v = evaluate(item(prepared_at="17:00"), NOW)
    assert v.human_safe            # still above 57 C and inside 6 h
    assert not v.donation_ok
    assert by_rule(v, "S5.window").status == "fail"
    assert v.staff_until == 23 * 60


def test_hot_item_past_six_hours_is_not_human_food():
    v = evaluate(item(prepared_at="14:30"), NOW)
    assert not v.human_safe


def test_cold_item_past_its_window_is_not_human_food():
    v = evaluate(item(storage="cold", temp_c=4.0, category="cut_produce",
                      prepared_at="18:30"), NOW)
    assert not v.human_safe
    assert "S5.window" in v.blockers


def test_open_container_blocks_donation_not_staff_meal():
    v = evaluate(item(container="open"), NOW)
    assert v.human_safe and not v.donation_ok
    assert by_rule(v, "S6.container").status == "fail"


def test_open_buffet_blocks_donation():
    v = evaluate(item(service_style="open_buffet"), NOW)
    assert v.human_safe and not v.donation_ok
    assert by_rule(v, "S7.service").status == "fail"


def test_unlabelled_allergen_is_a_routing_warning():
    v = evaluate(item(sealed_label=False, allergens=["milk"]), NOW)
    assert by_rule(v, "S8.allergen").status == "warn"
    assert v.donation_ok  # a capable recipient may still take it


def test_zero_quantity_blocks_intake():
    v = evaluate(item(qty_kg=0.0), NOW)
    assert not v.human_safe
    assert "S1.intake" in v.blockers


def test_every_item_carries_all_ten_rules():
    v = evaluate(item(), NOW)
    assert [c.rule for c in v.checks] == [
        "S1.intake", "S2.temp", "S3.returned", "S4.raw", "S5.window",
        "S6.container", "S7.service", "S8.allergen", "S9.cold_chain", "S10.transport",
    ]


@pytest.mark.parametrize("minutes,expected", [
    (0, "00:00"), (90, "01:30"), (1439, "23:59"), (1440, "00:00+1"), (1500, "01:00+1"),
])
def test_time_format_crosses_midnight(minutes, expected):
    assert fmt_minutes(minutes) == expected


def test_prep_time_just_after_midnight_is_previous_day():
    assert prep_minutes("23:40", 20) == -20
    assert prep_minutes("18:00", 20) == 18 * 60 - 1440
    assert prep_minutes("23:40", 23 * 60 + 50) == 23 * 60 + 40
