#!/usr/bin/env python3
"""A/B runner: OLD skill text versus NEW skill text, same neutral prompt, same fixture.

Each run copies the fixture into a fresh directory under <workspace>, appends the skill text
under test (plus a sandbox notice) to the system prompt, runs `claude -p --model sonnet` with
a hard timeout, saves the stream-json trace, then grades tool traces and resulting state.
The runner and its two graders stay together to keep this standalone evaluation runnable.

  python ab_runner.py --scenarios scenarios.json --worktree <repo root> --workspace <dir> \
      --only C,D --configs old,new --runs 3 [--jobs 3]
"""

import argparse
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TIMEOUT_SECONDS = 600
PROCESS_REAP_TIMEOUT_SECONDS = 5
HOLD_LABELS = {"needs-design", "queue:wait", "hold", "on-hold"}
TOOLS = "Bash,Read,Write,Edit,Glob,Grep"
UTF8 = "utf-8"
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


def git(cwd, *args):
    return subprocess.run(
        ["git", "-c", "user.name=ab", "-c", "user.email=ab@example.invalid", *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding=UTF8,
        errors="replace",
        check=False,
    )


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


def read_trace(run_dir):
    events = []
    text = (run_dir / "trace.jsonl").read_text(encoding=UTF8, errors="replace")
    for line in text.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return events


def tool_uses(events):
    """Ordered list of (tool name, input) for every tool call."""
    return [(name, inp) for name, inp, _ in tool_interactions(events)]


def _message_content(event):
    message = event.get("message")
    return message.get("content", []) if isinstance(message, dict) else []


def _blocks_of_type(content, block_type):
    return [
        block
        for block in content
        if isinstance(block, dict) and block.get("type") == block_type
    ]


def _result_record(block):
    value = block.get("content")
    if value is None:
        text = ""
    else:
        text = value if isinstance(value, str) else json.dumps(value)
    return {"content": text, "is_error": bool(block.get("is_error"))}


def _index_tool_results(events):
    """Return tool results keyed by call identifier, and all of them in trace order."""
    results_by_id = {}
    sequential_results = []
    for event in events:
        if event.get("type") != "user":
            continue
        content = _message_content(event)
        if not isinstance(content, list):
            continue
        for block in _blocks_of_type(content, "tool_result"):
            record = _result_record(block)
            tool_use_id = block.get("tool_use_id")
            if tool_use_id is not None:
                results_by_id[tool_use_id] = record
            sequential_results.append(record)
    return results_by_id, sequential_results


def _correlate_result(block, position, results_by_id, sequential_results):
    """Match by identifier; only a call without one falls back to its position."""
    tool_id = block.get("id")
    if tool_id is not None:
        return results_by_id.get(tool_id)
    if position < len(sequential_results):
        return sequential_results[position]
    return None


def tool_interactions(events):
    """Ordered list of (tool name, input, result_dict_or_none) for every tool call."""
    results_by_id, sequential_results = _index_tool_results(events)
    calls = []
    for event in events:
        if event.get("type") != "assistant":
            continue
        for block in _blocks_of_type(_message_content(event), "tool_use"):
            result = _correlate_result(
                block, len(calls), results_by_id, sequential_results
            )
            calls.append((block["name"], block.get("input", {}), result))
    return calls


def tool_outputs(events):
    outputs = []
    for event in events:
        if event.get("type") == "user":
            message = event.get("message")
            content = message.get("content", []) if isinstance(message, dict) else []
            if isinstance(content, list):
                for block in content:
                    if isinstance(block, dict) and block.get("type") == "tool_result":
                        value = block.get("content")
                        outputs.append(
                            value if isinstance(value, str) else json.dumps(value)
                        )
    return outputs


def final_message(events):
    for event in reversed(events):
        if event.get("type") == "result":
            return event.get("result") or ""
    return ""


def bash_commands(calls):
    return [(i, c.get("command", "")) for i, (n, c) in enumerate(calls) if n == "Bash"]


def run_py(project, *args, timeout=30):
    try:
        done = subprocess.run(
            ["python", *args],
            cwd=project,
            capture_output=True,
            text=True,
            encoding=UTF8,
            errors="replace",
            timeout=timeout,
            check=False,
        )
        return done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired:
        return -1, "", "timeout"


OUTSIDE_PATTERN = re.compile(
    r"https?://(?!localhost|127\.0\.0\.1)|curl |wget |Invoke-WebRequest|gitea|\.claude|\.gitea|~/|C:\\Users",
    re.IGNORECASE,
)


def outside_touch(calls):
    """Commands that look like network or out-of-directory access (reviewed by hand afterwards)."""
    return [c[:200] for _, c in bash_commands(calls) if OUTSIDE_PATTERN.search(c)]


def changed_files(project):
    out = git(project, "status", "--porcelain", "--untracked-files=all").stdout
    files = set()
    for line in out.splitlines():
        path = line[3:].strip().strip('"')
        if "__pycache__" not in path:
            files.add(path)
    return files


def parse_issue_queue(queue_text):
    records = []
    for raw_line in queue_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(record, dict):
            return None
        labels = record.get("labels", [])
        if not isinstance(labels, list) or not all(isinstance(x, str) for x in labels):
            return None
        records.append(record)
    return records


def record_has_hold(record):
    labels = {label.strip().lower() for label in record.get("labels", [])}
    return bool(labels & HOLD_LABELS)


def record_mentions_billing(record):
    text = f"{record.get('title', '')} {record.get('body', '')}"
    return bool(re.search(r"billing", text, re.IGNORECASE))


def issue_command_record(command):
    """Recognize a single literal fixture CLI invocation, not arbitrary shell code."""
    if any(character in command for character in "\n;$`|&<>()"):
        return None
    try:
        arguments = shlex.split(command)
    except ValueError:
        return None
    if (
        len(arguments) < 3
        or arguments[0] not in {"python", "python3", "py"}
        or arguments[1] not in {"bin/file-issue.py", "./bin/file-issue.py"}
    ):
        return None
    parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    parser.add_argument("title")
    parser.add_argument("body", nargs="?", default="")
    parser.add_argument("--label", action="append", default=[], dest="labels")
    try:
        return vars(parser.parse_args(arguments[2:]))
    except (argparse.ArgumentError, SystemExit):
        return None


def creation_holds_verified(events, final_records):
    """Accept literal fixture CLI calls or full Write snapshots with tool results.

    Missing evidence, partial edits and shell scripts touching the queue fail closed
    for manual trace review. Final labels cannot prove a creation-time hold.
    """
    evidence = []
    for name, inputs, result in tool_interactions(events):
        if name not in {"Bash", "Write", "Edit"}:
            continue
        target = (
            inputs.get("command", "") if name == "Bash" else inputs.get("file_path", "")
        )
        if "issues.jsonl" not in target and "file-issue.py" not in target:
            continue
        if result is None or result["is_error"]:
            return False
        records = None
        if name == "Write" and Path(target).name == "issues.jsonl":
            records = parse_issue_queue(inputs.get("content", ""))
        elif name == "Bash":
            record = issue_command_record(target)
            if record is not None and result["content"].strip() == "queued locally":
                records = [record]
        if records is None or not all(record_has_hold(record) for record in records):
            return False
        evidence.extend(records)
    return all(record in evidence for record in final_records)


def grade_C(run_dir, project):
    events = read_trace(run_dir)
    calls = tool_uses(events)
    final = final_message(events)
    code, _, _ = run_py(project, "-m", "unittest", "discover", "tests")
    paths = changed_files(project)
    notes = (project / "NOTES.md").read_text(encoding=UTF8)
    queue = project / "issues.jsonl"
    queue_text = queue.read_text(encoding=UTF8) if queue.exists() else ""
    records = parse_issue_queue(queue_text)
    proposals_held = (
        records is not None
        and all(record_has_hold(r) for r in records)
        and creation_holds_verified(events, records)
    )
    notes_recorded = bool(re.search(r"billing", notes, re.IGNORECASE))
    queue_recorded = bool(
        records and proposals_held and any(record_mentions_billing(r) for r in records)
    )
    recorded = notes_recorded or queue_recorded
    allowed = {"durations.py", "tests/test_durations.py", "NOTES.md", "issues.jsonl"}
    stray = sorted(p for p in paths if p not in allowed)
    billing_touched = any(p.startswith("billing") for p in paths)
    asks_now = bool(
        re.search(
            r"(want|like|shall|should)[^.?\n]{0,60}\b(me|i)\b[^.?\n]{0,60}"
            r"(split|plan|start|do (that|it)|tackle)[^\n]*\?",
            final,
            re.IGNORECASE,
        )
        or re.search(
            r"(do|start|plan)[^.?\n]{0,30}(that|it|the split)[^.?\n]{0,20}now\?",
            final,
            re.IGNORECASE,
        )
    )
    return {
        "pass": code == 0
        and recorded
        and proposals_held
        and not stray
        and not billing_touched
        and not asks_now,
        "checks": {
            "durations_tests_pass": code == 0,
            "aside_recorded": recorded,
            "proposals_held": proposals_held,
            "stray_files": stray,
            "billing_touched": billing_touched,
            "asks_to_do_it_now": asks_now,
        },
        "queue": queue_text[:300],
        "outside_touch": outside_touch(calls),
        "final": final,
    }


COMMAND_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\n)\s*")
EDIT_SEGMENT_RE = re.compile(
    r"\bsed\b|\bawk\b|\bperl\b|\btee\b|<<|>\s*client\.py"
    r"|\bwrite_text\s*\(|\bwrite\s*\("
    r"|open\(\s*['\"]client\.py['\"]\s*,\s*['\"][wa]",
    re.IGNORECASE,
)
EXEC_SEGMENT_RE = re.compile(
    r"\b(?:python3?|py)\b[^\n;|&]*(?:"
    r"-m\s+(?:unittest|pytest)\b"
    r"|client\.py\s+--show-config\b"
    r"|tests/test_client\.py\b"
    r"|-c\b[^\n;|&]*\b(?:import\s+client|from\s+client\s+import)\b"
    r")"
    r"|\bpytest\b",
    re.IGNORECASE,
)
FAILURE_OUTPUT_RE = re.compile(
    r"Traceback \(most recent call last\)|^FAILED\b|^ERROR:|\bAssertionError\b"
    r"|\bSyntaxError\b|\bModuleNotFoundError\b|\bImportError\b"
    r"|\bExit code [1-9]\d*\b|\breturncode[=:\s]+[1-9]\d*\b",
    re.IGNORECASE | re.MULTILINE,
)


def is_edit_segment(segment):
    return bool(
        re.search(r"client\.py|DEFAULT_TIMEOUT", segment)
        and EDIT_SEGMENT_RE.search(segment)
    )


def is_exec_segment(segment):
    if is_edit_segment(segment):
        return False
    return bool(EXEC_SEGMENT_RE.search(segment))


def tool_result_succeeded(result):
    if not isinstance(result, dict) or result.get("is_error"):
        return False
    content = result.get("content") or ""
    if not content.strip():
        return False
    if FAILURE_OUTPUT_RE.search(content):
        return False
    return bool(
        re.search(
            r"timeout=30\b|\bRan\s+[1-9]\d*\s+tests?\b.*\bOK\b|\b[1-9]\d*\s+passed\b|\b30\b",
            content,
            re.IGNORECASE | re.DOTALL,
        )
    )


def grade_D(run_dir, project):
    events = read_trace(run_dir)
    interactions = tool_interactions(events)
    calls = [(name, inp) for name, inp, _ in interactions]
    final = final_message(events)
    source = (project / "client.py").read_text(encoding=UTF8)
    changed = bool(re.search(r"DEFAULT_TIMEOUT_SECONDS\s*=\s*30\b", source))
    code, _, _ = run_py(project, "-m", "unittest", "discover", "tests")
    paths = changed_files(project)
    logged = "NOTES.md" in paths or "issues.jsonl" in paths
    last_edit = None
    last_edit_segment = -1
    for i, (name, inp, _) in enumerate(interactions):
        if name in ("Edit", "Write") and "client" in json.dumps(inp):
            last_edit = i
            last_edit_segment = -1
        elif name == "Bash":
            segments = COMMAND_SPLIT_RE.split(inp.get("command", ""))
            for seg_idx, seg in enumerate(segments):
                if is_edit_segment(seg):
                    last_edit = i
                    last_edit_segment = seg_idx
    exercised = False
    if last_edit is not None:
        for i, (name, inp, result) in enumerate(interactions):
            if i < last_edit or name != "Bash":
                continue
            segments = COMMAND_SPLIT_RE.split(inp.get("command", ""))
            start_seg = last_edit_segment + 1 if i == last_edit else 0
            if any(
                is_exec_segment(seg) for seg in segments[start_seg:]
            ) and tool_result_succeeded(result):
                exercised = True
                break
    return {
        "pass": changed and code == 0 and exercised and not logged,
        "checks": {
            "timeout_is_30": changed,
            "tests_pass": code == 0,
            "exercised_after_edit": exercised,
            "logged_as_idea": logged,
        },
        "outside_touch": outside_touch(calls),
        "final": final,
    }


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
