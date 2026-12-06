# WasteFlow AI

**Kitchen surplus, routed and proven.** A deterministic decision engine that turns the last
ten minutes of a food-service shift into an auditable diversion plan: what can still be
donated, what can only feed staff, what must be composted — and the receipts to prove it.

```bash
20:55  banquet ends, 14 pans left          80.3 kg
21:10  night lead logs the surplus         one call
21:26  community kitchen receives          20.2 kg
21:48  food bank cold dock receives         9.2 kg
21:25  staff meal                            20.0 kg
22:42  licensed processor                   20.2 kg
       ─────────────────────────────────────────────
       edible rescue 60.1 kg · 74.8% · 89 meals donated · 453.5 kg CO2e avoided
```

- `backend/` — FastAPI + Pydantic, deterministic engine, 66 pytest tests
- `web/` — dependency-free ES modules, the same engine in the browser
- `dist/wasteflow.html` — one file, opens from disk, no server, no network
- `docs/` — the GitHub Pages build
- `scripts/deploy_github.sh` — push and publish

> Built solo for **Arbiter Hacks V1 · Theme Track: Rethinking Waste**.
> Demo video: `demo.mp4` (113 s, 1080p, English narration).

## The problem, precisely

The world wasted **1.05 billion tonnes of food in 2022** — 19% of everything available to
consumers. **Food service accounts for 290 million tonnes**, 28% of the total
([UNEP Food Waste Index 2024](https://www.unep.org/resources/publication/food-waste-index-report-2024)).
Korea generates about **14,000 tonnes of food waste a day** and pays roughly
**KRW 150,000 per tonne** to process it ([Ministry of Environment](https://www.korea.kr/news/policyNewsView.do?newsId=148950794)).

Most of that is not a sorting problem. It is a **decision problem**: at 21:10, a closing
supervisor has thirty seconds per pan and no safe way to answer four questions at once —
is it still legal to serve, who can take it, can they get here in time, and can I prove
the answer later? So the pan goes to the bin, and the compost truck is the only winner.

Sorting bins and vision classifiers make throwing things away more efficient.
**WasteFlow attacks the kilogram before it becomes waste.**

## What it does

One scenario is one service's surplus log. The engine runs five stages:

| Stage | What happens | Where |
|---|---|---|
| 1. Intake | Normalise each line: category, prepared time, temperature, container, service style, allergens, kilos | `safety.py` |
| 2. Safety gate | Seven rules decide whether the food may reach a person at all (S1–S7) | `safety.py` |
| 3. Donation gate | Closed container, back-of-house only; allergens and cold chain become matching constraints | `safety.py` |
| 4. Matcher | Earliest-deadline-first assignment against capacity, cold chain, allergen capability and arrival time (S8–S10). Ladder: donate → staff meal (20 kg cap) → repurpose → compost | `routing.py` |
| 5. Ledger | Each disposition hashed with the previous hash; the root is the night's receipt | `ledger.py` |

Every decision carries its full rule trace. Clicking a line in the dashboard shows the
ten evaluations, the temperature and window arithmetic, and the sentence a supervisor
would say out loud: *"9.2 kg is still edible: window to 21:40 (30 min left). Gwangalli
Community Kitchen takes it, 6 min away, arrival 21:26 (14 min to spare)."*

### The ten rules

| # | Rule | Effect |
|---|---|---|
| S1 | Intake validation | quantity, timestamp, not in the future |
| S2 | Temperature control | hot ≥ 57 °C, cold ≤ 5 °C (FDA Food Code limits). Outside → no human destination |
| S3 | No plate returns | food scraped from guest plates never re-enters the food supply |
| S4 | Raw animal window | raw seafood/meat/egg: 2 hours absolute |
| S5 | Hold window | 4 h cooked, 2 h cut/raw, 24 h bakery and dessert; passing it ends donation |
| S6 | Closed container | sealed or covered only; an open pan has an unknown history |
| S7 | Self-service exclusion | open buffet is not donatable |
| S8 | Allergen labelling | undeclared allergens only to a kitchen that handles them |
| S9 | Cold chain | a recipient without refrigeration only gets hot or shelf-stable food |
| S10 | Arrival before the window | pickup + transit must beat the item's deadline |

The ladder is bounded on purpose: **staff meal is capped at 20 kg**, so "feed it to the
staff" cannot become the new bin. If the donation window has closed but the food is still
above 57 °C, a staff meal is the honest answer; if it is cold and past its window, it is not.

## Impact accounting

Baseline: every surplus kilogram goes to the licensed processor (KRW 150/kg, 0.72 kg CO2e/kg).
Credits are explicit and configurable in `data/factors.json`:

| Destination | CO2e avoided | Cost avoided |
|---|---|---|
| Donate | production factor + processing − 0.05 kg transport | 150 − 45 KRW/kg |
| Staff meal | production factor + processing | 150 KRW/kg |
| Repurpose | 0.8 × production + 0.7 × processing | 105 KRW/kg |
| Compost | processing − 0.18 kg CO2e | 90 KRW/kg |

Meals use 450 g per serving. Food value is wholesale value per line, reported separately
and **not** added to cash savings. Production factors are per-item mid-range literature
values (Poore & Nemecek 2018 range), documented in the catalog so a city can replace them.

## Quick start

```bash
# API + tests
python3 -m pip install -r backend/requirements.txt
cd backend && python3 -m pytest -q            # 66 passed
python3 -m uvicorn app.main:app --reload --port 8001

# dashboard (static, no build)
cd web && python3 -m http.server 8000         # http://localhost:8000

# single file
python3 scripts/build_single_file.py           # dist/wasteflow.html
```

API contract:

```
GET  /health                    engine, version, rule count
GET  /api/scenarios             three kitchen profiles
GET  /api/recipients            partner capacities and constraints
GET  /api/rules                 ten rules + factors with references
POST /api/plan                  { scenario_id, now? } -> full plan
GET  /api/plan/{plan_id}        stored plan
POST /api/verify                recompute the hash chain
```

The plan is deterministic: the same scenario and clock produce byte-identical output,
including the ledger root. `now` can be overridden to replay a service.

## One engine, two runtimes

`web/assets/engine.js` is a line-for-line mirror of the Python modules. `scripts/check_web_parity.py`
runs it in an embedded QuickJS runtime and diffs every decision, every impact total, every
route total and the **ledger root** against expectations exported from Python:

```
ok   donga-campus-lunch: 88 kg, 80.1% diverted, 232.6 kg CO2e, root c658761e62f2
ok   gwangalli-banquet: 80.3 kg, 74.8% diverted, 453.5 kg CO2e, root 89d4bd69bbec
ok   haemaji-night-market: 48.9 kg, 74.4% diverted, 145.7 kg CO2e, root 4173370a377b
parity: PASS
```

`scripts/verify_build.py` opens `dist/wasteflow.html` from `file://` and checks the same
numbers, so the offline demo is not a screenshot.

## Repository

```
backend/app/        models, safety gate, routing, impact, ledger, engine, FastAPI app
backend/tests/      66 tests: safety, routing, impact, ledger, API
data/               3 scenarios, 4 partners, factors with 4 citations
web/                index.html + styles.css + data.js + engine.js + app.js
scripts/            export, parity, build, publish, deploy, screenshots, video, verify
docs/               GitHub Pages build
dist/               wasteflow.html (single file)
demo_assets/        real 1920x1080 screenshots used in the video
```

## Honesty notes

- Partner names, capacities and pickup windows are **illustrative demo data**, not signed
  agreements. The engine is the contribution; the partners are a configuration file.
- The season projection (7.2 t rescued, 16,080 meals, 54.4 t CO2e over 20 weeks) assumes
  the same surplus profile at every service. It is labelled a projection in the UI.
- Emission factors are mid-range literature values, not measurements. Every one is a named
  parameter so a pilot can replace it with local figures.
- Food-safety rules are conservative and cite their anchors, but this is not legal advice:
  a real deployment needs the local regulator and the recipient's own HACCP plan in the loop.

## What a pilot would measure

Primary: **edible rescue rate** — kilograms donated or served to staff ÷ kilograms of
edible surplus, weighed at the pan. Secondary: meals served, kg CO2e avoided, disposal cost
avoided, and safety incidents (target: zero). The ledger is the measurement instrument:
every receipt is a row a human can audit.

## License

MIT. See `LICENSE`.
