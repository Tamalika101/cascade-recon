# Design: tiered matching with cost-aware escalation

Cascade Reconciliation matches bank lines to ledger entries in tiers. The cheapest, most certain method goes first; each later tier only sees what the earlier ones couldn't settle. A person sees only what's left, with the best candidates attached.

> **Rules first. Models only on the leftovers. A person only for what's genuinely unclear.**

The design follows published industry practice. Oracle's reconciliation guidance runs the most precise rules first and offers a "No Ambiguous" mode that refuses to pick between equal candidates; SAP runs machine learning only after its rules, and auto-clears only above a confidence threshold; Stripe describes the same layered funnel ending in a review queue. What's new here is a cheap **decision model** between the rules and the LLM, with cost and latency measured at every tier.

## Components

```mermaid
flowchart TD
    subgraph IN["Inputs"]
        B["Bank statement CSV"]
        L["Ledger CSV"]
        C["Funnel config JSON"]
    end

    N["Normalize<br/>column mapping, dates, signs, cleaned text"]

    subgraph RULES["Tier 1: deterministic rules"]
        R1["Reference ID<br/>same ID and same amount"]
        R2["Exact<br/>same amount, 0-5 days, one candidate both ways"]
        R3["Fuzzy<br/>amount + date + text score; ties settled only by clear text"]
        R4["Combination<br/>one line = sum of several, with a coincidence check"]
        R1 --> R2 --> R3 --> R4
    end

    SL["Shortlist builder<br/>open lines whose candidates already agree on amount"]

    subgraph MODELS["Tiers 2 and 3: models"]
        D["Decision model<br/>Strands Decider: picks one option or none, with a probability"]
        M["LLM<br/>Qwen, Claude...: picks one option or none, with confidence"]
        D -- "below threshold" --> M
    end

    G["Budget and safety gate<br/>max calls, max cost, largest amounts first, stop on errors"]

    subgraph HUMAN["Tier 4: a person"]
        Q["Review queue<br/>suggestions with reasons, plus exception buckets"]
    end

    subgraph OUT["Outputs"]
        MT["matches.csv<br/>layer, confidence, reason per match"]
        EX["exceptions.csv<br/>timing, missing from books, error, real problem"]
        U["usage<br/>tokens, latency, cost per model call"]
        RP["Reconciliation report<br/>and suggested journal entries"]
    end

    subgraph LOOP["Learning loop (designed, not built yet)"]
        DEC["Confirmed and rejected decisions"]
        LR["Learned rules<br/>payee aliases, usual amounts"]
        FX["Few-shot examples<br/>for the LLM"]
        TH["Threshold tuning<br/>per stage"]
    end

    B --> N
    L --> N
    C -.-> RULES
    C -.-> MODELS
    N --> R1
    R4 --> SL --> G --> D
    D -- "match" --> MT
    M -- "match" --> MT
    M -- "not sure" --> Q
    R4 -- "matched" --> MT
    R4 -- "suggestions and leftovers" --> Q
    D -.-> U
    M -.-> U
    Q -- "person accepts" --> MT
    Q --> EX
    MT --> RP
    EX --> RP

    Q -.-> DEC
    DEC -.-> LR -.-> RULES
    DEC -.-> FX -.-> M
    DEC -.-> TH -.-> MODELS
```

Dashed arrows are configuration, logging, or the planned learning loop. The loop is described in [learning-loop.md](learning-loop.md).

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
