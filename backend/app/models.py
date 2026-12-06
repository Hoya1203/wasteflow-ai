"""WasteFlow AI — domain models.

The engine is deliberately boring: every number a judge or a health inspector
sees is produced by an explicit rule or an explicit factor. Nothing is sampled.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Destination = Literal["DONATE", "STAFF_MEAL", "REPURPOSE", "COMPOST", "DISPOSE"]


class Item(BaseModel):
    id: str
    name: str
    category: str
    prepared_at: str
    storage: Literal["hot", "cold", "ambient"]
    temp_c: float
    container: Literal["sealed", "covered", "open"]
    service_style: Literal["kitchen", "open_buffet", "returned_plate"]
    allergens: list[str] = Field(default_factory=list)
    sealed_label: bool = False
    qty_kg: float
    value_krw_per_kg: float
    co2e_factor: float
    note: str | None = None


class Recipient(BaseModel):
    id: str
    name: str
    kind: str
    contact: str
    accepts: list[str]
    capacity_kg: float
    cold_chain: bool
    allergen_capable: bool
    need_servings: int
    vehicle: str
    note: str = ""


class PickupWindow(BaseModel):
    recipient_id: str
    open_in_min: int
    close_in_min: int
    transit_min: int


class Scenario(BaseModel):
    id: str
    title: str
    venue: str
    city: str
    service: str
    now: str
    services_per_week: int = 5
    note: str = ""
    pickup_plan: list[PickupWindow]
    items: list[Item]


class Check(BaseModel):
    rule: str
    title: str
    status: Literal["pass", "warn", "fail", "block"]
    detail: str


class Decision(BaseModel):
    item_id: str
    name: str
    category: str
    qty_kg: float
    destination: Destination
    recipient_id: str | None = None
    recipient_name: str | None = None
    pickup_at: str | None = None
    arrive_by: str | None = None
    safe_until: str
    staff_until: str
    human_safe: bool
    donation_ok: bool
    checks: list[Check]
    reasons: list[str]
    co2e_kg: float
    meals: float
    cost_delta_krw: float
    value_krw: float
    co2e_factor: float = 0.0
    value_krw_per_kg: float = 0.0
    note: str | None = None


class RouteStop(BaseModel):
    item_id: str
    name: str
    qty_kg: float
    destination: Destination


class Route(BaseModel):
    id: str
    kind: Literal["donate", "staff_meal", "repurpose", "compost", "dispose"]
    recipient_id: str | None = None
    recipient_name: str
    contact: str = ""
    vehicle: str = ""
    cold_chain: bool = False
    total_kg: float
    meals: float
    pickup_at: str | None = None
    arrive_by: str | None = None
    capacity_kg: float | None = None
    capacity_used_pct: float | None = None
    stops: list[RouteStop] = Field(default_factory=list)


class ByDestination(BaseModel):
    donate_kg: float = 0.0
    staff_meal_kg: float = 0.0
    repurpose_kg: float = 0.0
    compost_kg: float = 0.0
    dispose_kg: float = 0.0


class Impact(BaseModel):
    surplus_kg: float
    rescued_kg: float
    donated_kg: float
    staff_meal_kg: float
    repurpose_kg: float
    compost_kg: float
    dispose_kg: float
    diversion_rate: float
    donation_rate: float
    meals_rescued: int
    meals_donated: int
    co2e_kg: float
    disposal_cost_avoided_krw: int
    food_value_krw: int
    by_destination: ByDestination
    factors_version: str


class LedgerEntry(BaseModel):
    seq: int
    kind: str
    item_id: str
    destination: str
    qty_kg: float
    recipient_id: str
    payload_hash: str
    prev_hash: str
    hash: str
    ts: str


class Ledger(BaseModel):
    algorithm: str = "sha256"
    entries: list[LedgerEntry]
    root: str
    verified: bool = False


class PlanStats(BaseModel):
    items: int
    edible: int
    blocked: int
    rules_evaluated: int
    recipients_used: int
    capacity_kg: float
    unassigned_kg: float


class PlanResult(BaseModel):
    plan_id: str
    scenario_id: str
    title: str
    venue: str
    city: str
    service: str
    now: str
    note: str
    impact: Impact
    decisions: list[Decision]
    routes: list[Route]
    ledger: Ledger
    stats: PlanStats


class RuleDoc(BaseModel):
    id: str
    title: str
    detail: str
    stage: str
