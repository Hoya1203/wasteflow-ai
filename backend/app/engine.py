"""Orchestration: scenario in, auditable diversion plan out."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import ledger as ledger_mod
from .impact import Factors, attach, q, summarise
from .models import PlanResult, PlanStats, Recipient, Scenario
from .routing import plan as route_plan
from .safety import RULE_DOCS, parse_iso_minutes


class WasteFlowEngine:
    def __init__(self, data_dir: Path | None = None) -> None:
        root = Path(data_dir) if data_dir else Path(__file__).resolve().parents[2] / "data"
        self.data_dir = root
        factors_raw = json.loads((root / "factors.json").read_text(encoding="utf-8"))
        self.factors = Factors(version=factors_raw["version"], **{
            k: factors_raw[k] for k in (
                "processing_co2e_kg_per_kg", "processing_cost_krw_per_kg",
                "donation_transport_co2e_kg_per_kg", "donation_logistics_krw_per_kg",
                "compost_co2e_kg_per_kg", "compost_cost_krw_per_kg", "meals_kg_per_meal")
        })
        recipients_raw = json.loads((root / "recipients.json").read_text(encoding="utf-8"))
        self.recipients = [Recipient(**r) for r in recipients_raw["recipients"]]
        self.scenarios = {}
        for path in sorted((root / "scenarios").glob("*.json")):
            scenario = Scenario(**json.loads(path.read_text(encoding="utf-8")))
            self.scenarios[scenario.id] = scenario
        self.plans: dict[str, PlanResult] = {}

    # ------------------------------------------------------------------ reads
    def scenario_list(self) -> list[dict]:
        return [{
            "id": s.id, "title": s.title, "venue": s.venue, "city": s.city,
            "service": s.service, "now": s.now, "services_per_week": s.services_per_week,
            "items": len(s.items), "surplus_kg": q(sum(i.qty_kg for i in s.items), 3),
            "note": s.note,
        } for s in self.scenarios.values()]

    def rules(self) -> list[dict]:
        return [{"id": rid, "title": title, "detail": detail, "stage": stage, "summary": short}
                for rid, title, short, stage, detail in RULE_DOCS]

    # ------------------------------------------------------------------- plan
    def plan(self, scenario_id: str, now: str | None = None) -> PlanResult:
        if scenario_id not in self.scenarios:
            raise KeyError(scenario_id)
        scenario = self.scenarios[scenario_id]
        now_iso = now or scenario.now
        now_min = parse_iso_minutes(now_iso)

        bundle = route_plan(scenario.items, self.recipients, scenario.pickup_plan, now_min)
        items_by_id = {i.id: i for i in scenario.items}
        attach(bundle.decisions, items_by_id, self.factors)
        impact = summarise(bundle.decisions, self.factors)
        ledger = ledger_mod.build(bundle.decisions, now_iso)
        plan_id = "wf-" + hashlib.sha256(f"{scenario_id}|{now_iso}".encode()).hexdigest()[:10]

        stats = PlanStats(
            items=len(scenario.items),
            edible=sum(1 for d in bundle.decisions if d.human_safe),
            blocked=sum(1 for d in bundle.decisions if not d.human_safe),
            rules_evaluated=sum(len(d.checks) for d in bundle.decisions),
            recipients_used=sum(1 for r in bundle.routes if r.kind == "donate"),
            capacity_kg=bundle.capacity_kg,
            unassigned_kg=bundle.unassigned_kg,
        )
        result = PlanResult(
            plan_id=plan_id, scenario_id=scenario.id, title=scenario.title,
            venue=scenario.venue, city=scenario.city, service=scenario.service,
            now=now_iso, note=scenario.note, impact=impact,
            decisions=bundle.decisions, routes=bundle.routes, ledger=ledger, stats=stats,
        )
        self.plans[plan_id] = result
        return result
