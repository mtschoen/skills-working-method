---
name: ruling-owner-decisions
description: "Use when asked to work through, burn down, triage, or walk a forge queue of issues that wait on the owner's decision (the repo's decision label, for example `owner-decision`), or when about to message the owner about such an issue. Not for a single question that comes up mid-task."
---

# ruling-owner-decisions - research first, then one real decision per turn

## When to use

Use when the task is a queue: several forge issues carry the repo's decision label (for example
`owner-decision`) and the owner wants them cleared. Also use before sending the owner any message
about one of those issues. A single question that arose mid-task is not a queue walk; ask it in
plain words and carry on.

Most items in such a queue are not decisions. They are settled, shipped, hypothetical or hands-on
work that nobody closed. The owner's time goes to the few that are real, one cluster at a time.

## Order the queue

Take priority from the repo's own goals or plan file: milestones in the order the plan lists them,
the active milestone first. Inside a milestone, an issue that blocks other issues goes ahead of its
peers. Items with no milestone go last.

## Research each item before asking

For every item, in this order:

1. Read the whole thread: the body and every comment, every page, never a truncated read. The live
   question may have changed in a late comment; ask the current question, not the body's.
2. Check whether the owner already ruled: in the thread, in a linked pull request, or in a comment
   an agent recorded as an owner ruling.
3. Check whether the work shipped: the pull request merged, and the code on the main branch does
   the thing now.
4. Check whether it is a decision at all (see the routing table).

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

Do the closes and moves before writing to the owner. Closing an item that needs no ruling is an
agent's step, not the owner's, and that holds when the owner is away too: close it, provided the
closing comment says what was checked and what was not, and the issue can be reopened. Do not leave
it open or reopen it as "the owner's step". The exception: where closing means declining a feature
the thread recommended or left open, it is still a real yes-or-no for the owner.

## Cluster the real decisions

Once every item is researched and routed, group the remaining real decisions by the underlying
choice they share. One overarching decision or design choice often settles several issues at once
or makes them moot. Before grouping, cross-check each item against recorded rulings and landed code
again, since a cluster's choice may already be decided. The unit the owner sees is the cluster, not
the issue.

- Each cluster is one decision that names every issue it settles.
- When items in one cluster differ in what closing forgoes (nothing, a small "not now", a declined
  feature), say so and separate them instead of blurring them.
- A short index of the clusters, one line each, may precede the first decision.

## The closing comment

A closing comment has three parts: what was checked, what was not checked, and why the issue had
stayed open (for example the pull request said "Refs" instead of a closing keyword, or its closing
keyword named a sibling issue). It reports only what the owner actually said, in the owner's
words, and only when the thread holds them. Never write a close keyword (fix, close, resolve)
directly before an issue reference in a comment; some forges close the target when a pull request
merges.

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

The decision part is 150 to 250 words, the length of the worked example below. Each option is
one or two sentences: what happens, then what it costs. Measurements, line counts and history stay
on the issue; when the thread lacks them, post them there as a comment and keep the message short.

The message names no other cluster beyond the optional one-line index; a count ("six more after this") is fine. Every issue or
pull request is a full link with a plain-words gloss. Every technical term is replaced by plain
words, or explained in a few words where it first appears.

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
3. Close the issue, or release it for an agent to build, as the ruling implies.
4. Only then bring the next item.

## When an agent must take defaults

If the owner is away and work cannot wait, take the defaults and file one "defaults taken" issue.
It states "default if unanswered" and lists each default. The pull request that ships the defaults
references that issue with a closing keyword in its own closing line, so the issue closes on merge.

## Common mistakes

- Asking about an item the thread, a pull request or the main branch already settled.
- Asking issue by issue when one choice settles several; bring the cluster, naming every issue.
- Blurring items in a cluster whose closing forgoes different things (nothing, "not now", a declined feature).
- Treating a bundle issue as one item instead of routing each sub-item.
- Leaving a no-ruling close, or reopening one, as "the owner's step".
- Asking the owner to confirm the owner's own recorded words, or to answer a dated check-in.
- Citing a stated default and asking the owner to confirm it anyway.
- Queueing a hypothetical for the owner instead of asking for evidence and closing it.
- Posing an owner's hands-on checklist as a decision.
- Sending several decisions at once, or previewing the next ones.
- Writing the decision as a briefing of several hundred words; the owner answers a short one faster.
- Asking the body's old question after a late comment changed it.
- Naming issues by bare number, or leaving technical terms unexplained.
- Leaving a settled issue open without saying why it stayed open.
- Closing comments that speak for the owner.
- Carrying on with other work after the owner replied.
