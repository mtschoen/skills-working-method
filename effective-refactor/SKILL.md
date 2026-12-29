---
name: effective-refactor
description: "Use when changing code shape without changing behavior: renames, signature or data-shape changes, moves, extraction, removal, or repeated edits across call sites. Traverses the reference graph with semantic tools or compiler errors and recognizes when entanglement requires a migration plan."
---

# Effective Refactor

## When to use

Use for behavior-preserving symbol renames or deletions, signature changes,
method or module extraction, moves and data-shape conversions. Watch for
repeated hand edits across files, mass renames, API migrations, "update all
usages", widely used function or config removal, distant breakage and doubts
about whether a change is too entangled.

Never enumerate the reference graph by hand: it wastes context and silently
misses dynamic or string references. Refactoring tools traverse the graph,
compilers and type checkers enumerate it, tests sample it.

Three strategies, in escalation order:

1. **Mechanical tool** - the operation is expressible as one tool invocation.
2. **Break and chase** - make the breaking change at the definition, let the
   error surface enumerate the work.
3. **Not a refactor** - the change is too entangled to break-and-fix in place;
   it becomes a migration plan.

## Scope probe (always, before choosing)

1. **Start from green.** Run tests and record the baseline. Commit or stash
   for a clean tree and known-good return point.
2. **Count, don't read.** Count usages and files with `grep -rn '\bsymbol\b'`
   or the language's reference finder. Read only the definition and two or
   three representative call sites.
3. **Pick the strategy.** Purely mechanical (every site gets the same change)
   and a tool exists: Strategy 1. Selective or semantic (sites diverge, shape
   changes): Strategy 2. Suspected deep entanglement: run Strategy 2 as a
   read-only probe (below), then decide.

## Strategy 1: mechanical tools

Rename a symbol, extract a block or move a member with one semantic invocation
instead of N hand edits. It sees scopes, shadowing and imports. Never regex-replace
what a semantic tool can rename: `proc` inside `batch_proc`, same-named locals,
strings and comments can all change silently.

Per-language tool table and invocation shapes: [references/mechanical-tools.md](references/mechanical-tools.md).

Review `git diff` (the tool's idea of the operation may not match yours), run tests, then commit the operation alone.
If no tool covers the language or operation, use Strategy 2.

## Strategy 2: break and chase

Use for signature changes, data-shape conversions, function retirement or partial renames.

1. **Break the core.** Delete or rename the most deeply-linked symbol, change
   the signature, remove the field. Break the definition, not the call sites.
2. **Run the error surface** (table in
   [references/break-and-chase.md](references/break-and-chase.md)): the
   compiler in C#/C++/Go/Rust/Java, `pyright`/`mypy --strict` in Python,
   `tsc --noEmit` in TypeScript, the test suite as the surface of last resort.
   Every error is one work item with a file and line attached.
3. **Fix sites off the list, re-run, repeat** until green. Do not also grep
   ahead - trust the list, it re-derives itself on every run.
4. **Divergent call sites** (some usages keep old behavior, some get new): give
   each behavior its own well-named symbol, delete the old one so every site
   goes red, then route each red site deliberately to one of the new symbols.
   The old name must not survive with mutated meaning.
5. **Final sweep for what the checker cannot see:** grep the old name expecting
   zero hits - strings, comments, docs, reflection, config, serialized keys. After an
   extraction, also grep the old and the new owner for the moved member, any forwarding wrapper
   left behind, and every owned `Dispose` or cleanup the old owner performed (the new owner must
   release what it now owns); delete old branches nothing can reach.
6. **Checkpoint every green.** One refactor per commit. Never start the next
   refactor on top of a red tree.

**Precondition: fast feedback.** If each check takes minutes, narrow the loop
first (package-local build, targeted test file) or use Strategy 1.

**Escalation - Mikado.** If the first error wave is too large or a site needs
another refactor first, record a prerequisite graph from the errors, **revert
to green** and tackle leaves first, each as a small break-and-chase. See
[references/break-and-chase.md](references/break-and-chase.md).

## Strategy 3: recognizing that it is not a refactor

Signals that break-and-fix-in-place is the wrong frame:

- The Mikado graph keeps growing - prerequisites have prerequisites.
- Behavior must change along the way, or consumers need different things from
  the replacement than from the original.
- The tree would stay red across sessions, or the change cannot ship as one
  reviewable unit.

Stop refactoring and plan a strangler-fig migration. Build the replacement
function or class alongside the old one instead of untangling it first. Move
consumers one by one (small Strategy 1 or 2 changes). Delete the old path last,
once unreferenced. For ports, diff old and new public behavior before deletion
and grep retired framework, type and API names including comments and docs for zero hits.

**Probe to decide:** on a scratch branch delete the target, run the error
surface, harvest errors into the plan and revert. Ten minutes of deliberate
breakage estimates scope better than an afternoon of reading.

## Common mistakes

| Mistake | Fix |
| --- | --- |
| Reading the whole tree to find call sites | Count with grep, then let the tool or error surface enumerate |
| Regex-replacing a rename | Semantic tool (Strategy 1); regex hits substrings, strings, shadowed names |
| Batching several refactors, testing once at the end | One refactor per green checkpoint; a red tree with 14 edits cannot be attributed |
| Fixing call sites before breaking the definition | Break the definition first; otherwise there is no list and no done-signal |
| Keeping the old symbol but changing its meaning | New names for new behavior; delete the old name so the checker routes every site |
| Trusting the checker for the last mile | Grep the old name at the end: strings, comments, config are invisible to it |
| Pushing through an ever-growing error wave | Mikado: record prerequisites, revert to green, do leaves first |
| Calling a rebuild a refactor | If behavior changes or consumers diverge, plan a strangler migration instead |

## Quick reference

| Situation | Move |
| --- | --- |
| Same change at every site, tool exists | One tool invocation, diff review, tests, commit |
| Signature or shape change | Break definition, chase the error surface to green |
| Only some usages change | New symbols for each behavior, delete old, route red sites |
| Wave too big or nested prerequisites | Mikado graph, revert, leaves first |
| "What would break if we removed X?" | Scratch-branch probe: break, harvest errors, revert |
| Behavior changes or consumers diverge | Not a refactor - strangler migration plan |
