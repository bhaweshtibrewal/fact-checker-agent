# The mechanical pass

Save an archived copy of each Verified source (a saved page, a PDF or a web archive link) and put its path or link in
`evidence` next to the location. Pages change; the archived copy keeps the evidence checkable later.

Run this before reading a single claim. It is cheap and catches invented sources fast.

1. **List every URL.** `claim_ledger.py urls report.md`. The cleaner undoes common export damage:
   - escaped characters such as `https\://`, `www\.` and `\_`
   - trailing punctuation and closing brackets from the sentence
   - footnote numbers glued onto the end of a link after a file extension (for example `.html12`)

   It cannot tell a glued footnote from a real path ending in digits such as `/items/12`. Look at those by eye.
2. **Cross-check against the cited list.** `claim_ledger.py crosscheck report.md` compares links in the body with the
   works-cited (or references) section. A link used in the body but missing from the list is a suspect. Check suspects
   first.
3. **Fetch.** `urls report.md --check-urls` requests each link once with a short timeout. A 404 or a DNS error settles
   the source as missing. A 200 only proves the page exists. Some sites block scripts (403), so open those by hand.
   It ends with exit code 1 when a link does not answer with 2xx. Addresses inside your own network are named and never called.
4. **Then read.** For each claim, open the source and look for the exact statement. Record where you found it.

Large reports: split the claims into batches of about ten and give each batch to a separate checker, then merge the
verdicts into one ledger. Base the final write-up on the report whose claims verify best, not the longest one.
