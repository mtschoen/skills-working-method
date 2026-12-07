# Is this test worth running at all

Apply this to a slow test before tuning it. The cheapest speedup is a test that no
longer runs, but only when nothing real stops guarding the behavior. The aim is to cut
cost and performative checks without weakening a real guard, so every deletion below
needs the check in the third column first.

Four shapes recur in slow suites. A profile that shows one specific test taking tens of
seconds is the cue to ask which shape it is, if any.

| Shape | Recognize it | Check before removing | Action |
| --- | --- | --- | --- |
| Gate rerun as a test | The body runs a lint, guard or static-analysis entry point over the real checkout, and a CI gate job already runs that same entry point | The gate runs the same entry point and a failure blocks the merge. The tool's own logic (clean input returns 0, a violation returns 1) still has tests on small synthetic input | Delete the test. If the check is a whole-workspace invariant that has no gate yet, move it into the gate phase and delete the test copy |
| Live-repository scan | The test walks the whole real workspace although the logic under test needs only a few files | A small temporary tree reproduces the same inputs (several packages, the odd file that triggers the branch). Something else still exercises the real workspace, such as a scheduled report job, if real-workspace behavior matters | Rebuild the test on a temporary tree, keeping every assertion. Pass the tree through an existing root argument rather than adding a test-only knob |
| Prose assertion | The assertion is a substring or phrase in a document, comment, docstring or message, and no behavior depends on the wording | Read what the text is compared with. A test that compares documentation to a real source of truth (the dataclass that defines the keys, the parser that defines the commands) is a drift guard, not prose. Text that is itself the contract (an error message a caller matches on, generated output) is behavior | Delete when only the wording is pinned. Keep or rewrite as a comparison against the real source when drift is the risk |
| Passes for the wrong reason | The test would pass if the code under test did nothing: a wait that ends on its own, an assertion on a value the setup already guarantees, a docstring claim ("never touches disk") that nobody verified | Break the production behavior on purpose and run the test. Green means the test did not catch that break. For a resource claim, look at the resource itself (the directory, the process table), not at the docstring | Fix so it can fail (make the child outlive the wait, assert the end state) and prove it red against the broken behavior. Delete a wholly vacuous check after recording why there is nothing to preserve. If it was meant to be the sole guard for a real contract, repair or replace it before deleting it |

## Rules that apply to all four

- **Name the surviving guard for real behavior or drift contracts.** Before deleting such
  a test, write down which test, gate or job still catches a break in the behavior or drift
  contract. If you cannot name one, the test is not redundant: shrink or speed it instead.
  For wording-only or wholly vacuous checks, record why there is nothing to preserve and
  follow the deletion procedure below.
- **Provenance and the removal procedure.** A test that traces to a fixed bug is a
  regression guard and may be reshaped, not dropped. The coverage, identifier and
  fault-isolation checks, and the legitimate-versus-wrong deletion lists, live in
  `writing-tests` (`references/suite-lifecycle.md`); follow them rather than restating
  them here.
- **Shrink is not delete.** If the only argument is cost and the test is the sole guard,
  go back to the numbered levers. A real-process or real-repository test that is the only
  guard for an incident stays.
- **Report the evidence.** State the measured seconds before and after, the test count
  removed, and either the named surviving guard or why there was nothing to preserve, so
  a reviewer can check the claim without rerunning the suite.

## What to avoid concluding

- A slow test is not suspect because it is slow. Ask the four questions above; a test
  that fails none of them is a candidate for the setup levers, not for deletion.
- A gate and a test that look alike are not necessarily the same check. Compare the
  entry point and its arguments, not the names.
- "Coverage did not drop" proves nothing about a deletion either way (see
  `writing-tests`).
