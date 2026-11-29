# Plan: making the synthetic data representative

Goal: make the generator representative of real small-business reconciliation, with a diverse set of mismatch causes, so the benchmarks mean something.

## Principles

- **No single source is enough.** Combine real data (for statistics), realistic formats (for text), and practitioner knowledge (for mismatch types).
- **Every scenario gets its own answer-key label** and the tier that should resolve it.
- **Report results per scenario,** so a weakness on one pattern isn't hidden by an average.
- **Be honest in the docs:** calibrated and diverse is still not the same as real.

## Sources

| Source | What it is | Use it for | Limits |
|---|---|---|---|
| BenchRec (Kaggle, published by Operartis) | Labelled, obfuscated production ledger-vs-bank data, which the publisher says comes from a Tier 1 financial institution | Real date lags, amount repetition, label-noise rate; a real-world precision test of the rules | Bank scale (amounts from $40 to billions), no readable descriptions, not a small business; provenance is the publisher's claim |
| Hugging Face: `DoDataThings/us-bank-transaction-categories-v2` | 68,000 synthetic descriptions modelled on real US bank formats | Realistic bank description text and wrappers (PayPal, POS, ACH) | Synthetic; consumer spending categories |
| Mendeley Bank Transactions Dataset | 6,500+ real retail bank transactions over 7 years, with descriptions | Real description noise, posting rhythm, recurring items | Personal banking; small |
| arXiv 2508.05425 (SME bank transaction categorisation) | Research on Open Banking transactions of small and medium businesses | How small-business descriptions differ (non-standard, context-specific) | No public dataset; patterns only |
| Practitioner guides (accounting software vendors, bookkeeping firms, accounting courses) | Lists of common discrepancy causes | The mismatch scenario catalogue | Qualitative; no rates |

## Mismatch scenarios

### Already in the generator

| Scenario | Since |
|---|---|
| Shared ID, clean no-ID, garbled description, ambiguous twins, lump deposit, transposed digits, duplicate entry, outstanding check, bank fee missing, unknown charge | First version |
| Repeated amounts (plan prices, round payments) | v0.1 |
| Partial payment, small recurring overcharge, processor net deposit, split payment, refund, returned payment (NSF), duplicate with different dates, deposit in transit, test or fraud charge | **Added with this plan** |

### Still to add (need several consecutive months)

| Scenario | What happens | Expected outcome |
|---|---|---|
| Wrong-period posting | Ledger entry dated in the wrong month | Exception: timing or error |
| Stale check | Old outstanding check that never clears | Exception: timing, flagged as stale |
| Prior-period edit | A past, already-reconciled entry changed in the ledger | Exception: error, opening-balance mismatch |

These need a multi-month mode with open items carried forward.

## Calibration steps

| # | Step | Status |
|---|---|---|
| 1 | Profile real data: date lags, repeated amounts, one-to-many share, reference coverage | **Tool built:** `synth/profile_dataset.py`. Needs the data: BenchRec requires a Kaggle sign-in to download, so it has to be fetched by hand |
| 2 | Set the generator's date lags and repetition rates from those numbers, scaled to small-business volumes | Waiting on step 1 |
| 3 | Replace hand-written bank text templates with patterns drawn from the Hugging Face description formats, keeping the payee name recoverable where real banks keep it | To do (dataset must be fetched by hand) |
| 4 | Add the new scenarios, each with configurable rates and its own label | **Done** for the nine single-month scenarios |
| 5 | Add a multi-month mode with carry-forward of open items | To do |
| 6 | Extend `check_dataset.py` to verify every new scenario independently | **Done** |
| 7 | Re-run the rules-only baseline, then the model benchmarks, reporting per scenario | Rules-only **done** ([benchmarks.md](benchmarks.md)); models next |

## Validation

- Run the rules against BenchRec directly and report precision and match rate as a real-world check.
- Compare the realistic profile against public auto-match figures (vendor-reported 85–92% for standard bank transactions), treating those as rough guides, not measurements.
- **Best validation:** a few anonymised months of real small-business books, profiled with `synth/profile_dataset.py` to measure the true mix and tune the profiles. The profiler prints only aggregate statistics, so its output is safe to share.

## First gap the profiler already shows

The generated sample's median transaction is about $1,400. A typical small business has many more small card payments and subscriptions, so its real median is likely far lower. Profiling real books will settle it; until then, treat amount-size results as provisional.

## Open questions

- BenchRec's licence, and whether derived statistics can be published.
- Target rates for each new scenario: no public source gives rates, so they start as documented judgment calls (see `DEFAULT_RATES` and `PROFILES` in `synth/generate.py`).
- Whether to add a third source (processor payout reports) at the same time as processor net deposits.
