# Devpost submission — WasteFlow AI

**Track:** Theme Track · Rethinking Waste
**Team:** solo (Juho Lee, @Hoya1203)
**Deadline:** 2026-12-20 21:00 PST / 2026-12-21 14:00 KST

---

## Title

WasteFlow AI

## Elevator pitch (≤200 characters)

WasteFlow decides, in one call, which surplus pans can still be donated, which can only
feed staff, and what must be composted — then seals a hash-chained receipt for every
kilogram.

## Tagline

Kitchen surplus, routed and proven.

---

## About the project

### Inspiration

I am a computer science and finance student in Busan. The finance half taught me that a
number nobody can audit is not a number; the local half is that Busan, like every city,
throws away food it could have given away. When I looked at why, the answer was not a
missing bin or a missing app. A closing supervisor at 21:10 has thirty seconds per pan and
must answer four questions at once: is it still legal to serve, who can take it, can they
get here in time, and can I prove the answer later? Nobody can do that consistently, so the
pan goes to compost — and the compost truck is the only winner.

Sorting bins and vision classifiers make throwing things away more efficient. They do not
save a kilogram. WasteFlow is built for the thirty seconds before the bin.

### What it does

You give it one service's surplus log: fourteen lines with a category, a preparation time,
a holding temperature, a container type, allergens and a weight. In one call it returns:

- **A disposition for every line** — Donate, Staff meal, Repurpose, Compost or Dispose —
  with the full rule trace: ten evaluations, the temperature margin, the window arithmetic,
  and a one-sentence explanation a supervisor can say out loud.
- **A pickup plan** — which partner takes which pans, at what time, arriving before which
  deadline, against capacity, cold chain and allergen capability.
- **An impact account** — kilograms diverted, meals, CO2e avoided, disposal cost avoided and
  the wholesale value redirected, each from a named factor.
- **A hash-chained ledger** — every disposition sealed with the previous hash. Change one
  kilogram and the chain breaks; that is the point.

For the demo banquet at 21:10: 80.3 kg of surplus, 60.1 kg still edible (74.8%), 40.1 kg
donated to three partners (89 meals), 20.0 kg to the staff meal, 20.2 kg composted,
453.5 kg CO2e and KRW 715,400 of food value redirected.

The theme is not a label on the front. **Food safety is the hard part of rescuing food**, so
safety is the engine: temperature limits, plate returns, raw-animal windows, open
self-service exclusion, allergen capability, cold chain and arrival time are the code, and
the donation ladder is what remains after they speak.

### How we built it

- **Python engine** — FastAPI + Pydantic. `safety.py` implements rules S1–S10 with the
  real-world anchors (FDA Food Code hot/cold holding, 2 h and 4 h time-as-control limits).
  `routing.py` is an earliest-deadline-first matcher over capacity, cold chain, allergens
  and arrival, with a deliberately capped staff-meal step so "feed it to staff" cannot
  become the new bin. `impact.py` converts kilograms into meals, CO2e and money from
  explicit factors. `ledger.py` builds the hash chain.
- **Browser mirror** — the dashboard is dependency-free ES modules with a line-for-line
  port of the same engine. It runs from a single HTML file with no server and no network.
- **Parity as a test** — `scripts/check_web_parity.py` runs the browser engine in QuickJS
  and diffs every decision, every total and the ledger root against Python. Both runtimes
  produce the same root hash; the closing card in the video is that output.
- **66 pytest tests** across safety boundaries, capacity spill, cold-chain and allergen
  rejection, impact formulas, tamper detection and the API contract.
- **Real demo footage** — Playwright drives the running dashboard at 1920×1080; the video
  is assembled from those screenshots with synthesized narration, not a mockup.

### Challenges we ran into

- **Two runtimes, one truth.** Rounding and time are where ports die. We fixed a shared
  half-away-from-zero rounding function and read minutes from the scenario string rather
  than a `Date`, then made the ledger root the parity assertion — if the two engines
  disagree by a gram, the root differs.
- **Hot food is not expired food.** A hot-held pan at 63 °C is safe to eat; what expires is
  the ability to cool, label and move it. Modelling donation and staff meal as different
  gates (rather than one "edible" flag) was the design correction that made the output
  believable.
- **The escape hatch.** Early versions sent every unassignable kilogram to "staff meal",
  which looked green and meant nothing. Capping it at 20 kg forced the ladder — repurpose
  or compost — to be honest.
- **Making the decision legible.** A score would not survive a health inspector. The unit
  of output had to be a rule trace and a sentence, not a number.

### Accomplishments we're proud of

- A deterministic engine that is **byte-identical** in Python and JavaScript, proven by a
  shared ledger root across three scenarios.
- A safety model that produces the uncomfortable answers correctly: sushi blocked after
  3 h 50 min, open buffet kimchi blocked from donation, soup that misses every pickup and
  becomes a staff meal, beef going to the shelter because it is hot and the shelter has no
  fridge.
- A dashboard that a judge can click: every line explains itself, every route shows its
  capacity, every receipt shows its hash — and a "test tamper" button that breaks the chain
  on purpose.
- A single HTML file that opens from disk and still matches the server engine.

### What we learned

- In food rescue, **the constraint is trust, not transport**. The engine spends most of its
  rules on what must *not* be donated.
- Auditability is a product feature. The ledger changed how the impact numbers feel: they
  stop being estimates and become receipts.
- A hackathon demo should be generated from the product. The screenshots, the numbers and
  the video all come out of the same run.

### What's next

- **Pilot in one kitchen for four weeks** with a two-week weighed baseline, then compare
  edible rescue rate and safety incidents. The ledger is already the measurement instrument.
- **Localise the factors and partners** — the model is a configuration file, not a rewrite.
- **Intake adapters** for POS exports and spreadsheet templates, so the night lead does not
  retype the log.
- **Recipient-side confirmation** (a signed pickup with weight and temperature), closing the
  loop from pan to plate.
- **Multi-site monthly Merkle root** for ESG reporting.

---

## Theme Track: the specific waste problem and how we'd measure it

**Problem and measurement.** We target one narrow, high-value stream: **edible prepared food
left at the end of service in commercial and institutional kitchens** — the pans that are
still safe but get composted because a closing supervisor cannot decide, in thirty seconds,
whether they may be donated, who can collect them before their time-temperature window
closes, and how to prove the decision afterwards. The intervention is a deterministic
safety-and-routing decision with a tamper-evident receipt, not a better bin. We would
measure it in a four-week pilot in one Busan hotel banquet kitchen (about six services a
week), with a two-week weighed baseline before switching the tool on. The primary metric is
**edible rescue rate**: kilograms donated or served to staff divided by kilograms of edible
surplus, weighed at the pan at close; secondary metrics are meals served (450 g per meal),
kg CO2e avoided against the licensed-processor baseline, disposal cost avoided, and
**safety incidents, with a target of zero**. Each service produces a ledger of receipts, so
the weekly number is auditable rather than self-reported. We would call the pilot a success
if edible rescue rises by at least 30% over baseline (from roughly 25% to 55%+ of edible
surplus) with no safety incident, and we would publish the per-service ledger alongside the
result. The demo's 74.8% rescue on an 80.3 kg banquet is the modelled upper bound of that
metric, not a field result.

---

## Built with

`python` · `fastapi` · `pydantic` · `pytest` · `javascript` · `html5` · `css` · `playwright` ·
`ffmpeg` · `edge-tts` · `github-pages`

## Try it out

- **Source:** https://github.com/Hoya1203/wasteflow-ai
- **Live dashboard:** https://hoya1203.github.io/wasteflow-ai/
- **Demo video:** _to be filled after YouTube upload_ (113 s, 1080p)
- **Single-file demo:** `dist/wasteflow.html` in the repository — opens from disk, no server

## Submission checklist

- [ ] Public repository exists and contains `README.md`, `LICENSE`, `backend/`, `web/`, `dist/`
- [ ] Demo video uploaded to YouTube (unlisted is fine) and linked above — 2 to 3 minutes max
- [ ] Written description pasted into Devpost (this file, minus the checklist)
- [ ] Theme Track paragraph pasted into the Theme Track field
- [ ] Track selected: **Theme Track — Rethinking Waste** (only one track may be submitted)
- [ ] Screenshots uploaded: `demo_assets/plan.png`, `demo_assets/routes.png`,
      `demo_assets/impact.png`, `demo_assets/ledger-broken.png`
- [ ] Source zip uploaded if the form asks for a file (`downloads/arbiter-wasteflow-source.zip`)
- [ ] Submitted before **2026-12-20 21:00 PST / 2026-12-21 14:00 KST**
