# The learning loop (design)

> **Status: designed, not built yet.** This page describes how each tier will learn from people's decisions. The code today runs the cascade without learning; contributions are welcome.

Every month a reviewer confirms some suggestions and rejects others. Today those decisions are used once and thrown away. The learning loop keeps them and feeds them back, so each tier settles more next cycle, and the same question never reaches a person twice.

The principle: **learn rules and examples, not hidden weights.** Everything the loop learns stays visible, reviewable and reversible, because an auditor has to be able to ask why something matched.

```mermaid
flowchart LR
    subgraph RUN["Monthly run"]
        T1["Rules"] --> T2["Decision model"] --> T3["LLM"] --> T4["Person"]
    end

    T4 -- "confirm / reject / fix bucket" --> DL[("Decision log<br/>every decision, who, when, why")]

    DL --> P["Pattern miner<br/>repeated confirmations,<br/>no contradictions"]

    P --> LR["Learned rules<br/>(proposed)"]
    LR --> AP{"Person approves<br/>'save as rule'"}
    AP -- "yes" --> RS[("Rule store<br/>versioned, per firm")]
    RS --> T1

    DL --> EX["Example bank<br/>confirmed and rejected pairs"]
    EX --> T3

    DL --> CAL["Calibration<br/>was the model right at each confidence?"]
    CAL --> TH["Thresholds per stage"]
    TH --> T2
    TH --> T3

    DL --> RQ["Review memory<br/>rejected suggestions, known exceptions"]
    RQ --> T4
```

## What each tier learns

### Tier 1: rules learn payees and patterns

The biggest win, and the safest. When the same pattern is confirmed repeatedly, the loop proposes a **learned rule**:

> Bank text containing `GRNWAY SVCS` → vendor **Greenway Facilities**, usual amount $1,200–$1,350, bank posts 0–3 days after the book entry.

- **Where it comes from:** decisions a person confirmed. Nothing a model guessed counts until a person approves it.
- **When it becomes a rule:** after the same pattern is confirmed at least 2–3 times with no rejections, and the reviewer clicks "save as rule".
- **Where it runs:** as its own layer right after the reference-ID layer. It narrows a bank line to one payee's open entries, then the normal amount and date checks apply.
- **Guardrails:**
  - The "never guess" rule still applies: if a learned rule points to two equally good entries, it suggests instead of matching.
  - An amount outside the learned range becomes a suggestion, not a match. That's the "price went up" case.
  - Every match records which learned rule made it, so a reviewer can see it and switch the rule off.
  - Rules are stored per firm and versioned, so a bad rule can be rolled back.

### Tier 2: the decision model learns where to trust itself

The decision model's probabilities are only useful if they're honest. The loop checks, from logged decisions, how often a 0.9 pick was actually right.

- **Threshold tuning:** if 0.9 picks are right 99.5% of the time, the threshold can safely drop to 0.85; if they're right only 95% of the time, it rises.
- **Per-situation thresholds:** for example, stricter for large amounts or for payees with look-alike names.
- **Later, optionally:** fine-tuning the open model on a firm's own confirmed pairs. Strands Decider publishes its training recipe, which makes this possible on your own hardware.

### Tier 3: the LLM learns from examples

- **Few-shot examples:** a handful of the firm's own confirmed and rejected pairs, chosen to resemble the current question, are added to the prompt. ("Last month, `ACH CREDIT JDOE` was confirmed as *John Doe Consulting*.")
- **Hard negatives:** rejected pairs teach it what *not* to match. They're the most valuable examples.
- **Threshold tuning,** as for the decision model, on the LLM's confidence levels.

### Tier 4: people stop seeing the same question twice

- **Rejected suggestions are remembered.** A pairing a person rejected isn't suggested again next month.
- **Known exceptions are pre-sorted.** A recurring item the reviewer always marks "missing from books, bank fee" arrives already sorted, with the journal entry drafted, for a one-click confirm.
- **The queue gets shorter and more useful each cycle.** That's the metric the loop is measured by.

## How we'll know it works

The benchmark will run several months in sequence on the synthetic data: month 1 cold, then each month learning from the previous month's simulated decisions. Success means, from month to month:

- **Precision stays at 100%:** learning must never add wrong matches.
- **Items for a person fall.**
- **Model calls and cost fall,** because the rules settle more.

## Storage

The current tool has no database, by design: it runs on your laptop. The learning loop will start with plain files:

- `decisions.jsonl`: one line per reviewer decision.
- `learned_rules.json`: approved rules, with version numbers.

You keep them next to your data and pass them in on the next run. A shared store per firm comes later, for teams.
