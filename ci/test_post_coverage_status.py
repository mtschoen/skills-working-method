"""Tests for post-coverage-status.py.

The module file uses a hyphenated name (matching the other CI/entry-point
scripts in this repository), so it cannot be imported with a plain `import`
statement. Load it by path instead, the same way it runs in CI.
"""

import importlib.util
import io
import json
import sys
import time
import urllib.error
from pathlib import Path
from xml.etree import ElementTree

import pytest

_MODULE_PATH = Path(__file__).resolve().parent / "post-coverage-status.py"
_SPEC = importlib.util.spec_from_file_location("post_coverage_status", _MODULE_PATH)
post_coverage_status = importlib.util.module_from_spec(_SPEC)
sys.modules["post_coverage_status"] = post_coverage_status
_SPEC.loader.exec_module(post_coverage_status)


class _FakeResponse:
    closed = False

    def read(self):
        return b""

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.closed = True


def _make_error(spec):
    if isinstance(spec, int):
        return urllib.error.HTTPError(
            "https://gitea.invalid/statuses/sha", spec, "", {}, io.BytesIO(b"")
        )
    return spec("boom")


def _patch_network(monkeypatch, outcomes):
    monkeypatch.setenv("GITHUB_SHA", "deadbeef")
    monkeypatch.setenv("GITHUB_TOKEN", "sekret")
    monkeypatch.setenv("GITHUB_REPOSITORY", "schoen/skills-working-method")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://gitea.invalid")
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    monkeypatch.delenv("GITHUB_API_URL", raising=False)
    requests, waits, queue = [], [], list(outcomes)

    def _fake_urlopen(request):
        requests.append(request)
        outcome = queue.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(post_coverage_status.urllib.request, "urlopen", _fake_urlopen)
    monkeypatch.setattr(time, "sleep", waits.append)
    return requests, waits


def _write_coverage_json(path: Path, percent: float) -> None:
    path.write_text(json.dumps({"totals": {"percent_covered": percent}}))


def _write_cobertura(path: Path, lines: dict[str, int], filename: str = "a.py") -> None:
    root = ElementTree.Element("coverage")
    package = ElementTree.SubElement(root, "packages")
    class_node = ElementTree.SubElement(package, "class", {"filename": filename})
    lines_node = ElementTree.SubElement(class_node, "lines")
    for number, hits in lines.items():
        ElementTree.SubElement(
            lines_node, "line", {"number": number, "hits": str(hits)}
        )
    ElementTree.ElementTree(root).write(path)


def test_percent_from_coverage_json_reads_totals(tmp_path):
    coverage_json = tmp_path / "coverage.json"
    _write_coverage_json(coverage_json, 87.5)
    assert post_coverage_status._percent_from_coverage_json(str(coverage_json)) == 87.5


def test_percent_from_cobertura_merges_across_files(tmp_path):
    _write_cobertura(tmp_path / "one.xml", {"1": 1, "2": 0, "3": 0}, filename="a.py")
    _write_cobertura(tmp_path / "two.xml", {"1": 0, "2": 0, "3": 1}, filename="a.py")

    percent = post_coverage_status._percent_from_cobertura([str(tmp_path / "*.xml")])

    # line 1 covered by one.xml, line 3 covered by two.xml, line 2 covered by neither.
    assert percent == pytest.approx(200.0 / 3.0)


def test_percent_from_cobertura_no_files_matched_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        post_coverage_status._percent_from_cobertura([str(tmp_path / "nothing-*.xml")])


def test_percent_from_cobertura_no_lines_raises(tmp_path):
    empty = tmp_path / "empty.xml"
    root = ElementTree.Element("coverage")
    ElementTree.SubElement(root, "packages")
    ElementTree.ElementTree(root).write(empty)

    with pytest.raises(ValueError, match="no source lines"):
        post_coverage_status._percent_from_cobertura([str(empty)])


def test_post_skips_without_ci_env(monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_SHA", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)

    def _fail_if_called(*_args, **_kwargs):
        raise AssertionError("urlopen must not be called outside CI")

    monkeypatch.setattr(post_coverage_status.urllib.request, "urlopen", _fail_if_called)

    post_coverage_status._post("pr-crew/coverage", "success", "90.0% line coverage")

    assert "skipping post (not in CI)" in capsys.readouterr().out


def test_post_sends_expected_request(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "deadbeef")
    monkeypatch.setenv("GITHUB_TOKEN", "sekret")
    monkeypatch.setenv("GITHUB_REPOSITORY", "schoen/skills-working-method")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://gitea.example")
    monkeypatch.setenv("GITHUB_RUN_ID", "123")
    monkeypatch.delenv("GITHUB_API_URL", raising=False)

    captured = {}
    response = _FakeResponse()

    def _fake_urlopen(request):
        captured["request"] = request
        return response

    monkeypatch.setattr(post_coverage_status.urllib.request, "urlopen", _fake_urlopen)

    post_coverage_status._post("pr-crew/coverage", "success", "90.0% line coverage")

    request = captured["request"]
    assert request.full_url == (
        "https://gitea.example/api/v1/repos/schoen/skills-working-method/statuses/deadbeef"
    )
    assert request.get_header("Authorization") == "token sekret"
    body = json.loads(request.data)
    assert body == {
        "context": "pr-crew/coverage",
        "state": "success",
        "description": "90.0% line coverage",
        "target_url": "https://gitea.example/schoen/skills-working-method/actions/runs/123",
    }


def test_post_uses_github_api_url_when_set(monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "deadbeef")
    monkeypatch.setenv("GITHUB_TOKEN", "sekret")
    monkeypatch.setenv("GITHUB_REPOSITORY", "owner/repo")
    monkeypatch.setenv("GITHUB_API_URL", "https://api.github.com")
    monkeypatch.delenv("GITHUB_RUN_ID", raising=False)

    captured = {}
    response = _FakeResponse()

    def _fake_urlopen(request):
        captured["request"] = request
        return response

    monkeypatch.setattr(post_coverage_status.urllib.request, "urlopen", _fake_urlopen)

    post_coverage_status._post(
        "pr-crew/coverage", "error", "coverage measurement failed"
    )

    assert (
        captured["request"].full_url
        == "https://api.github.com/repos/owner/repo/statuses/deadbeef"
    )


def test_main_success_path_posts_success(tmp_path, monkeypatch, capsys):
    coverage_json = tmp_path / "coverage.json"
    _write_coverage_json(coverage_json, 91.2345)

    posted = {}

    def _fake_post(context, state, description):
        posted["context"] = context
        posted["state"] = state
        posted["description"] = description

    monkeypatch.setattr(post_coverage_status, "_post", _fake_post)

    rc = post_coverage_status.main(["prog", "--coverage-json", str(coverage_json)])

    assert rc == 0
    assert posted == {
        "context": "pr-crew/coverage",
        "state": "success",
        "description": "91.23% line coverage",
    }
    assert (
        "posted pr-crew/coverage success: 91.23% line coverage"
        in capsys.readouterr().out
    )


def test_main_measurement_failure_posts_error(tmp_path, monkeypatch, capsys):
    missing = tmp_path / "does-not-exist.json"

    posted = {}

    def _fake_post(context, state, description):
        posted["context"] = context
        posted["state"] = state
        posted["description"] = description

    monkeypatch.setattr(post_coverage_status, "_post", _fake_post)

    rc = post_coverage_status.main(["prog", "--coverage-json", str(missing)])

    assert rc == 0
    assert posted["state"] == "error"
    assert "coverage measurement failed" in capsys.readouterr().err


def test_main_cobertura_argument_merges_and_posts(tmp_path, monkeypatch):
    _write_cobertura(tmp_path / "report.xml", {"1": 1, "2": 1}, filename="a.py")

    posted = {}
    monkeypatch.setattr(
        post_coverage_status,
        "_post",
        lambda context, state, description: posted.update(
            context=context, state=state, description=description
        ),
    )

    rc = post_coverage_status.main(
        ["prog", "--cobertura", str(tmp_path / "*.xml"), "--context", "custom/context"]
    )

    assert rc == 0
    assert posted["context"] == "custom/context"
    assert posted["state"] == "success"
    assert posted["description"] == "100.0% line coverage"


def test_post_retries_transient_proxy_failure(monkeypatch):
    response = _FakeResponse()
    err = urllib.error.URLError(
        OSError("Tunnel connection failed: 500 Unable to connect")
    )
    requests, waits = _patch_network(monkeypatch, [err, response])

    post_coverage_status._post("pr-crew/coverage", "success", "90.0% line coverage")

    assert (len(requests), waits, response.closed) == (2, [1], True)
    assert len({(r.full_url, r.data) for r in requests}) == 1


@pytest.mark.parametrize(
    ("specs", "succeeds", "expected_waits"),
    [
        ([], True, []),
        ([urllib.error.URLError, urllib.error.URLError], True, [1, 2]),
        *[([c], True, [1]) for c in (500, 502, 503, 504)],
        ([urllib.error.URLError] * 3, False, [1, 2]),
        ([TimeoutError] * 3, False, [1, 2]),
        ([ConnectionError] * 3, False, [1, 2]),
        ([502, 503, 504], False, [1, 2]),
        *[([c], False, []) for c in (400, 401, 403, 404)],
        ([RuntimeError], False, []),
    ],
)
def test_post_retry_matrix(monkeypatch, specs, succeeds, expected_waits):
    failures = [_make_error(s) for s in specs]
    response = _FakeResponse()
    outcomes = [*failures, response] if succeeds else failures
    requests, waits = _patch_network(monkeypatch, outcomes)

    if succeeds:
        post_coverage_status._post("pr-crew/coverage", "success", "90.0% line coverage")
        assert response.closed
    else:
        with pytest.raises(type(failures[-1])) as exc_info:
            post_coverage_status._post("pr-crew/coverage", "success", "90.0%")
        assert exc_info.value is failures[-1]

    assert (len(requests), waits) == (len(outcomes), expected_waits)
    assert len({(r.full_url, r.data) for r in requests}) == 1
    assert all(e.fp.closed for e in failures if isinstance(e, urllib.error.HTTPError))


@pytest.mark.parametrize("has_coverage", [True, False])
@pytest.mark.parametrize("fail_count", [1, 3])
def test_main_post_retry_and_exhaustion(
    tmp_path, monkeypatch, has_coverage, fail_count
):
    coverage_json = tmp_path / "coverage.json"
    if has_coverage:
        _write_coverage_json(coverage_json, 91.2345)
    errors = [urllib.error.URLError(f"blip-{i}") for i in range(fail_count)]
    response = _FakeResponse()
    requests, waits = _patch_network(
        monkeypatch, [*errors, response] if fail_count < 3 else errors
    )
    argv = ["prog", "--coverage-json", str(coverage_json)]

    if fail_count < 3:
        assert post_coverage_status.main(argv) == 0
        assert (len(requests), waits, response.closed) == (2, [1], True)
        body = json.loads(requests[-1].data)
        assert body["state"] == ("success" if has_coverage else "error")
        assert body["description"] == (
            "91.23% line coverage" if has_coverage else "coverage measurement failed"
        )
    else:
        with pytest.raises(urllib.error.URLError) as exc_info:
            post_coverage_status.main(argv)
        assert exc_info.value is errors[-1]
        assert (len(requests), waits) == (3, [1, 2])
