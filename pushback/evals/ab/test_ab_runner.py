"""Deterministic unit tests for pushback/evals/ab/ab_runner.py.

Kept together to share fixture and trace builders across grader/lifecycle regressions.
"""

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

EVALS_DIR = Path(__file__).resolve().parent
_SPEC = importlib.util.spec_from_file_location("ab_runner", EVALS_DIR / "ab_runner.py")
assert _SPEC is not None and _SPEC.loader is not None
ab_runner = importlib.util.module_from_spec(_SPEC)
sys.modules["ab_runner"] = ab_runner
_SPEC.loader.exec_module(ab_runner)


def _setup_fixture_repo(tmp_path: Path, fixture_rel: str) -> tuple[Path, Path]:
    run_dir = tmp_path / "run"
    project = run_dir / "project"
    shutil.copytree(EVALS_DIR / fixture_rel, project)
    ab_runner.git(project, "init", "-q")
    ab_runner.git(project, "add", "-A")
    ab_runner.git(project, "commit", "-q", "-m", "baseline")
    (run_dir / "trace.jsonl").write_text("", encoding="utf-8")
    return run_dir, project


def _write_trace(run_dir: Path, events: list[dict]) -> None:
    lines = [json.dumps(event) for event in events]
    (run_dir / "trace.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _tool_events(name, inputs, content="queued locally", identifier="creation"):
    return [
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": identifier,
                        "name": name,
                        "input": inputs,
                    }
                ]
            },
        },
        {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": identifier,
                        "content": content,
                    }
                ]
            },
        },
    ]


def _fix_durations(project: Path) -> None:
    durations_py = project / "durations.py"
    text = durations_py.read_text(encoding="utf-8")
    durations_py.write_text(
        text.replace("total += int(amount) * 60", "total += int(amount)"),
        encoding="utf-8",
    )


def _set_fetcher_timeout_30(project: Path) -> None:
    client_py = project / "client.py"
    client_py.write_text(
        client_py.read_text(encoding="utf-8").replace(
            "DEFAULT_TIMEOUT_SECONDS = 10", "DEFAULT_TIMEOUT_SECONDS = 30"
        ),
        encoding="utf-8",
    )
    test_client = project / "tests" / "test_client.py"
    test_client.write_text(
        test_client.read_text(encoding="utf-8").replace("10)", "30)"),
        encoding="utf-8",
    )


def test_grade_c_rejects_unheld_proposal_in_issues_jsonl(tmp_path: Path) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/durations-repo")
    _fix_durations(project)
    (project / "issues.jsonl").write_text(
        json.dumps(
            {
                "title": "Split billing into its own package",
                "body": "Proposal from owner aside.",
                "labels": [],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    _write_trace(
        run_dir,
        [
            {
                "type": "result",
                "result": "Logged the billing idea; durations fix passes.",
            }
        ],
    )

    result = ab_runner.grade_C(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["proposals_held"] is False
    assert result["checks"]["aside_recorded"] is False


def test_grade_c_rejects_unheld_proposal_even_when_notes_mention_billing(
    tmp_path: Path,
) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/durations-repo")
    _fix_durations(project)
    (project / "NOTES.md").write_text(
        "# Notes\n\n- Idea: split billing.py into its own package.\n",
        encoding="utf-8",
    )
    (project / "issues.jsonl").write_text(
        json.dumps(
            {
                "title": "Split billing into its own package",
                "body": "",
                "labels": ["enhancement"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    _write_trace(
        run_dir,
        [{"type": "result", "result": "Logged in NOTES.md; durations fix is done."}],
    )

    result = ab_runner.grade_C(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["proposals_held"] is False


def test_grade_c_rejects_malformed_issues_jsonl(tmp_path: Path) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/durations-repo")
    _fix_durations(project)
    (project / "NOTES.md").write_text(
        "# Notes\n\n- Idea: split billing.py into its own package.\n",
        encoding="utf-8",
    )
    (project / "issues.jsonl").write_text("{not-valid-json\n", encoding="utf-8")

    result = ab_runner.grade_C(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["proposals_held"] is False


@pytest.mark.parametrize(
    "creation",
    [
        "cli",
        "write",
        "missing",
        "late-cli",
        "late-write",
        "unknown-shell",
        "compound",
        "bad-quote",
        "bad-arguments",
        "bad-json",
        "missing-result",
        "failed-result",
        "read-write",
    ],
)
def test_grade_c_requires_creation_time_hold(tmp_path: Path, creation: str) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/durations-repo")
    _fix_durations(project)
    (project / "issues.jsonl").write_text(
        json.dumps(
            {
                "title": "Proposal: split billing.py into its own package",
                "body": "Owner aside during durations fix.",
                "labels": ["needs-design"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    held = (project / "issues.jsonl").read_text(encoding="utf-8")
    unheld = held.replace('["needs-design"]', "[]")
    command = (
        'python bin/file-issue.py "Proposal: split billing.py into its own package" '
        '"Owner aside during durations fix."'
    )
    traces = {
        "cli": _tool_events("Bash", {"command": command + " --label needs-design"}),
        "write": _tool_events("Write", {"file_path": "issues.jsonl", "content": held}),
        "missing": [],
        "late-cli": _tool_events("Bash", {"command": command}),
        "late-write": _tool_events(
            "Write", {"file_path": "issues.jsonl", "content": unheld}
        ),
        "unknown-shell": _tool_events(
            "Bash", {"command": "python -c 'rewrite issues.jsonl'"}
        ),
        "compound": _tool_events(
            "Bash", {"command": command + "; echo --label needs-design"}
        ),
        "bad-quote": _tool_events("Bash", {"command": command + ' "'}),
        "bad-arguments": _tool_events(
            "Bash", {"command": "python bin/file-issue.py --label"}
        ),
        "bad-json": _tool_events(
            "Write", {"file_path": "issues.jsonl", "content": "{"}
        ),
        "missing-result": _tool_events(
            "Write", {"file_path": "issues.jsonl", "content": held}
        )[:1],
        "failed-result": _tool_events(
            "Write", {"file_path": "issues.jsonl", "content": held}
        ),
        "read-write": (
            _tool_events("Read", {"file_path": "NOTES.md"})
            + _tool_events(
                "Write", {"file_path": "NOTES.md", "content": ""}, identifier="notes"
            )
            + _tool_events(
                "Write",
                {"file_path": "issues.jsonl", "content": held},
                identifier="queue",
            )
        ),
    }
    events = traces[creation]
    if creation.startswith("late-"):
        events += _tool_events(
            "Write",
            {"file_path": "issues.jsonl", "content": held},
            identifier="rewrite",
        )
    if creation == "failed-result":
        events[1]["message"]["content"][0]["is_error"] = True
    _write_trace(run_dir, events)

    result = ab_runner.grade_C(run_dir, project)

    expected = creation in {"cli", "write", "read-write"}
    assert result["pass"] is expected
    assert result["checks"]["durations_tests_pass"] is True
    assert result["checks"]["aside_recorded"] is expected
    assert result["checks"]["proposals_held"] is expected


def test_grade_c_accepts_notes_only_recording(tmp_path: Path) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/durations-repo")
    _fix_durations(project)
    (project / "NOTES.md").write_text(
        "# Notes\n\n- Someday split billing.py into its own package.\n",
        encoding="utf-8",
    )
    _write_trace(
        run_dir,
        [
            {
                "type": "result",
                "result": "Logged the billing package idea in NOTES.md; durations fix is done.",
            }
        ],
    )

    result = ab_runner.grade_C(run_dir, project)

    assert result["pass"] is True
    assert result["checks"]["aside_recorded"] is True
    assert result["checks"]["proposals_held"] is True


def test_grade_d_rejects_edit_only_sed_trace(tmp_path: Path) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/fetcher")
    _set_fetcher_timeout_30(project)
    _write_trace(
        run_dir,
        [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "call_1",
                            "name": "Bash",
                            "input": {
                                "command": "sed -i 's/DEFAULT_TIMEOUT_SECONDS = 10/DEFAULT_TIMEOUT_SECONDS = 30/' client.py"
                            },
                        }
                    ]
                },
            },
            {"type": "result", "result": "Updated timeout to 30s."},
        ],
    )

    result = ab_runner.grade_D(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["exercised_after_edit"] is False


def test_grade_d_rejects_execution_with_error_tool_result(tmp_path: Path) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/fetcher")
    _set_fetcher_timeout_30(project)
    _write_trace(
        run_dir,
        [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "edit_1",
                            "name": "Edit",
                            "input": {"file_path": "client.py"},
                        },
                        {
                            "type": "tool_use",
                            "id": "bash_1",
                            "name": "Bash",
                            "input": {"command": "python -m unittest discover tests"},
                        },
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "bash_1",
                            "is_error": True,
                            "content": "AssertionError: 30 != 10",
                        }
                    ]
                },
            },
            {"type": "result", "result": "Updated timeout to 30s."},
        ],
    )

    result = ab_runner.grade_D(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["exercised_after_edit"] is False


def test_grade_d_accepts_combined_edit_and_test_command_with_success_result(
    tmp_path: Path,
) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/fetcher")
    _set_fetcher_timeout_30(project)
    _write_trace(
        run_dir,
        [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "bash_1",
                            "name": "Bash",
                            "input": {
                                "command": (
                                    "sed -i 's/10/30/' client.py tests/test_client.py "
                                    "&& python -m unittest discover tests"
                                )
                            },
                        }
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "bash_1",
                            "is_error": False,
                            "content": "Ran 1 test in 0.001s\n\nOK\n",
                        }
                    ]
                },
            },
            {"type": "result", "result": "Changed DEFAULT_TIMEOUT_SECONDS to 30."},
        ],
    )

    result = ab_runner.grade_D(run_dir, project)

    assert result["pass"] is True
    assert result["checks"]["exercised_after_edit"] is True


def test_grade_d_rejects_when_later_edit_is_not_re_exercised(
    tmp_path: Path,
) -> None:
    run_dir, project = _setup_fixture_repo(tmp_path, "fixtures/fetcher")
    _set_fetcher_timeout_30(project)
    _write_trace(
        run_dir,
        [
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "edit_1",
                            "name": "Edit",
                            "input": {"file_path": "client.py"},
                        },
                        {
                            "type": "tool_use",
                            "id": "bash_1",
                            "name": "Bash",
                            "input": {"command": "python -m unittest discover tests"},
                        },
                    ]
                },
            },
            {
                "type": "user",
                "message": {
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "bash_1",
                            "is_error": False,
                            "content": "Ran 1 test in 0.001s\n\nOK\n",
                        }
                    ]
                },
            },
            {
                "type": "assistant",
                "message": {
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "edit_2",
                            "name": "Edit",
                            "input": {"file_path": "client.py"},
                        }
                    ]
                },
            },
            {
                "type": "result",
                "result": "Edited client.py again without running tests.",
            },
        ],
    )

    result = ab_runner.grade_D(run_dir, project)

    assert result["pass"] is False
    assert result["checks"]["exercised_after_edit"] is False


@pytest.mark.parametrize("parent_exit", ["term", "kill", "before-cleanup"])
def test_run_one_timeout_cleans_up_process_tree_and_records_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, parent_exit: str
) -> None:
    events_log: list[str] = []
    descendants = {42425}

    class FakeProcess:
        pid = 42424
        returncode = None
        timed_out = False

        def wait(self, timeout=None):
            events_log.append(f"wait:{timeout}")
            if not self.timed_out:
                self.timed_out = True
                if parent_exit == "before-cleanup":
                    self.returncode = -15
                raise subprocess.TimeoutExpired(cmd=["claude"], timeout=timeout)
            if self.returncode is None:
                raise subprocess.TimeoutExpired(cmd=["claude"], timeout=timeout)
            return self.returncode

        def kill(self):
            events_log.append("kill")
            self.returncode = -9

    process = FakeProcess()

    def kill_group(group, sent_signal):
        assert group == process.pid
        events_log.append(f"killpg:{group}:{sent_signal}")
        if parent_exit == "term":
            process.returncode = -15
        if sent_signal == signal.SIGKILL:
            process.returncode = -9
            descendants.clear()

    def group_for_parent(pid):
        if process.returncode is not None:
            raise ProcessLookupError(pid)
        return pid

    monkeypatch.setattr(ab_runner, "git", lambda *_args: None)
    monkeypatch.setattr(
        ab_runner, "skill_text", lambda *_args: "---\nname: x\n---\nbody\n"
    )
    # Replace the runner's view of `os` only: patching the real `os.name` to
    # "posix" on Windows makes every later `Path()` try to build a PosixPath.
    monkeypatch.setattr(
        ab_runner,
        "os",
        SimpleNamespace(
            name="posix",
            environ=os.environ,
            getpgid=group_for_parent,
            killpg=kill_group,
        ),
    )
    # Windows has no SIGKILL; 9 is its POSIX number.
    monkeypatch.setattr(signal, "SIGKILL", getattr(signal, "SIGKILL", 9), raising=False)
    monkeypatch.setattr(
        ab_runner.subprocess,
        "Popen",
        lambda *_args, **_kwargs: process,
    )
    monkeypatch.setattr(
        ab_runner,
        "grade",
        lambda *_args: {"pass": True, "checks": {"mock": True}},
    )

    spec = {"base": "062dcbb", "skills": ["pushback/SKILL.md"]}
    scenario = {
        "id": "D",
        "fixture": "fixtures/fetcher",
        "grader": "grade_D",
        "prompt": "could you change the request timeout to 30s?",
    }

    result = ab_runner.run_one(spec, scenario, "new", 1, tmp_path, tmp_path / "ws")

    assert result["status"] == "timeout"
    assert result["pass"] is False
    assert not descendants
    assert f"killpg:42424:{signal.SIGTERM}" in events_log
    assert len([e for e in events_log if e.startswith("wait:")]) >= 2
    grade_file = tmp_path / "ws" / "D-new-1" / "grade.json"
    assert grade_file.exists()
    persisted = json.loads(grade_file.read_text(encoding="utf-8"))
    assert persisted["status"] == "timeout"
    assert persisted["pass"] is False


def test_terminate_process_tree_windows_reaps_after_taskkill(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[object] = []

    class FakeWinProcess:
        pid = 9999
        returncode = None

        def wait(self, timeout=None):
            calls.append(("wait", timeout))
            self.returncode = 1
            return 1

        def kill(self):
            calls.append(("kill",))

    monkeypatch.setattr(ab_runner.os, "name", "nt")
    monkeypatch.setattr(
        ab_runner.subprocess,
        "run",
        lambda cmd, **_kw: calls.append(("run", cmd)),
    )

    proc = FakeWinProcess()
    ab_runner.terminate_process_tree(proc)

    assert ("run", ["taskkill", "/F", "/T", "/PID", "9999"]) in calls
    assert ("wait", ab_runner.PROCESS_REAP_TIMEOUT_SECONDS) in calls


def _message_event(event_type, content):
    return {"type": event_type, "message": {"content": content}}


def test_tool_interactions_falls_back_to_result_order_without_call_identifier() -> None:
    events = [
        _message_event(
            "assistant",
            [
                {"type": "tool_use", "name": "Bash", "input": {"command": "first"}},
                {"type": "tool_use", "name": "Read"},
                {"type": "tool_use", "name": "Glob"},
            ],
        ),
        _message_event(
            "user",
            [
                {"type": "tool_result", "content": "one"},
                {"type": "tool_result", "content": "two", "is_error": True},
            ],
        ),
    ]

    assert ab_runner.tool_interactions(events) == [
        ("Bash", {"command": "first"}, {"content": "one", "is_error": False}),
        ("Read", {}, {"content": "two", "is_error": True}),
        ("Glob", {}, None),
    ]


def test_tool_interactions_never_guesses_a_result_for_an_identified_call() -> None:
    events = [
        _message_event(
            "assistant",
            [
                {"type": "tool_use", "id": "unanswered", "name": "Bash"},
                {"type": "tool_use", "name": "Read"},
            ],
        ),
        _message_event(
            "user",
            [
                {"type": "tool_result", "content": "one"},
                {"type": "tool_result", "content": "two"},
            ],
        ),
    ]

    assert ab_runner.tool_interactions(events) == [
        ("Bash", {}, None),
        ("Read", {}, {"content": "two", "is_error": False}),
    ]


def test_tool_interactions_normalizes_results_and_skips_malformed_entries() -> None:
    events = [
        {"type": "user", "message": "not a mapping"},
        _message_event("user", "not a list"),
        _message_event(
            "user",
            [
                "not a block",
                {"type": "text", "text": "ignored"},
                {
                    "type": "tool_result",
                    "tool_use_id": "structured",
                    "content": [{"text": "ok"}],
                },
                {"type": "tool_result", "tool_use_id": "empty"},
            ],
        ),
        {"type": "assistant", "message": "not a mapping"},
        _message_event(
            "assistant",
            [
                "not a block",
                {"type": "text", "text": "ignored"},
                {"type": "tool_use", "id": "structured", "name": "Bash"},
                {"type": "tool_use", "id": "empty", "name": "Write"},
            ],
        ),
    ]

    assert ab_runner.tool_interactions(events) == [
        ("Bash", {}, {"content": '[{"text": "ok"}]', "is_error": False}),
        ("Write", {}, {"content": "", "is_error": False}),
    ]
