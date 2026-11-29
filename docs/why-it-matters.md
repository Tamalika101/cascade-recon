# Why it matters: the Synapse collapse

In April 2024, a fintech middleman called Synapse filed for bankruptcy. Its own records of whose money was where didn't match the banks' records. About 100,000 people lost access to their savings for months [11], and tens of millions of dollars have never been traced. Regulators put the failure in reconciliation terms. This page explains what happened and what transaction-level matching would and wouldn't have changed.

## What Synapse did

Synapse sat between consumer fintech apps (Yotta, Juno, Copper and others) and a handful of small partner banks (Evolve Bank & Trust, Lineage Bank, AMG National Trust, American Bank). Customers' money sat at the banks in large pooled accounts. **Only Synapse's ledger said how much of each pool belonged to whom.**

From mid-2023, Synapse spread customer money across several banks through a "cash management" program. According to the US Consumer Financial Protection Bureau (CFPB), Synapse directed those transfers and was responsible for making sure its records matched the banks' records. [1]

## What went wrong

**The gap was known early and left open.** The CFPB's complaint says that as early as September 2023, Synapse's records showed more customer money at its original partner bank than the bank actually held. Both companies knew of a deficit of tens of millions of dollars. They blamed each other, and nobody resolved it. [1]

**Money moved in large blocks.** In October and November 2023, Synapse had Evolve move all of Yotta's customer funds, about $182 million, and all of Juno's, about $43 million, to other banks, plus more than $90 million belonging to another fintech's users. [2]

**The ledger contradicted itself.** Evolve told the bankruptcy court that Synapse's ledger showed about $109 million held for Yotta customers across a network of banks on April 11, 2024. About a month later, it showed just $1.4 million, and Evolve said no money had gone out to customers in between. [3]

**Then the lights went off.** Synapse lost its largest customer, Mercury, filed for Chapter 11 on April 22, 2024, and in May stopped sending the banks its daily ledger reports. The banks froze every account. [1][4]

## The size of the gap

The court-appointed trustee, former FDIC chair Jelena McWilliams, compared the records in June 2024. Fintech customers' balances added up to $265 million; the banks held about $180 million against them. [5] The estimate was later revised to a range of $65–96 million. [6]

Then reconciliation after the fact turned out to be almost impossible. The trustee reported that the exact amounts and sources of the shortfall had not been established, citing the difficulty of accounting for the money movements and the complexity of any reconciliation. [7] With no money left to pay forensic accountants, reconciliation work wound down, and the bankruptcy case was dismissed in November 2025, 19 months after the collapse. [8][9]

## The human cost

- Some customers waited more than eight months to reach their money; many reported being unable to pay rent and bills. [1]
- At Yotta alone, 13,725 customers said they were offered a combined $11.8 million against $64.9 million deposited. [10]
- The CFPB's complaint names the cause: Synapse failed to keep adequate records of where consumers' funds were, and failed to ensure those records matched the partner banks' records. [1]

## Would a tool like this have helped? Honestly: partly

**Where it would have helped:**

- **An earlier, specific warning.** Matching every Synapse-directed transfer against each bank's statement, every day, would have turned the September 2023 gap into a list of specific unmatched transfers months before the collapse, instead of a disputed total.
- **Transfers that leave but never arrive.** A $182 million transfer should appear on two bank statements and in the ledger. A transfer that leaves one bank and never lands at the other is exactly the "missing from the books" exception this pipeline produces.
- **A trail that survives.** The trustee couldn't reconstruct where the money went. This pipeline records every match with the rule or model that made it, its confidence and a reason. That record is what was missing.

**Where it wouldn't:**

- **Per-customer shares are invisible to the bank.** Banks saw one pooled balance; only Synapse's ledger split it by customer. Matching can prove the pooled movements, but not each person's share, unless the bank also keeps per-customer records. The FDIC has since proposed requiring exactly that. [10]
- **A known gap still needs an owner.** People saw the mismatch in 2023 and argued instead of resolving it. A tool surfaces exceptions; someone has to act on them.
- **More than two parties.** Synapse involved several banks and a brokerage. That needs three-way (or n-way) matching, which is on this project's roadmap.

**What to be careful not to claim:** the mismatch didn't cause Synapse's bankruptcy; losing Mercury's business did. The mismatch is what turned the bankruptcy into a disaster for customers. And no one has been found to have taken the money, so this is a story about records, not proven fraud.

## The lesson for this project

Reconciliation is only possible while the data is fresh. Done daily, at the level of individual transactions, with every decision recorded, it's routine. Done after the fact, across companies that blame each other, it may never be finished. That's why this pipeline matches transactions (not only balances), treats every unmatched line as an exception that needs an owner, and keeps a full audit trail.

## Sources

1. CFPB, [complaint against Synapse Financial Technologies](https://files.consumerfinance.gov/f/documents/cfpb_synapse-financial-technologies_complaint_2025-08.pdf) (August 2025), and [enforcement action page](https://www.consumerfinance.gov/enforcement/actions/synapse-financial-technologies-inc/)
2. American Banker, [Evolve Bank update and fresh lawsuit in Synapse bankruptcy](https://americanbanker.com/news/evolve-bank-update-fresh-lawsuit-in-synapse-bankruptcy)
3. CNBC via NBC New York, [Nearly $109 million in deposits held for Yotta's customers vanished, bank says](https://nbcnewyork.com/news/business/money-report/nearly-109-million-in-deposits-held-for-fintech-yottas-customers-vanished-in-synapse-collapse-bank-says/5527522)
4. TechCrunch via Yahoo News, [Synapse's collapse has frozen nearly $160M from fintech users](https://news.yahoo.com/news/synapse-collapse-frozen-nearly-160m-150000528.html)
5. NBC News, [Synapse bankruptcy trustee says $85 million of customer savings is missing](https://www.nbcnews.com/business/business-news/synapse-bankruptcy-trustee-says-85-million-customer-savings-missing-fi-rcna156108)
6. Yahoo Finance, [A fintech collapse is rippling through a small corner of the banking world](https://malaysia.news.yahoo.com/a-fintech-collapse-is-rippling-through-a-small-corner-of-the-banking-world-143054499.html)
7. PYMNTS, [Synapse bankruptcy trustee seeks Chapter 7 or dismissal](https://www.pymnts.com/legal/2025/update-synapse-bankruptcy-trustee-seeks-chapter-7-or-dismissal/)
8. PYMNTS, [Frozen funds still unresolved as Synapse bankruptcy nears conclusion](https://www.pymnts.com/?p=2683619)
9. Banking Dive, [Synapse bankruptcy case tossed](https://www.bankingdive.com/news/synapse-bankruptcy-case-tossed/805575/)
10. NBC News, ['I have no money': Thousands of Americans see their savings vanish in Synapse fintech crisis](https://www.nbcnews.com/business/consumer/-no-money-thousands-americans-see-savings-vanish-synapse-fintech-crisi-rcna181419)
11. Banking Dive, [Synapse partner banks hit with lawsuit over fund mismanagement](https://www.bankingdive.com/news/synapse-partner-banks-evolve-amg-lineage-american-bank-hit-with-lawsuit-over-fund-mismanagement/734219/)

Trustee status reports are filed in *In re Synapse Financial Technologies, Inc.*, Case No. 1:24-bk-10646-MB (Bankr. C.D. Cal.).
