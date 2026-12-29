# Worked example (invented)

A market scan says a rival's starter plan costs $12, the market grew 40% to $2.1 billion from $1.6 billion and "most
buyers switch within a year".

## Ledger

```csv
id,claim,source,status,checked_on,evidence,used_as_evidence,note
C1,Rival starter plan costs $12 per month,https://rival.example/pricing,Verified,2026-11-20,pricing table row 1; archived archive/rival-pricing-2026-11-20.pdf,yes,
C2,Market grew 40% to $2.1 billion from $1.6 billion,https://research.example/report,Wrong,2026-11-20,page 4,no,1.6 to 2.1 is 31% not 40%
C3,Most buyers switch within a year,https://blog.example/post,Unverified,,,yes,no number or study behind it
```

## Check

```text
$ python3 scripts/claim_ledger.py check ledger.csv --max-age 90
Verified: 1 / Unverified: 1 / Wrong: 1
BLOCKING: C3: Unverified but used as evidence
(exit 1)
```

C3 comes out of the evidence (`used_as_evidence` to no) and the plan drops the line. A second run exits 0.

In March the same ledger run with `--max-age 90` prints `WARN: C1: price, limit or law claim last checked 120 days
ago`, so the pricing page is read again before the deck goes out.

## Hand-back

- Tally: 1 Verified, 1 Wrong (arithmetic), 1 Unverified.
- Cut from the evidence: C3.
- Changed meaning: C2's growth is 31%, not 40%.
