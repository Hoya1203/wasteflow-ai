# Architecture

WasteFlow is deliberately small. The interesting part is not the stack; it is the
separation between **rules that decide**, **a matcher that assigns**, **an accounting layer
that quantifies**, and **a ledger that proves**. Each layer is pure and testable, and the
same code runs on a server and in a browser tab.

```
                      ┌──────────────────────────── one service ────────────────────────────┐
 surplus log  ──────► │ intake ─► safety gate ─┬─► donation gate ─► matcher ─► ladder       │
 (14 items)           │  (S1)     (S2–S4)      │   (S5–S7)          (S8–S10)   (bounded)    │
                      │                        └─► blocked ─────────────────────► compost    │
                      │                                                                     │
                      │  decisions ─► impact accounting ─► hash-chained ledger ─► receipts  │
                      └─────────────────────────────────────────────────────────────────────┘
```

## Modules

| File | Responsibility | Pure? |
|---|---|---|
| `backend/app/models.py` | Pydantic contracts for items, recipients, scenarios, decisions, routes, impact, ledger | yes |
| `backend/app/safety.py` | Rules S1–S10, time arithmetic, human-safety and donation eligibility | yes |
| `backend/app/routing.py` | Disposition ladder and earliest-deadline recipient matcher | yes |
| `backend/app/impact.py` | Per-item impact, totals, shared rounding | yes |
| `backend/app/ledger.py` | Canonical payloads, SHA-256 chain, verification | yes |
| `backend/app/engine.py` | Loads data, orchestrates, stores plans | I/O at the edges |
| `backend/app/main.py` | FastAPI surface | I/O |

No module reads the clock, the network, or a random source. Time enters as
`Scenario.now` (an ISO-8601 string with an offset); everything else is arithmetic. That is
what makes the demo reproducible and the ledger root comparable between runtimes.

## Determinism

Three details make Python and JavaScript agree bit for bit:

1. **Rounding.** `impact.q(value, digits)` is `floor(x · 10ⁿ + 0.5) / 10ⁿ` in both
   languages — half away from zero, never Python's banker's rounding.
2. **Time.** Minutes since local midnight are read from the scenario string
   (`iso[11:16]`), not from a `Date` object, so the browser's timezone cannot shift a
   window. Cross-midnight times render as `15:00+1`.
3. **Ordering.** Donation candidates sort by `(safe_until, item_id)`; staff candidates by
   `(staff_until, safe_until, item_id)`; recipients by `(transit, -need, id)`. Every sort
   is total, so ties never depend on hash order.

`scripts/check_web_parity.py` compares decisions, impact totals, route totals, stats and
the ledger root across all three scenarios. It also self-tests SHA-256 against the standard
`"abc"` and empty-string vectors.

## The safety gate

`safety.evaluate(item, now)` returns a verdict with a check for each rule and three
derived facts:

- `safe_until` — end of the donation window (`prep + category window`)
- `staff_until` — end of any human use (`prep + 6 h` for hot food, window otherwise)
- `human_safe`, `donation_ok`

Status semantics matter:

| Status | Meaning |
|---|---|
| `pass` | rule satisfied |
| `warn` | satisfied, but constrains routing (allergen label, cold chain, arrival) |
| `fail` | donation impossible, on-site human use may still be possible |
| `block` | no human destination at all |

Hot food is the subtle case. A hot-held pan at ≥ 57 °C is safe to eat; what expires is the
ability to **cool it, label it and move it** before the four-hour mark. So a soup whose
window closed at 21:15 can still be a staff meal at 21:25, while cold cut fruit past its
two-hour window cannot be served at all.

## The matcher

For each donation-eligible item, in earliest-deadline order, candidate partners are
filtered by:

1. category accepted,
2. remaining capacity ≥ item weight,
3. cold chain if the item is cold,
4. allergen capability if the label is missing,
5. pickup inside the partner's receiving hours,
6. `pickup + transit ≤ safe_until`.

The best remaining candidate is `(shortest transit, highest need, id)`. Capacity is
deducted as items are placed, so a small community kitchen fills first and overflow goes to
the larger food bank. If nothing fits, the ladder continues — no partial splits, no
silent dropping.

The 20 kg staff-meal cap is a design decision, not a limitation: without it, "staff meal"
absorbs every unassignable kilogram and the ladder stops being a decisions ladder.

## Impact

`impact.item_impact` returns `(co2e, meals, cost, value)` for one decision; `summarise`
aggregates with the same rounding. The baseline is always "all surplus to the licensed
processor", so:
- donation earns the food's production emissions **plus** processing avoided, **minus** the
  van;
- compost earns only the processing difference;
- disposal earns nothing.

Food value is reported separately, never added to cash savings.

## Ledger

Each receipt is:

```
payload = "{seq}|{kind}|{item_id}|{destination}|{qty:.3f}|{recipient_id or '-'}|{iso_time}"
hash    = SHA-256("{prev_hash}|{payload}")
```

The chain starts at 64 zeros and ends with a `plan.seal` entry carrying total kilograms.
Verification recomputes every payload and hash. One altered kilogram, destination or order
breaks the chain and the UI says where. The format is intentionally human-readable so an
auditor can rebuild it with `sha256sum` and a spreadsheet.

## API

`PlanResult` is the single response type:

```
plan_id, scenario_id, title, venue, city, service, now, note
impact{...}
decisions[14]{item, destination, recipient, pickup, arrival, checks[10], reasons, co2e, meals, ...}
routes[5]{kind, recipient, stops[], total_kg, pickup, arrival, capacity_used_pct}
ledger{entries[15], root, verified}
stats{items, edible, blocked, rules_evaluated, recipients_used, capacity_kg, unassigned_kg}
```

Plans are stored in memory keyed by `plan_id = "wf-" + sha256(scenario|now)[:10]`, so the
same input yields the same id and a page can be refreshed or shared.

## Extension points

- **Local factors** — replace `data/factors.json`; every number in the UI follows.
- **Partner onboarding** — `data/recipients.json` plus a `pickup_plan` in a scenario.
- **New categories** — add a window to `WINDOW_MIN` in both runtimes (parity test will
  catch a mismatch).
- **POS / spreadsheet intake** — the API takes a scenario object; a CSV adapter only needs
  to emit items.
- **Multi-site reporting** — the ledger entries are self-contained; concatenate per-site
  chains into a monthly Merkle root.

## Failure modes considered

| Failure | Behaviour |
|---|---|
| Unknown recipient in a pickup plan | ignored, not crashed |
| Item with zero or negative weight | `DISPOSE` with an intake block |
| No feasible partner | ladder continues to staff / repurpose / compost |
| Clock override in the past | windows close, more food composted — honest output |
| Browser without network | single-file build still runs; no fetch anywhere |
| Tampered ledger | `verify()` returns false and names the first broken receipt |

## Privacy and security

No accounts, no personal data, no telemetry. The API accepts a surplus log and returns a
plan; partner contacts are organisation-level. The demo build makes no network requests at
all, which is also why it works from a USB stick in a kitchen office.

## Testing strategy

- `test_safety.py` — one test per rule plus boundary times, temperature edges and
  midnight formatting.
- `test_routing.py` — capacity spill, cold-chain and allergen rejection, pickup and
  arrival deadlines, staff cap, mass conservation, determinism.
- `test_impact.py` — hand-computed credits for each destination, totals, rounding.
- `test_ledger.py` — chain linkage, tamper detection (quantity, destination, dropped
  entry), reproducible root.
- `test_api.py` — contract, 404s, verification endpoint, OpenAPI.
- `check_web_parity.py` — cross-runtime equivalence, including SHA-256 vectors.
- `verify_build.py` — the offline single file renders and matches Python.
