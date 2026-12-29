---
name: research-first
description: "Use when facing a decision before design, planning, custom code, refactoring, tool or protocol selection, or debugging an unfamiliar error. Requires a web search, or Read/Grep for codebase-only questions, before acting; user narration does not trigger it."
---

# research-first - search before you decide

## When to use

Search before acting on decisions you face, not when the user narrates plans.
Prefer maintained libraries, official docs and recent issues to training-data recall.

## The rule

Run the search tool **before**:

- **Designing or planning** an approach to a non-trivial problem.
- **Implementing custom code** for something a library likely already does.
- **Refactoring or extracting** code into a new shape/abstraction.
- **Choosing a tool, library, protocol, or format.**
- **Debugging an unfamiliar error** (a message/stack you don't already
  recognize from this session).

Default to **WebSearch** for current libraries, API changes and known pitfalls.
Use **Read/Grep instead** only for purely local questions ("where is X defined
here", "what does our wrapper do"). For mixed or uncertain cases, search the web too.

## What counts, what doesn't

- **A decision you face** -> search. "What's the right way to rate-limit
  this?" / "Is there a maintained client for this API?" / "Why does this
  error happen?" all trigger a search.
- **User narration** -> "I'm going to add a cache here" states a plan, not
  a request for guidance. Take it as context; don't search.
- **Listing terms doesn't count.** "I would search for X" isn't execution.
- **Only skip** the same query already run for this question this session.
  Search again for each new topic or sub-decision, even immediately after
  a related search. "WGC behavior for minimized windows" doesn't answer
  "which event API detects a stalled capture".

## Why this is a default-on nudge

"I already know this" risks stale assumptions; a redundant search costs a few
seconds. `hooks/prompt-reminder.sh` fires on **every** owner-typed prompt,
skipping harness-generated task notifications and teammate messages. Track
prior searches yourself; the hook doesn't.

## Relation to running-spikes

Search is usually the cheaper first step. If a small experiment can settle
observable external behavior, use `running-spikes` (if installed) when reading
is inconclusive or running is cheap.

## Examples

**Triggers a search:**

> User: "Let's add retry-with-backoff to the HTTP client."
> Agent: [WebSearch for the language's maintained retry/backoff libraries
> and current best practice] -> then proposes using one instead of
> hand-rolling.

**Does not trigger (narration):**

> User: "I'm about to bump us to the new SDK version, just FYI."
> Agent: absorbs as context, no search.

**Codebase-only (Read/Grep, not web):**

> User: "Why does our `retry()` give up after 3 tries?"
> Agent: Grep/Read the local `retry()` implementation.
