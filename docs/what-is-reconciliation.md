# What is account reconciliation?

Every business keeps two records of the same money:

- **The bank's record:** the bank statement, which lists what actually moved in and out of the account.
- **The business's own record:** the ledger (the "books"), kept in accounting software such as QuickBooks or Xero, which lists what the business *thinks* happened.

Reconciliation is the job of proving the two agree, and explaining every place they don't. It's usually done monthly, at period end, before the books are closed.

## A small example

| Bank statement | | | Ledger | | |
|---|---|---|---|---|---|
| Nov 3 | ACH CREDIT ACME CORP | +1,240.00 | Nov 1 | Payment received - Acme Corp INV-1041 | +1,240.00 |
| Nov 5 | ACH DEBIT ULINE | −312.48 | Nov 4 | Bill payment - Uline BILL-551 | −312.48 |
| Nov 7 | MONTHLY SVC FEE | −15.00 | | *(nothing)* | |
| | *(nothing)* | | Nov 29 | Check 1101 - FedEx | −800.00 |

- **Rows 1 and 2 match**, even though the dates and descriptions differ. Banks post a few days after the books, and describe things their own way.
- **Row 3** is a bank fee the business never recorded. That's **missing from the books**, and it needs a journal entry.
- **Row 4** is a check written on Nov 29 that hasn't cleared yet. That's a **timing difference**: it will show up on next month's statement. Nothing is wrong.

At the end, the reconciliation report shows that the bank balance, adjusted for timing items, equals the book balance, adjusted for missing entries. If it doesn't, something is unexplained: a mistake, a missing transaction, or worse.

## Why it's hard

Matching sounds easy. In practice:

- **Shared IDs are often missing.** An invoice number may be in the ledger but not on the bank line.
- **Descriptions don't agree.** "Pacific Gas & Electric" in the books becomes `PGANDE WEB ONLINE*X7Q2` at the bank.
- **Dates drift.** Banks post 0–5 days after the books, sometimes more.
- **One-to-many.** One deposit can cover five invoices, and one payment can be split in two.
- **Look-alikes.** Members on the same $99 plan, or contractors paid a round $500, can't be told apart by amount and date alone.
- **Errors.** Digits get swapped ($1,250 recorded as $1,520), entries get posted twice, and charges appear that nobody recognises.

## Where things go when they don't match

Every unmatched line ends up in one of four buckets:

| Bucket | Meaning | Typical action |
|---|---|---|
| Timing | Recorded on one side, will appear on the other next period | None; carry it forward |
| Missing from books | On the bank statement, not in the ledger (fees, interest) | Add a journal entry |
| Error | Both sides have it, but one is wrong (swapped digits, duplicates) | Correct the entry |
| Real problem | Nobody can explain it (an unknown charge) | Investigate |

## What this project automates

Cascade Reconciliation does the matching and the sorting into buckets, and leaves the judgment calls to a person. It's built around one rule: **never make a wrong match automatically.** A missed match costs a reviewer a click; a wrong match can hide a real problem. See [design.md](design.md) for how.

Today the tool matches **transactions** between two sources (bank vs. ledger). Matching against a third source, such as a payment processor's payout report, is on the roadmap.
