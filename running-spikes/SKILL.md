---
name: running-spikes
description: "Use when extended reading or thinking could be replaced by a small experiment on observable behavior of an external system, library, framework, or runtime. Prefers running a scratch probe in any work phase, excluding this codebase, subjective design, and questions already spiked."
---

# Running Spikes

## When to use

Use when about to do extended Read/Grep/thinking on a question whose answer is observable behavior
of an external system, library, framework, or runtime: prefer running code in a scratch dir over
inferring from docs. Suppressed when the question is about THIS codebase, is subjective/design, or
was already spiked (check `~/.agents/memories/spike_*.md` first). Fires in any phase:
brainstorming, plan-writing, AND mid-implementation.

## Why this skill exists

The default is to read, search and think more even when running code would answer in five minutes,
producing confidence without evidence and decisions on training-data hunches that fail on first
contact. The skill must not create the opposite failure either (scratch projects "to be thorough",
scattered artifacts, install prompts, avoiding the real codebase), so it is tightly gated.

## The trigger moment

Fires when you catch yourself reaching for:

- "Let me read more docs about how X behaves."
- "Let me grep across other projects for how this is usually done."
- "Let me think through whether Y will work."

...AND the question is about **observable behavior of an external system** (library, framework,
runtime, host environment, third-party API) AND a small experiment could answer it definitively.

Web search is deliberately not a fourth signal (it would over-fire with the `research-first` prompt
hook, if installed). Division of labor: research-first is *look it up*; this skill is *run it and
observe*.

## The four suppression gates

Before firing, silently answer. If any is "yes," don't spike.

1. **Is this about THIS codebase?** -> Read the code or write a test against it.
2. **Is the answer subjective / a design opinion?** -> No experiment resolves "which feels nicer."
   Reason it out.
3. **Already spiked, by me or a past session?** -> Check `~/.agents/memories/spike_registry.md`
   first, then glob `~/.agents/memories/spike_*.md`. If found, cite and skip.
4. **Did the user just say "just answer"?** -> Last-message override beats the skill.

"Authoritative docs exist" is deliberately NOT a suppression gate: still prefer running code.

## Tiering - small vs. medium+

The boundary is **"does it leave artifacts beyond a single scratch file?"**

**Small (announce-and-go):**

- Single-file scripts (`python3 -c`, `node -e`; Windows: `python`)
- REPL-style probes (`python3 -i`, `dotnet fsi`)
- `curl` against a known endpoint
- `<tool> --help` / version checks
- A single file in `.agents/spikes/<slug>/probe.py` (the dir itself is the only filesystem footprint)

Heads-up format - one line, then go:

> "Spiking on whether httpx follows redirects across schemes - single-file probe."

**Medium+ (ask first):**

- New project templates (`npm init`, `dotnet new`, `cargo new`, `uv init`)
- Package installs (`pip install`, `npm install`)
- Cloning third-party repos to inspect
- Anything creating `.venv/`, `node_modules/`, `target/`, etc.

Ask format:

> "I want to spike on X. Best path is `dotnet new console` in `.agents/spikes/x/` then add SomeThing. ~3 minutes, leaves a scratch dir. OK to proceed?"

## Scratch directory

**Location precedence:**

1. cwd in a git repo -> `.agents/spikes/<slug>/` in repo root, gitignored (add `.agents/spikes/` to
   `.gitignore` if missing, as part of spike setup).
2. Otherwise -> `~/.agents/spikes/<slug>/`.

**Slug:** kebab-case, 2-4 words (`httpx-redirect-schemes`). On collision, append a date suffix
(`-20260508`).

**Hygiene:** happy path only, sloppy is fine; the only verification is "did the code run and produce
the answer." Exempt from the skills under "Exemptions" below.

## Memory layer

### Per-topic note (always written)

`~/.agents/memories/spike_<slug>.md`:

```markdown
---
name: spike <topic>
description: <one-line answer>
type: spike
---

**Question:** <the concrete question this spike answered>

**Answer:** <one or two sentences, lead with the conclusion>

**Spiked:** YYYY-MM-DD on <machine>; scratch at `<path>` (may be deleted by now)

**Existence proofs:** <links to working code in this or other projects on this machine, e.g. `~/cant_stop_the_beat/server.py:42` - only fill in if you found one>

<free-form narrative: what you tried, what surprised you, gotchas, references to docs that turned out wrong>
```

A breadcrumb for future-you, so the bar is low. Always written.

### Curated registry (sometimes)

`~/.agents/memories/spike_registry.md`:

```markdown
# Spike registry

Curated index of spikes whose answers are likely to recur. Per-topic notes live alongside as `spike_<slug>.md`; only the cross-context-useful ones get an entry here.

- 2026-05-07 - [httpx redirect schemes](spike_httpx-redirect-schemes.md) - httpx follows http->https but NOT https->http by default; needs custom transport
- 2026-05-03 - [unity batch-mode exit codes](spike_unity-batch-mode-exit-codes.md) - exit 1 on compile error, 2 on test failure, 3 on Editor crash; 0 only on full success
```

Newest at top. One line per registered spike: date - title (linked) - one-sentence TL;DR.

### The razor - register or not?

After the spike concludes, silently answer:

> "Would this spike's answer help me on a different project / different file / different task in the future?"

- **Yes** -> append a registry line. (Generally useful: library quirks, runtime behavior, host-environment facts, framework gotchas.)
- **No** -> leave as note-only. (Project-specific: how *this* particular service's auth flow works, what *this* schema looks like.)

Not gated on user approval. Cheap, append-only, easy to prune later.

## Pre-spike check

Before firing, in order:

1. Grep `~/.agents/memories/spike_registry.md` for keywords. Hit -> cite the line, follow the link to
   the note, skip the spike.
2. Glob `~/.agents/memories/spike_*.md`. Filename or content match -> read the note, skip.
3. Check earlier turns of this conversation for in-flight findings the user chose not to register.
4. No hit anywhere -> proceed.

## Promotion mechanic

When the spike yields keep-able code, present three options:

> "The hello-world is working and matches what your `<component>` needs. Three options:
>
> 1. **Promote** - move `.agents/spikes/<slug>/probe.py` into `<destination-path>` as the foundation. From there it re-engages TDD/smoke-test/coverage as normal production code.
> 2. **Keep iterating** - refine in scratch first.
> 3. **Leave as scratch** - I have what I need; the spike note is saved.
>
> Which?"

If promoted, the per-topic note gains a line: `**Promoted to:** <path>`.

Promotion crosses a hygiene boundary: once code lands in the project tree, the exempted skills
**re-engage**. Don't carry "sloppy is fine" into production code.

## Exemptions from adjacent skills (while in scratch)

- `superpowers:test-driven-development`: no red-green-refactor; this isn't production.
- `smoke-test`: the spike *is* the smoke test for the question.
- `maintaining-full-coverage`: out of scope until promotion.
- `superpowers:verification-before-completion`: "completion" is "the answer," not "shipped code."

## Examples

**Example A - small spike, announce-and-go (during design):**

> User: "I'm thinking about using `httpx`. Will it follow redirects across http->https and back?"
>
> Agent: "Cleanest way to know is to run it. Spiking on httpx redirect behavior - single-file probe at `.agents/spikes/httpx-redirect-schemes/probe.py`.
>
> [runs the probe]
>
> Result: with `follow_redirects=True`, httpx follows http->https but NOT https->http by default (security guardrail); allowing it needs a custom transport. Note saved at `~/.agents/memories/spike_httpx-redirect-schemes.md` and registered (likely to recur). Do you actually need https->http, or is the default safe?"

**Example B - medium+ spike, ask first (mid-implementation):**

> User: "Add a Cosmos DB persistence layer to the order service."
>
> Agent: "Before wiring this in I want to confirm partition key constraints and the bulk-execution path. Quickest path is `dotnet new console` in `.agents/spikes/cosmos-bulk-partition/` and a 30-line probe against the local emulator. ~5 minutes, leaves a scratch dir. OK?"

**Example C - suppression, this codebase (read, don't spike):**

> User: "Does our `sanitizeFilename` actually strip backslashes on Windows?"
>
> Agent: [greps and reads `sanitizeFilename`, answers from the code - gate 1]

**Example D - suppression, prior spike found:**

> Agent: "Already spiked this on 2026-05-07 - see `~/.agents/memories/spike_httpx-redirect-schemes.md`. TL;DR: http->https is followed, https->http is not without a custom transport. Do you want the default or the custom transport?"

**Example E - promotion offer:** the three-option message under "Promotion mechanic", naming the real
destination (`src/clients/http_client.py`).

**Example F - no-spike override:**

> User: "Just answer from the docs - no scratch project right now."
>
> Agent: "Got it, no spike. From the httpx docs: ..." [gate 4]

## Pre-fire self-check

Before announcing a spike:

- **Bucket:** an *observable behavior* question about an *external* system?
- **Gates:** all four checked, including the grep of `spike_*.md` and `spike_registry.md`?
- **Tier:** asking when medium+, announcing-and-going when small?
- **Frame:** can I state the question in one concrete sentence? If not, narrow it first.

If any check is "no," reset.

## Post-spike self-check

Before reporting back:

- **Answered the question?** If I drifted, summarize what was learned and flag that the original
  question is still open.
- **Wrote the note** with Question / Answer / Spiked / Existence proofs?
- **Applied the razor** (generally useful -> registry line)?
- **Offered promotion** if the code is keep-able and the user would plausibly want it?
- **Closed out scratch?** Left it (default) or noted it's deletable.

## Anti-patterns

- **Spiking on the user's codebase** ("a quick test to see how their `parseConfig` behaves"). Just
  read it.
- **Spiking to look thorough.** If one Fetch of the official docs answers it, do that; the bias
  toward action is calibrated against a real read-loop, not a single-page lookup.
- **Skipping the prior-spike check.** Re-deriving an answer already on disk wastes the session.
- **Skipping the per-topic note.** The note is the value; the scratch code is incidental.
- **Carrying "sloppy is fine" into promoted code.**
- **Manufacturing "general usefulness" to register every spike.** If everything is generally useful,
  nothing is.
- **Auto-promoting.** The user picks promotion, not the agent.
- **Spiking on a subjective question.** "axios or fetch" has no experiment-resolvable answer;
  "does fetch handle X edge case" might. Frame tightly or don't spike.
