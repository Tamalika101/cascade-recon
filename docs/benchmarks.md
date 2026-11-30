# Benchmarks

The question this benchmark answers: **for the lines rules can't settle, what does each extra tier buy, and at what cost?** Every configuration runs on the same synthetic datasets, and every match is scored against the known answer.

## Method

- **Data:** synthetic months from `synth/generate.py` ([details](synthetic-data.md)), all on the `realistic` profile, which includes all 20 scenarios. Three seeds per size give three different months with the same mix, for a margin of error. The same seed always produces the same data.
- **Why one difficulty level:** a business's books can turn messy at any time, so the system has to cope with a realistic mix rather than be tuned to a tidy one. Comparing approaches on easy and hard mixes as well would add runs without changing that conclusion. The `easy` and `hard` profiles remain in the generator for anyone who wants them.
- **Configurations:** rules only; rules + decision model; rules + LLM; rules + decision model + LLM. See [design.md](design.md#configurations-compared-in-the-benchmark).
- **Scoring:** each predicted pair is checked against `truth.csv`.
- **Cost:** model input and output tokens × configured price per million tokens. Local runs cost nothing per token; the configured prices show what the same run would cost hosted.
- **Time:** rule time plus every model call's measured latency, one call after another. Laptop latency isn't production latency.

## Metrics

| Metric | Meaning |
|---|---|
| **Precision** | Share of automatic matches that are right. The number that must stay at 100%. |
| **Recall (all)** | Share of all true matches made automatically, including look-alikes no method can separate. |
| **Left after rules** | Share of lines the rules couldn't settle. Model tiers are billed on these. |
| **Items for a person** | Lines left for manual review, matched or not. |
| **Person-hours** | Items for a person × 2 minutes (configurable). |
| **Cost / 1k lines** | Model cost per thousand bank + ledger lines. |
| **Est. time** | Rules plus model latency for the whole run. |

## Results so far

### Baseline: rules only

3 seeds per row, mean ± standard deviation. "Lines" counts bank plus ledger lines. Generated with this repo's current rules on the current generator (20 scenarios, including repeated amounts and the nine mismatch types from the [data realism plan](data-realism-plan.md)).

| Profile | Lines | Precision | Recall (all) | Left after rules | Items for a person | Person-hours |
|---|---|---|---|---|---|---|
| realistic | 1,914 | 100.00% ± 0.00% | 79.9% ± 2.1% | 23.1% | 443 ± 29 | 14.8 |
| realistic | 19,229 | 100.00% ± 0.00% | 76.1% ± 0.4% | 26.2% | 5,041 ± 55 | 168.0 |

What this shows:

- **Rules are safe:** precision is 100% at both sizes.
- **Rules leave about a quarter of lines behind.** That leftover is what the model tiers are for, and what they'll be measured on.
- **Some of the leftover isn't for models at all.** Partial payments, overcharges and processor fees have different amounts on each side, so they go straight to a person (with a suggestion). Bounced deposits, duplicates and fraud charges are exceptions to act on, not matches to find.
- **Realistic auto-match (about 76–80%) is below the 85–92% vendors report.** Vendor figures are best-case and usually assume good bank feeds and integrations, so the realistic profile may be on the harsh side. Calibrating against real books will settle it.
- **Scale hurts recall even with the same mix,** because a busier month puts more look-alikes inside the same date window.

### Local models: 1,000-event months

Three realistic months at 1,000 events, on a 16 GB Apple-silicon MacBook Pro, Strands Decider 2B and Qwen 3.5 9B through Ollama (MLX runner), no order-swap check. Mean ± standard deviation across the three months.

#### Run 3 (current code, unseen months): decision model at 0.7

Three new realistic months (seeds 4–6) that weren't used to choose any setting. Run on 30 November 2026.

| Configuration | Precision | Wrong matches (3 months) | Recall (all) | Items for a person | Model time per month | Cost / 1k lines (hosted-equivalent) |
|---|---|---|---|---|---|---|
| Rules only | 100.00% | 0 | 82.0% ± 2.2% | 415 ± 28 | none | $0 |
| Rules + decision model | 100.00% | 0 | 88.0% ± 0.4% | 340 ± 8 | 4 s | $0.0003 |
| Rules + Qwen | 100.00% | 0 | 90.8% ± 0.3% | 287 ± 9 | 85 s | $0.0014 |
| **Rules + decision model + Qwen** | **100.00%** | **0** | **90.9% ± 0.3%** | **287 ± 9** | **50 s** | **$0.0010** |

- **No wrong matches in any configuration,** on months the settings were never tuned on. The 0.7 threshold holds.
- **The decision model now earns its place.** On its own, in 4 seconds a month, it cuts the manual queue from 415 to 340 items. In the full cascade it settles about 20 lines a month that would otherwise go to Qwen, so the cascade matches Qwen's accuracy with **about 40% less model time and 30% lower cost.**
- **Against rules alone, the full cascade** lifts automatic matching from 82% to 91% and cuts the manual queue by about 30% (415 to 287 items, about 4 hours of review a month at 2 minutes an item), without a single wrong match.

#### Run 2 (threshold 0.9, same months as run 1): evidence in every option, coin tosses kept from models

Run on 29 November 2026, after the changes below.

| Configuration | Precision | Wrong matches (3 months) | Recall (all) | Items for a person | Model time per month | Cost / 1k lines (hosted-equivalent) |
|---|---|---|---|---|---|---|
| Rules only | 100.00% | 0 | 79.9% ± 2.1% | 443 ± 29 | none | $0 |
| Rules + decision model (threshold 0.9) | 100.00% | 0 | 80.4% ± 2.0% | 435 ± 28 | 4 s | $0.0003 |
| Rules + Qwen | 99.96% ± 0.07% | 1 | 90.4% ± 1.2% | 294 ± 25 | 102 s | $0.0015 |
| Rules + decision model + Qwen | 99.96% ± 0.07% | 1 | 90.4% ± 1.2% | 294 ± 25 | 97 s | $0.0017 |

- **Wrong matches fell from about 32 a month to 1 in three months,** while Qwen still cuts the manual queue by a third (443 to 294 items) and lifts recall from 80% to 90%.
- **121 questions a month on average never reached a model** because the evidence couldn't separate the candidates; they go to a person.
- **The decision model now answers instead of abstaining,** but the 0.9 threshold throws most answers away. Checking every pick it made against the answer key:

  | Decider's probability | Picks | Right |
  |---|---|---|
  | below 0.6 | 11 | 10 |
  | 0.6–0.7 | 7 | 7 |
  | 0.7–0.8 | 15 | 15 |
  | 0.8–0.85 | 30 | 30 |
  | 0.85–0.9 | 10 | 10 |
  | 0.9 and above | 12 | 12 |

  84 of its 85 picks were right; the one wrong pick was below 0.6. At 0.9 it accepted only 12. **The local configs now use 0.7,** which would have accepted 67 picks with none wrong, handing those to the cheap model instead of Qwen. Because this threshold was chosen on these three months, it has to be confirmed on months it hasn't seen (seeds 4–6) before it's reported as a result.

#### Run 1: before the changes

Same months and models, run earlier the same night.

| Configuration | Precision | Wrong matches per month | Recall (all) | Items for a person |
|---|---|---|---|---|
| Rules + Qwen | 96.40% ± 0.15% | 32 | 91.2% ± 0.6% | 216 ± 12 |
| Rules + decision model + Qwen | 96.47% ± 0.24% | 31 | 91.2% ± 0.6% | 217 ± 13 |

Replaying Qwen's answers against the answer key showed every wrong match came from candidates no evidence could separate: look-alike twins from one payer (60 of 60 wrong; the generator happens to make the closest date the wrong pairing, which is the pick Qwen favoured) and same-amount lines with generic bank text (35 of 111 wrong). The decision model answered "none" to 263 of 278 questions. Where there was real evidence (garbled names, deposits covering several invoices), Qwen was right every time.

**Changes made between the runs:** each option now lists its evidence (a vowel-dropped payee name, a shared reference, a matching item count); the question no longer says "clearly"; the date hint no longer implies a hard 5-day limit; and lines whose candidates the evidence can't separate skip the models entirely (`skip_indistinguishable`).

Raw results (`results.csv`, `summary.md`, one JSON per run) stay with the benchmark output on the machine that ran it.

### Local models: 10,000-event months

Three realistic months at 10,000 events (seeds 1–3), same machine and models, decision model at 0.7. Run on 30 November 2026.

| Configuration | Precision | Recall (all) | Items for a person | Model time per month | Cost / 1k lines (hosted-equivalent) |
|---|---|---|---|---|---|
| Rules only | 100.00% | 76.1% ± 0.4% | 5,041 ± 55 | none | $0 |
| Rules + decision model | 98.95% ± 0.37% | 78.6% ± 0.6% | 4,491 ± 47 | 51 s | $0.0003 |
| Rules + Qwen | 98.21% ± 0.25% | 80.8% ± 0.4% | 4,005 ± 30 | 17 min | $0.0015 |
| Rules + decision model + Qwen | 98.18% ± 0.39% | 80.9% ± 0.5% | 3,985 ± 11 | 12 min | $0.0012 |

**In a busy month the models made wrong matches again.** Replaying every model answer against the answer key found two causes, both from density, not from the models' reading:

- **Coincidental groups.** With about 19,000 open lines, unrelated entries add up to a deposit's total surprisingly often. The rules refuse those groups, but they were still offered to the models, which accepted them: of the groups Qwen accepted, 99 were wrong and 72 right. The item-count clue didn't protect it, because a coincidental five-entry group still "matches" a bank line saying 5 items.
- **Knock-on errors.** Each wrong group used up ledger entries that belonged to other lines, often one of a pair of look-alike payments. That left the other twin looking like a lone, obvious candidate, which the models then matched wrongly.

**Fix (in the code now, not yet re-run):** a group the rules couldn't prove is only offered to a model when the bank line states its item count, the group has exactly that many entries, and every member's amount is unique in the ledger. Every real grouped deposit in both sizes met all three; most coincidental ones didn't. Replaying the same answers with the fix: Qwen's wrong matches fall from 146 to 16 across the three months and the decision model's from 66 to 6, with every correct group kept. The 1,000-event results are unchanged.

**Still open:** most of the remaining wrong matches are lone candidates whose amount appears more than once in the ledger, with generic bank text ("MOBILE DEPOSIT"). Requiring a text clue in that case would remove them, at the cost of some correct matches. To be decided after the re-run.

## Running the benchmark

Small, to check timings on your machine:

```bash
python3 benchmarks/run_benchmark.py \
  --configs benchmarks/configs/rules_only.json \
            benchmarks/configs/rules_decider_local.json \
            benchmarks/configs/rules_decider_llm_local.json \
  --events 300 --seeds 1
```

Full benchmark: three realistic months at 1,000 events and three at 10,000. On a 16 GB Mac, expect roughly 4 hours, almost all of it LLM calls, which run one at a time. A realistic 10,000-event month sends about 1,100 lines to the LLM, about 30 minutes at 1.5 s per call; a 1,000-event month sends about 100. Run the 1,000-event months first (`--events 1000`) to measure your machine's speed. `caffeinate -i` keeps a Mac awake:

```bash
caffeinate -i python3 benchmarks/run_benchmark.py \
  --configs benchmarks/configs/rules_only.json \
            benchmarks/configs/rules_decider_local.json \
            benchmarks/configs/rules_llm_local.json \
            benchmarks/configs/rules_decider_llm_local.json \
  --events 1000 10000 --seeds 1 2 3
```

The six benchmark months are committed in `benchmarks/datasets/`, so everyone runs on identical data even if the generator changes later. Any other size or seed is generated there on first use. Results go to `benchmarks/results/<timestamp>/`:

| File | Contents |
|---|---|
| `summary.md` | Mean ± standard deviation per config, profile and size |
| `results.csv` | Every metric for every run, including per-stage calls, tokens, cost and latency percentiles |
| `runs/*.json` | Every model call: choice, confidence, tokens, latency, cost |

More options are in [benchmarks/README.md](../benchmarks/README.md).

## Known limits

- **Coincidental sums at high density.** In a 10,000-event month, unrelated lines occasionally add up exactly to a line on the other side within the same few days. The combination rule's coincidence check catches most of these, but not every one.
- **Synthetic data.** Results compare methods on the same problems; they don't predict accuracy on your books.
- **Local latency.** Laptop timings are for comparison only. Production latency depends on hardware and batching.
- **Prices.** Cost figures use the configured per-token prices; check your provider's current rates before quoting them.
