---
name: filing-issues
description: "Use when opening a forge issue, ticket, or follow-up for an observation during work, or triaging or rewriting an existing issue. Routes small fixes to immediate repair and repeat sightings to existing issues, then requires mechanism or incident evidence before the create call."
---

# filing-issues - tie the sighting to its mechanism

## When to use

Use **before** creating a Gitea, GitHub or GitLab issue, ticket or follow-up
for a failed job, wrong review, flaky gate, loose end at session close or
mid-task "we should". Also use when triaging or rewriting others' issues.
Identify each defect as a mechanism issue or incident report and include
identifiers so later readers can connect sightings.

## Route before you write

Classify intent with `pushback` first. An owner's idea is a **Proposal**:
record the possibility and context without inventing a mechanism,
implementation order or acceptance criteria. On a repo whose automation
adopts new issues, verify the repo has the hold label that automation honors
(`needs-design` for pr-crew) and include it at creation, never later; if the
forge can't guarantee that hold, use the project's plan or notes instead. Promote only on an actual request for the work.

For everything else, take the first branch whose predicate holds:

1. **Small in-scope defect**, not speculation: one file, mechanical, no
   design choice, under about five minutes (formatting drift, wrong argument
   order, flag typo). Fix now in the current change or a one-commit PR. Don't file.
2. **Known mechanism:** search open issues by component and wrong behavior,
   not PR number. On a match, comment with new evidence as below. Don't refile.
3. **Otherwise file:** a mechanism issue for a known cause, an incident report
   for an unknown one. Never guess to fill the template.

Search means running the query, not remembering. Gitea:
`GET /repos/{owner}/{repo}/issues?state=open&type=issues&q=<words>`. GitHub:
`GET /search/issues?q=repo:{owner}/{repo} is:issue is:open <words>`. GitLab:
`GET /projects/{id}/issues?state=opened&search=<words>`.

## The issue contract

**Title.** Mechanism issue: the component and the wrong behavior, true
of every sighting. Incident report: what happened, where, when.

**Body**, in this order:

- **Mechanism:** what component does what wrong, one to three
  sentences. Incident report: "Unknown", then the leading hypothesis
  if there is one, labeled as a hypothesis.
- **Evidence:** every sighting as a bullet with the identifiers that
  make it re-findable: PR, job id, sha, timestamp, file path, log line,
  host and load if timing is involved. Two sightings on different
  inputs beat one.
- **Detection:** how a recurrence would be caught automatically once
  fixed: the guard, test, status check, or log line that would go red.
  Incident report: what to capture next time it happens (the log, the
  process tree, the coverage diff) so the mechanism can be identified.
- **Done when:** the observable state that closes the issue. Mechanism
  issue: not "fix the reviewer" but "the review body's reviewed sha
  equals the PR head at post time, enforced by a test". Incident
  report: "mechanism identified and this issue linked or merged into
  its mechanism issue" is a complete answer.
- **Decision:** one question a human must answer before work starts, or "None"
  for an unambiguous next step. The choice must change what gets built or run. When the options
  include a reversible, code-only fix you would recommend anyway, that is not
  a decision: state it as the recommended fix, set Decision to "None" and list
  alternatives in one line for redirection. Unnecessary choices stall work:
  September 2026 Windows test churn ("fewer files, RAM disk, or accept")
  waited seven weeks off the crew queue; sibling bugs shipped in days.
  Record an already-taken, unblocked default on the work issue without
  filing a decision. Hands-on owner-only steps and dated check-ins ("ask again
  in a few days") are not decisions: put them with repository owner to-dos instead. Quote the owner's recorded
  words and proceed; never ask for reconfirmation.
- **Related:** each existing issue number this touches and the
  relation in two words: "same class", "blocks", "superseded by",
  "possible cause", or "None".

**Labels:** whatever the repo's triage reads (agent-ready,
needs-design, needs-info), set to match the Decision line. An incident
report with no hypothesis usually wants the label that means "needs
investigation", not the one that means "ready to implement".
An issue whose Decision line is "None" never carries the label that
waits on the owner's decision.

**Milestone:** set at creation on every issue, including Proposals, for
visibility in the owner's priority queue. Query every page of open milestones,
read each description and attach the goal this issue serves.
Gitea: `GET /repos/{owner}/{repo}/milestones?state=open` (without the
explicit state it can return closed ones; it sends no next link, so
raise `page` until the rows read reach `X-Total-Count`), then
`"milestone": <id>` in the create body (the integer id, not the
title). GitHub:
`GET /repos/{owner}/{repo}/milestones`, then `"milestone": <number>`.
GitLab: `GET /projects/{id}/milestones?state=active&include_ancestors=true`
(group milestones are assignable too), then `milestone_id` with the
returned global `id`.

Before moving on, compare returned labels and milestone (Gitea `milestone.id`,
GitHub `milestone.number`, GitLab `milestone.id`) with the request. Without
write access (Gitea: issue-write; GitHub: push), creation can silently drop
both. Report any omission or mismatch as pending: give someone with write access the issue
link and exactly what to apply. Don't refile or use the no-fit fallback.

If none fits after all pages, including when none exist, propose a title
and one-sentence description of the goal shared with likely sibling issues,
not this issue's title. The owner decides.

- **A human is in the session:** before the create call, name the
  milestone you propose and why the existing ones do not fit, and ask
  whether to create it. On their yes, create it, then file the issue
  with it attached.
- **Nobody to ask (unattended run):** file without a milestone, add the
  label that means "waiting on a human" (needs-info), and put the
  proposal in the Decision line:
  `Milestone: none of <titles> fits because <reason>; proposed: "<title>" (<description>). Create it, or which one?`

## Comment contract (branch 2)

"Another instance:" then the Evidence bullet for the new sighting, then
one line if it changes the Mechanism or Detection.

## Example: mechanism issue

Sighting: the reviewer graded PR 2517 round 4 on sha 6d43b389; head was
951cbfc6, pushed forty minutes earlier, with all three findings fixed.

> **Title:** reviewer grades the sha it was enqueued with, not the PR
> head at run time
>
> **Mechanism:** the review job resolves the head sha at enqueue and
> never re-reads it, so any push during the queue wait is invisible to
> the grade.
>
> **Evidence:**
>
> - PR 2517 round 4: reviewed 6d43b389, head 951cbfc6
> - PR 2513 round 3: reviewed 7379d4e7, head 8aa82c5c
>
> **Detection:** a test asserting the posted review's reviewed sha
> equals the PR head fetched immediately before posting.
>
> **Done when:** that test exists and passes; a push during queue wait
> produces a review of the new head or a requeue.
>
> **Decision:** re-review the new head, or requeue and lose the slot?
>
> **Related:** #2476 same class (job trusts state captured at start).

Milestone: `reliable-reviews`, the open milestone whose description
is "grades an author can act on without re-checking".

## Example: incident report

Sighting: a coverage gate read 99% against a 100% floor on one CI run
and 100% on a rerun of the same commit; nothing was inspected.

> **Title:** tools coverage 99% on main 7be46b8a at 03:12 UTC, 100% on
> rerun at 03:40, no code change
>
> **Mechanism:** Unknown. Hypothesis: a timing-dependent branch in the
> dashboard code is skipped under load (runner load 9.4 at 03:12, 4.1
> at 03:40).
>
> **Evidence:**
>
> - main 7be46b8a, run at 03:12 UTC on steamdeck: 99%, coverage report
>   not saved
> - main 7be46b8a, rerun at 03:40 UTC on steamdeck: 100%
>
> **Detection:** keep the coverage XML from every red run as an
> artifact so the missed line is readable without a repro.
>
> **Done when:** the missed line is identified and this issue is linked
> to or merged into its mechanism issue.
>
> **Decision:** None.
>
> **Related:** None.

## Common mistakes

- Duplicate filings: one mechanism, one issue, N evidence bullets.
- Invented causes: if uninspected, say Unknown.
- "CI was flaky last night" without sha, job, time and host.
- Missing or late Proposal hold: automation may already have adopted it.
- Filing ten-second fixes instead of checking branch 1.
- Symptoms without Detection and Done-when, forcing fresh diagnosis.
- Decision labels on "None", defaults already taken, chores, check-ins or recorded words.
- Implicit Decision: third week, zero comments.
- Missing milestone without a question, nearest-fit guesses or creation without owner approval. Wrong milestones silently reorder work.
- Asking "which milestone?" without a proposed goal title and description.
