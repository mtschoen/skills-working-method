---
name: using-a-debugger
description: "Use when any C#/C++ or similar runtime work needs a debugger or memory forensics: crashes, unknown exceptions, locals, healthy-process checks, leaks, GC roots, or core dumps. Guides batch or live inspection; load before lldb, gdb, cdb, netcoredbg, dotnet-dump, or createdump, even for one command."
---

# Using a Debugger

A debugger stops a running program at a chosen point and reads its real state (locals, arguments,
call stack, memory) instead of guessing from source or print statements. Reach for it when reading
code and adding logs is not converging.

## When to use

Use for ANY debugger or memory-forensics work in C#/C++ and similar native/managed runtimes. **Load
this skill before running `lldb`, `gdb`, `cdb`, `netcoredbg`, `dotnet-dump`, or `createdump`, even
for a one-shot batch command.** It serves:

- A crash or wrong value you cannot localize by reading the code.
- An exception with no clear origin.
- Inspecting locals, arguments, or memory at a specific point in execution.
- Print-debugging that would take many rebuild-and-rerun cycles to bisect the state.
- **Not a bug at all**: verifying claims about runtime behavior, inspecting a *healthy* process,
  heap/GC analysis (SOS, dumpheap, gcroot, "who is holding a reference to this object?"), leaks,
  and post-mortem core dumps. See `references/memory-forensics.md`.

Also covers scripted/batch debugging, a persistent live-session driver, and the classic traps:
hanging attach on large binaries (symbol preload), live attach versus core dump, finding the right
PID.

## When NOT to use

- A one-line, obvious bug a single log line settles - just fix it.
- A static question about a binary with no source ("what does this code do", "which version
  shipped"): that is `using-a-decompiler`, which also decides whether the artifact is yours
  to read. The debugger answers what happens at runtime.
- This is the *tooling* arm, not the *process*: reproduce, hypothesize and isolate belong to
  `superpowers:systematic-debugging`, which decides *what* to investigate; this skill *observes* it.
  Do not aimlessly single-step.

## The loop

The debugger serves a hypothesis. Every breakpoint should be able to confirm or refute one:

1. Form a hypothesis about what is wrong (via `superpowers:systematic-debugging`).
2. Pick the breakpoint that would confirm or refute it - the line where the suspect state
   should be observable.
3. Set it, run, read the state.
4. Step only as far as the hypothesis needs; read state again.
5. Conclude: hypothesis confirmed (now fix) or refuted (form the next one).

If you find yourself stepping without a question in mind, stop and go back to step 1.

## Break on the exception

For an exception with no clear origin (a `NullReferenceException` from a deep stack, a C++ `throw`
you cannot localize), do not guess a line breakpoint: break at the throw, with the null or bad
argument live in scope. This is the first move. netcoredbg `catch throw *` (scripted CLI) or
`raw -break-exception-insert throw *` (through the driver, which runs MI), gdb `catch throw`, lldb
`break set -E c++`, cdb `sxe eh`/`sxe clr`. Full grammar, stages (throw vs unhandled), a worked NRE
example, and the Windows lldb nuance: `references/break-on-exception.md`.

## Trigger a breakpoint from code

When the debugger cannot easily reach the moment from outside (the condition is expressible only in
code, the process is launched indirectly so you cannot attach in time, or a line breakpoint would
stop on every iteration of a hot path), put the breakpoint *in the source*, guarded by the real
condition; rebuild and run under the debugger. C# `System.Diagnostics.Debugger.Break()` (or
`Debugger.Launch()` when nothing is attached yet; guard with `Debugger.IsAttached`), native
`__debugbreak()` (MSVC) / `raise(SIGTRAP)` (POSIX) / `__builtin_debugtrap()` (Clang), Python
`breakpoint()`. It is a source edit: remove it (or guard it inert) before shipping. Full table,
`Break` vs `Launch`, examples, and the `__builtin_trap` pitfall:
`references/programmatic-breakpoints.md`.

## Mode decision

**Start scripted** whenever the breakpoint location is known: a fixed command list, run
non-interactively, output read afterwards. Reliable, reproducible, CI-friendly.
See `references/scripted-batch.md`.

**Escalate to a live session** only when you don't yet know where the bug is and where you look next
depends on what you just read. `scripts/dbg-session.py` holds the debuggee alive across separate
tool calls. See `references/interactive-sessions.md`.

## Memory forensics: dumps over live attach

When the question is about *state*, not *control flow* (leaks, GC roots, heap composition, "what pins
this object"), you usually want no live session. Live attach to a large debug binary can hang 10+
minutes on symbol preload (mitigation: `settings set target.preload-symbols false` /
`settings set symbols.load-on-demand true` before `process attach`) and freezes the target while you
type. Prefer an offline snapshot: `createdump --withheap PID` (ships with the .NET runtime; a
multi-GB process in seconds, target keeps running), then `dotnet-dump analyze` with SOS
(`dumpheap -type`, `gcroot`, `dumpobj`, `eeheap -loader`). SOS reads managed state through the DAC,
so release runtimes work with no native symbols. PID trap: `pgrep -f NAME | head -1` often returns
your own shell wrapper; use `pgrep -x BINARY`. Full workflow, SOS setup, and gcroot-at-scale:
`references/memory-forensics.md`.

## Debugger selection

Pick by language and platform (build a debug build first - symbols are required):

| Language | Platform | Debugger | Reference |
|---|---|---|---|
| .NET (C#/F#/VB) | any | netcoredbg | `references/netcoredbg-dotnet.md` |
| .NET memory/leak forensics | any | dotnet-dump + SOS | `references/memory-forensics.md` |
| native C/C++ | Linux | gdb (or lldb) | `references/gdb-native.md` |
| native C/C++ | macOS | lldb | `references/lldb-native.md` |
| native C/C++ | Windows (MSVC/clang-cl PDB) | cdb | `references/cdb-windows.md` |
| native C/C++ | Windows (clang/DWARF) | lldb (IDE-bundled) | `references/lldb-native.md` |

Not installed? Run `scripts/setup-debuggers.py` (idempotent, platform-gated) or follow
`references/tooling-setup.md`; don't give up.

**cdb is the biggest trap - it shares NONE of gdb's verbs. Never write `break F:L`, `run`,
or `info locals`/`locals` for cdb, and never invent a `-pdb` flag. cdb breaks with
`` bp `F:L` ``, runs/continues with `g`, dumps locals with `dv`, walks the stack with `k`;
pass program arguments on the launch line (`cdb ... app.exe ARGS`) and symbols via `-y` or
`_NT_SYMBOL_PATH`; for a narrow `char*` use `da ADDR`, not `du` (that is wide/UTF-16).**
More generally, never carry one debugger's commands into another. First command per action:

| Action | gdb | lldb | cdb | netcoredbg CLI |
|---|---|---|---|---|
| breakpoint | `break F:L` | `breakpoint set -f F -l L` | `` bp `F:L` `` | `break F:L` |
| run / continue | `run` / `continue` | `run` / `continue` | `g` | `run` / `continue` |
| step over / into | `next` / `step` | `next` / `step` | `p` / `t` | `next` / `step` |
| backtrace | `backtrace` | `bt` | `k` | `backtrace` |
| read locals / args | `info locals` / `info args` | `frame variable` | `dv` | `print NAME` |

Per-debugger detail (and the cdb `0nNNN` decimal notation) in each `references/*-native.md`
/ `-dotnet.md`.

## Mixed managed/native (C# P/Invoke into C++)

No single pipe-driveable tool cleanly crosses the managed/native boundary; per-platform limits and
workarounds: `references/mixed-mode.md`.

## The driver

```text
scripts/dbg-session.py start --debugger {netcoredbg|gdb|lldb|cdb} --session NAME -- PROGRAM [ARGS...]
scripts/dbg-session.py send  --session NAME "VERB ..."     # break FILE:LINE | run | continue | step | stepin | local NAME | bt | raw ...
scripts/dbg-session.py stop  --session NAME
```

One uniform verb language across all four debuggers; the server keeps the debuggee alive
between calls. Details in `references/interactive-sessions.md`.

`PROGRAM` is what the OS launches. Native debuggers take the compiled binary directly
(`-- ./hello`); **netcoredbg takes the .NET host with the assembly as its argument
(`-- dotnet App.dll`), never the bare `-- App.dll`** - the bare assembly leaves breakpoints
unresolved and the next `run` hangs.

## netcoredbg: three command vocabularies, never mixed

netcoredbg has two interpreters and the driver adds a verb layer. Each command belongs to exactly
one; combining them invents commands that don't exist (`raw catch throw *`, `-catch-throw`, or
`local`/`bt` in a CLI file):

| Where you are | Vocabulary | Examples |
|---|---|---|
| Scripted/batch (`--interpreter=cli --command=FILE`) | **CLI** | `break F:L`, `run`, `print NAME`, `backtrace`, `catch throw *` |
| The driver (`dbg-session.py send`) | **uniform verbs** | `break F:L`, `local NAME`, `bt`; `raw <MI>` for anything else |
| Inside `raw ...` (the driver runs MI) | **MI**, dash-prefixed | `-break-insert F:L`, `-var-create N * N`, `-break-exception-insert throw *` |

In a scripted CLI file read locals with `print NAME` and the stack with `backtrace`; the driver verbs
`local`/`bt` are NOT netcoredbg commands. Through the driver, break on an exception with
`raw -break-exception-insert throw *`, never `raw catch throw *` (`raw` runs MI; `catch throw` is
CLI syntax). Full tables: `references/netcoredbg-dotnet.md`.
