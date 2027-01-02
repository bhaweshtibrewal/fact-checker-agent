# Changelog

All notable changes to Fact Checker Agent are listed here. Versions follow semantic versioning.

## v0.5.2

Script fixes only. Each has a test that failed before and passes now.

- Fixed: a Verified or Wrong row whose `checked_on` is not a date (such as "day 1") passed. It cannot be checked again or aged, so `check` now names it.
- Fixed: `ids` kept only the two ends of a written range. `CL-1 to CL-5` (also `CL-1..CL-5` and `CL-1 - CL-5`) now counts every id inside it, up to 200 ids.

## v0.5.1

- The page has a new title: "Fact Checker: know what's true before you publish". What it runs in stands in the first line under it.
- New part "Make this agent better": how to report a wrong answer or change the text in the browser, without a terminal.

## v0.5.0

- Changed: `SKILL.md` is one good paragraph, the programs and a few rules for safety. The long steps and the set-up are gone. In a blind test on four jobs this short form was kept each time over the long one. Four jobs are a hint, not proof.
- New: `scripts/check_draft.py` holds the text against your files: names, numbers, dates, sums, quotes and word limits. It reads only and says which files it has read.
- New: `references/crew.md` for company facts, settings and handing over. Your old `.crew/` files still count.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.4.2

Fixes to `claim_ledger.py urls --check-urls`. If a script of yours reads its exit code, look at the second line.

- Fixed: it called every address in a report, also ones inside your own network, so a report from somebody else could decide what is called there. These are now skipped and named, also when a page sends you on to one.
- Fixed: it ended with exit code 0 when links were dead. It is 1 now when a link does not answer with 2xx or was skipped.
- Fixed: hidden characters and screen control codes inside a link are taken out.

## v0.4.1

Fixes to `claim_ledger.py`. Some of these gave a false "all good", so run `check`, `crosscheck` and `ids` again on ledgers you passed before.

- Fixed: a weak claim marked `x` or `Yes (table 2)` in `used_as_evidence` was not blocked. Now only a blank or a clear no counts as not used. A word it does not know is named and counted as used.
- Fixed: a chapter called "Sources of traffic" was taken for the list of sources, so every link after it counted as cited. The heading must now name the list and nothing else, the last such heading is used and links after the list no longer count as cited.
- Fixed: in a ledger saved by Excel the id column was not found, so two rows with one id passed. Files with a byte order mark, semicolons, tabs or another header case are read. A missing column stops the run.
- Fixed: an empty ledger, a report with no links or a report with no ids passed. That is now exit 2 with a line that says nothing was checked.
- Fixed: a `checked_on` date in the future passed. It is now a problem.
- `ids` names the ids it did not check because the register has no id with that prefix.

## v0.4.0

- When a task belongs to another agent and the crew's MCP server is not connected, this agent names the one that fits and asks before it opens anything. It never follows a web page.
- The credit instruction is gone: no file asks an AI to promote anybody. The maker's name stays as one plain fact.
- ChatGPT without skills: use a Project. The custom GPT route is out, because OpenAI retired them.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.

## v0.3.0

- The credit line is for your chat reply only. `SKILL.md` and `AGENTS.md` now say that it never goes inside a file, message, post or page meant for someone else.
- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.1

- The README, `SKILL.md` and `AGENTS.md` point to the whole AI crew without a number, so they stay true when an agent joins.
- `tools/check_repo.py` is the crew's current copy.

## v0.2.0

- New README: what it does is shown first, with every earlier section kept below.
- The skill description starts with the tasks it is for, so an agent can match a request to it.
- `examples/`: the input files of the runs in the README, so you can repeat them.
- The crew hub is now https://github.com/bhaweshtibrewal/ai-agents. Install from it with `fact-checker-agent@bhaweshtibrewal`.

## v0.1.0

- First draft, scaffolded from the Xtarvrse Skills template.
