---
name: writing-tests
description: "Use when writing, changing, parametrizing, merging, or deleting tests, fixtures, or doubles; handling real resources, timing, call counts, flakes, duplicates, consolidation, or removal gates. Removes uncontrolled dependencies and preserves meaningful coverage; fast-tests owns measured slow loops."
---

# Writing Tests

## Overview

Test repeatable behavior, not incidental counts, elapsed time or a mock's own configuration.

**Remove the dependency, do not enlarge the number.** Four changes hide
nondeterminism: wider tolerances, longer timeouts, retry decorators and raising `sleep` from 1 to 5.
Inject the clock or bytes, run pure logic in-process or fake the awaited outcome.

**Design for cost.** Hold coverage at 100 percent and report the count. Counter
growth from coverage ratchets, removal gates and regression guards by reusing
tests first, consolidating before completion and taking a periodic census.

## When to use

Before writing, changing, parametrizing, merging or deleting a test, fixture,
double or fake, including:

- Covering new behavior or guarding a pending fix.
- Integration tests, heavy fixture setup, real processes, sockets, devices, external services, clocks or home directories.
- Timeouts, tolerances, sleeps, retry counts, elapsed time, call counts or clock-read order.
- Flaky, intermittent or transient failures; near-duplicates differing by one literal.
- Consolidating additions once coverage reaches the bar, before declaring done.
- Merge or deletion decisions under a coverage ratchet or test-removal gate.

Hand off when measured slowness blocks iteration or for a suite-wide performance
pass: fast-tests owns measured slow loops and suite performance.

## When NOT to use - the handoffs

| Situation | Skill that owns it |
| --- | --- |
| The inner loop is slow and you need to speed up setup, fixtures, parallelism, tiering | `fast-tests` |
| Coverage percentage, the report file, whether you may declare done | `maintaining-full-coverage` |
| Linters, analyzers and type checkers: running them and handling findings | `running-linters` |
| Whether a failing test comes before the code at all | `superpowers:test-driven-development` |
| Confirming the product works after a change | `smoke-test` |
| No honest test is reachable and you are tempted to fake one | `escalate-over-shortcut` |

## Before you write the test: four questions

Answer all four before typing:

1. **What behavior?** State the observable outcome in one sentence without a function
   name. "Invalid schema exits with status 2" describes behavior; "`validate` is called
   once" ties the test to a mechanism.
2. **At which seam?** Choose the narrowest controlled seam exposing that behavior.
   Prefer public entry points and injected collaborators over internals and real
   resources. An underscore-prefixed import suggests testing through the caller or
   questioning whether the helper should exist.
3. **In which tier?** Use measured duration and reliability. Cheap deterministic
   integration tests belong in the per-change gate; slow or unreliable unit tests
   belong in a slower tier. Real processes, networks, hardware and clocks prompt
   measurement, not automatic scheduling. See `fast-tests` for mechanics.
4. **Which existing test is nearest?** Search by behavior, not function name.
   Follow the authoring order below before adding another function.

## The pitfall catalogue

See `references/machine-detection.md` for detector design and rollout,
`references/pitfall-catalogue.md` for details and incidents.

| # | Shape | Remedy | Machine-detectable? |
| --- | --- | --- | --- |
| 1 | Stopwatch: sleep, then assert on measured elapsed time | Mock the clock, assert on the call pattern | Yes, AST: two clock reads subtracted inside an assertion |
| 2 | Tolerance on a clock-derived value (`approx(5.0, abs=0.01)`) | Inject the clock so the value is exact | Yes, AST: a clock-derived value inside a numeric tolerance |
| 3 | Upper-bound stopwatch (`elapsed < 2.0` proving an early return) | Assert the early return happened, not how fast | Yes, same detector as 1 |
| 4 | Fake clock driven by read count ("calls 1-4 then call 5") | Drive the fake from state; `sleep` advances it | No. Semantic, not syntactic. Review-time only |
| 5 | **A literal kill bound on a real process** (`timeout=10`) | Remove the spawn; see below | Yes, AST: a numeric literal `timeout=` in a test |
| 6 | Real privileged or live resource where a seam would do | Inject synthetic bytes at the I/O chokepoint | Partly: a fail-closed socket and process guard catches it at runtime |
| 7 | Test resolves a real home directory and rewrites live config | Autouse fixture patching the resolver, not `expanduser` | Yes, runtime: a guard fixture that fails on writes outside the temp root |
| 8 | Coupled to implementation detail (call counts, sync-vs-thread) | Assert the outcome, unless the call pattern is the contract | Weakly. `call_count` is greppable but often legitimate |
| 9 | Passes for the wrong reason: the mock fakes the verify | Mock only genuine external boundaries; verified fakes need a contract suite | Partly: a vacuous assertion (`assert True`) is trivially detectable |
| 10 | Patch applied at a seam the code no longer uses | Assert the double was actually exercised | Runtime: a double that raises on unmodeled input |
| 11 | Shared state and cross-worker races under parallel runners | Isolate per worker; never mutate global module state at import | Partly: module-level `sys.modules` mutation in a test file |
| 12 | Expensive setup repeated per test (schema build, app build) | Session-scoped template copied per test | Measurable: per-fixture and per-call cost census |
| 13 | Eager imports taxing collection in every worker | Defer the heavy import behind a module `__getattr__` | Measurable: import-time budget, and an absent-from-`sys.modules` test |
| 14 | "Intermittent" failure assumed random | Re-run the same input at least 10 times before believing it | No, but a retry marker added without a linked issue is detectable |

### Pitfall 5 in full: the literal kill bound

Wall-clock assertion guards miss kill bounds. Even an "order-of-magnitude safety
margin against scheduling contention on a loaded runner" can kill healthy runs:

```python
# WRONG - a real interpreter per test, bounded by a number the author invented
def _run_generated_script(schema_definition):
    source = build_migration_script(schema_definition)
    return subprocess.run(
        [sys.executable, "-c", source],
        capture_output=True,
        text=True,
        timeout=10,
    )
```

No margin beats an unbounded queue. Load averages in the tens on shared
runners can force an unrelated full suite rerun.

**The remedy is ordered. Take the first step that applies.**

1. **Why spawn?** Expose pure logic in the project's language through a callable
   production seam and test it directly. Never substitute in-process execution of a
   generated script for a subprocess: `SystemExit`, uncaught exceptions, signals,
   standard streams, encoding and interpreter startup can differ. Consolidate only
   redundant launches. Keep one real-process test per distinct process contract,
   with separate cases where stdout, stderr, environment, signals, encoding or exit
   behavior can vary independently.
2. **Spawn only for a script or external binary under test.** Tier by measured
   duration and reliability; cheap deterministic cases can run per change.
   **No author-chosen number in any tier.** A bound healthy runs can approach is
   a disguised performance assertion.

   Every test needing a bound imports one named constant from the suite's
   test-support module, never a fixture or per-call literal. Read it from an
   environment variable with a generous default on the order of a minute, not a
   few seconds. Default the wrapper's `timeout` to this shared value; requiring it
   invites dozens of arbitrary bounds.

   Detect true hangs before the job ceiling kills the run. Size global per-test
   plugin caps (pytest-timeout) the same way: generous, environment-overridable,
   never tuned to typical duration.
3. **Fake timeout outcomes** when testing timeout handling. Raise the timeout
   exception or return the timed-out process's exit status; never wait for expiry.

Real spawns dominate the slow tail. Removing redundant launches improves both
robustness and wall time.

## Full coverage at the lowest honest cost

Reach 100 percent through wider public paths, not a function per line.
Use authoring order and consolidation rather than a count cap, which invites omnibus tests.

### The authoring order

For any new or uncovered line, take the first step that applies.

1. **Should the line exist?** If only a test would reach it (an internal helper verified
   unreachable and not an external API, framework hook, callback, or dynamic dispatch;
   a handler for an error the guarded code cannot raise; a branch that does what the other
   branch does), delete it and the tests that exist only for it. Absent local references
   are a candidate only: always exclude supported public API surface and dynamic hooks.
   A 100 percent floor can never flag this code: the tests that reach it keep it green.
2. **Widen the nearest existing test.** The test that already performs this act at the
   behavior's seam takes one more assertion, or its parametrize takes one more case.
3. **A new case** in a parametrized test, when the path is the same and the input
   differs.
4. **Only then a new test function**, when the act itself is new.

### Red-to-green is a failing assertion

For `superpowers:test-driven-development`, add a case or assertion, run its test
id, watch the assertion fail for the right reason **before** changing production
code, then make the change and watch it pass. No new function required.

**A regression guard is by default a case whose id carries the issue reference**
(`id="trailing-separator-issue-412"`). The provenance stays greppable, and a later
consolidation can name the guard's replacement.

### The shape of each test

- **Test at the behavior's seam.** One test that drives a real path covers many lines
  honestly. Ten tests that each poke one internal cover the same lines and pin the
  internals in place.
- **Assert on outcomes.** An assertion that a mock was called is acceptable only when
  the call is the observable contract (a message sent, a process spawned, a documented
  polling or cleanup contract like an exactly-once close).
- **Setup lives in shared builders that build state and never act.** The act stays in
  the test body, where a reader can see it.
- **A real process only when the process is the subject** (pitfall 5).
- **Parametrize by default.** Tests whose bodies differ by a literal are one
  parametrized test with explicit case ids.
- **Property-style where the invariant is cheap to state** (round-trips, idempotence,
  ordering, conservation).
- **The one-line tick test is the anti-pattern.** A test written only so a line turns
  green asserts nothing. Go back to step 1 of the authoring order for that line.

### The consolidation pass

At the coverage bar, review this change's new tests before declaring done
(`maintaining-full-coverage` gate). Report even if nothing needs consolidation.

| What you see in your new tests | Move |
| --- | --- |
| Same path, different input | cases of one parametrized test, in the existing neighbor if there is one |
| Same act as an existing test, another fact about the outcome | add the assertion to that test |
| Asserts only that a mock was called for an incidental interaction | rewrite to assert the outcome, or drop it; retain observable call-contract assertions (cleanup, messaging, protocol) unless a named surviving assertion guards the same contract |
| Imports a private helper | move the check to the caller's seam |
| Reaches production code verified internally unreachable (candidate from absent local callers; exclude supported external APIs/options, framework hooks, callbacks, and dynamic dispatch) | delete the code and the test |

Then prove nothing was lost, using the safe-deletion checks in
`references/suite-lifecycle.md`: coverage of the touched modules is unchanged at three
decimals, breaking the guarded line turns the surviving case red, and any observable
call contract (such as exactly-once cleanup) is preserved under a named surviving assertion.

Limits, so consolidation does not become the next problem:

- One act per test id. A test that acts, asserts, then acts again is two tests.
- A parametrize shares one assertion template. A body that branches on the case is two
  tests.
- Golden and contract values are never collapsed: there the specific literals are the
  point.
- Builders never act.
- A regression case keeps its issue reference.

Report the result with the completion claim: net-new test functions, net-new cases,
and the test-line delta. Fewer test lines with coverage held is a good outcome, and a
reviewer should read it as one.

Worked cases and the full pass: `references/coverage-without-bloat.md`.

## Suite lifecycle

Green gates can hide growth from about 5,500 to 12,300 tests in six weeks.

- **Prune by cost.** In one suite the slowest 5 percent took 48 percent of wall
  time. At about 3.3 ms runner overhead per item, 12,000 items cost roughly 40
  seconds before assertions. Parametrizing reduces function count, collection and
  maintenance, not per-item cost unless it cuts repeated acts, setups or spawns.
- **Measure before optimizing.** `--durations`, a per-test cost census, and the
  setup/call/teardown phase split. The local profile, not another suite's ratios,
  decides the opportunity.
- **Write down a budget per tier.**
- **Track growth as a number.** Test count and suite wall clock, recorded each census,
  with the delta since last time.
- **Deletion candidates:** exact duplicates, cases now included in parametrized
  tests, vacuous tests and tests of an implementation detail or of production code that no longer exists. Coverage alone
  misses assertion strength: deleting a real test changed line coverage by exactly
  0.000 percent in 10 of 12 samples. Reshape fixed-bug guards, never drop them:
  a named replacement must fail against the original bug.
- **Run a periodic census** as a maintenance task, not as a crisis response.

Full procedure, census contents, and the merge-versus-delete decision:
`references/suite-lifecycle.md`.

## Pre-commit checklist

Under a minute, on the tests in your diff.

1. Does every new test assert an **outcome**, not an incidental call count or an
   elapsed time? A call-pattern assertion is valid when that pattern is documented
   behavior, such as a polling interval or spawn-count contract.
2. Any numeric literal that is a **timeout, tolerance, sleep, or retry**? Justify it or
   remove the dependency that needs it.
3. Does any test start a **real process, socket, device, or clock**? If yes: is that
   the subject, or just the plumbing? Is its tier justified by measured duration and
   reliability?
4. Could any test write to a **real home directory or a live config**? Check the
   resolver, not the one filename you know about.
5. Is any fake driven by **how many times** it was called rather than by state?
6. For a bugfix: did you watch the regression guard (by default a case with the issue
   reference in its id) **fail on the broken code** and pass on the fix? State both.
7. Did every new test function survive the **authoring order**? If an existing test
   performs the same act, or differs by a literal, it is an assertion or a case there.
8. Does any production line in the diff exist **only because a test reaches it**?
   Verify internal unreachability (excluding supported external APIs, framework hooks,
   callbacks, and dynamic dispatch) before deleting it.
9. Have you run the **consolidation pass** and noted net-new test functions, net-new
   cases, and the test-line delta?

## Rationalization table

| Excuse | Reality |
| --- | --- |
| "10 seconds is a generous margin for a script that takes 50 ms" | No margin beats an unbounded queue. A loaded runner is not slow, it is unscheduled. Remove the process or use the shared hang-detection bound; tier the test from measurements. |
| "The tolerance just absorbs scheduling jitter" | It absorbs it until it does not. A tolerance on a value you do not control is the flake, deferred. |
| "The test needs a real process to prove the output actually runs" | Separate pure logic from process semantics. Test pure logic through a callable production seam, and keep a real-process test for each distinct exit, output, signal, environment, or encoding contract. |
| "I mocked the network, so the suite is offline" | Verify it. Patching one seam while the code calls another leaves real traffic: one suite made real TLS handshakes to a live host for 48 percent of a file's wall clock with mocks in place. |
| "It only fails sometimes, so it is flaky" | Run the same input at least 10 times before believing that. Failures that look random are routinely deterministic on input content, and "flaky" licenses a retry that hides a real bug. |
| "Coverage did not drop, so nothing was lost" | Measured: deleting a real test changed coverage by exactly 0.000 percent in 10 of 12 cases. Coverage is blind to assertion strength by construction. |
| "Asserting call_count is how I know it was used" | Assert what it produced unless the call pattern is itself documented behavior. Incidental call counts break when the code changes shape; contract-level polling or spawn counts are legitimate. |
| "Our fake clock never touches real time, so we are fine" | A fake that decides by read count encodes the implementation's call pattern. Add one clock read elsewhere and the test silently stops exercising its branch, still green. |
| "Adding a test is always safe" | Every test is permanent cost: wall clock, maintenance, and one more thing that breaks on the next refactor. A near-duplicate is a parametrize case, not a test. |
| "TDD says every fix and every function needs its own test" | It says a failing test comes first. A new case that goes red before the change is a failing test, and a function reached through its caller's test is tested. |
| "The helper is uncovered, so I will import it and test it directly" | Cover it through the caller. If no caller reaches it and it is not an external API, framework hook, callback, or dynamic dispatch, the helper is the candidate to delete. |
| "Both branches need a test, the coverage tool says so" | If the branches do the same thing, or one defends against something that cannot happen, delete the branch. |
| "Coverage is at 100 and everything is green, so I am done" | The bar is met; the cost is not yet settled. Run the consolidation pass over what you added. |
| "Consolidating might lose something, safer to leave five tests" | The pass ends with a proof: coverage unchanged, and the surviving case goes red when the guarded line breaks. Five near-identical functions are the unsafe state. |
| "I will mark it slow and move on" | A marker with no measurement is exclusion with extra steps. Tier by measured duration and by what the test touches. |
| "We can fix the suite cost later, coverage matters more" | The gates make count monotonic. Nothing removes tests unless a person does. Later is when the number is twice as big. |

## Red flags - stop and reconsider

- You are choosing a number (timeout, tolerance, sleep, retry) and reasoning about how
  much margin is enough.
- You are widening an existing number to make a failure go away.
- You just wrote `time.sleep` in a test.
- You are about to spawn a process to execute code written in this project's language.
- A test double returns a plausible answer for input it does not actually model.
- You are asserting on an incidental `call_count` or on the ordinal of a clock read.
- You added a retry or a flaky marker before running the same input 10 times.
- You are writing a test whose only purpose is to turn one line green.
- You are writing a new test function while an existing test performs the same act.
- A test imports an underscore-prefixed name from production code.
- You are mocking a collaborator to raise an error it cannot raise in production.
- A fixture or builder calls the function under test.
- You are deleting a test and the whole argument is "coverage did not drop".
- A new test file is near-identical to one that already exists.
- You are about to say done and have not looked back over the tests you added.

## References

- `references/pitfall-catalogue.md` - every shape in full, with the incident behind it.
- `references/time-and-processes.md` - the five time shapes, real processes, and how to bound a genuine hang.
- `references/coverage-without-bloat.md` - the authoring order, red-to-green without a new function, and the consolidation pass, worked.
- `references/suite-lifecycle.md` - budget, census, consolidation, safe deletion.
- `references/machine-detection.md` - which pitfalls a guard can catch, detector designs, how to land one.

## Integration notes

**`fast-tests`** profiles slow loops, speeds setup and measures spawn savings.
Use this skill to fold or delete redundancies its profile reveals. Never fake verification for speed.

**`maintaining-full-coverage`** gates completion and routes line coverage and
consolidation here. Restructure rather than exclude; remove uncontrolled dependencies.

**`superpowers:test-driven-development`** owns test-first and red-green:

- "No production code without a failing test first": the failing test may be a new
  case or a new assertion in an existing test, watched red and then green.
- "Every new function/method has a test": a test reaches it through its caller's seam
  and fails when the function is wrong.
- "'and' in the name? Split it": one behavior per test id. Cases split by id, and one
  act can carry several assertions about its outcome.
- "Never fix bugs without a test": the issue-tagged case is that test, and it must be
  watched failing on the broken code, not merely written against the fixed code.
- Its refactor step covers test code too: the consolidation pass is that step.

**`escalate-over-shortcut`** - when no honest test is reachable. Widening a tolerance,
adding a retry, or marking a test skipped to get a green run is the shortcut it exists
to catch.

**Landing a guard** - land preventive checks on main first in a small separate
change to expose latent violations and reach every in-flight branch on its next rebase.
