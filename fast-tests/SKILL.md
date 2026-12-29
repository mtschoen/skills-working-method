---
name: fast-tests
description: "Use when measured slow test runs block iteration: multi-minute runs, repeated waits, subprocess volume, or coverage overhead. Profiles the bottleneck and speeds setup without weakening integration checks; writing-tests owns test authoring until measured slowness blocks the loop."
---

# Fast Tests

**Speed up setup, preserve real integration.** Unit mocks miss boundary failures:
DPI mismatches, launcher indirection, codec queues and protocol drift.

## When to use

Use only when measured slowness blocks iteration this session:

- Multi-minute runs, repeated waits, thousands of subprocess spawns or coverage/instrumentation overhead dominate the inner loop.
- Profiling points to starting services, databases or browsers, explicit `sleep()`, timeout-driven assertions, external services, network access or heavy fixtures.

Integration or these risks alone don't qualify: writing-tests owns test authoring until measured slowness blocks the loop.

## When NOT to use

- **Test correctness** - whether to write a test, what to test, or how to structure assertions:
  that's `superpowers:test-driven-development`.
- **Test coverage** - whether every line is covered and the coverage gate passes:
  that's `maintaining-full-coverage`.
- **Post-change verification** - confirming a change works before claiming done:
  that's `smoke-test`.
- **Hardware-bound platform code** that is genuinely untestable without physical devices or elevated
  privileges and has no viable mock path: escalate via `escalate-over-shortcut`.
  Don't improvise a test-skipping shortcut.
- **CI parallelism and sharding strategy** - this skill focuses on the developer inner loop.
  CI implications surface in the references where relevant, but CI architecture is out of scope here.

## The decision tree

**Profile first - never guess.** Every branch below starts from a profile result;
do not skip profiling to jump straight to parallelism. Look for which *phase* is slow
(fixture setup, teardown or body), not merely which test.

**How to profile:** for Python, `pytest --durations=20` surfaces the 20 slowest test items immediately;
for deeper fixture attribution use `pytest-profiling` or `py-spy`.
For JVM, Gradle's `--profile` flag writes an HTML report; for Maven, `mvn test -Dsurefire.reportFormat=brief`.
For .NET, `dotnet test --logger "console;verbosity=detailed"` shows per-test timing.

**Does the slow test earn its cost?** Before optimizing it, check four cases:
repeated CI gates, real workspace scans a small temporary tree could replace, prose-only
assertions and tests that pass even if the code does nothing. Before removal,
name a surviving guard for real behavior and drift contracts. For wording-only
or wholly vacuous checks, record why nothing needs preserving. Repair or replace
vacuous checks meant to guard real behavior first. See `references/worth-running.md`.

1. **Profile shows setup / fixtures heavy (>40% of wall clock in fixture code, database migrations,
   or test wiring)** -> amortize the expensive setup across the maximum number of tests.
   For pytest this means session-scoped or module-scoped fixtures; for JUnit 5 this means
   `@TestInstance(Lifecycle.PER_CLASS)` + `@BeforeAll`; for xUnit this means `IClassFixture`
   or `ICollectionFixture`.
   See `references/shared-fixtures.md`.
   If the fixture outlives a single test class - a database container, a browser instance, a running
   daemon - that's a persistent environment: see `references/persistent-environments.md`.

2. **Cold downloads or first-run compilation** (model weights, package caches,
   JIT warm-up, emulator first-boot) -> prime caches before the suite, once per
   environment rather than per fixture. Cache compiled JVM bytecode across CI runs,
   bake an emulator snapshot into a container or pre-import via Python `.pth`.
   See `references/pre-warming.md`.

3. **Sequential runs, low CPU, no shared mutable state** -> parallelize with
   pytest-xdist, Gradle parallel test execution or xUnit parallel collections.
   First audit global singletons, ambient environment variables and in-process
   caches for hidden shared state that causes flakes. Scale workers only as far
   as resources permit without conflicts.
   See `references/parallelism.md`.

4. **One or a handful of specific slow tests (explicit `sleep()`, network timeout, polling loop)** -> cut waits. Replace async `sleep(5)`
   with polling + timeout or an event/signal; reduce a 30-second network default
   timeout or mock the socket; replace condition polling with a callback or
   observable. Mock only external boundaries (socket, OS timer). Mocking your
   event bus hides the production wait. See `references/pitfalls.md`.

5. **Process or resource leaks** (leftover daemons, port conflicts, growing memory,
   isolated passes but progressively slower or flakier runs) -> kill leaked
   processes and restore isolation. Check subprocess, socket and other resource
   cleanup on failure.
   On Windows, use job objects or a snapshot-then-kill-tree on teardown.
   On Unix, track the parent PID and kill the process group.
   See `references/process-cleanup.md`.

6. **Suite mixes wall-clock-fast and wall-clock-slow tests, and the slow subset is blocking the
   iteration loop** -> tier the suite by wall clock.
   Fast tier runs on every save or test command; slow tier runs pre-commit, in CI, and before
   claiming done.
   The threshold is a choice - 500ms is a reasonable starting point - and it belongs in the
   project's test configuration, not in human memory.
   Tagging is by *measured* duration, not by category label: a 20ms integration test stays in the
   fast tier, a 2-second unit test that starts a subprocess goes in the slow tier.
   See `references/tiering.md`.

7. **Spawn volume dominates** (hundreds to thousands of short-lived git, CLI or
   compiler processes, workers I/O-blocked on creation, low CPU despite parallelism)
   -> census then cut launches. Instrument the sanctioned wrapper all calls use
   for one suite run. Record argv, cwd and calling stack per spawn to distinguish
   fixture and production calls. First remove redundant production calls (same
   argv+cwd, no intervening state mutation). Then consider a verified wrapper fake
   only for orchestration tests, never for external tool semantics. Measure the
   payoff floor **before** faking and require the contract suite in
   `references/verified-fakes.md`. Guard gains with deterministic, load-independent
   spawn counts, not wall clock.

8. **Profile or census shows redundancy** (same path differing by one input,
   repeated act, incidental mock call as sole assertion, verified internally
   unreachable code) -> fold or delete via `writing-tests` and its
   `references/suite-lifecycle.md`. Verify unchanged coverage, show the surviving
   case fails when its guarded line breaks and retain named regression guards.

   Estimate payoff in the slow tail first. Parametrizing N same-path functions
   cuts maintenance and module definition costs but leaves N collected items,
   N body executions and N function-scoped fixture setups. Credit runtime gains
   only for measured reductions in repeated acts, amortized setup or fixture
   lifecycles, or avoided spawns. Saving minutes requires cutting the repeated
   launches or heavy setup themselves.

**Swapping instrumentation** (coverage tracer core, profiler mode): run both ways.
Compare wall clock and diff coverage line by line before changing anything a
gate reads. Generator delegation or teardown timing can shift a covered line
to missed, failing a 100% floor even with all tests green.

If no branch fits and design prevents cheap, honest testing, restructure production
code (Principle 5). Never exclude tests or weaken assertions. See
`maintaining-full-coverage` for exclusions and unreachable branches.

## Principles

**1. Integration tests are the authoritative signal.**

Exercise the real system path. Unit correctness is necessary but can't prove
the product works. Treat replacing integration coverage with unit tests as a red flag.

**2. Profile before optimizing.**

Profile before any optimization, and at the first impulse to restructure. A two-line fixture change may cut
a 20-second hotspot from a 10-minute run; parallelism can't fix a single 5-minute setup.

**3. Speed up SETUP, not the test.**

Target emulator startup, migrations, DI wiring or model downloads before the
usually cheap body. Preserve assertions and coverage; prove both when folding (8).

**4. Tier by wall clock, not by unit-vs-integration.**

Measure each test against the threshold (e.g., 500ms): a 20ms integration test
is fast; a 90-second subprocess unit test is slow.

**5. Restructure code, not the coverage gate.**

Make misplaced slow dependencies injectable ("Restructure Over Exclude" in
`maintaining-full-coverage`). If profiling reveals redundant production spawns,
duplicate fetches or re-derived state, fix production: live runs benefit too.
Test-only knobs or seams production never uses trigger `escalate-over-shortcut`.

**6. Mock at genuine external boundaries only - never at boundaries you own.**

Mock the external database driver, HTTP socket or OS timer. Mocking your service
layer, repository or interfaces between owned modules bypasses the integration.

Only a **verified fake** may stand in for an owned seam: run the same parametrized
contract tests against real and fake for every modeled behavior. An in-process
library reimplementation changes the system under test and doesn't qualify.
See `references/verified-fakes.md` for economics and migration order.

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

**`maintaining-full-coverage`** handles coverage pressure. Never skip tests, let
speed dictate which tests get written, weaken assertions or lower coverage. Tiering changes only local frequency:
run the full suite in CI, pre-commit and before claiming done; keep 100%.
Consolidating redundant tests is neither skipping nor tiering: `maintaining-full-coverage`'s completion gate requires that pass on every change, and fewer test lines with coverage held is a win.

**`smoke-test`** verifies the product after changes regardless of suite speed.
Passing tests count only if they exercise the product.

**`escalate-over-shortcut`** - escalate immediately rather than ship a fake pass:
`[ExcludeFromCodeCoverage]` on a slow class, hard-coded emulator shortcut or
real component mocked to skip startup.

**`writing-tests`** owns authoring, merging and deletion (branch 8);
**`superpowers:test-driven-development`** owns what to test and red-green.

**`superpowers:dispatching-parallel-agents`** - coordinate shared persistent
emulators and daemons via `references/persistent-environments.md`. Contention
for ports, test databases or fixed-count emulator licenses causes flakes and hangs.
