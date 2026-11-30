# Cascade Reconciliation

**Tiered matching with cost-aware escalation.**

An open-source bank reconciliation engine that matches bank statement lines to ledger entries in tiers: deterministic rules first, then a small decision model, then an LLM, then a person. Each tier only sees what the cheaper tiers before it couldn't settle. It runs on your laptop or your own server, and it comes with a benchmark that measures accuracy, cost and time at every tier.

```
 bank + ledger ──► Rules ──► Decision model ──► LLM ──► Person
                   most lines   fast, cheap       slow,     only what's
                   settled      picks or abstains  smarter   genuinely unclear
```

## Why

Reconciliation is how a business proves its books match the bank. When it isn't done, or is done too late, small gaps become disasters: when the fintech middleman Synapse collapsed in 2024, its records didn't match its partner banks', and about 100,000 people lost access to their money for months. [Read the story](docs/why-it-matters.md).

Most reconciliation tools are either rigid rules (which leave a long manual queue) or black-box AI (which an auditor can't trust). This project tests a middle path:

- **Rules settle everything they can prove,** and nothing they can't.
- **Models only judge the leftovers,** and only lines whose candidates already agree on amount, so they never do arithmetic.
- **A cheap decision model runs before an expensive LLM,** so most of the model work costs fractions of a cent.
- **Every match is explained:** which tier made it, how confident it was, and why.
- **It never guesses.** Ambiguous items go to a person with the best candidates attached.

## Quick start

```bash
git clone https://github.com/Tamalika101/cascade-recon
cd cascade-recon
python3 -m pip install -e ".[dev]"

# Rules only, on the included sample month (no models needed)
cascade-recon run --bank examples/sample/bank.csv --ledger examples/sample/ledger.csv \
                  --truth examples/sample/truth.csv --out results/
```

```
Matched 229/280 bank and 242/295 ledger lines (81.9%). By layer: {'reference_id': 86, 'exact': 103, 'fuzzy': 32, 'combination': 7}
Exceptions: {'missing_from_books': 12, 'needs_decision': 66, 'real_problem': 4, 'error': 13, 'timing': 9}
Match pairs  precision 100.0%  recall 96.8%
```

To add the models (Strands Decider and Qwen through [Ollama](https://ollama.com), or Claude), see [running it yourself](docs/running-locally.md).

## Documentation

| Page | What's in it |
|---|---|
| [What is account reconciliation?](docs/what-is-reconciliation.md) | The problem, in plain terms, with an example |
| [Why it matters: the Synapse collapse](docs/why-it-matters.md) | A real failure, and an honest look at what matching would and wouldn't have prevented |
| [Design](docs/design.md) | Component diagram, every tier, the safety rules, code map |
| [Learning loop](docs/learning-loop.md) | How each tier will learn from reviewers' decisions *(designed, not built yet)* |
| [Benchmarks](docs/benchmarks.md) | Method, metrics and results so far |
| [Synthetic data](docs/synthetic-data.md) | The test data generator and its 20 scenarios |
| [Data realism plan](docs/data-realism-plan.md) | How the generator is being calibrated against real data |
| [Running it yourself](docs/running-locally.md) | Laptop, server or EC2; Ollama or hosted models; config reference |

## Status

| Part | Status |
|---|---|
| Rule tiers (reference ID, exact, fuzzy, combination) | Working, tested |
| Decision model and LLM tiers, budgets, cost tracking | Working, tested with local and hosted models |
| Benchmark runner and synthetic data | Working |
| Benchmark with local models | Done on 1,000-event months: no wrong matches, manual queue cut by about 30% ([results](docs/benchmarks.md#local-models-1000-event-months)); 10,000-event run found coincidental groups in busy months; fixed, re-run pending |
| Learning loop | Designed |
| Three-way matching (payment processor reports) | Planned |

## Repository layout

```
cascade_recon/   the engine (standard library only)
benchmarks/      benchmark runner, funnel configs, and the six benchmark months
synth/           synthetic data generator and checker
examples/sample/ one generated month with its answer key
mappings/        column mappings for bank and ledger CSVs
docs/            everything above
tests/           unit and end-to-end tests
```

## Contributing

Issues, ideas and pull requests are welcome, especially benchmark results from other hardware and models. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE). This project is a matching aid, not accounting or audit advice; a person remains responsible for the reconciliation.
