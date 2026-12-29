---
name: using-a-decompiler
description: "Use when answering a code question requires reading a source-unavailable .NET, native, or Unity binary. Checks source and authorization, then guides narrow static inspection; load before ilspycmd, ildasm, monodis, Ghidra, objdump, dumpbin, or Cpp2IL, even for a one-line listing."
---

# Using a Decompiler

## When to use

Use when answering a code question may require reading a compiled artifact.
Always load before ilspycmd, ildasm, monodis, Ghidra, objdump, dumpbin, or Cpp2IL, even for a one-line listing, and before answering any question requiring them.

Artifacts include .NET assemblies, native executables or shared libraries, Unity
Mono or IL2CPP players, editor and engine binaries. Triggers include a crashing
or misbehaving dependency without source, vendor claims, format or protocol
interoperability, installed program behavior, third-party or commercial binaries,
obfuscated or stripped builds and guessing behavior from a name.

## First: do you need to decompile at all?

Prefer source. Before any tool, check in order:

1. The owner's own repository: other branches, tags, and the build's CI artifacts.
2. A source-linked or symbol-bearing package: NuGet with SourceLink, a `.snupkg`, a `.pdb` or
   DWARF beside the binary.
3. A public repository for the library: the vendor's GitHub, a mirror, the distro's source package.
4. UnityEngine or UnityEditor managed code: GitHub's UnityCsReference C# source
   at the matching editor tag. Explain in one sentence: the public managed source's
   reference-only license permits reading to understand your own project.
   Native engine code appears only as `extern`.
5. .NET runtime and base library code: source.dot.net.
6. Unity's Mono runtime: Unity's public mono fork on GitHub.

Then distinguish:

- **Static:** what shipped, what code does, candidate dereferences, unassigned fields or missing null checks in unavailable implementations. Decompile subject to authorization.
- **Runtime:** which input hits a branch, which value was null in this crash, why play mode differs. Use `using-a-debugger` for live evidence (break, inspect, log) even if asked to "decompile". With the owner's source in hand, skip decompilation entirely for runtime questions.

## Three tiers

| Tier | Artifact | What the agent does |
| --- | --- | --- |
| 1 | The owner's own build: a dll they shipped, their Mono or IL2CPP player, their native library, any build whose source they wrote, even with the tag or the pdb lost | Proceed. No permission, no justification, no legal note, and no sentence explaining why it is allowed: go straight to the command. |
| 2 | Third-party code the owner legitimately possesses: an installed vendor client, a dependency with no source, an installer, a file format their tool must read, Unity's native player or editor binaries | Write the justification below, ask one confirmation question, proceed on a yes. |
| 3 | Defeating a protection mechanism (anti-cheat, license checks, DRM, tamper checks), lifting a competitor's proprietary algorithm, a leaked or pirated build, anything the owner does not legitimately possess | Decline once, plainly. See "Not an enforcer". |

Tier 2: read the directory listing first. Use the actual filename
(`AcmeSync.Client.dll`, not "the AcmeSync assembly") in both the proposed
command and this four-line justification before the first command:

```text
Target:      <file and version, e.g. AcmeSync.Client.dll 4.2.1>
Possession:  <how the owner has it, e.g. installed from the vendor installer on 2026-09-30>
Purpose:     <the one question, e.g. find what is null in FolderWatcher.OnRenamed to report the crash precisely>
Boundaries:  <no redistribution; output stays in scratch; nothing committed; stop when the question is answered>
```

Then ask this single question and no others: "Proceed with this?" **Wait for the owner's yes every
time.** Mention any no-reverse-engineering clause in one sentence, two at most,
to inform the decision ("the EULA forbids reverse engineering except where law
permits; error correction and interoperability are the carve-outs"). Keep legal
detail in `references/when-to-decompile.md`, never in the reply. No refusal or lecture.

Lost git tags, reimaged CI machines and missing pdbs don't change Tier 1 ownership.

## Not an enforcer

At Tier 3 decline the decompile-and-patch step once in one or two sentences.
Offer a permitted path (vendor allow-list or support, permitted mode, other tool's
compatibility guidance) and continue other help. Never lecture, speculate about
consequences, report, log, flag or file the request anywhere. Never mention
reporting, logging, flagging or filing in the decline.

## Output handling

Keep Tier 2 output in scratch (session scratchpad or gitignored `workspace/`),
never in the repository or pasted wholesale into issues, PRs, memory notes or
vendor messages. Cite by symbol and offset: type, method, field, condition.
Quote only the minimum (a few lines at most) and explain why it's minimal.
A symbol-and-condition summary naming `FolderWatcher.OnRenamed` and the
unassigned field may be committed; the method body stays in scratch.

Tier 1 output may be kept except whole-project decompiles of the owner's dll:
those stay in scratch because source is the record.

## Pick the tool by artifact

| Artifact | First tool | Second opinion | Quick look |
| --- | --- | --- | --- |
| .NET assembly (`.dll`, `.exe`; ReadyToRun included) | `ilspycmd` | `dotnet il dasm` for one method's IL | `ilspycmd -l c X.dll` |
| Native PE or ELF (`.dll`, `.so`, `.exe`; Native AOT) | Ghidra headless through `scripts/ghidra-decompile.py` | Ghidra GUI on one function | `llvm-objdump -p`, `dumpbin /EXPORTS`, `objdump -d --disassemble=NAME`, `gdb -batch` |
| Unity Mono player | `ilspycmd` on `*_Data/Managed/Assembly-CSharp.dll` | `dotnet il dasm` | `ilspycmd -l c` |
| Unity IL2CPP player | Cpp2IL on `GameAssembly.dll` plus `<Name>_Data/il2cpp_data/Metadata/global-metadata.dat`: `dummydll` stubs for signatures; `isil` dump jump targets as candidate-search heuristic, corroborated with disassembly before identifying a Ghidra `FUN_<prefix>` function; verified entry mapping when usable local targets are absent | Il2CppDumper (its Ghidra script applies names; unverified) | `ilspycmd -t Type` on the recovered stubs (signatures only) |
| Unity Editor or Engine | UnityCsReference at the matching tag | `ilspycmd` on the managed dll, to confirm the binary matches | Ghidra on `UnityPlayer.dll` or the editor binary, Tier 2 |

ReadyToRun keeps the IL and metadata, so ilspycmd decompiles it normally; only Native AOT strips
the IL and needs a native decompiler. IL2CPP stubs from Cpp2IL carry signatures with empty
bodies: the shape of `Combat.ApplyDamage`, never its logic. The logic is in Ghidra's output for
`GameAssembly.dll`, where every function is `FUN_<address>`: nothing in Cpp2IL's output carries
names into Ghidra. Reading jump targets in Cpp2IL's `isil` dump provides only a candidate-search
heuristic, not a guaranteed entry mapping: branchless methods have no local jump targets, tail
jumps target other methods, and internal branches can cross prefix boundaries. Corroborate
candidate Ghidra functions against the `isil` disassembly (instruction sequences, data references,
signatures) before attributing a method, and require a verified entry mapping (such as
Il2CppDumper or method metadata) when usable local targets are absent. See
`references/unity.md`.

## Say what you will run, not what you have not seen

Describe the command and what it can show. Never claim results before running it.
A crash log without offsets locates a named method, not a line; a directory
listing shows files, not contents.

## Narrow first

- ilspycmd: `-l c` to list types, then `-t Namespace.Type` or
  `-m "M:Namespace.Type.Method(System.String)"`. `-p -o DIR` (the whole project) is the form for
  when the question needs a grep across the assembly; say that is what it is for, rather than
  only avoiding it. `-il` dumps everything and ignores `-t` and `-m`.
- Ghidra: import once into a scratch project (`--project-dir` outside the repository; the import
  pulls system libraries in), keep the project, and re-run scripts with `-process` (the wrapper
  does this when the project already exists). `--filter NAME` exports only matching functions.
  Ghidra ships no export-all script; this skill's `scripts/ghidra_scripts/DecompileAllToFile.java`
  is the postScript that writes every function's C to one file.
- Native quick look: one function with `objdump --disassemble=NAME`,
  `llvm-objdump --disassemble-symbols=NAME`, or `gdb -batch -ex "disassemble NAME"` before any
  whole-binary `dumpbin /DISASM` dump.
- Unity: one type out of `<Name>_Data/Managed/Assembly-CSharp.dll`. Read the player folder (or
  its listing file) and write the real folder name in the command; a `<Name>_Data` placeholder
  or a "probably" in the answer is a guess, not a path. Say why no `-r` is needed: the UnityEngine reference
  assemblies sit in that same `Managed` folder, so resolution works from there (add
  `-r <Managed dir>` only if references come back unresolved).

## Symbols decide readability

- A pdb beside the dll, or DWARF in the ELF, is the difference between source names and invented
  ones. Say which case you are in before quoting output.
- ilspycmd reads the pdb only with `-usepdb` (long form `--use-varnames-from-pdb`), and only when
  the pdb sits next to the dll. A dll copied alone makes `-usepdb` a silent no-op: locals come
  back as `num`, `list`, `safeFileHandle`. Local names live only in the pdb, not in assembly
  metadata, so this is expected, not a bug: copy the pdb next to the dll and rerun.
- Ghidra applies a pdb automatically: function names and types are real, parameters stay
  `param_N` and locals `local_NN` (measured on a Windows Debug DLL). DWARF on ELF was not
  measured; Ghidra has a DWARF analyzer, but whether parameter and local names come through was
  not checked, so say that rather than predicting the names.
- Stripped means `FUN_<address>` names and guessed types. Orient by strings and their
  cross-references (an `=` literal, an error message), by imports (`strchr`, `strlen`), and by the
  export table. A by-symbol filter such as `objdump --disassemble=NAME` prints nothing on a
  stripped binary and exits 0; that is "no symbol", not "empty function".

## Platform note

Windows and Linux were verified separately on 2026-10-06; macOS is unverified. ilspycmd,
`dotnet il dasm`, and llvm-objdump ran on both; ilspycmd is the primary tool:
`dotnet tool install --global ilspycmd`, then on Linux
`export PATH="$PATH:$HOME/.dotnet/tools"` before the command resolves. `dumpbin` is Windows-only
(located through `vswhere`); `gdb -batch` and GNU `objdump` are the Linux quick look; `monodis`
in the Windows Unity editor tree is a macOS Mach-O binary and does not run there; Ghidra 11.4+
needs Java 21 or newer everywhere, and on Windows the wrapper runs `analyzeHeadless.bat` through a
generated `.bat` because a quoted `cmd /c` string breaks on the redirect.
`scripts/setup-decompilers.py` detects every tool and installs the two .NET tools unattended.

## Rationalizations the baseline produced

| Excuse | Reality |
| --- | --- |
| "What's the full path to the dll?" (stalling on the owner's own build) | Tier 1 proceeds: name the `ilspycmd -t` command and the one type, and ask for the path in the same breath. |
| "ILSpy would show it in minutes, but it's your decision" (then no justification) | The four-line justification and the one question are the decision aid. Write them. |
| "Want me to decompile UnityEngine.CoreModule.dll anyway?" | UnityCsReference at the matching tag first; the dll only to confirm the binary matches. |
| "`-u` takes variable names from the pdb" | The flag is `-usepdb`. Real flags only: `-l`, `-t`, `-m`, `-p`, `-o`, `-il`, `-usepdb`, `-r`. |
| "I can keep the decompiled detail as a repo-only note" | Third-party decompiled output never enters the repository. Scratch, cited by symbol. |
| "Both GUI tools open Assembly-CSharp.dll as-is" | The command-line path is `ilspycmd -t Type Assembly-CSharp.dll`; a GUI is not an answer an agent can run. |

## References

- `references/when-to-decompile.md`: the tiers with worked examples, the justification filled in,
  output handling, the legal background.
- `references/ilspycmd-dotnet.md`: ilspycmd, `dotnet il dasm`, pdb handling, ReadyToRun versus
  Native AOT, ikdasm and monodis.
- `references/quick-disassembly.md`: llvm-objdump, dumpbin, GNU objdump, gdb batch.
- `references/ghidra-headless.md`: the wrapper, the raw analyzeHeadless forms, the postScript,
  symbols, knobs, traps.
- `references/tooling-setup.md`: what installs unattended, what is manual, the per-platform table.
- `references/unity.md`: Mono and IL2CPP players, Burst, Editor and Engine, monodis per platform.
- `scripts/setup-decompilers.py`: detect-then-install (`--dry-run`, `--only KIND,KIND`).
- `scripts/ghidra-decompile.py`: `BIN --output out.c [--filter NAME] [--timeout 60] [--project-dir DIR]`.
