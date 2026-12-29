# The three statuses

| Status | Means | Needs |
|---|---|---|
| Verified | You opened the source and it says this, in substance and in detail. | `checked_on`, `evidence` (where on the page: a heading, a table row, a quoted sentence of a few words) |
| Unverified | Not checked yet, the source cannot be reached or it is behind a login. | nothing, but it may not be used as evidence |
| Wrong | The source does not exist, does not say this or says something different. | `checked_on`, a `note` saying what is wrong |

## Edge cases

- **Right in substance, wrong in detail** (the trend is right, the number is off): mark Wrong for the claim as
  written. If the corrected claim matters, add it as a new row with its own status.
- **A real page that never says the claim:** Wrong. A working link proves the page exists, not the claim.
- **Several sources agree:** that helps only if they are independent. Five articles quoting one survey count as one
  source. Go to the survey.
- **Two sources disagree:** settle it on the primary source (the original study, the official docs, the law text).
  Never by majority vote.
- **An unsourced number:** Unverified until you find where it came from.
- **A claim that clashes with known facts, simple sums or your project's data:** Wrong unless a primary
  source proves the surprise. Say why in the note.

Keep failed rows in the ledger with their status. Deleting them hides how weak the report was.

## Digest first, then CLEAN or HOLD per piece

- When many pieces come from one shared digest, check the digest against primary sources before checking the
  pieces. A fix pass that runs through a wrong digest puts the same errors back.
- Then give each piece one verdict: CLEAN when every specific is Verified, HOLD when any is Unverified or Wrong.
- You may cut a sentence to turn HOLD into CLEAN. You never rewrite one: a rewrite is a new claim nobody checked.
- Report the HOLD pieces with the line that held each one, so the owner can answer or cut.
