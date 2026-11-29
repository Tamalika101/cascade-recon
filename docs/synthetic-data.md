# Synthetic data

Real bank statements can't be shared, so the benchmark runs on synthetic data with a known answer for every line. `synth/generate.py` creates one month of a fictional small business and writes it out twice, the way the bank and the accounting software would each record it. It then injects the problems real reconciliations have and writes the correct answer to `truth.csv`.

```bash
python synth/generate.py --seed 42 --events 300 --out data/            # one month, ~300 events
python synth/generate.py --profile hard --events 10000 --out data_hard/ # a busy month, harder mix
python synth/check_dataset.py data/                                     # independent sanity check
```

It uses only the Python standard library, and the same seed always gives the same data.

## Files

| File | Contents |
|---|---|
| `bank.csv` | Bank export: posting date, description (uppercase, truncated to 32 characters), debit/credit columns, running balance, sometimes a bank trace ID |
| `ledger.csv` | Accounting export: date, account, memo, signed amount, reference |
| `truth.csv` | For every event: which bank row goes with which ledger rows, the scenario, the layer that *should* resolve it, and the expected outcome |
| `meta.json` | Seed, profile, row counts, scenario counts, and a check that the balance difference is fully explained |

## Scenarios

| Scenario | What it is | Should be resolved by |
|---|---|---|
| `shared_id` | Same reference number on both sides | Reference-ID rule |
| `clean_no_id` | No shared ID; same amount, bank posts 1–5 days later | Exact rule |
| `garbled` | Bank text mangled (`PGANDE WEB*X7Q2`) and posted 6–9 days later | Fuzzy rule, or a model |
| `repeated_amount` | Many payments of the same amount in one month: members on the same plan ($49, $99…), contractors paid a round $500. Some bank lines name the payer, some say only "MOBILE DEPOSIT" | Exact if alone in its window; the description if named; otherwise a person |
| `ambiguous_twins` | Two same-amount payments from the same payer a day apart, no IDs | A person (no rule or model can tell them apart) |
| `lump_deposit` | One bank deposit covering 2–5 invoices | Combination rule |
| `transposed` | Ledger amount has two digits swapped ($1,250 vs $1,520) | Exception: error |
| `duplicate_entry` | Ledger line posted twice (integration retry) | Exception: error |
| `outstanding_check` | Check written late in the month, not yet cleared | Exception: timing |
| `bank_fee_missing` | Bank fee never recorded in the books | Exception: missing from books |
| `unknown_charge` | Odd bank debit nobody recognises | Exception: real problem |
| `partial_payment` | Customer pays 30–70% of an invoice | A person (suggested, never matched: amounts differ) |
| `overcharge` | One vendor bills 1–3% above the agreed price on several bills | A person (suggested, never matched) |
| `processor_net` | Card sales booked gross; the processor deposits them minus its fee | A person (suggested, never matched) |
| `split_payment` | One invoice paid in two transfers a few days apart | Combination rule |
| `refund` | Money returned to a customer | Exact rule |
| `returned_payment` | A customer's deposit bounces: the bank reverses it and charges a fee | Deposit: exact rule. Reversal and fee: exception, missing from books |
| `duplicate_dated` | The same bill keyed in twice, about a week apart, no reference | Exception: error |
| `deposit_in_transit` | Customer payment booked in the last days of the month, not yet at the bank | Exception: timing |
| `test_charge` | A tiny unknown card charge followed by a larger one (stolen card) | Exception: real problem |

Rent and payroll are added on a fixed schedule with references, as payroll providers and landlords usually send them.

## Profiles

| Profile | Shared IDs | Garbled | Same-amount groups | Missing ledger refs | Other mismatch types | Use it for |
|---|---|---|---|---|---|---|
| `easy` | 60% | 3% | 3% | 5% | about half the realistic rates | A well-run business with good integrations |
| `realistic` (default) | 40% | 8% | 10% | 15% | 0.3–2% each | A typical small business |
| `hard` | 20% | 20% | 20% | 40% | about double | Messy books, poor integrations |

Override any rate with `--rate NAME=VALUE`; `python synth/generate.py --help` lists them all.

The rates are judgment calls, not measurements; [data-realism-plan.md](data-realism-plan.md) describes how they'll be calibrated against real data.

## Measuring real data against the generator

`synth/profile_dataset.py` prints aggregate statistics for any bank + ledger pair: volumes, repeated and round amounts, reference and description coverage, and (with a labels file) date lags and one-to-many share. Run it on an anonymised month of real books and on a generated month, and compare. It never prints individual transactions.

```bash
python synth/profile_dataset.py --bank data/bank.csv --ledger data/ledger.csv --labels data/truth.csv
```

## Why "representative" includes repeated amounts

An earlier version made every amount unique across the dataset, so amount and date alone were nearly proof of a match. Real books aren't like that: a gym has hundreds of members on the same plan, and a contractor business pays round amounts. Adding same-amount groups exposed three rule weaknesses that unique amounts had hidden (see [design.md](design.md#tier-1-deterministic-rules)): wrong matches on near-identical amounts, coincidental sums built from repeated amounts, and same-amount ties the rules couldn't settle even when the bank text named the payer. All three are now fixed or routed to a person, and the benchmark measures how much of the rest the models can settle.

## Scale

`--events` sets the number of true events in the month. As a rough guide:

| Events per month | Roughly |
|---|---|
| 300 | A sole trader or small shop |
| 1,000–3,000 | A busy small business |
| 10,000 | A mid-size business, or a small one with card settlements |

More events in the same month means more look-alikes close together. That's the real reason reconciliation gets harder at scale, and why the benchmark reports results by size.

## Limits

- **One month, one bank account, two sources.** No multi-month carry-forward, no third source such as a processor's payout report yet.
- **English, US-style data.** Dates, descriptions and amounts follow US bank conventions.
- **Synthetic is not real.** The scenario mix is a judgment call. Results show how methods compare on the same problems; they don't predict accuracy on your books. Run the tool on your own (anonymised) data before relying on it.
