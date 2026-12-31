---
name: simplifying-a-codebase
description: "Use when a codebase needs simplification: pre-release cleanup, dead or redundant code, duplicate or confusing APIs or concepts, over-abstraction, pivot residue, test bloat, line-count alarm, pre-ship performance pass; also when a lane or review is about to delete something because nothing calls it."
---

# Simplifying a Codebase

## When to use

Use for repository or area reviews, not single changes; also when a lane or review is about to delete something because nothing calls it.
Triggers include release readiness, "would we design it this way from scratch?",
alarming line counts, libraries grown through pivots, dead code, stale docs,
duplicate APIs, cleanup PRs adding more than they remove and proposed deletion
of uncalled scripts, members or tests.

Not for: executing one agreed change across call sites (effective-refactor), coverage gates
(maintaining-full-coverage), lint and analyzer runs (running-linters), or catching shortcuts in your own draft (escalate-over-shortcut).

## Core principle

Delete only redundant code, never merely unused code. "No caller" is a fact to report with the
member's apparent purpose; the owner rules on intent. The lens is the owner's question, and "yes,
this is what from-scratch looks like" is a valid verdict. Do not manufacture findings.

## The pass

A pass is a wave: audit, rank, file, fix, land, re-audit. Judgment stays in the orchestrator seat;
reading and drafting go to lanes.

1. **Frame one owner question.** Name prior fixes so lanes check today's tree
   instead of refiling. Lenses: from-scratch design, consumer features in a
   library, two members for one job, parameters passed the same value at every call site, unset options, vague names.
2. **Fan out read-only area audits** with a shared preamble and scoped briefs
   ([references/audit-lane-brief.md](references/audit-lane-brief.md)). Each usage
   claim needs `path:line`, the exact grep command and count, or `unverified`.
   At most twelve to fifteen findings per lane. Require "Checked and fine"
   to show coverage; a thorough section with no findings is valid.
3. **Reconcile, then rank.** Before filing, one lane merges parallel reports,
   deduplicates by cause and cross-checks conflicts into one list. Rank by
   cross-lane convergence. The orchestrator must re-grep every count before
   quoting it anywhere; counts drift within hours.
4. **Challenge top claims.** Have one lane refute them with independent evidence.
   Uniform verdict wording proves nothing; one evidenced refutation beats ten
   confirmations. Add two fields per verified finding:

   - `origin`: the change that introduced it, one of original gap, refactor left old path, port or
     migration, added beside existing, doc drift, review iteration, parallel work, unknown (decide
     from commit messages and diffs, never from the date alone). Tallied across a wave, origins
     show which prevention check to add to briefs and reviews.
   - `test`: whether an existing test would have caught it (name it), or none.

   Probe release blockers in a throwaway worktree with a throwaway test or the
   built program. Rule on observation: REPRODUCED, NOT REPRODUCED or COULD NOT PROBE.
5. **Tier the findings**: fix now; owner ruling needed (facts, never removal recommendations);
   defer.
6. **File each finding as an issue** with the filing-issues contract, adding one sentence on what
   the from-scratch design is. Rulings go in the issue body, never in comments. Label exactly one
   of agent-ready or needs-design; sequence a flood with a wait label rather than queueing forty
   at once.
7. **Bring decisions to the owner one per turn, with the inventory attached**: every instance of
   the same pattern across the surface, earlier rulings, outside guidance, and one proposed
   consistent rule. Record the ruling in the repository's decision log in the same change.
8. **Implement in lanes** under [references/fix-lane-brief.md](references/fix-lane-brief.md):
   fresh worktree, verify base commit first, targeted tests during iteration,
   one pull request per finding. Treat code-reading findings as unproven: write the
   failing test first. NOT REPRODUCED without product edits is welcome. Send
   disproportionate fixes to a reduction lane under the same brief.
9. **Gate removals mechanically, not by prose**: an approval test that pins the public surface,
   a test that every public member has a production or sample caller, a CI step that at least
   parses every maintained script. Never a regex, reflection or IL guard over source text.
10. **Audit the cleanup pull requests before merging them**, classifying every removed unit
    ([references/removal-classification.md](references/removal-classification.md)). The next
    wave names what this one fixed.
11. **Cold-read:** ask a fresh lane with no prior context what it can't follow in the final area or list,
    what looks left over and what names fail to convey. Confusion is a finding;
    full comprehension is closing evidence.

## Deciding a removal

| Observation | Verdict |
| --- | --- |
| Unused return payload or envelope from an internal member | Retain the call and its side effects; return void and remove the unused payload only after checking construction and return-expression evaluation for observable effects, preserving any such effects |
| Two helpers with identical bodies | Consolidate: delete the duplicate, keep the one every caller's project can reach (check the project reference direction), move its tests onto the survivor |
| Flag with the same value at every call site; option no caller sets | The value every caller passes is the live behavior: inline it, then delete the parameter and the alternative no call site can reach, subject to the compatibility policy |
| Public member with zero consumer callers; a sample prints it | A fact for the owner: classify the sample use by where the value goes, NATURAL (control flow, a computation or a persisted artifact consumes it) or GATE-ONLY (its only destination is a console write or a variable nothing reads); definitions and one example of each in [references/removal-classification.md](references/removal-classification.md); never delete on your own |
| Manual script, diagnostic or dev tool CI never runs | Keep it; add a CI exercise or a syntax parse so it stops looking dead |
| Analyzer or inspection says unused | A candidate list only: grep the whole solution including sibling projects and read one caller |
| Many warnings from one rule; one suppression silences them all | Trace to the production cause and fix it there; per-site suppression with a reason only for deliberate bad-code fixtures |
| Tests asserting the same thing with different inputs | Consolidate, keeping every distinct assertion as a row |
| Production seam that exists for one test | Drive the test another way first; what cannot be replaced stays and is documented |
| Consumer-shaped feature inside a library | Rebuild it in the consumer on a general primitive; measure the primitive before claiming a performance need |
| A dependency would replace hand-written code | The dependency counts toward complexity, a third-party one more so; the net test includes its weight |
| A concept that exists only to serve another retired concept | Delete the concept, not its patches |

## Compatibility and deadlines

Read repository policy before the first verdict. No backward compatibility:
delete in place, no obsolete attribute, dual read paths, "next breaking release"
or asking whether to preserve compatibility. No policy: ask the owner once,
not per item. Land all non-feature cleanup before release regardless of date.
Only the owner raises ship-or-defer.

## Red flags

| Rationalization | Reality |
| --- | --- |
| "Nothing calls it, delete it" | A fact, not a verdict. Find the intent: decision log, documented feature not yet wired, identical consumer code hoisted on purpose. Past passes overturned three of four such recommendations. |
| "CI never runs it" | Manual tools and diagnostics are kept and exercised, not culled. |
| "External consumers might depend on it" | Under a no-compatibility policy this reasoning is void; the question is whether a real use case exists. |
| "Mark it obsolete for now" | Preservation cruft. Delete in place or leave it; never both paths. |
| "The release is next week, defer the public-surface items" | Shape before ship. Cleanup is pre-release work unless it adds a feature. |
| "One suppression line fixes all 27" | It hides the next real hit. Trace to the cause. |
| "The analyzer says unused" | Cross-project false positives are routine. Grep and read a caller. |
| "Net-negative lines, so cut the test" | Net-negative is the expectation, not a rule; every distinct assertion survives. |
| "Net-negative lines, so skip the CI exercise" | A kept tool's parse step adds lines and is still the simplification: it turns "looks dead" into "demonstrated". |
| "A library would replace this file" | Count the dependency's weight before calling it simpler. |
| "The report needs findings" | "Checked and fine" is a result. |

## Pull request shape for a cleanup

The body starts with `## Problem` (what was observed, not the fix), then `## Change` by file, then
`## Consumer migration` by file when a public surface moves, and a net-effect line: test functions,
cases and lines removed, insertions and deletions. No narrative comments in code about what was
removed. Docs describe the current contract only, with no tombstone sentences about retired
designs. When a cleanup pull request adds more than it deletes, ask whether the simplification goal
was met before opening it.

## Performance pass

A performance pass is the same wave with measurement as the evidence: baseline on a quiet machine,
interleaved runs, the same harness before and after in every pull request body, and digging until
the ranked options are exhausted. Method and rules in
[references/performance-pass.md](references/performance-pass.md).

## Common mistakes

- Quoting a lane's count in a ruling without re-grepping it in the orchestrator seat.
- Writing "remove it" where the finding is a fact and the owner has not ruled.
- Posing an owner question without the inventory of every instance of the pattern.
- Keeping the finished plan, audit reports or lane briefs in the repository; delete them when the
  wave is done, git history is the archive.
- Running the full suite in every lane; targeted tests while iterating, full suite in CI.
