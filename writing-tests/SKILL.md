---
name: writing-tests
description: "Use when writing, changing, parametrizing, merging, or deleting tests, fixtures, or doubles; handling real resources, timing, call counts, flakes, duplicates, or removal gates. Removes uncontrolled dependencies and preserves meaningful coverage; fast-tests owns slow loops and suite performance."
---

# Writing Tests

## Overview

A test is a claim about behavior that a machine can re-check forever. Most bad tests
check something other than the behavior (a call count, an elapsed duration, a mock's
own configuration), or depend on something the test does not control.

**Core principle: remove the dependency, do not enlarge the number.**

A wider tolerance, a longer timeout, a retry decorator, a `sleep` bumped from 1 to 5:
each makes the failure rarer without making the test deterministic, and hides that the
test asserts on something nobody owns. Take the uncontrolled thing out of the test:
inject the clock, inject the bytes, run the subject in-process, fake the outcome you
were waiting for.

**Second principle: a suite's cost is a design output.** Optimize for cost, hold
coverage at 100 percent, report the count. Gates (coverage ratchet, removal gate,
regression guard per fix) only ask for more, so every change pushes back: reach for an
existing test before a new one, consolidate before declaring done, take a periodic
census.

## When to use

Use when about to write, change, parametrize, or delete a test, fixture, or test double, including
an integration test or one involving a real process, socket, device, clock, external service, real home directory,
heavy fixture setup, sleep, timeout, tolerance, or retry count; when asserting on elapsed time, call counts, or clock-read
order; when changing a flaky, intermittent, or transient test; when near-duplicate tests differ by
one literal; when coverage has just reached the bar and the tests the change added have not been
consolidated; when handling test consolidation; or when deciding whether a test may be merged or
deleted under a coverage ratchet or test-removal gate. Also when guarding a fix you are about to
make. Do not use after measured test slowness is blocking the loop or for a suite-wide performance
pass; fast-tests owns those.

## When NOT to use - the handoffs

| Situation | Skill that owns it |
| --- | --- |
| The inner loop is slow and you need to speed up setup, fixtures, parallelism, tiering | `fast-tests` |
| Coverage percentage, lint findings, the report file, whether you may declare done | `maintaining-full-coverage` |
| Whether a failing test comes before the code at all | `superpowers:test-driven-development` |
| Confirming the product works after a change | `smoke-test` |
| No honest test is reachable and you are tempted to fake one | `escalate-over-shortcut` |

## Before you write the test: four questions

Answer all four before typing.

1. **What behavior?** Name the observable outcome in one sentence, without naming a
   function. "Invalid schema exits with status 2" is a behavior; "`validate` is called
   once" is a mechanism, and phrasing only a mechanism means the test will be coupled
   to implementation detail.
2. **At which seam?** The narrowest seam at which the behavior is observable and the
   uncontrolled world is excluded. Prefer the unit's public entry point over its
   internals, and an injected collaborator over the real resource behind it; do not
   reach for the real thing because it is already there. An underscore-prefixed import
   in a test is a prompt to test through the caller, or to question whether the helper
   should exist.
3. **In which tier?** Tier by measured duration and reliability, not architectural
   label. A cheap, deterministic integration test belongs in the per-change gate; a
   slow or unreliable test belongs in a slower tier even if called a unit test. Real
   processes, networks, hardware, and clocks are risk signals to measure, not an
   automatic reason to schedule a test. `fast-tests` owns tiering mechanics.
4. **Which existing test is nearest?** Search for the behavior, not the function name,
   then follow the authoring order below.

## The pitfall catalogue

`references/machine-detection.md` has detector designs and how to land one;
`references/pitfall-catalogue.md` has each shape in full.

| # | Shape | Remedy | Machine-detectable? |
| --- | --- | --- | --- |
| 1 | Stopwatch: sleep, then assert on measured elapsed time | Mock the clock, assert on the call pattern | Yes, AST: two clock reads subtracted inside an assertion |
| 2 | Tolerance on a clock-derived value (`approx(5.0, abs=0.01)`) | Inject the clock so the value is exact | Yes, AST: a clock-derived value inside a numeric tolerance |
| 3 | Upper-bound stopwatch (`elapsed < 2.0` proving an early return) | Assert the early return happened, not how fast | Yes, same detector as 1 |
| 4 | Fake clock driven by read count ("calls 1-4 then call 5") | Drive the fake from state; `sleep` advances it | No. Semantic, review-time only |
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

It is not an assertion, so wall-clock guards walk past it, and it looks responsible. A
baseline agent wrote exactly this, calling the number "an order-of-magnitude safety
margin against scheduling contention on a loaded runner":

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

On a loaded shared box (load average in the tens is normal) a healthy run dies on that
bound and the job goes red for a reason unrelated to the change. No margin is large
enough against an unbounded queue.

**The remedy is ordered. Take the first step that applies.**

1. **Ask why the test spawns at all.** If the behavior is pure logic written in the
   project's own language, expose it through a callable production seam and test the
   seam directly. Do not execute a generated script in-process as a subprocess
   substitute: `SystemExit`, uncaught exceptions, signals, standard streams, encoding,
   and interpreter startup can all behave differently. When any of those is the
   contract, retain a real-process test for it.

   Consolidate only redundant launches. Keep one real-process test per distinct
   process-level contract, with separate cases where stdout, stderr, environment,
   signals, encoding, or exit behavior can vary independently.

2. **A real process is legitimate only when the subject genuinely is a script or an
   external binary.** Tier it by measured duration and reliability (a cheap,
   deterministic one can stay in the per-change gate). In every tier, **the author does
   not pick a number**: a bound a healthy run can approach is a performance assertion
   in disguise.

   The shared bound is one named constant in the suite's test-support module, read
   from an environment variable with a generous default, imported by every test that
   needs one: not a fixture (the value is a constant, not per-test state), and not a
   different literal per call site. Size it at the order of a minute, not a few
   seconds: it exists to turn a true hang into a failure before a job's own ceiling
   kills the run uninformatively. A test-runner plugin's per-test cap is a backstop
   for the same purpose, sized the same way, never tuned to typical duration.

3. **A test that must observe timeout handling fakes the timeout's outcome.** Raise
   the timeout exception, or return the exit status a timed-out process would return.
   Waiting out a real expiry buys no extra confidence and costs the expiry every run.

Two root causes manufacture this pitfall at scale:

- **An API that makes `timeout` a required argument** forces a literal at every call
  site. Give the wrapper a default from the shared helper so a test has to opt in to a
  number rather than opt out.
- **A global per-test cap** (the pytest-timeout shape) is itself a wall-clock bound.
  Size it as a hang detector: generous, environment-overridable, and never tuned to
  "how long this test usually takes".

Deleting an unnecessary spawn is both the robustness fix and, since real spawns
dominate the slow tail, the largest single wall-time win available.

## Full coverage at the lowest honest cost

100 percent is reachable with a small suite; it gets large when each uncovered line
gets its own test function instead of a wider path through the front door. There is no
cap on test count (a cap produces omnibus tests). The pressure comes from the order in
which you reach for things, and a pass over your own tests before you stop.

### The authoring order

For any new or uncovered line, take the first step that applies.

1. **Should the line exist?** If only a test would reach it (an internal helper
   verified unreachable and not an external API, framework hook, callback, or dynamic
   dispatch; a handler for an error the guarded code cannot raise; a branch that does
   what the other branch does), delete it and the tests that exist only for it. Absent
   local references are only a candidate: always exclude supported public API surface
   and dynamic hooks. A 100 percent floor can never flag this code.
2. **Widen the nearest existing test.** The test that already performs this act at the
   behavior's seam takes one more assertion, or its parametrize takes one more case.
3. **A new case** in a parametrized test, when the path is the same and the input
   differs.
4. **Only then a new test function**, when the act itself is new.

### Red-to-green is a failing assertion

`superpowers:test-driven-development` requires a failing test before production code.
What has to fail is an assertion, under a test id you ran and watched go red for the
right reason. A new parametrize case does that (add it, run its id, watch it fail,
make the change, watch it pass), and so does a new assertion in an existing test.
Neither needs a new function, and both satisfy the iron law in full.

**A regression guard is by default a case whose id carries the issue reference**
(`id="trailing-separator-issue-412"`), so provenance stays greppable and a later
consolidation can name the guard's replacement.

### The shape of each test

- **Test at the behavior's seam.** One test driving a real path covers many lines
  honestly; ten poking internals cover the same lines and pin the internals in place.
- **Assert on outcomes.** Asserting a mock was called is acceptable only when the call
  is the observable contract (a message sent, a process spawned, a documented polling
  or cleanup contract like an exactly-once close).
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

When coverage reaches the bar, and before declaring done, go back over the tests this
change added (`maintaining-full-coverage` requires this in its completion gate).
Finding nothing to consolidate is a normal result; say so.

| What you see in your new tests | Move |
| --- | --- |
| Same path, different input | cases of one parametrized test, in the existing neighbor if there is one |
| Same act as an existing test, another fact about the outcome | add the assertion to that test |
| Asserts only that a mock was called for an incidental interaction | rewrite to assert the outcome, or drop it; retain observable call-contract assertions (cleanup, messaging, protocol) unless a named surviving assertion guards the same contract |
| Imports a private helper | move the check to the caller's seam |
| Reaches production code verified internally unreachable (candidate from absent local callers; exclude supported external APIs/options, framework hooks, callbacks, and dynamic dispatch) | delete the code and the test |

Then prove nothing was lost with the safe-deletion checks in
`references/suite-lifecycle.md`: coverage of the touched modules is unchanged at three
decimals, breaking the guarded line turns the surviving case red, and any observable
call contract (such as exactly-once cleanup) is preserved under a named surviving
assertion.

Limits:

- One act per test id. A test that acts, asserts, then acts again is two tests.
- A parametrize shares one assertion template. A body that branches on the case is two
  tests.
- Golden and contract values are never collapsed: the specific literals are the point.
- Builders never act.
- A regression case keeps its issue reference.

Report with the completion claim: net-new test functions, net-new cases, and the
test-line delta. Fewer test lines with coverage held is a good outcome.

Worked cases and the full pass: `references/coverage-without-bloat.md`.

## Suite lifecycle

The census catches what accumulated despite the per-change order and pass. One real
suite went from about 5,500 to about 12,300 tests in six weeks with every gate green.

- **Prune by cost.** It concentrates in the slow tail (in one profiled suite the
  slowest 5 percent of tests were 48 percent of wall clock). Executed item count still
  matters through per-item runner overhead (about 3.3 ms there, so 12,000 items cost
  roughly 40 seconds before assertions run); function count affects collection time
  and maintenance surface. Folding functions into parametrized cases reduces those but
  not per-item execution overhead, unless repeated acts, setups, or spawns are reduced.
- **Measure before optimizing:** `--durations`, a per-test cost census, and the
  setup/call/teardown phase split. The local profile, not another suite's ratios,
  decides.
- **Budget per tier, written down.** An unwritten budget is never exceeded and never
  met.
- **Track growth as a number:** test count and suite wall clock, recorded each census,
  with the delta since last time.
- **Deleting is sometimes right:** an exact duplicate; a case subsumed by a
  parametrized test that now includes it; a test of an implementation detail or of
  production code that no longer exists; a vacuous test. "Coverage did not drop" is
  never the whole argument: coverage cannot see assertion strength, and deleting a
  real test changed line coverage by exactly 0.000 percent in 10 of 12 sampled cases
  in one package. A guard for a fixed bug may be reshaped, never dropped: its named
  replacement must still go red against the original broken behavior.
- **Run a periodic census** as a maintenance task, not as a crisis response.

Full procedure, census contents, and the merge-versus-delete decision:
`references/suite-lifecycle.md`.

## Pre-commit checklist

Under a minute, on the tests in your diff.

1. Does every new test assert an **outcome**, not an incidental call count or elapsed
   time? A call-pattern assertion is valid when that pattern is documented behavior
   (a polling interval or spawn-count contract).
2. Any numeric literal that is a **timeout, tolerance, sleep, or retry**? Justify it or
   remove the dependency that needs it.
3. Does any test start a **real process, socket, device, or clock**? Is that the
   subject or just plumbing? Is its tier justified by measured duration and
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
| "10 seconds is a generous margin for a script that takes 50 ms" | No margin beats an unbounded queue; a loaded runner is unscheduled, not slow. Remove the process or use the shared hang-detection bound; tier from measurements. |
| "The tolerance just absorbs scheduling jitter" | Until it does not. A tolerance on a value you do not control is the flake, deferred. |
| "The test needs a real process to prove the output actually runs" | Test pure logic through a callable production seam, and keep a real-process test for each distinct exit, output, signal, environment, or encoding contract. |
| "I mocked the network, so the suite is offline" | Verify it. Patching one seam while the code calls another leaves real traffic: one suite made real TLS handshakes to a live host, 48 percent of a file's wall clock, with mocks in place. |
| "It only fails sometimes, so it is flaky" | Run the same input at least 10 times first. Random-looking failures are routinely deterministic on input content, and "flaky" licenses a retry that hides a real bug. |
| "Coverage did not drop, so nothing was lost" | Deleting a real test changed coverage by exactly 0.000 percent in 10 of 12 cases. Coverage is blind to assertion strength. |
| "Asserting call_count is how I know it was used" | Assert what it produced unless the call pattern is documented behavior. Incidental counts break when code changes shape; contract-level polling or spawn counts are legitimate. |
| "Our fake clock never touches real time, so we are fine" | A fake that decides by read count encodes the call pattern. Add one clock read elsewhere and the test silently stops exercising its branch, still green. |
| "Adding a test is always safe" | Every test is permanent cost: wall clock, maintenance, and one more thing that breaks on refactor. A near-duplicate is a parametrize case, not a test. |
| "TDD says every fix and every function needs its own test" | It says a failing test comes first. A new case that goes red before the change is one, and a function reached through its caller's test is tested. |
| "The helper is uncovered, so I will import it and test it directly" | Cover it through the caller. If no caller reaches it and it is not an external API, framework hook, callback, or dynamic dispatch, it is the candidate to delete. |
| "Both branches need a test, the coverage tool says so" | If the branches do the same thing, or one defends against something that cannot happen, delete the branch. |
| "Coverage is at 100 and everything is green, so I am done" | The bar is met; the cost is not settled. Run the consolidation pass. |
| "Consolidating might lose something, safer to leave five tests" | The pass ends with a proof: coverage unchanged, and the surviving case goes red when the guarded line breaks. Five near-identical functions are the unsafe state. |
| "I will mark it slow and move on" | A marker with no measurement is exclusion with extra steps. Tier by measured duration and what the test touches. |
| "We can fix the suite cost later, coverage matters more" | The gates make count monotonic. Nothing removes tests unless a person does, and later the number is twice as big. |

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

**`fast-tests`** - fires on a slow loop and speeds setup; this skill decides what a
test depends on as it is written. Never buy speed by faking the verify. When its
profile shows redundant tests, it hands folding and deleting to the procedure here;
when this skill says "remove the spawn", measure the payoff with `fast-tests` tooling.

**`maintaining-full-coverage`** - downstream gate. It decides whether the numbers let
you declare done; this skill decides how a line gets covered and how tests are
consolidated, and its gate sends you here for both. Its restructure-over-exclude rule
is the same lever as remove-the-dependency.

**`superpowers:test-driven-development`** - upstream. It owns "test first" and the
red-green cycle, and nothing here relaxes it. Read its rules by what they protect:

- "No production code without a failing test first": the failing test may be a new
  case or assertion in an existing test, watched red and then green.
- "Every new function/method has a test": a test reaches it through its caller's seam
  and fails when the function is wrong.
- "'and' in the name? Split it": one behavior per test id. Cases split by id, and one
  act can carry several assertions about its outcome.
- "Never fix bugs without a test": the issue-tagged case is that test, watched failing
  on the broken code, not merely written against the fixed code.
- Its refactor step covers test code too: the consolidation pass is that step.

**`escalate-over-shortcut`** - when no honest test is reachable. Widening a tolerance,
adding a retry, or marking a test skipped to get a green run is the shortcut it exists
to catch.

**Landing a guard** - a check that would have prevented a pitfall goes to the main
branch first, via its own small change, so every in-flight branch inherits it on the
next rebase. Guards routinely flush latent violations when they land, which is most of
their value.
