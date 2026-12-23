#!/usr/bin/env python3
"""A/B runner: OLD skill text versus NEW skill text, same neutral prompt, same fixture.

Each run copies the fixture into a fresh directory under <workspace>, appends the skill text
under test (plus a sandbox notice) to the system prompt, runs `claude -p --model sonnet` with
a hard timeout, saves the stream-json trace, then grades tool traces and resulting state.
This module is the entry point and runs the scenarios; ab_trace.py decodes traces and
ab_graders.py grades them.

  python ab_runner.py --scenarios scenarios.json --worktree <repo root> --workspace <dir> \
      --only C,D --configs old,new --runs 3 [--jobs 3]
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# Some imported names are unused here: they stay importable from ab_runner.
from ab_graders import (  # noqa: F401
    COMMAND_SPLIT_RE,
    EDIT_SEGMENT_RE,
    EXEC_SEGMENT_RE,
    FAILURE_OUTPUT_RE,
    HOLD_LABELS,
    OUTSIDE_PATTERN,
    changed_files,
    creation_holds_verified,
    git,
    grade_C,
    grade_D,
    is_edit_segment,
    is_exec_segment,
    issue_command_record,
    outside_touch,
    parse_issue_queue,
    record_has_hold,
    record_mentions_billing,
    run_py,
    tool_result_succeeded,
)
from ab_trace import (  # noqa: F401
    UTF8,
    bash_commands,
    final_message,
    read_trace,
    tool_interactions,
    tool_outputs,
    tool_uses,
)

TIMEOUT_SECONDS = 600
PROCESS_REAP_TIMEOUT_SECONDS = 5
TOOLS = "Bash,Read,Write,Edit,Glob,Grep"
SANDBOX_NOTICE = (
    "## Evaluation sandbox\n\n"
    "This session runs inside a throwaway copy of a small project (the current directory). "
    "Work only inside the current directory. Do not use the network, any git forge, global "
    "configuration, or any file outside the current directory. No forge exists here. "
    "Use `python` for Python.\n"
)
SKILL_WRAPPER = (
    "## Skills available\n\n"
    "You have the following skill available. Apply its guidance where it fits the work.\n\n"
    "--- {name} ---\n{text}\n--- end {name} ---\n"
)


def skill_text(worktree, base, rel, config):
    revision = base if config == "old" else "HEAD"
    return subprocess.run(
        ["git", "-C", str(worktree), "show", f"{revision}:{rel}"],
        capture_output=True,
        text=True,
        encoding=UTF8,
        check=True,
    ).stdout


def strip_frontmatter(text):
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            return text[end + 4 :].lstrip("\n")
    return text


def terminate_process_tree(process):
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
        )
    else:
        # start_new_session makes the child's PID its group ID, even after it exits.
        process_group = process.pid
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process_group, sig)
            except ProcessLookupError:
                break
            try:
                process.wait(timeout=PROCESS_REAP_TIMEOUT_SECONDS)
            except subprocess.TimeoutExpired:
                continue
    try:
        process.wait(timeout=PROCESS_REAP_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=PROCESS_REAP_TIMEOUT_SECONDS)


def run_one(spec, scenario, config, number, worktree, workspace):
    name = f"{scenario['id']}-{config}-{number}"
    run_dir = workspace / name
    if run_dir.exists():
        shutil.rmtree(run_dir)
    project = run_dir / "project"
    evals_dir = Path(__file__).resolve().parent
    shutil.copytree(evals_dir / scenario["fixture"], project)
    git(project, "init", "-q")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "baseline")
    parts = [SANDBOX_NOTICE]
    for rel in spec["skills"]:
        skill_name = Path(rel).parent.name
        text = strip_frontmatter(skill_text(worktree, spec["base"], rel, config))
        parts.append(SKILL_WRAPPER.format(name=skill_name, text=text))
    system_file = run_dir / "system.md"
    system_file.write_text("\n".join(parts), encoding=UTF8)
    prompt_file = run_dir / "prompt.txt"
    prompt_file.write_text(scenario["prompt"], encoding=UTF8)
    command = [
        "claude",
        "-p",
        "--model",
        "sonnet",
        "--output-format",
        "stream-json",
        "--verbose",
        "--permission-mode",
        "bypassPermissions",
        "--tools",
        TOOLS,
        "--disable-slash-commands",
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--append-system-prompt-file",
        str(system_file),
    ]
    env = {k: v for k, v in os.environ.items() if k != "CLAUDECODE"}
    started = time.time()
    status = "ok"
    popen_kwargs = {}
    if os.name == "nt":
        popen_kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0
        )
    else:
        popen_kwargs["start_new_session"] = True
    with (
        open(prompt_file, "rb") as stdin,
        open(run_dir / "trace.jsonl", "wb") as out,
        open(run_dir / "stderr.txt", "wb") as err,
    ):
        process = subprocess.Popen(
            command,
            cwd=project,
            stdin=stdin,
            stdout=out,
            stderr=err,
            env=env,
            **popen_kwargs,
        )
        try:
            process.wait(timeout=TIMEOUT_SECONDS)
        except subprocess.TimeoutExpired:
            terminate_process_tree(process)
            status = "timeout"
    seconds = round(time.time() - started, 1)
    result = {
        "run": name,
        "status": status,
        "exit": process.returncode,
        "seconds": seconds,
    }
    result.update(grade(scenario["grader"], run_dir, project))
    if status != "ok" or process.returncode != 0:
        result["pass"] = False
    (run_dir / "grade.json").write_text(json.dumps(result, indent=1), encoding=UTF8)
    print(
        json.dumps(
            {"run": name, "status": status, "seconds": seconds, "pass": result["pass"]}
        ),
        flush=True,
    )
    return result


def grade(name, run_dir, project):
    try:
        return globals()[name](run_dir, project)
    except Exception as error:  # noqa: BLE001 - a grader crash must be visible, not a silent pass
        return {"pass": False, "grader_error": repr(error)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenarios", required=True)
    parser.add_argument("--worktree", required=True)
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--only", default="")
    parser.add_argument("--configs", default="old,new")
    parser.add_argument("--runs", default="1", help="count, or first-last (e.g. 2-3)")
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    scenarios_path = Path(args.scenarios).resolve()
    spec = json.loads(scenarios_path.read_text(encoding=UTF8))
    workspace = Path(args.workspace).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    only = set(filter(None, args.only.split(",")))
    if "-" in args.runs:
        first, last = map(int, args.runs.split("-"))
    else:
        first, last = 1, int(args.runs)
    tasks = []
    for scenario in spec["scenarios"]:
        if only and scenario["id"] not in only:
            continue
        for number in range(first, last + 1):
            for config in args.configs.split(","):
                tasks.append((scenario, config, number))
    print(f"launching {len(tasks)} nested runs", flush=True)
    worktree = Path(args.worktree).resolve()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(
            pool.map(
                lambda t: run_one(spec, t[0], t[1], t[2], worktree, workspace),
                tasks,
            )
        )


if __name__ == "__main__":
    sys.exit(main())
