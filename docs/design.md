# Design: tiered matching with cost-aware escalation

Cascade Reconciliation matches bank lines to ledger entries in tiers. The cheapest, most certain method goes first; each later tier only sees what the earlier ones couldn't settle. A person sees only what's left, with the best candidates attached.

> **Rules first. Models only on the leftovers. A person only for what's genuinely unclear.**

The design follows published industry practice. Oracle's reconciliation guidance runs the most precise rules first and offers a "No Ambiguous" mode that refuses to pick between equal candidates; SAP runs machine learning only after its rules, and auto-clears only above a confidence threshold; Stripe describes the same layered funnel ending in a review queue. What's new here is a cheap **decision model** between the rules and the LLM, with cost and latency measured at every tier.

## Components

```mermaid
flowchart TD
    IN["Bank CSV + Ledger CSV<br/>+ funnel config"] --> N["Normalize<br/>mapping, dates, signs, text"]

    subgraph RULES["Tier 1: deterministic rules"]
        direction TB
        R1["Reference ID"] --> R2["Exact"] --> R3["Fuzzy + tie-break"] --> R4["Combination"]
    end

    N --> R1
    R4 -- "can't prove" --> SL["Shortlist<br/>candidates already agree on amount<br/>largest amounts first, within budget"]
    SL --> D["Tier 2: decision model<br/>picks an option or none, with a probability"]
    D -- "below threshold" --> M["Tier 3: LLM<br/>picks an option or none, with confidence"]
    M -- "not sure" --> Q["Tier 4: a person<br/>suggestions with reasons, exception buckets"]
    R4 -- "no shortlist" --> Q

    RULES -- "proved" --> OUT["Outputs<br/>matches with tier, confidence, reason<br/>exceptions, usage and cost, report"]
    D -- "confident" --> OUT
    M -- "confident" --> OUT
    Q -- "decided" --> OUT

    Q -. "decisions" .-> LOOP["Learning loop (designed)<br/>learned rules, examples, thresholds"]
    LOOP -.-> RULES
    LOOP -.-> D
    LOOP -.-> M
```

Dashed arrows are the planned learning loop. The loop is described in [learning-loop.md](learning-loop.md).

## The tiers

### Tier 1: deterministic rules

Each rule settles only what it can prove, and passes everything else down. Defaults below; every number is configurable in the funnel config's `rules` block.

| Layer | Matches when | Confidence |
|---|---|---|
| Reference ID | Same reference number and same amount on both sides | 100 |
| Exact | Same amount, bank posts 0–5 days after the book entry, and it's the only candidate in both directions | 95 |
| Fuzzy | Weighted score (amount 50%, date 20%, description 30%) of at least 90, beating the runner-up by 10 or more, **amounts equal** | the score |
| Fuzzy tie-break | Several same-amount candidates, but the description clearly points to one (at least 50% similar, 30 points ahead of every rival, checked both ways) | 85 |
| Combination | One line equals the sum of 2–5 lines on the other side, searched in 3-day bands, only one such group exists, a chance match is under 1% likely, and the group isn't built from repeated or all-round amounts | 90 |

Anything a rule can't prove becomes a **suggestion** for a person (or a later tier), never a guess.

The three safety rules that matter most, learned the hard way on the synthetic data:

- **Different amounts are never matched automatically,** however alike the text. In a busy month the same vendor bills $412.10 and $412.62.
- **Look-alikes need evidence beyond amount and date.** Members on the same $99 plan are only matched when the bank text names the payer and the rivals' text doesn't. Two "MOBILE DEPOSIT" lines for $99 go to a person.
- **Sums built from weak amounts aren't proof.** $3,581.77 + $900 + $900 happening to equal a mistyped $5,381.77 is a coincidence, not a deposit. Groups that rely on repeated or all-round amounts are suggested, never matched.

### The shortlist: models never do arithmetic

Models only see open bank lines whose candidate ledger entries **already agree on amount** (or exact-sum groups the rules found). Swapped digits, fees and unknown charges never reach a model. The model's only job is the judgment the rules can't make: *which of these same-amount entries is this?* For example, it might link `GRNWY SVCS*7Q2` to "Greenway Facilities".

Each option carries the **evidence** found for it, spelled out in plain words: a payee name with its vowels dropped inside run-together bank text ("bank text 'ULN' is 'Uline' with the vowels dropped"), a shared reference, or an item count that matches a group ("the bank line says 4 items and this group has 4 entries"). Small decision models weigh evidence they're given far better than they discover it.

**Coin tosses never reach a model.** If two or more candidates have the same amount and the evidence doesn't favour one of them (look-alike payments from one payer, or several $99 lines that say only "MOBILE DEPOSIT"), the line goes straight to a person. Any pick there would be a guess. In the first local benchmark, every wrong model match came from exactly these cases. (`skip_indistinguishable`, on by default.)

**Groups need independent proof.** In a busy month, unrelated entries add up to a deposit by coincidence surprisingly often, and a model can't check a sum any better than the rules can. A group the rules couldn't prove is only shown to a model if the bank line states how many items it holds, the group has exactly that many, and every member's amount is unique in the ledger.

Each question is built fresh just before the call, so a line matched earlier can't be offered twice. Items are handled **largest amount first**, so a limited budget is spent where the money is.

### Tier 2: decision model

A decision model ("System One" model) reads text but cannot write it. It picks one of the options it's given and returns a probability for each. This project uses AWS's open-source [Strands Decider](https://github.com/strands-labs/strands-decider) (2B parameters, runs on a laptop through Ollama). TypeSafe's Jev is a hosted alternative.

- **Options:** A, B, C… (closest date first), plus "none of these".
- **Accepts** a pick only at or above `threshold` (default 0.9). Anything less moves on.
- **Cost:** tens of milliseconds per call on a laptop, and fractions of a cent hosted.

### Tier 3: LLM

A general language model (local Qwen through Ollama, or Claude through the Anthropic API) gets the same question, plus instructions, and returns a choice, a confidence level and a short reason.

- **Accepts** only confidence levels listed in `accept_confidence` (default: `high`).
- **Cost:** seconds per call locally, and more per call hosted. That's why it only sees what the decision model wasn't sure about.

### Budget and safety gate

Every model stage has `max_calls` and `max_cost_usd` limits per run, and stops after several errors in a row. Anything not asked goes to a person. Every call logs input and output tokens, latency and cost (tokens × configured price), so each configuration's cost can be compared.

### Tier 4: a person

What's left arrives as a review queue, not a flat list. Each line comes with its best candidate matches and the reason each was suggested, or a suggested exception bucket (timing, missing from books, error, real problem) when nothing fits. The reviewer confirms or rejects instead of searching from scratch.

## Configurations compared in the benchmark

| Config | Tiers |
|---|---|
| `rules_only` | Rules → person |
| `rules_decider_local` | Rules → decision model → person |
| `rules_llm_local` | Rules → LLM → person |
| `rules_decider_llm_local` | Rules → decision model → LLM → person |
| `rules_llm_claude` | Rules → Claude → person (hosted; needs an API key) |

See [benchmarks.md](benchmarks.md) for the method and results.

## Code map

| Path | What it does |
|---|---|
| `cascade_recon/normalize.py` | Reads CSVs through a column mapping into one transaction format |
| `cascade_recon/layers.py` | The rule layers, and the `@register_layer` plug-in point |
| `cascade_recon/engine.py` | Runs the layers in order, times each stage, classifies exceptions |
| `cascade_recon/model_stages.py` | Shortlist builder and the model stage (budgets, logging) |
| `cascade_recon/ai.py` | Model providers: Ollama decider, Ollama chat, Anthropic, simulated |
| `cascade_recon/funnel.py` | Loads a funnel config and runs rules + model stages |
| `cascade_recon/report.py` | Reconciliation report and suggested journal entries |
| `cascade_recon/evaluate.py` | Scores a run against `truth.csv` |
| `synth/generate.py` | Synthetic bank + ledger data with ground truth |
| `benchmarks/run_benchmark.py` | Runs configs × datasets and writes the summary |

## Adding your own tier

Rule layers are plug-ins. Subclass `Layer`, give it a unique `name`, decorate it with `@register_layer`, and add the name to `layers` in the config. Model stages are added in the funnel config's `stages` list; any provider with an HTTP endpoint can be added in `cascade_recon/ai.py`.
