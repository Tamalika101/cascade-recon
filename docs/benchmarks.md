# Benchmarks

The question this benchmark answers: **for the lines rules can't settle, what does each extra tier buy, and at what cost?** Every configuration runs on the same synthetic datasets, and every match is scored against the known answer.

## Method

- **Data:** synthetic months from `synth/generate.py` ([details](synthetic-data.md)) in three difficulty profiles (`easy`, `realistic`, `hard`), at several sizes, with three seeds each. The same seed always produces the same data.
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
| easy | 1,934 | 100.00% ± 0.00% | 95.3% ± 1.4% | 8.7% | 169 ± 21 | 5.6 |
| easy | 19,314 | 99.97% ± 0.03% | 91.4% ± 0.2% | 11.0% | 2,122 ± 23 | 70.7 |
| realistic | 1,914 | 100.00% ± 0.00% | 79.9% ± 2.1% | 23.1% | 443 ± 29 | 14.8 |
| realistic | 19,229 | 100.00% ± 0.00% | 76.1% ± 0.4% | 26.2% | 5,041 ± 55 | 168.0 |
| hard | 1,856 | 100.00% ± 0.00% | 51.4% ± 1.4% | 50.0% | 925 ± 21 | 30.8 |
| hard | 18,536 | 100.00% ± 0.00% | 44.9% ± 0.6% | 56.3% | 10,423 ± 99 | 347.4 |

What this shows:

- **Rules are safe:** precision stays at 100% everywhere except the easy 10,000-event months, where a handful of coincidental sums slip through (see [known limits](#known-limits)).
- **Rules leave a lot behind as data gets messier and busier:** about a quarter of lines on realistic data and half on hard data. That leftover is what the model tiers are for, and what they'll be measured on.
- **Some of the leftover isn't for models at all.** Partial payments, overcharges and processor fees have different amounts on each side, so they go straight to a person (with a suggestion). Bounced deposits, duplicates and fraud charges are exceptions to act on, not matches to find.
- **Realistic auto-match (about 76–80%) is below the 85–92% vendors report.** Vendor figures are best-case and usually assume good bank feeds and integrations, so the realistic profile may be on the harsh side. Calibrating against real books will settle it.
- **Scale hurts recall even with the same mix,** because a busier month puts more look-alikes inside the same date window.

### First local model run (preliminary)

One month of 300 events, one seed, `realistic` profile, on a 16 GB Apple-silicon Mac with Strands Decider 2B and Qwen 3.5 9B through Ollama. **This ran on an earlier version of the rules and generator** (before repeated amounts were added), so treat it as a first look, not a result.

| Configuration | Wrong automatic matches | Items for a person |
|---|---|---|
| Rules only | 0 | 40 |
| Rules + decision model | 0 | 40 |
| Rules + Qwen | 6 | 20 |
| Rules + decision model + Qwen | 6 | 20 |

What it showed:

- **The decision model was safe but timid.** It answered "none" on garbled bank text and abstained on look-alike twins: no wrong matches, but no help either. Calls took about 0.06 s each once loaded.
- **Qwen was helpful but overconfident.** It correctly matched all 4 garbled lines. But on the 6 twin pairs, which no method can tell apart, it picked option A with "high" confidence every time and was wrong every time. Calls took about 1.5 s each.
- **What to try next:** an order-swap check for the LLM (ask twice with the options reversed and accept only if both answers agree), which should catch exactly that failure; and better prompts for the decision model on garbled text.

### Large-scale run with local models

In progress. Command and expected run time are below. Results will be added here with the configs, machine and model versions used.

## Running the benchmark

Small, to check timings on your machine:

```bash
python3 benchmarks/run_benchmark.py \
  --configs benchmarks/configs/rules_only.json \
            benchmarks/configs/rules_decider_local.json \
            benchmarks/configs/rules_decider_llm_local.json \
  --events 300 --seeds 1
```

Large (an overnight job on a laptop, because LLM calls run one at a time; `caffeinate -i` keeps a Mac awake):

```bash
caffeinate -i python3 benchmarks/run_benchmark.py \
  --configs benchmarks/configs/rules_only.json \
            benchmarks/configs/rules_decider_local.json \
            benchmarks/configs/rules_llm_local.json \
            benchmarks/configs/rules_decider_llm_local.json \
  --profiles realistic hard --events 1000 3000 --seeds 1 2 3
```

Datasets are generated into `benchmarks/data/` and reused. Results go to `benchmarks/results/<timestamp>/`:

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
