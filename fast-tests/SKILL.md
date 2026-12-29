---
name: fast-tests
description: "Use when measured slow test runs block iteration: multi-minute runs, repeated waits, subprocess volume, or coverage overhead. Profiles the bottleneck and speeds setup without weakening integration checks; writing-tests owns test authoring until measured slowness blocks the loop."
---

# Fast Tests

Integration tests are the authoritative signal: they verify the product works.
If they're slow, **speed up the setup**; do not replace them with unit-level mocks that pretend to verify behavior.
The interesting bugs live at integration boundaries (DPI mismatches, launcher indirection, codec queues, protocol drift), and unit tests show none of them.
These techniques make integration tests cheap enough to BE the fast path.

## When to use

Use when you observe slow test runs in this session: multi-minute wall clock, repeated fix-and-rerun
cycles blocking iteration, tests dominating the inner loop, thousands of subprocess spawns, or
coverage/instrumentation overhead; or when profiling shows real services, databases, browsers,
explicit `sleep()`, timeout-driven assertions, network access, or heavy fixture setup dominating
the loop.

Do not use merely because a test being authored is an integration test or involves sleeps, timeouts,
external services, or fixture-heavy setup. `writing-tests` owns authoring until measured slowness
blocks the loop.

## When NOT to use

This skill covers the inner loop only.

- **Test correctness** (whether to write a test, what to test, how to assert): `superpowers:test-driven-development`.
- **Test coverage** and the coverage gate: `maintaining-full-coverage`.
- **Post-change verification** before claiming done: `smoke-test`.
- **Hardware-bound platform code** genuinely untestable without physical devices or elevated
  privileges, with no viable mock path: escalate via `escalate-over-shortcut`; don't improvise a
  test-skipping shortcut.
- **CI parallelism and sharding architecture**: CI implications surface in the references only.

## The decision tree

Profile first: every branch below starts from a profile result, not a guess. It takes two minutes
and changes which lever you reach for. Skipping straight to "I'll add parallelism" spends a session
on the wrong fix.

**How to profile:** Python, `pytest --durations=20` for the 20 slowest items (`pytest-profiling` or
`py-spy` for deeper fixture attribution). JVM, Gradle's `--profile` HTML report; Maven,
`mvn test -Dsurefire.reportFormat=brief`. .NET, `dotnet test --logger "console;verbosity=detailed"`.
Look for which *phase* of which test is slow (fixture setup, teardown, or body), not just which test.

**Before picking a lever for one specific slow test, ask whether it earns its cost.**
Four shapes are often cheaper to remove or fix than to speed up: a test that reruns a gate CI
already runs, a scan of the whole real workspace where a small temporary tree proves the same logic,
an assertion that only pins prose, and a test that would pass even if the code did nothing.
Real behavior and drift contracts need a named surviving guard before their tests go. For
wording-only or wholly vacuous checks, record why there is nothing to preserve; if a vacuous test
was meant to guard real behavior, repair or replace it first. Speed never licenses weakening a real
guard. Table, checks and actions: `references/worth-running.md`.

1. **Profile shows setup / fixtures heavy (>40% of wall clock in fixture code, database migrations,
   or test wiring)** -> pay the expensive setup once and share it across as many tests as possible:
   pytest session- or module-scoped fixtures; JUnit 5 `@TestInstance(Lifecycle.PER_CLASS)` +
   `@BeforeAll`; xUnit `IClassFixture` or `ICollectionFixture`. See `references/shared-fixtures.md`.
   A fixture that outlives one test class (database container, browser, daemon) is a persistent
   environment: `references/persistent-environments.md`.

2. **Profile shows cold-start downloads or first-run compilation (model weights, package caches,
   JIT warm-up, emulator first-boot)** -> prime the cache before the suite runs. These costs are
   one-time per environment, not per test, so fix them at environment level: CI-cached compiled
   bytecode, a container image with the emulator snapshot baked in, a Python `.pth` that
   pre-imports the heavy module. See `references/pre-warming.md`.

3. **Profile shows sequential runs, low CPU utilization, and no shared mutable state** ->
   run tests in parallel (pytest-xdist, Gradle parallel execution, xUnit parallel collections).
   Before enabling, audit for shared mutable state (global singletons, ambient environment
   variables, in-process caches): it produces intermittent failures once tests stop running
   serially, and auditing is faster than debugging a flaky parallel suite.
   See `references/parallelism.md`.

4. **Profile shows a few specific slow tests (explicit `sleep()`, network timeout, polling loop)**
   -> reduce or eliminate the wait: replace a `sleep(5)` for an async event with polling + timeout
   or an event/signal; shorten a 30-second default network timeout or mock at the socket boundary;
   replace a polling loop with a callback or observable.
   Mock at the real external boundary (the network socket, the OS timer), not one you own: mocking
   your own event bus leaves the slow path in production.
   See `references/pitfalls.md` for the anti-pattern catalogue.

5. **Profile shows process or resource leaks (tests slowing over the run, leftover daemons, port
   conflicts, memory growing; passes in isolation but flakier as the run progresses)** -> kill leaked
   processes and restore isolation between tests. Usually a test starts a subprocess, socket, or
   resource and doesn't clean up on failure. On Windows, use job objects or snapshot-then-kill-tree
   on teardown; on Unix, track the parent PID and kill the process group.
   See `references/process-cleanup.md`.

6. **Suite mixes fast and slow tests, and the slow subset blocks the iteration loop** -> tier by
   wall clock. The fast tier runs on every save or test command; the slow tier runs pre-commit, in
   CI, and before claiming done. The threshold (500ms is a reasonable start) belongs in the
   project's test configuration, not human memory. Tag by *measured* duration, not category label.
   See `references/tiering.md`.

7. **Profile shows subprocess spawn volume dominating (hundreds to thousands of short-lived git, CLI
   or compiler processes; low CPU despite parallelism already on)** -> census the spawns, then do
   less of them. Instrument the project's sanctioned subprocess chokepoint (the wrapper all calls
   route through) to record argv, cwd, and calling stack per spawn for one suite run; the stack
   separates fixture spawns from production spawns. Attack in this order: (a) production-side
   redundancy: identical argv+cwd with no state mutation between calls is pure waste, and removing
   it speeds production too; (b) a verified fake at the chokepoint seam for tests asserting
   orchestration rather than the external tool's semantics (`references/verified-fakes.md`: the
   contract-suite requirement, and the payoff-floor measurement to do FIRST).
   Regression-guard the win by asserting on spawn counts, not wall clock: counts are deterministic
   and load-independent.

8. **Profile or census shows redundant tests (many tests through one path differing by one input,
   several repeating the same act, tests whose only assertion is that a mock was called for an
   incidental interaction, tests of code verified internally unreachable)** -> fold or delete them.
   This is not skipping: the behavior stays asserted by fewer functions. Hand off to
   `writing-tests`, which owns the consolidation moves and safe-deletion procedure
   (`references/suite-lifecycle.md` there): coverage verified unchanged, the surviving case shown to
   go red when its guarded line breaks, regression guards kept by name.
   Size the payoff honestly: wall time is won in the slow tail, and fewer functions is not fewer
   executed items. Folding N same-path functions into one parametrized function still leaves N
   collected items, N body executions, and N function-scoped fixture setups. Attribute runtime
   savings only to measured reductions in repeated acts, amortized setup or fixture lifecycles, or
   avoided process spawns.

Levers that swap the measurement instrumentation itself (coverage tracer core, profiler mode): A/B
the semantic OUTPUT as well as wall clock, diffing the coverage report line-by-line before flipping
anything a gate reads. Tracer cores differ at the margins (generator delegation, teardown timing):
lines can shift from covered to missed while every test passes, and at a 100% floor any shifted line
is a red gate.

If no branch fits and the slowness is structural (the design makes cheap testing impossible without
weakening assertions), restructure the production code; do not exclude tests or weaken assertions
(Principle 5). Restructuring away exclusions and unreachable branches is covered in
`maintaining-full-coverage`.

## Principles

**1. Integration tests are the authoritative signal.**

A passing integration test means the product works; a passing unit test means only that the unit
works. Interface contracts drift at boundaries while unit tests stay green. Exercise the real system
path, and treat the impulse to swap integration coverage for unit coverage as a red flag.

**2. Profile before optimizing.**

The slow part is almost never what you think until you look; a 10-minute run often has a 20-second
hotspot a two-line fixture change eliminates. Profile the first time you're tempted by a structural
fix, or you'll apply the wrong lever (parallelism against a single 5-minute setup).

**3. Speed up SETUP, not the test.**

The test body is usually cheap; the cost is what happens before the first assertion (emulator boot,
migrations, DI wiring, model download). Speed never buys a weaker assertion or a lower coverage
number: if either would move, you've left this skill. Folding redundant tests moves neither, which
is why it is branch 8 and runs through the `writing-tests` procedure that proves so.

**4. Tier by wall clock, not by unit-vs-integration.**

A 20ms integration test belongs in the fast tier; a 90-second unit test that spawns a subprocess
belongs in the slow tier. Set a threshold (e.g., 500ms), measure each test, assign accordingly.

**5. Restructure code, not the coverage gate.**

When production code tangles a slow dependency where it doesn't belong, refactor so it is
injectable: the "Restructure Over Exclude" rule from **maintaining-full-coverage**, which owns the
full statement and examples, applied to speed.

Sometimes tests are slow because PRODUCTION is slow. A suite driving real orchestration bills you
for every redundant subprocess, duplicate fetch, and re-derived state. When the profile shows
production doing wasted work, fixing production IS the test speedup, a sanctioned case of changing
production code for tests since the same waste occurs in every live run. Adding test-only knobs or
seams production never exercises is still an `escalate-over-shortcut` event.

**6. Mock at genuine external boundaries only - never at boundaries you own.**

Mock the database driver, the HTTP socket, the OS timer: things outside your process. Do not mock
your own service layer, repository, or interface between modules you control; the test then passes
because the mock says so, not because the product works.

One exception, earned: a **verified fake** of an owned seam is legitimate when a contract suite runs
the same parametrized tests against the real implementation AND the fake, pinning every behavior the
fake models. Without the contract suite it is just a mock that fakes the verify. Swapping in a
different real implementation of the external tool (an in-process library reimplementation) is NOT
this pattern: it changes the system under test instead of modeling the seam.
Full pattern, economics, and migration order: `references/verified-fakes.md`.

## Rationalization table

| Excuse | Reality |
|--------|---------|
| "I'll mock this integration to make it fast" | Mocks at boundaries you own fake the verify. The suite passes while the product breaks at exactly the boundary the mock was hiding. |
| "These tests are inherently slow" | Profile first. The inherently-slow set is usually less than 10% of wall clock. Surgery on those specific tests is faster than a blanket intervention that changes what you're testing. |
| "We'll skip integration tests in dev and run them in CI" | The 5-minute outer loop the user pays is now your problem too. CI catches regressions; dev catches them before push. Shifting them to CI doesn't make them faster - it makes failures more expensive. |
| "Slowness is just how this codebase is" | Slowness is composable. Each new `sleep(5)` compounds. Today's "just how it is" is yesterday's deferred fix. Pick the highest-value hotspot and start there. |
| "Add `@pytest.mark.slow` and skip them in dev" | Tag by wall clock, not by category. A 20ms integration test stays in the fast tier. A `@pytest.mark.slow` tag on a test you're not measuring is not tiering - it's exclusion with extra steps. |
| "Restructuring code to be testable is overkill" | Restructuring code to be testable is the same lever as deleting dead code - both eliminate uncovered, hard-to-reason-about branches and pay down design debt. |
| "Parallelism will fix everything" | Parallelism helps when CPU is the bottleneck. When the bottleneck is a single serialized setup step, parallel test workers all wait on the same thing. Profile first. |
| "The tests are fast enough for now" | Fast enough for now means slow enough to defer. Write down the current wall clock. When it doubles - and it will - you'll be glad you had the number. |
| "An in-process library version of the external tool is faster and still real" | It's a different implementation, so the tests now exercise the library's semantics, not the tool the product ships against. Use a verified fake with a contract suite, or keep the real tool. |
| "Consolidating tests means touching tests, and speed never licenses that" | Speed never licenses weakening an assertion or dropping coverage. Folding five same-path tests into five cases, or deleting a test of code verified internally unreachable, does neither. Use the `writing-tests` procedure and show the proof. |
| "This integration test is slow and a unit test covers the same lines, so it's redundant" | Redundant means the same behavior is still asserted at the same seam. Same lines through a mock is not that. The integration test is the authoritative signal; speed up its setup. |
| "The instrumentation swap doesn't change results, just speed" | Tracer cores and profiler modes differ at the margins. Diff the semantic output (per-line coverage) both ways before flipping anything a gate reads. |

## References

- `references/profiling.md` - Where the time goes. Per-language profilers and cues.
- `references/parallelism.md` - pytest-xdist, Gradle parallel, xUnit collections.
- `references/shared-fixtures.md` - Amortize expensive setup across many tests.
- `references/persistent-environments.md` - Long-lived emulators, browsers, daemons, test hosts.
- `references/pre-warming.md` - Cache priming so fan-outs don't cold-start.
- `references/process-cleanup.md` - Snapshot-then-kill-tree on Windows; ppid tracking on Unix.
- `references/tiering.md` - Wall-clock-based tagging, NOT unit-vs-integration.
- `references/pitfalls.md` - Cross-cutting anti-patterns to recognize and avoid.
- `references/worth-running.md` - Is the slow test worth running at all: gate reruns, live-repository scans, prose assertions, tests that cannot fail.
- `references/verified-fakes.md` - The sanctioned owned-seam fake: contract suite, payoff-floor measurement, spawn-count regression guards.

## Integration notes

**`maintaining-full-coverage`** - orthogonal axes. Speed never licenses skipping a test, weakening
an assertion, or lowering coverage. *Tiering* means "run less often in the dev inner loop," never
"omit from the suite": the full suite still runs in CI, pre-commit, and before claiming done, and
coverage stays 100%. Consolidating redundant tests is neither: its completion gate requires that pass
on every change. Both reject mocking owned boundaries. If speed pressure is eroding coverage, that is
its event, not a fast-tests trade-off.

**`smoke-test`** - the outer-loop verify ("does the product work after this change?"); fast-tests is
the inner-loop mechanic. Passing tests mean a working product only if they exercise it.

**`escalate-over-shortcut`** - when no lever fits. `[ExcludeFromCodeCoverage]` on a slow class, a
hard-coded emulator shortcut, or a mock swapped in to skip startup cost is a hack: escalate, don't
ship.

**`writing-tests` and `superpowers:test-driven-development`** - upstream. `writing-tests` owns the
authoring moment and merging and deleting tests (branch 8 hands off to it); TDD owns what to test and
red-green. Fast-tests picks up only after measured slowness blocks the loop.

**`superpowers:dispatching-parallel-agents`** - parallel fan-outs sharing a persistent emulator or
daemon need coordination: subagents binding the same port, writing the same test database, or
competing for a fixed-count emulator license produce flaky or hanging runs. See
`references/persistent-environments.md`.

Don't let speed pressure decide *which* tests get written (that is `maintaining-full-coverage`'s
fight) or whether `smoke-test` runs, or silently become "make this fake-pass" (escalate the moment
that temptation surfaces: the suite's job is to tell the truth).
