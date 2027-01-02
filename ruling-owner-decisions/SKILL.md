---
name: ruling-owner-decisions
description: "Use when asked to work through, burn down, triage, or walk a forge queue of issues that wait on the owner's decision (the repo's decision label, for example `owner-decision`), or when about to message the owner about such an issue. Not for a single question that comes up mid-task."
---

# ruling-owner-decisions - research first, then one real decision per turn

## When to use

Use to clear a forge decision queue (e.g., `owner-decision`) and before any
message to the owner about those issues. Not for a single question that comes up mid-task.
Ask that plainly and continue. Reserve owner time for real decisions, one cluster at a time.

## Order the queue

Follow the repo's goals or plan file: milestones in the order the plan file lists
them (active milestone first), blockers first within each milestone, items without
milestones last.

## Research each item before asking

For every item, in this order:

1. Read the entire body and every comment on every page, never truncated.
   Ask the current question; a late comment may supersede the body.
2. Check for owner rulings in the thread, linked pull requests and agent-recorded comments.
3. Verify shipment: the pull request merged **and** main now does the work.
4. Check whether a decision remains using the routing table.

## Route each item

Take the first row whose predicate holds.

| If | Then |
| --- | --- |
| A ruling is recorded and carried out | Close with a comment. Do not ask. |
| A ruling is recorded but not carried out | Remove the decision label and release the issue for an agent to build, with a comment pointing at the ruling. Do not ask again. |
| Already fixed or moot on the main branch | Close with a comment. Do not ask. |
| The body states a default if unanswered and the defaults are on the main branch | The defaults stand. Close with a comment naming the pull request that shipped them. Do not ask the owner to confirm. |
| Hands-on steps only the owner can do (a checklist, something to look at or click), or a dated check-in | Move it to wherever the repo tracks owner to-dos, take it out of the decision queue, and mention it in one line. Do not pose it as a question. |
| The issue asks the owner to confirm the owner's own recorded words | Quote them on the issue and proceed as the words say. Do not ask. |
| A bundle issue (a list of parked questions) | Break it into sub-items and route each sub-item on its own through this table. |
| A hypothetical: no observed incident, log or reproduction | Comment asking for evidence, remove it from the decision queue, and close it as reopenable. |
| Otherwise | It is a real decision. Cluster it (next section), then ask. |

Close and move items before messaging the owner. Even while the owner is away,
close items needing no ruling if reopenable and the comment states what was
and wasn't checked. Never leave or reopen them as "the owner's step".
Declining a feature the thread recommended or left open still needs an owner yes-or-no.

## Cluster the real decisions

After researching and routing everything, recheck each item against rulings and
landed code. Group remaining decisions by shared choice for the owner.

- Each cluster is one decision that names every issue it settles.
- When items in one cluster differ in what closing forgoes (nothing, a small "not now", a declined
  feature), say so and separate them instead of blurring them.
- A short index of the clusters, one line each, may precede the first decision.

## The closing comment

Give three parts: what was checked, what wasn't and why the issue stayed open
(e.g., "Refs" instead of a closing keyword, or a keyword naming a sibling).
Attribute only the owner's exact words present in the thread. Never put a
closing keyword (fix, close, resolve) directly before an issue reference in a
comment; some forges close the target on merge.

## The message to the owner

Plain chat with full context, not a one-sentence question widget. The message has these parts, in
this order:

1. **Closed without asking** (omit if none): one line per item, a full link plus what it was in
   plain words.
2. **Exactly one decision** (one cluster), written as:

   - what the work is, in plain words, before any identifier;
   - what is stuck on it: name each issue the choice settles or blocks, and the milestone;
   - the options, each with its practical consequence;
   - what was verified and what was not;
   - a recommendation and the reason for it.

3. **Last line: one question** naming the options, shaped "Should X (my recommendation), or Y?"

Use 150 to 250 words for the decision, the length of the worked example below.
Give each option one or two sentences:
outcome, then cost. Keep measurements, line counts and history on the issue;
post missing details there as a comment.

Name no other cluster outside the optional index; a count ("six more after this")
is fine. Give every issue and pull request a full link and plain-words gloss.
Replace technical terms or explain each briefly at first use.

### Worked example

> Closed without asking:
>
> - [Issue 88](https://forge.example/photos/issues/88), thumbnails blurry on retina screens: the
>   fix merged in [PR 91](https://forge.example/photos/pulls/91) and the main branch renders them
>   sharp; the PR said "Refs", so it never closed.
>
> The photo library tool can import pictures from a phone, and it must decide what to do when two
> pictures have the same file name but different contents. Right now it overwrites silently.
> This blocks [issue 102](https://forge.example/photos/issues/102) (the phone-import screen) and
> [issue 103](https://forge.example/photos/issues/103) (the import report), both in the
> "1.0 import" milestone, which is the active one.
>
> Option A: keep both by adding a number to the new file's name. Nothing is lost; the library grows
> with near-duplicates. Option B: ask on every clash. Safest, but an import of a thousand pictures
> can stop a hundred times.
>
> I read the whole thread; nobody has ruled. I did not test a real phone import. I recommend A,
> because lost photos cannot be recovered and extra copies can be cleaned up later.
>
> Four more items wait behind this one. Should clashes keep both files (my recommendation), or ask
> each time?

## When the owner replies

Stop other work and apply the reply first. Any typed reply is an answer or a redirect: free text
matching none of your options counts, and so does a question back. Answer a question back with
research, then re-ask in the same shape. Applying an answer means:

1. Post an "Owner ruling" plus the date comment on the issue, quoting the owner's own words.
2. Remove the decision label.
3. Close the issue, or release it for an agent to build, as the ruling implies. Recording a ruling does not release the work: on a repository that
   [pr-crew](https://github.com/mtschoen/schoen-lab) works, also swap any hold label for `agent-ready`, run `pr-crew skip` on a job parked for that
   issue (check its worktree first for unpushed work), and confirm with `pr-crew drain-order` that the issue is listed.
4. Only then bring the next item.

## When an agent must take defaults

If the owner is away and work cannot wait, take the defaults and file one "defaults taken" issue.
It states "default if unanswered" and lists each default. The pull request that ships the defaults
references that issue with a closing keyword in its own closing line, so the issue closes on merge.

## Common mistakes

- Asking stale or settled questions, reconfirming recorded words or stated defaults.
- Routing a bundle whole, asking per issue instead of per choice, or blurring different sacrifices.
- Leaving or reopening settled work for the owner, omitting why it stayed open or speaking for the owner.
- Sending hypotheticals, checklists or dated check-ins as decisions.
- Multiple decisions, previews, several hundred words of briefing, bare numbers or unexplained terms.
- Continuing other work after a reply.
