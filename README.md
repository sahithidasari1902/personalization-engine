# Ecommerce personalization rules engine

Classifies a shopper's session into one of five behavioral states —
**browser, comparer, discount seeker, cart abandoner, loyal customer**
— and returns evidence, a confidence score, and a concrete recommended
nudge for that specific session. Built for Option C of the assignment.

Two things are shipped:

1. **`engine/`** — a Python pipeline: mock event-stream generator →
   deterministic feature extraction → rule-based scoring → LLM
   judgment layer. Run it from `cli.py`.
2. **`simulator.html`** — a standalone browser simulator. Drag sliders
   to change a session's signals and watch the rule-engine scores
   re-rank in real time, then click "Classify with Claude" for a
   narrated verdict, confidence, and nudge (the bonus "simulator"
   requirement).

## Why a hybrid rules + LLM design, not "just ask an LLM"

Session classification has a modal case and a margin case. For the
modal case — someone who added to cart, started checkout, then fired
an exit-intent signal — a hand-written rule confidently and cheaply
gets the right answer, and a human can audit exactly why (every rule
carries its own evidence string, see `engine/rules.py`). Sending every
session straight to an LLM would mean paying for judgment you don't
need, and losing the auditability a rules layer gives for free.

The margin case is where an LLM earns its keep: a lapsed loyal
customer who's also coupon-hunting, or a comparer one click from
becoming a cart abandoner. Rather than let the LLM read raw
clickstream events and reason freely (expensive, harder to audit, and
prone to inventing plausible-sounding but unverifiable claims), it's
only ever shown the **pre-computed features and rule scores** and
asked to do a narrow job: pick the best-fit state, note a genuine
secondary state if the session really is mixed, calibrate confidence
from the score margin (not just magnitude), and choose one concrete
nudge. This keeps the LLM's job bounded and its output traceable back
to specific evidence lines. If no API key is available, the pipeline
falls back to a deterministic argmax over rule scores so it still
produces a usable answer end to end (see `_fallback_classification` in
`engine/llm_classifier.py`).

## Architecture

```
raw event stream (Segment/GA4/Shopify-shaped JSON)
        │  engine/events.py — schema + mock generator
        ▼
extracted features (page_views, dwell time, cart state, coupon
attempts, checkout step, purchase history, ...)
        │  engine/features.py
        ▼
per-state rule scores + evidence strings
        │  engine/rules.py  (5 states × hand-written heuristics)
        ▼
LLM judgment layer: final state, confidence, secondary state,
evidence narrative, recommended action
        │  engine/llm_classifier.py  (falls back to rule argmax offline)
        ▼
report dict  →  engine/pipeline.py::classify_session()
```

## Running it

```bash
cd personalization-engine
pip install -r requirements.txt   # stdlib only, kept for clarity — no deps needed
python cli.py                     # rule-fallback mode
ANTHROPIC_API_KEY=sk-ant-... python cli.py --json   # LLM mode, writes last_run.json
python -m pytest tests/ -q        # 4 tests covering feature extraction + rule accuracy
```

`cli.py` generates one session per archetype (seeded, so it's
reproducible), runs the full pipeline, and prints a report. With the
rule fallback it currently classifies 5/5 generated archetypes
correctly against their own generator ground truth — a useful sanity
check that the deterministic layer is sound before layering the LLM on
top for the harder, mixed-signal cases it's actually meant for.

**`simulator.html`** — just open the file in a browser. Paste an
Anthropic API key into the field (used only for the direct
`fetch()` call to `api.anthropic.com` from that tab; nothing is sent
anywhere else) to enable the "Classify with Claude" button. Every
slider/toggle updates the rule-score bars immediately, with no network
call — the LLM call is only made on demand, since it's the one part of
the loop that costs money and latency.

## State catalog and default actions

| State | Signature evidence | Default action |
|---|---|---|
| Browser | wide, shallow product views, no cart activity | Bestsellers / editorial content, low-friction email capture |
| Comparer | narrow set of SKUs revisited, long dwell, reviews/specs scrolled | Comparison table, trust signals, live chat |
| Discount seeker | coupon-channel referrer, repeated failed coupon attempts | One real, time-boxed offer — not stacked discounts |
| Cart abandoner | cart add + checkout start, no purchase, exit-intent | Exit-intent offer + abandoned-cart sequence |
| Loyal customer | 3+ past orders, recent order history, fast low-deliberation path | Fast-track checkout, loyalty perks, no blanket discount |

## Extending this

- **New state**: add an entry to `STATE_DEFINITIONS` in `rules.py`,
  write its heuristics in `score_states`, add it to `STATE_DEFS` in
  `simulator.html` for parity.
- **Real event source**: swap `engine/events.py`'s mock generator for
  a real Segment/GA4/Shopify webhook consumer — `extract_features()`
  only assumes the event shape documented at the top of `events.py`.
- **Model swap**: `engine/llm_classifier.py` isolates the API call
  behind one function (`classify`); swapping models or providers means
  editing one file.

## Known simplifications (given the scope of this exercise)

- The mock generator produces one archetype-shaped stream at a time
  rather than pulling from a real warehouse; it's deliberately noisy
  (random dwell times, extra page views, varied coupon codes) so the
  classifier is doing real work, not reading a label.
- `simulator.html` exposes pre-aggregated features directly (sliders
  for "unique products viewed", etc.) rather than raw events, since
  simulating a full clickstream via UI controls would add interaction
  cost without adding judgment-testing value — the rules/LLM logic
  it exercises is identical to the Python pipeline.
- Five states covers the assignment's brief; a production version
  would likely add "high-intent new visitor" and "at-risk churn" as
  distinct from today's five.
