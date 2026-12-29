---
name: using-a-debugger
description: "Use when any C#/C++ or similar runtime work needs a debugger or memory forensics: crashes, unknown exceptions, locals, healthy-process checks, leaks, GC roots, or core dumps. Guides batch or live inspection; load before lldb, gdb, cdb, netcoredbg, dotnet-dump, or createdump, even for one command."
---

# Using a Debugger

When reading code and adding logs stop helping, pause execution and inspect
actual locals, arguments, stack and memory.

## When to use

For **any** C#/C++ or similar native/managed debugging or memory forensics,
load before lldb, gdb, cdb, netcoredbg, dotnet-dump, or createdump, even for one command.
This includes batch runs, live sessions, post-mortem core dumps, PID selection,
symbol preload hangs and choosing live attach versus dumps.

- A crash or wrong value you cannot localize by reading the code.
- An exception with no clear origin.
- You need to inspect locals, arguments, or memory at a specific point in execution.
- Print-debugging would mean many rebuild-and-rerun cycles to bisect the state.
- Verifying runtime claims, inspecting a *healthy* process or asking "who is
  holding a reference to this object?" (leaks, GC roots, heap composition;
  SOS, dumpheap, gcroot). See `references/memory-forensics.md`.

## When NOT to use

- A one-line, obvious bug a single log line settles - just fix it.
- Static questions about sourceless binaries ("what does this code do", "which
  version shipped") and permission to read them belong to `using-a-decompiler`.
- Use `superpowers:systematic-debugging` to reproduce, hypothesize and isolate
  what to investigate. Use this skill to observe it.

## The loop

1. Form a hypothesis about what is wrong (via `superpowers:systematic-debugging`).
2. Pick the breakpoint that would confirm or refute it - the line where the suspect state
   should be observable.
3. Set it, run, read the state.
4. Step only as far as the hypothesis needs; read state again.
5. Conclude: hypothesis confirmed (now fix) or refuted (form the next one).

If you find yourself stepping without a question in mind, stop and go back to step 1.

## Break on the exception

Unknown origin (deep `NullReferenceException`, unlocated C++ `throw`)? First
break at throw, not a guessed line, while the null or bad argument is in scope.
Use netcoredbg `catch throw *` (scripted CLI) or `raw -break-exception-insert throw *`
(through the driver, which runs MI), gdb `catch throw`, lldb `break set -E c++`, cdb
`sxe eh`/`sxe clr`. Full grammar, stages (throw vs unhandled), a worked NRE example, and the
Windows lldb nuance are in `references/break-on-exception.md`.

## Trigger a breakpoint from code

For code-only conditions, indirect launches too fast to attach or hot paths
that would stop on every iteration, add a one-line source trap guarded by the
real condition. Rebuild and run under the debugger. Use C#
`System.Diagnostics.Debugger.Break()` (or `Debugger.Launch()` when nothing is
attached yet; guard with `Debugger.IsAttached`), native `__debugbreak()` (MSVC) /
`raise(SIGTRAP)` (POSIX) / `__builtin_debugtrap()` (Clang), Python `breakpoint()`.
Remove the trap or guard it inert before shipping.
Full table, the `Debugger.Break` vs `Launch` distinction, worked examples, and the
`__builtin_trap` pitfall are in `references/programmatic-breakpoints.md`.

## Mode decision

**Start scripted.** Whenever the breakpoint is known, run a fixed command list
non-interactively and read the captured output. See `references/scripted-batch.md`.

**Escalate to live** only when the bug's location is unknown and each observation
determines the next step. `scripts/dbg-session.py` keeps the debuggee alive
across calls. See `references/interactive-sessions.md`.

## Memory forensics: dumps over live attach

For *state* (leaks, roots, heap composition, "what pins this object") rather
than control flow, prefer an offline snapshot. Live attach freezes the target
while you type; symbol preload on large debug binaries can hang for 10+ minutes.
Mitigate with `settings set target.preload-symbols false` /
`settings set symbols.load-on-demand true` before `process attach`.

Use `pgrep -x BINARY`; `pgrep -f NAME | head -1` often finds the shell wrapper.
Run `createdump --withheap PID` (ships with .NET; snapshots multi-GB processes
in seconds, target keeps running), then `dotnet-dump analyze` with SOS
(`dumpheap -type`, `gcroot`, `dumpobj`, `eeheap -loader`). SOS reads managed
state through the DAC even on release runtimes without native symbols. See
`references/memory-forensics.md` for setup, workflow and gcroot at scale.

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

Not installed? Do not give up - run `scripts/setup-debuggers.py` (idempotent, platform-gated,
installs the missing ones), or follow `references/tooling-setup.md` to install one by hand.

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

No single pipe-driveable tool cleanly crosses the managed/native boundary. For what is and
is not possible per platform, and the realistic workarounds, see `references/mixed-mode.md`.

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

Keep netcoredbg's two interpreters and the driver's verbs separate.
`raw catch throw *`, `-catch-throw` and CLI-file `local`/`bt` are invalid.

| Where you are | Vocabulary | Examples |
|---|---|---|
| Scripted/batch (`--interpreter=cli --command=FILE`) | **CLI** | `break F:L`, `run`, `print NAME`, `backtrace`, `catch throw *` |
| The driver (`dbg-session.py send`) | **uniform verbs** | `break F:L`, `local NAME`, `bt`; `raw <MI>` for anything else |
| Inside `raw ...` (the driver runs MI) | **MI**, dash-prefixed | `-break-insert F:L`, `-var-create N * N`, `-break-exception-insert throw *` |

Scripted CLI: `print NAME` reads locals; `backtrace` shows the stack.
Driver exception break: `raw -break-exception-insert throw *`. `raw` runs MI;
`catch throw` is CLI syntax. Full tables in `references/netcoredbg-dotnet.md`.
