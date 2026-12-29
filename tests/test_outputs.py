"""Grading tests for Harbor task #17274 (电商交易 · 可观测性建设)."""
from __future__ import annotations

import ast
import dataclasses
import importlib
import inspect
import json
import math
import os
import socket
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

TASK_ROOT = Path(__file__).resolve().parents[1]
WORKDIR = Path(os.environ.get("HARBOR_WORKDIR", TASK_ROOT / "solution")).resolve()
if str(WORKDIR) not in sys.path:
    sys.path.insert(0, str(WORKDIR))

ct: Any = importlib.import_module("app.commerce_tracing")

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
PARENT = "00f067aa0ba902b7"
HEADER = f"00-{TRACE}-{PARENT}-01"

REQUIRED_FILES = (
    "task.yaml", "instruction.md", "milestones.json", "README.md", "pyproject.toml", "LICENSE",
    "starter/app/__init__.py", "starter/app/commerce_tracing.py",
    "solution/solve.sh", "solution/app/__init__.py", "solution/app/commerce_tracing.py",
    "tests/test_outputs.py", "scripts/run.sh", "scripts/validate_structure.py",
    "scripts/mutation_check.py", "scripts/run_milestones.py",
    "environment/README.md", "environment/requirements-dev.txt", "environment/check_env.py",
    "docs/SOURCES.md", "docs/PROVENANCE.md", "docs/audit_record.json", "docs/mutation_report.json",
    "docs/run-telemetry.jsonl", "docs/test-results.txt", "docs/dag.md",
    "docs/model-trial.md", "docs/anti-cheat-audit.md",
    ".github/workflows/ci.yml", ".gitignore",
)
TELEMETRY_FIELDS = ("milestone_id", "timestamp", "started_at", "finished_at",
                    "wait_ms", "tokens_in", "tokens_out", "agent_turns")
PUBLIC_SYMBOLS = (
    "BURN_FAST", "BURN_SLOW", "TracingError", "InvalidTraceparent", "InvalidSpan",
    "DuplicateSpan", "EmptyTrace", "MultipleRoots", "OrphanSpan", "CycleDetected", "Trace",
    "parse_traceparent", "format_traceparent", "child_traceparent", "build_trace",
    "critical_path", "self_time_by_span", "slo_report", "burn_alerts", "should_sample",
    "dedupe_alerts", "inhibit_alerts",
    "root_id", "duration_ms", "error_budget", "allowed_bad", "budget_consumed_pct",
    "burn_rate", "within_budget", "total_events", "bad_events", "trace_id", "parent_id",
    "flags", "sampled", "span_id", "start_ms", "end_ms", "dedupe_window_sec",
    "keep_errors", "fingerprint", "severity", "labels", "source", "target",
    "not_str", "empty", "whitespace", "too_few_parts", "invalid_version", "invalid_trace_id",
    "invalid_parent_id", "invalid_flags", "version_00_extra_fields", "empty_extension",
    "invalid_span_id", "invalid_sampled",
    "def parse_traceparent(header: str) -> dict[str, Any]",
    "def format_traceparent(version: str, trace_id: str, parent_id: str, flags: str) -> str",
    "def child_traceparent(header: str, new_span_id: str, sampled: bool | None = None) -> str",
    "def build_trace(spans: list[dict[str, Any]]) -> Trace",
    "def critical_path(spans: list[dict[str, Any]]) -> list[str]",
    "def self_time_by_span(spans: list[dict[str, Any]]) -> dict[str, float]",
    "def slo_report(total_events: int, bad_events: int, target: float = 0.99) -> dict[str, Any]",
    "def burn_alerts(burn_rate: float, fast: float = BURN_FAST, slow: float = BURN_SLOW) -> list[str]",
    "def should_sample(trace_id: str, rate: float = 0.1, error: bool = False, keep_errors: bool = True) -> bool",
    "def dedupe_alerts(alerts: list[dict[str, Any]], dedupe_window_sec: float = 300.0) -> list[dict[str, Any]]",
    "def inhibit_alerts(alerts: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[str]",
    "class InvalidTraceparent(TracingError)",
    "@dataclass(frozen=True)",
    "ROUND_FLOOR",
)
PUBLIC_PHRASES = (
    "Python 3.12", "无网络", "HARBOR_WORKDIR", "字典序", "确定性", "严格小于", "十进制精确", "AC1",
)
FORBIDDEN_IMPORTS = {"socket", "urllib", "http", "requests", "httpx", "ftplib", "smtplib",
                     "os", "io", "pathlib"}
NON_DETERMINISTIC_IMPORTS = {"time", "datetime", "random", "secrets", "uuid"}
FIXTURE_LITERALS = (
    "4bf92f3577b34da6a3ce929d0e0e4736", "00f067aa0ba902b7", "aaaaaaaaaaaaaaaa",
    "bbbbbbbbbbbbbbbb", "db_down", "db_latency", "api_err", "db_low_conf", "db_equal",
    "ghost", "80000000", "not-a-trace-id",
)
GATE_RUN = os.environ.get("HARBOR_GATE_RUN") == "1"
BOOTSTRAP = os.environ.get("HARBOR_TELEMETRY_BOOTSTRAP") == "1"
MUTATION_RUN = os.environ.get("HARBOR_MUTATION_RUN") == "1"


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("network is disabled for this Harbor task")

    monkeypatch.setattr(socket, "socket", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


def _spans() -> list[dict[str, Any]]:
    return [
        {"span_id": "r", "parent_id": None, "name": "root", "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "a", "parent_id": "r", "name": "a", "start_ms": 10.0, "end_ms": 70.0},
        {"span_id": "b", "parent_id": "a", "name": "b", "start_ms": 20.0, "end_ms": 30.0},
        {"span_id": "c", "parent_id": "r", "name": "c", "start_ms": 70.0, "end_ms": 90.0},
    ]


def _expect_traceparent_error(fn: Any, *args: Any, reason: str) -> None:
    with pytest.raises(ct.InvalidTraceparent) as exc:
        fn(*args)
    assert isinstance(exc.value, ct.TracingError)
    assert exc.value.reason == reason
    assert str(exc.value) == f"invalid traceparent: {reason}"


# -- package-level checks (AC1 / AC3 / AC4 / AC5 / AC6) ----------------------
def test_task_yaml_and_layout() -> None:
    meta = yaml.safe_load((TASK_ROOT / "task.yaml").read_text(encoding="utf-8"))
    assert meta["format"] == "harbor"
    assert str(meta["id"]) == "17274"
    assert str(meta["runtime"]["python"]) == "3.12"
    assert meta["runtime"]["database"] == "none"
    assert meta["runtime"]["network"] == "none"
    assert meta["grading"]["reference_must_pass"] is True
    assert meta["grading"]["empty_must_fail"] is True
    assert meta["grading"]["min_kill_rate"] == 1.0
    for rel in REQUIRED_FILES:
        if (GATE_RUN or BOOTSTRAP) and rel in ("docs/test-results.txt", "docs/mutation_report.json",
                                               "docs/run-telemetry.jsonl"):
            continue
        assert (TASK_ROOT / rel).exists(), rel
    assert (os.stat(TASK_ROOT / "scripts" / "run.sh").st_mode & 0o777) == 0o755
    assert os.access(TASK_ROOT / "solution" / "solve.sh", os.X_OK)
    assert len((TASK_ROOT / "instruction.md").read_text(encoding="utf-8")) >= 300
    assert (TASK_ROOT / "environment" / "README.md").read_text(encoding="utf-8").strip()


def test_milestones_dag() -> None:
    ms = json.loads((TASK_ROOT / "milestones.json").read_text(encoding="utf-8"))
    nodes = {n["id"]: n for n in ms["milestones"]}
    assert len(nodes) >= 6
    assert {"M1", "M6"} <= set(nodes)
    for node in nodes.values():
        assert node["checkpoint"] and node["check"]
        assert all(dep in nodes for dep in node["depends_on"])
    derived = {(dep, k) for k, v in nodes.items() for dep in v["depends_on"]}
    explicit = {(e["from"], e["to"]) for e in ms["edges"]}
    assert explicit == derived
    indeg = {k: len(v["depends_on"]) for k, v in nodes.items()}
    children: dict[str, list[str]] = {k: [] for k in nodes}
    for k, v in nodes.items():
        for dep in v["depends_on"]:
            children[dep].append(k)
    stack = [k for k, d in indeg.items() if d == 0]
    visited = 0
    while stack:
        cur = stack.pop()
        visited += 1
        for nxt in children[cur]:
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                stack.append(nxt)
    assert visited == len(nodes)
    fields = " ".join(ms["telemetry"]["fields"]).lower()
    for need in ("milestone_id", "timestamp", "started_at", "finished_at", "wait_ms", "token"):
        assert need in fields, need
    assert ms["telemetry"]["log_path"] == "docs/run-telemetry.jsonl"


def test_telemetry_records() -> None:
    ms = json.loads((TASK_ROOT / "milestones.json").read_text(encoding="utf-8"))
    telemetry_path = TASK_ROOT / "docs" / "run-telemetry.jsonl"
    if (GATE_RUN or BOOTSTRAP) and not telemetry_path.exists():
        return
    lines = [json.loads(line) for line in telemetry_path.read_text(encoding="utf-8").splitlines()
             if line.strip()]
    ids = {m["id"] for m in ms["milestones"]}
    if not GATE_RUN and not BOOTSTRAP:
        assert len(lines) == len(ids)
        assert {row["milestone_id"] for row in lines} == ids
    for row in lines:
        for field in TELEMETRY_FIELDS:
            assert field in row, field
        for field in ("tokens_in", "tokens_out", "agent_turns"):
            assert isinstance(row[field], int) and row[field] >= 0
        assert isinstance(row["wait_ms"], int) and row["wait_ms"] >= 0
        assert datetime.fromisoformat(str(row["started_at"]).replace("Z", "+00:00"))
        assert datetime.fromisoformat(str(row["finished_at"]).replace("Z", "+00:00"))
        assert datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00"))
        assert isinstance(row.get("exit_code"), int)


def test_mutation_report() -> None:
    if MUTATION_RUN:
        return
    report = json.loads((TASK_ROOT / "docs" / "mutation_report.json").read_text(encoding="utf-8"))
    assert report["task_id"] == "17274"
    assert report["mutants"] >= 80
    assert report["killed"] == report["mutants"] and report["kill_rate"] == 1.0
    assert all(r["status"] == "killed" for r in report["results"])
    assert len({r["label"] for r in report["results"]}) == report["mutants"]
    assert all(r.get("description") and r.get("module") for r in report["results"])
    assert all(r.get("failed_tests") for r in report["results"])
    assert report.get("python", "").startswith("3.12")


def test_audit_record_schema() -> None:
    audit = json.loads((TASK_ROOT / "docs" / "audit_record.json").read_text(encoding="utf-8"))
    assert audit["task_id"] == "17274"
    trial = audit["model_trial"]
    assert trial["status"] == "completed"
    assert trial["result"] == "passed"
    assert trial["run_at"]
    assert trial["duration_sec"] > 0
    assert trial["tokens_in"] > 0 and trial["tokens_out"] > 0
    assert "passed" in trial["pytest"]
    assert trial.get("notes")
    anti = audit["anti_cheat"]
    assert anti["status"] == "passed"
    assert len(anti["checks"]) >= 7
    assert all(c["result"] == "pass" and c["method"] and c["evidence"] for c in anti["checks"])


def test_sources_license_and_provenance() -> None:
    text = (TASK_ROOT / "docs" / "SOURCES.md").read_text(encoding="utf-8")
    for kw in ("原创", "AI 训练", "授权", "许可", "不含任何真实生产数据"):
        assert kw in text, kw
    lic = (TASK_ROOT / "LICENSE").read_text(encoding="utf-8")
    for kw in ("AI", "training", "evaluation", "modify", "redistribute"):
        assert kw.lower() in lic.lower(), kw
    prov = (TASK_ROOT / "docs" / "PROVENANCE.md").read_text(encoding="utf-8")
    assert "17274" in prov and "原创" in prov
    for item in ("| 1 |", "| 2 |", "| 3 |", "| 4 |", "| 5 |", "| 6 |", "| 7 |", "| 8 |",
                 "| 9 |", "| 10 |", "| 11 |", "| 12 |"):
        assert item in prov, item


def test_instruction_documents_public_api() -> None:
    text = (TASK_ROOT / "instruction.md").read_text(encoding="utf-8")
    assert len(text) >= 15000
    for sym in PUBLIC_SYMBOLS:
        assert sym in text, sym
    for phrase in PUBLIC_PHRASES:
        assert phrase in text, phrase


def test_environment_manifest() -> None:
    readme = (TASK_ROOT / "environment" / "README.md").read_text(encoding="utf-8")
    req = (TASK_ROOT / "environment" / "requirements-dev.txt").read_text(encoding="utf-8")
    for kw in ("3.12", "无网络", "no network"):
        assert kw in readme, kw
    for pkg in ("pytest", "ruff", "mypy", "PyYAML"):
        assert pkg.lower() in req.lower(), pkg
    ci = (TASK_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "scripts/run.sh" in ci and "3.12" in ci and "run_milestones.py" in ci


def test_no_network_or_clock_dependencies() -> None:
    modules = [p for p in (WORKDIR / "app").glob("*.py") if p.name != "__init__.py"]
    assert len(modules) >= 1
    for mod in modules:
        imports = _imports(mod)
        assert not imports & FORBIDDEN_IMPORTS, mod.name
        assert not imports & NON_DETERMINISTIC_IMPORTS, mod.name
        text = mod.read_text(encoding="utf-8")
        assert "tests" not in text, mod.name
        assert "HARBOR_WORKDIR" not in text, mod.name


def test_starter_is_stub() -> None:
    stub = (TASK_ROOT / "starter" / "app" / "commerce_tracing.py").read_text(encoding="utf-8")
    assert "NotImplementedError" in stub and len(stub) < 400
    for sym in ("def parse_traceparent", "def build_trace", "def slo_report", "class Trace"):
        assert sym not in stub, sym


def test_test_results_artifact() -> None:
    if GATE_RUN or BOOTSTRAP:
        return
    text = (TASK_ROOT / "docs" / "test-results.txt").read_text(encoding="utf-8")
    assert "ALL GATES PASSED" in text
    assert "passed" in text
    assert "/workspace" not in text and "bounty-work" not in text
    assert "FAIL:" not in text


def test_reference_module_safety() -> None:
    path = TASK_ROOT / "solution" / "app" / "commerce_tracing.py"
    text = path.read_text(encoding="utf-8")
    for literal in FIXTURE_LITERALS:
        assert literal not in text, literal
    for marker in ("ghp_", "github_pat_", "AKIA", "-----BEGIN", "PRIVATE KEY"):
        assert marker not in text, marker
    assert "isinstance(value, bool)" in text
    assert "math.isfinite" in text
    assert "fullmatch" in text
    assert "ROUND_FLOOR" in text
    assert "self.reason = reason" in text
    assert "@dataclass(frozen=True)" in text
    assert "class InvalidTraceparent(TracingError)" in text


# -- constants, exceptions, dataclasses, signatures --------------------------
def test_public_constants_and_exception_hierarchy() -> None:
    assert ct.BURN_FAST == 14.4 and isinstance(ct.BURN_FAST, float)
    assert ct.BURN_SLOW == 1.0 and isinstance(ct.BURN_SLOW, float)
    assert issubclass(ct.TracingError, Exception)
    for name in ("InvalidTraceparent", "InvalidSpan", "DuplicateSpan", "EmptyTrace",
                 "MultipleRoots", "OrphanSpan", "CycleDetected"):
        cls = getattr(ct, name)
        assert issubclass(cls, ct.TracingError), name
        assert cls.__bases__ == (ct.TracingError,), name
    err = ct.InvalidTraceparent("invalid_version")
    assert err.reason == "invalid_version"
    assert str(err) == "invalid traceparent: invalid_version"
    assert isinstance(err, ct.TracingError)


def test_public_api_signatures() -> None:
    sig = inspect.signature
    expected = {
        "parse_traceparent": (["header"], {}),
        "format_traceparent": (["version", "trace_id", "parent_id", "flags"], {}),
        "child_traceparent": (["header", "new_span_id", "sampled"], {"sampled": None}),
        "build_trace": (["spans"], {}),
        "critical_path": (["spans"], {}),
        "self_time_by_span": (["spans"], {}),
        "slo_report": (["total_events", "bad_events", "target"], {"target": 0.99}),
        "burn_alerts": (["burn_rate", "fast", "slow"], {"fast": 14.4, "slow": 1.0}),
        "should_sample": (["trace_id", "rate", "error", "keep_errors"],
                          {"rate": 0.1, "error": False, "keep_errors": True}),
        "dedupe_alerts": (["alerts", "dedupe_window_sec"], {"dedupe_window_sec": 300.0}),
        "inhibit_alerts": (["alerts", "rules"], {}),
    }
    for name, (params, defaults) in expected.items():
        fn = getattr(ct, name)
        assert callable(fn)
        s = sig(fn)
        assert list(s.parameters) == params, name
        for key, value in defaults.items():
            assert s.parameters[key].default == value, (name, key)


def test_trace_dataclass_frozen() -> None:
    assert [f.name for f in dataclasses.fields(ct.Trace)] == ["root_id", "spans", "duration_ms"]
    assert ct.Trace.__dataclass_params__.frozen is True
    trace = ct.build_trace(_spans())
    with pytest.raises(dataclasses.FrozenInstanceError):
        trace.root_id = "x"  # type: ignore[misc]


# -- traceparent parsing ------------------------------------------------------
def test_parse_traceparent_valid_basic() -> None:
    parsed = ct.parse_traceparent(HEADER)
    assert parsed == {"version": "00", "trace_id": TRACE, "parent_id": PARENT,
                      "flags": "01", "sampled": True}
    assert list(parsed) == ["version", "trace_id", "parent_id", "flags", "sampled"]
    assert type(parsed["sampled"]) is bool


def test_parse_traceparent_sampled_flag_bits() -> None:
    for flags, sampled in (("00", False), ("01", True), ("02", False), ("03", True),
                           ("04", False), ("fe", False), ("ff", True)):
        parsed = ct.parse_traceparent(f"00-{TRACE}-{PARENT}-{flags}")
        assert parsed["flags"] == flags
        assert parsed["sampled"] is sampled, flags


def test_parse_traceparent_future_version_extensions() -> None:
    future = ct.parse_traceparent(f"01-{TRACE}-{PARENT}-01-extra")
    assert future["version"] == "01" and future["sampled"] is True
    assert future["flags"] == "01"
    many = ct.parse_traceparent(f"0a-{TRACE}-{PARENT}-03-x-y-z")
    assert many["version"] == "0a" and many["trace_id"] == TRACE
    assert ct.parse_traceparent(f"00-{TRACE}-{PARENT}-00")["sampled"] is False


def test_parse_traceparent_rejects_version_00_extra_fields() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-01-extra",
                              reason="version_00_extra_fields")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-01-",
                              reason="version_00_extra_fields")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-01-a-b",
                              reason="version_00_extra_fields")


def test_parse_traceparent_rejects_empty_extension() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"01-{TRACE}-{PARENT}-01-",
                              reason="empty_extension")
    _expect_traceparent_error(ct.parse_traceparent, f"01-{TRACE}-{PARENT}-01-a--b",
                              reason="empty_extension")


def test_parse_traceparent_rejects_uppercase() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"0A-{TRACE}-{PARENT}-01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE.upper()}-{PARENT}-01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT.upper()}-01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-0F",
                              reason="invalid_flags")


def test_parse_traceparent_rejects_zero_ids() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"00-{'0' * 32}-{PARENT}-01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{'0' * 16}-01",
                              reason="invalid_parent_id")


def test_parse_traceparent_rejects_bad_lengths_and_parts() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE[:31]}-{PARENT}-01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}0-{PARENT}-01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT[:15]}-01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}0-01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-1",
                              reason="invalid_flags")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-001",
                              reason="invalid_flags")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}",
                              reason="too_few_parts")
    _expect_traceparent_error(ct.parse_traceparent, "00-abc",
                              reason="too_few_parts")
    _expect_traceparent_error(ct.parse_traceparent, f"0-{TRACE}-{PARENT}-01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.parse_traceparent, f"000-{TRACE}-{PARENT}-01",
                              reason="invalid_version")


def test_parse_traceparent_rejects_ff_version() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"ff-{TRACE}-{PARENT}-01",
                              reason="invalid_version")


def test_parse_traceparent_rejects_whitespace() -> None:
    for header in (f" {HEADER}", f"{HEADER} ", f"\t{HEADER}", f"{HEADER}\n",
                   f"00-{TRACE}-{PARENT}- 01", f"00-{TRACE} -{PARENT}-01"):
        _expect_traceparent_error(ct.parse_traceparent, header, reason="whitespace")


def test_parse_traceparent_rejects_empty_and_non_str() -> None:
    _expect_traceparent_error(ct.parse_traceparent, "", reason="empty")
    for value in (None, 123, 0, b"00-abc-def-01", ["00", TRACE, PARENT, "01"], True):
        _expect_traceparent_error(ct.parse_traceparent, value, reason="not_str")


def test_parse_traceparent_rejects_non_hex() -> None:
    _expect_traceparent_error(ct.parse_traceparent, f"zz-{TRACE}-{PARENT}-01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE[:-1]}g-{PARENT}-01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT[:-1]}g-01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-0g",
                              reason="invalid_flags")
    # trailing newline inside flags must not be accepted by a $-anchored regex
    _expect_traceparent_error(ct.parse_traceparent, f"00-{TRACE}-{PARENT}-01\n",
                              reason="whitespace")


def test_invalid_traceparent_attributes() -> None:
    with pytest.raises(ct.InvalidTraceparent) as exc:
        ct.parse_traceparent(f"ff-{TRACE}-{PARENT}-01")
    assert isinstance(exc.value, ct.InvalidTraceparent)
    assert isinstance(exc.value, ct.TracingError)
    assert exc.value.reason == "invalid_version"
    assert str(exc.value).startswith("invalid traceparent: ")


# -- format / child traceparent ----------------------------------------------
def test_format_traceparent_roundtrip() -> None:
    assert ct.format_traceparent("00", TRACE, PARENT, "01") == HEADER
    assert ct.format_traceparent("00", TRACE, PARENT, "00") == f"00-{TRACE}-{PARENT}-00"
    assert ct.format_traceparent("01", TRACE, PARENT, "03") == f"01-{TRACE}-{PARENT}-03"
    assert type(ct.format_traceparent("00", TRACE, PARENT, "01")) is str


def test_format_traceparent_rejects_bad_fields() -> None:
    _expect_traceparent_error(ct.format_traceparent, "ff", TRACE, PARENT, "01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.format_traceparent, "0A", TRACE, PARENT, "01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.format_traceparent, "00", "0" * 32, PARENT, "01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE.upper(), PARENT, "01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, "0" * 16, "01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, PARENT, "1",
                              reason="invalid_flags")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, PARENT, "01\n",
                              reason="invalid_flags")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, PARENT, "01 ",
                              reason="invalid_flags")


def test_format_traceparent_non_str_fields() -> None:
    _expect_traceparent_error(ct.format_traceparent, 0, TRACE, PARENT, "01",
                              reason="invalid_version")
    _expect_traceparent_error(ct.format_traceparent, "00", None, PARENT, "01",
                              reason="invalid_trace_id")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, 123, "01",
                              reason="invalid_parent_id")
    _expect_traceparent_error(ct.format_traceparent, "00", TRACE, PARENT, None,
                              reason="invalid_flags")


def test_child_traceparent_inherits_and_swaps() -> None:
    child = ct.child_traceparent(HEADER, "aaaaaaaaaaaaaaaa")
    assert child == f"00-{TRACE}-aaaaaaaaaaaaaaaa-01"
    assert ct.parse_traceparent(child)["sampled"] is True
    no_sample = ct.child_traceparent(HEADER, "aaaaaaaaaaaaaaaa", sampled=False)
    assert no_sample == f"00-{TRACE}-aaaaaaaaaaaaaaaa-00"
    sampled = ct.child_traceparent(f"00-{TRACE}-{PARENT}-00", "bbbbbbbbbbbbbbbb", sampled=True)
    assert sampled == f"00-{TRACE}-bbbbbbbbbbbbbbbb-01"
    assert ct.child_traceparent(HEADER, "aaaaaaaaaaaaaaaa", sampled=None) == child


def test_child_traceparent_preserves_other_flag_bits() -> None:
    assert ct.child_traceparent(f"00-{TRACE}-{PARENT}-03", "aaaaaaaaaaaaaaaa", sampled=False) \
        == f"00-{TRACE}-aaaaaaaaaaaaaaaa-02"
    assert ct.child_traceparent(f"00-{TRACE}-{PARENT}-02", "aaaaaaaaaaaaaaaa", sampled=True) \
        == f"00-{TRACE}-aaaaaaaaaaaaaaaa-03"
    assert ct.child_traceparent(f"00-{TRACE}-{PARENT}-ff", "aaaaaaaaaaaaaaaa", sampled=False) \
        == f"00-{TRACE}-aaaaaaaaaaaaaaaa-fe"


def test_child_traceparent_drops_extension_fields() -> None:
    future = f"01-{TRACE}-{PARENT}-01-extra-seg"
    child = ct.child_traceparent(future, "aaaaaaaaaaaaaaaa")
    assert child == f"01-{TRACE}-aaaaaaaaaaaaaaaa-01"
    assert len(child.split("-")) == 4


def test_child_traceparent_rejects_bad_span_id() -> None:
    for bad in ("zzzz", "AAAAAAAAAAAAAAAA", "0" * 16, "", "  ", "a" * 15, "a" * 17,
                "a" * 16 + "\n", None, 123):
        _expect_traceparent_error(ct.child_traceparent, HEADER, bad, reason="invalid_span_id")


def test_child_traceparent_rejects_bad_sampled() -> None:
    for bad in (1, 0, "true", "false", [], {}):
        _expect_traceparent_error(ct.child_traceparent, HEADER, "aaaaaaaaaaaaaaaa", bad,
                                  reason="invalid_sampled")


def test_child_traceparent_propagates_header_reason() -> None:
    _expect_traceparent_error(ct.child_traceparent, f"ff-{TRACE}-{PARENT}-01",
                              "aaaaaaaaaaaaaaaa", reason="invalid_version")
    _expect_traceparent_error(ct.child_traceparent, f"00-{TRACE}-{PARENT}-01-extra",
                              "aaaaaaaaaaaaaaaa", reason="version_00_extra_fields")
    _expect_traceparent_error(ct.child_traceparent, "bad", "aaaaaaaaaaaaaaaa",
                              reason="too_few_parts")


# -- span tree / build_trace --------------------------------------------------
def test_build_trace_valid_graph() -> None:
    trace = ct.build_trace(_spans())
    assert isinstance(trace, ct.Trace)
    assert trace.root_id == "r"
    assert trace.duration_ms == 100.0
    assert list(trace.spans) == ["r", "a", "b", "c"]
    assert set(trace.spans) == {"r", "a", "b", "c"}
    assert trace.spans["r"]["parent_id"] is None
    assert trace.spans["a"]["parent_id"] == "r"
    assert trace.spans["a"]["name"] == "a"
    assert trace.spans["a"]["start_ms"] == 10.0 and trace.spans["a"]["end_ms"] == 70.0
    assert isinstance(trace.spans["a"]["start_ms"], float)
    assert isinstance(trace.duration_ms, float)


def test_build_trace_does_not_mutate_input() -> None:
    spans = _spans()
    snapshot = json.loads(json.dumps(spans))
    trace = ct.build_trace(spans)
    assert spans == snapshot
    trace.spans["r"]["name"] = "changed"
    assert spans[0]["name"] == "root"
    assert trace.spans["a"] is not spans[1]


def test_build_trace_normalizes_int_timestamps_and_missing_parent() -> None:
    trace = ct.build_trace([{"span_id": "only", "start_ms": 5, "end_ms": 9}])
    assert trace.root_id == "only"
    assert trace.duration_ms == 4.0
    assert trace.spans["only"]["parent_id"] is None
    assert type(trace.spans["only"]["start_ms"]) is float
    assert type(trace.spans["only"]["end_ms"]) is float


def test_build_trace_zero_duration_allowed() -> None:
    trace = ct.build_trace([{"span_id": "z", "parent_id": None, "start_ms": 7.5, "end_ms": 7.5}])
    assert trace.duration_ms == 0.0


def test_build_trace_preserves_extra_fields() -> None:
    spans = [{"span_id": "r", "parent_id": None, "start_ms": 0, "end_ms": 5,
              "service": "checkout", "http.status": 500}]
    trace = ct.build_trace(spans)
    assert trace.spans["r"]["service"] == "checkout"
    assert trace.spans["r"]["http.status"] == 500


def test_build_trace_rejects_empty() -> None:
    with pytest.raises(ct.EmptyTrace):
        ct.build_trace([])
    with pytest.raises(ct.EmptyTrace):
        ct.build_trace(())


def test_build_trace_rejects_non_sequence() -> None:
    for bad in (None, "abc", 42, {"span_id": "r"}, iter([])):
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace(bad)


def test_build_trace_rejects_non_dict_element() -> None:
    for bad in ([["r", 0, 1]], ["r"], [None], [1]):
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace(bad)  # type: ignore[arg-type]


def test_build_trace_rejects_bad_span_id() -> None:
    for sid in (None, "", "   ", 123, True):
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace([{"span_id": sid, "parent_id": None, "start_ms": 0.0, "end_ms": 1.0}])
    with pytest.raises(ct.InvalidSpan):
        ct.build_trace([{"parent_id": None, "start_ms": 0.0, "end_ms": 1.0}])


def test_build_trace_rejects_bad_timestamps() -> None:
    bad_values: tuple[Any, ...] = (None, "0", True, False, float("nan"), float("inf"),
                                   float("-inf"), [0])
    for bad in bad_values:
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace([{"span_id": "r", "parent_id": None, "start_ms": bad, "end_ms": 1.0}])
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace([{"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": bad}])
    with pytest.raises(ct.InvalidSpan):
        ct.build_trace([{"span_id": "r", "parent_id": None, "start_ms": 0.0}])


def test_build_trace_rejects_negative_duration() -> None:
    with pytest.raises(ct.InvalidSpan):
        ct.build_trace([{"span_id": "r", "parent_id": None, "start_ms": 10.0, "end_ms": 5.0}])
    with pytest.raises(ct.InvalidSpan):
        ct.build_trace([
            {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "c", "parent_id": "r", "start_ms": 5.0, "end_ms": 4.999},
        ])


def test_build_trace_rejects_bad_parent_id() -> None:
    for parent in ("", "   ", 123, True, ["r"]):
        with pytest.raises(ct.InvalidSpan):
            ct.build_trace([
                {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
                {"span_id": "c", "parent_id": parent, "start_ms": 1.0, "end_ms": 2.0},
            ])


def test_build_trace_rejects_duplicate_span() -> None:
    base = {"span_id": "dup", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0}
    with pytest.raises(ct.DuplicateSpan) as exc:
        ct.build_trace([base, dict(base)])
    assert "dup" in str(exc.value)


def test_build_trace_rejects_orphan() -> None:
    with pytest.raises(ct.OrphanSpan) as exc:
        ct.build_trace([
            {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "c", "parent_id": "ghost", "start_ms": 1.0, "end_ms": 2.0},
        ])
    assert "ghost" in str(exc.value)
    # nested orphan (parent exists but grandparent is ghost is impossible; direct orphan in
    # a chain of two)
    with pytest.raises(ct.OrphanSpan) as exc2:
        ct.build_trace([
            {"span_id": "a", "parent_id": "missing", "start_ms": 0.0, "end_ms": 2.0},
            {"span_id": "b", "parent_id": "a", "start_ms": 0.0, "end_ms": 1.0},
        ])
    assert "missing" in str(exc2.value)


def test_build_trace_rejects_multiple_roots() -> None:
    with pytest.raises(ct.MultipleRoots) as exc:
        ct.build_trace([
            {"span_id": "r2", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "r1", "parent_id": None, "start_ms": 0.0, "end_ms": 5.0},
        ])
    assert "r1" in str(exc.value) and "r2" in str(exc.value)


def test_build_trace_rejects_cycle_two_nodes() -> None:
    with pytest.raises(ct.CycleDetected) as exc:
        ct.build_trace([
            {"span_id": "b", "parent_id": "a", "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "a", "parent_id": "b", "start_ms": 1.0, "end_ms": 5.0},
        ])
    assert "a" in str(exc.value)


def test_build_trace_rejects_self_cycle() -> None:
    with pytest.raises(ct.CycleDetected) as exc:
        ct.build_trace([{"span_id": "a", "parent_id": "a", "start_ms": 0.0, "end_ms": 10.0}])
    assert "a" in str(exc.value)


def test_build_trace_rejects_disconnected_cycle() -> None:
    with pytest.raises(ct.CycleDetected) as exc:
        ct.build_trace([
            {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 100.0},
            {"span_id": "y", "parent_id": "x", "start_ms": 1.0, "end_ms": 2.0},
            {"span_id": "x", "parent_id": "y", "start_ms": 1.0, "end_ms": 2.0},
        ])
    assert "x" in str(exc.value)


def test_build_trace_rejects_multi_root_with_cycle_as_multiroot() -> None:
    with pytest.raises(ct.MultipleRoots):
        ct.build_trace([
            {"span_id": "r1", "parent_id": None, "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "r2", "parent_id": None, "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "x", "parent_id": "y", "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "y", "parent_id": "x", "start_ms": 0.0, "end_ms": 1.0},
        ])


def test_build_trace_precedence_invalid_before_duplicate() -> None:
    with pytest.raises(ct.InvalidSpan):
        ct.build_trace([
            {"span_id": "dup", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "dup", "parent_id": None, "start_ms": 10.0, "end_ms": 5.0},
        ])
    with pytest.raises(ct.DuplicateSpan):
        ct.build_trace([
            {"span_id": "dup", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
            {"span_id": "dup", "parent_id": "ghost", "start_ms": 0.0, "end_ms": 1.0},
        ])


def test_build_trace_precedence_orphan_before_multiroot() -> None:
    with pytest.raises(ct.OrphanSpan):
        ct.build_trace([
            {"span_id": "r1", "parent_id": None, "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "r2", "parent_id": None, "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "c", "parent_id": "ghost", "start_ms": 0.0, "end_ms": 1.0},
        ])


# -- critical path / self time -------------------------------------------------
def test_critical_path_main_example() -> None:
    assert ct.critical_path(_spans()) == ["r", "a", "b"]


def test_critical_path_single_span() -> None:
    assert ct.critical_path([{"span_id": "solo", "parent_id": None,
                              "start_ms": 1.0, "end_ms": 2.0}]) == ["solo"]


def test_critical_path_tie_lexicographic() -> None:
    tie = [
        {"span_id": "root", "parent_id": None, "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "y", "parent_id": "root", "start_ms": 0.0, "end_ms": 50.0},
        {"span_id": "x", "parent_id": "root", "start_ms": 0.0, "end_ms": 50.0},
        {"span_id": "z", "parent_id": "x", "start_ms": 10.0, "end_ms": 20.0},
    ]
    assert ct.critical_path(tie) == ["root", "x", "z"]


def test_critical_path_compares_child_duration_not_subtree() -> None:
    spans = [
        {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "long_child", "parent_id": "r", "start_ms": 0.0, "end_ms": 40.0},
        {"span_id": "short_parent", "parent_id": "r", "start_ms": 0.0, "end_ms": 30.0},
        {"span_id": "short_parent_child", "parent_id": "short_parent",
         "start_ms": 0.0, "end_ms": 29.0},
    ]
    assert ct.critical_path(spans) == ["r", "long_child"]


def test_critical_path_deep_chain_and_tie_at_depth() -> None:
    spans = [
        {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 200.0},
        {"span_id": "a1", "parent_id": "r", "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "a2", "parent_id": "a1", "start_ms": 0.0, "end_ms": 60.0},
        {"span_id": "a3", "parent_id": "a2", "start_ms": 0.0, "end_ms": 60.0},
        {"span_id": "a4", "parent_id": "a3", "start_ms": 0.0, "end_ms": 10.0},
    ]
    assert ct.critical_path(spans) == ["r", "a1", "a2", "a3", "a4"]


def test_critical_path_validation_propagates() -> None:
    with pytest.raises(ct.EmptyTrace):
        ct.critical_path([])
    with pytest.raises(ct.OrphanSpan):
        ct.critical_path([
            {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 1.0},
            {"span_id": "c", "parent_id": "ghost", "start_ms": 0.0, "end_ms": 1.0},
        ])


def test_self_time_by_span_example() -> None:
    times = ct.self_time_by_span(_spans())
    assert times == {"r": 20.0, "a": 50.0, "b": 10.0, "c": 20.0}
    assert all(isinstance(v, float) for v in times.values())


def test_self_time_clamped_to_zero() -> None:
    overlap = [
        {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "d", "parent_id": "r", "start_ms": 10.0, "end_ms": 40.0},
        {"span_id": "e", "parent_id": "d", "start_ms": 5.0, "end_ms": 50.0},
    ]
    assert ct.self_time_by_span(overlap)["d"] == 0.0


def test_self_time_multiple_children_sum() -> None:
    spans = [
        {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 100.0},
        {"span_id": "c1", "parent_id": "r", "start_ms": 0.0, "end_ms": 30.0},
        {"span_id": "c2", "parent_id": "r", "start_ms": 0.0, "end_ms": 25.0},
        {"span_id": "c3", "parent_id": "r", "start_ms": 0.0, "end_ms": 15.0},
    ]
    assert ct.self_time_by_span(spans) == {"r": 30.0, "c1": 30.0, "c2": 25.0, "c3": 15.0}


def test_self_time_leaf_and_zero_overlap() -> None:
    spans = [
        {"span_id": "r", "parent_id": None, "start_ms": 0.0, "end_ms": 10.0},
        {"span_id": "leaf", "parent_id": "r", "start_ms": 2.0, "end_ms": 2.0},
    ]
    assert ct.self_time_by_span(spans) == {"r": 10.0, "leaf": 0.0}


# -- SLO ---------------------------------------------------------------------
def test_slo_report_basic() -> None:
    rep = ct.slo_report(1000, 5, target=0.99)
    assert rep == {"total_events": 1000, "bad_events": 5, "error_budget": 10.0,
                   "allowed_bad": 10, "budget_consumed_pct": 50.0, "burn_rate": 0.5,
                   "within_budget": True}
    assert list(rep) == ["total_events", "bad_events", "error_budget", "allowed_bad",
                         "budget_consumed_pct", "burn_rate", "within_budget"]
    assert type(rep["allowed_bad"]) is int and type(rep["within_budget"]) is bool


def test_slo_report_budget_boundaries() -> None:
    rep10 = ct.slo_report(1000, 10, target=0.99)
    assert rep10["within_budget"] is True
    assert rep10["burn_rate"] == pytest.approx(1.0)
    assert rep10["budget_consumed_pct"] == pytest.approx(100.0)
    rep11 = ct.slo_report(1000, 11, target=0.99)
    assert rep11["within_budget"] is False
    assert rep11["burn_rate"] == pytest.approx(1.1)
    assert rep11["budget_consumed_pct"] == pytest.approx(110.0)


def test_slo_report_decimal_exact_floor() -> None:
    # binary float: 1000 * (1 - 0.9) == 99.99999999999999 -> naive floor gives 99
    rep = ct.slo_report(1000, 0, target=0.9)
    assert rep["error_budget"] == pytest.approx(100.0)
    assert rep["allowed_bad"] == 100
    assert ct.slo_report(1000, 50, target=0.9)["burn_rate"] == pytest.approx(0.5)
    assert ct.slo_report(1000, 50, target=0.9)["budget_consumed_pct"] == pytest.approx(50.0)
    assert ct.slo_report(1000, 100, target=0.9)["within_budget"] is True
    assert ct.slo_report(1000, 101, target=0.9)["within_budget"] is False


def test_slo_report_fractional_small_counts() -> None:
    rep = ct.slo_report(3, 1, target=0.9)
    assert rep["error_budget"] == pytest.approx(0.3)
    assert rep["allowed_bad"] == 0
    assert rep["within_budget"] is False
    assert rep["burn_rate"] == pytest.approx(float(Decimal(1) / Decimal(3) / Decimal("0.1")))
    assert rep["budget_consumed_pct"] == pytest.approx(float(Decimal(1) / Decimal("0.3") * 100))
    rep7 = ct.slo_report(7, 1, target=0.99)
    assert rep7["error_budget"] == pytest.approx(0.07)
    assert rep7["allowed_bad"] == 0
    assert rep7["burn_rate"] == pytest.approx(float(Decimal(1) / Decimal(7) / Decimal("0.01")))


def test_slo_report_all_bad_and_zero_bad() -> None:
    rep = ct.slo_report(5, 5, target=0.5)
    assert rep["error_budget"] == pytest.approx(2.5)
    assert rep["allowed_bad"] == 2
    assert rep["burn_rate"] == pytest.approx(2.0)
    assert rep["budget_consumed_pct"] == pytest.approx(200.0)
    assert rep["within_budget"] is False
    zero_bad = ct.slo_report(1, 0, target=0.99)
    assert zero_bad["error_budget"] == pytest.approx(0.01)
    assert zero_bad["allowed_bad"] == 0
    assert zero_bad["burn_rate"] == 0.0
    assert zero_bad["budget_consumed_pct"] == 0.0
    assert zero_bad["within_budget"] is True


def test_slo_report_zero_total() -> None:
    empty = ct.slo_report(0, 0)
    assert empty == {"total_events": 0, "bad_events": 0, "error_budget": 0.0, "allowed_bad": 0,
                     "budget_consumed_pct": 0.0, "burn_rate": 0.0, "within_budget": True}
    assert ct.slo_report(0, 0, target=0.5)["within_budget"] is True


def test_slo_report_invalid_counts() -> None:
    for args in ((-1, 0), (0, -1), (10, 11), (5, -2)):
        with pytest.raises(ValueError):
            ct.slo_report(*args)
    for total, bad in ((True, 0), (10, False), (1.5, 0), (10, "1"), (None, 0), (10, None)):
        with pytest.raises(ValueError):
            ct.slo_report(total, bad)  # type: ignore[arg-type]


def test_slo_report_invalid_target() -> None:
    for target in (0.0, 1.0, -0.1, 1.5, float("nan"), float("inf"), float("-inf"),
                   True, False, "0.99", None):
        with pytest.raises(ValueError):
            ct.slo_report(10, 1, target=target)  # type: ignore[arg-type]


def test_slo_report_default_target() -> None:
    assert ct.slo_report(1000, 5) == ct.slo_report(1000, 5, target=0.99)


# -- burn alerts ---------------------------------------------------------------
def test_burn_alerts_boundaries() -> None:
    assert ct.burn_alerts(14.4) == ["page"]
    assert ct.burn_alerts(20.0) == ["page"]
    assert ct.burn_alerts(14.39) == ["ticket"]
    assert ct.burn_alerts(1.0) == ["ticket"]
    assert ct.burn_alerts(0.99) == []
    assert ct.burn_alerts(0.0) == []
    assert type(ct.burn_alerts(14.4)) is list


def test_burn_alerts_custom_thresholds() -> None:
    assert ct.burn_alerts(14.4, fast=3.0, slow=1.0) == ["page"]
    assert ct.burn_alerts(5.0, fast=10.0, slow=6.0) == []
    assert ct.burn_alerts(6.0, fast=10.0, slow=6.0) == ["ticket"]
    assert ct.burn_alerts(10.0, fast=10.0, slow=6.0) == ["page"]
    assert ct.burn_alerts(2.0, fast=2.0, slow=2.0) == ["page"]


def test_burn_alerts_invalid() -> None:
    for bad in (-0.1, float("nan"), float("inf"), True, "1.0", None):
        with pytest.raises(ValueError):
            ct.burn_alerts(bad)  # type: ignore[arg-type]
    for kw in ({"fast": 0.0}, {"slow": 0.0}, {"fast": -1.0}, {"fast": 1.0, "slow": 2.0},
               {"fast": float("nan")}, {"slow": float("inf")}, {"fast": True}):
        with pytest.raises(ValueError):
            ct.burn_alerts(5.0, **kw)


# -- sampling -------------------------------------------------------------------
def test_should_sample_boundary_strict() -> None:
    half = "a" * 24 + "80000000"
    assert ct.should_sample(half, rate=0.5) is False
    assert ct.should_sample(half, rate=0.5000001) is True
    assert ct.should_sample(half, rate=0.4999999) is False
    top = "a" * 24 + "ffffffff"
    assert ct.should_sample(top, rate=1.0) is True
    assert ct.should_sample(top, rate=0xffffffff / 2**32) is False
    assert ct.should_sample(top, rate=0.9999999998) is True
    low = "a" * 24 + "00000000"
    assert ct.should_sample(low, rate=0.0) is False
    assert ct.should_sample(low, rate=1e-300) is True


def test_should_sample_rate_extremes_and_error_keep() -> None:
    zero = "0" * 32
    assert ct.should_sample(zero, rate=0.0) is False
    assert ct.should_sample(zero, rate=1.0) is True
    assert ct.should_sample(zero, rate=0.0, error=True, keep_errors=True) is True
    assert ct.should_sample(zero, rate=0.0, error=True, keep_errors=False) is False
    assert ct.should_sample(zero, rate=1.0, error=True, keep_errors=False) is True
    assert ct.should_sample(zero, rate=0.0, error=False, keep_errors=True) is False


def test_should_sample_uses_last_eight_hex_only() -> None:
    tid1 = "0" * 24 + "7fffffff"
    tid2 = "f" * 24 + "7fffffff"
    assert ct.should_sample(tid1, rate=0.5) is True
    assert ct.should_sample(tid2, rate=0.5) is True
    tid3 = "f" * 24 + "80000000"
    assert ct.should_sample(tid3, rate=0.5) is False


def test_should_sample_invalid_trace_id() -> None:
    for bad in ("", "not-a-trace-id", "A" * 32, "a" * 31, "a" * 33, "a" * 31 + "\n",
                "a" * 32 + " ", "g" * 32, None, 123, 0):
        with pytest.raises(ValueError):
            ct.should_sample(bad, rate=0.5)  # type: ignore[arg-type]


def test_should_sample_invalid_rate() -> None:
    for rate in (1.1, -0.1, float("nan"), float("inf"), float("-inf"), True, False,
                 "0.5", None):
        with pytest.raises(ValueError):
            ct.should_sample(TRACE, rate=rate)  # type: ignore[arg-type]


def test_should_sample_deterministic() -> None:
    results = [ct.should_sample(TRACE, rate=0.1) for _ in range(5)]
    assert results == [results[0]] * 5
    expected = 0x0E0E4736 / 2**32 < 0.1
    assert results[0] is expected


# -- alert dedupe ---------------------------------------------------------------
def test_dedupe_alerts_basic_example() -> None:
    alerts = [
        {"fingerprint": "x", "at": 10.0, "severity": 1},
        {"fingerprint": "x", "at": 1.0, "severity": 1},
        {"fingerprint": "y", "at": 5.0, "severity": 1},
        {"fingerprint": "x", "at": 301.0, "severity": 1},
        {"fingerprint": "x", "at": 600.99, "severity": 1},
    ]
    kept = ct.dedupe_alerts(alerts, dedupe_window_sec=300.0)
    assert [(a["fingerprint"], a["at"]) for a in kept] == [("x", 1.0), ("y", 5.0), ("x", 301.0)]
    assert len(ct.dedupe_alerts(alerts, dedupe_window_sec=0.0)) == 5


def test_dedupe_alerts_window_boundary() -> None:
    alerts = [
        {"fingerprint": "x", "at": 0.0},
        {"fingerprint": "x", "at": 299.999},
        {"fingerprint": "x", "at": 300.0},
        {"fingerprint": "x", "at": 599.999},
        {"fingerprint": "x", "at": 600.0},
    ]
    kept = ct.dedupe_alerts(alerts, dedupe_window_sec=300.0)
    assert [a["at"] for a in kept] == [0.0, 300.0, 600.0]


def test_dedupe_alerts_uses_last_kept_not_last_seen() -> None:
    alerts = [
        {"fingerprint": "x", "at": 0.0},
        {"fingerprint": "x", "at": 100.0},
        {"fingerprint": "x", "at": 250.0},
        {"fingerprint": "x", "at": 299.99},
        {"fingerprint": "x", "at": 300.0},
        {"fingerprint": "x", "at": 450.0},
        {"fingerprint": "x", "at": 599.99},
        {"fingerprint": "x", "at": 600.0},
    ]
    kept = ct.dedupe_alerts(alerts, dedupe_window_sec=300.0)
    assert [a["at"] for a in kept] == [0.0, 300.0, 600.0]


def test_dedupe_alerts_sorted_by_at_then_fingerprint() -> None:
    alerts = [
        {"fingerprint": "b", "at": 5.0},
        {"fingerprint": "a", "at": 5.0},
        {"fingerprint": "c", "at": 1.0},
    ]
    kept = ct.dedupe_alerts(alerts)
    assert [a["fingerprint"] for a in kept] == ["c", "a", "b"]


def test_dedupe_alerts_stable_tie_same_at_same_fingerprint() -> None:
    first = {"fingerprint": "x", "at": 10.0, "note": "first"}
    second = {"fingerprint": "x", "at": 10.0, "note": "second"}
    assert ct.dedupe_alerts([first, second], dedupe_window_sec=0.0) == [first, second]
    kept = ct.dedupe_alerts([first, second], dedupe_window_sec=10.0)
    assert kept == [first]
    assert kept[0] is first


def test_dedupe_alerts_returns_original_objects_and_keeps_fp_independent() -> None:
    a = {"fingerprint": "x", "at": 1.0}
    b = {"fingerprint": "y", "at": 2.0}
    c = {"fingerprint": "x", "at": 2.5}
    kept = ct.dedupe_alerts([c, b, a], dedupe_window_sec=300.0)
    assert kept == [a, b]
    assert kept[0] is a and kept[1] is b
    assert [r["fingerprint"] for r in kept] == ["x", "y"]


def test_dedupe_alerts_empty_and_multiple_fps() -> None:
    assert ct.dedupe_alerts([]) == []
    alerts = [
        {"fingerprint": "a", "at": 0.0}, {"fingerprint": "b", "at": 1.0},
        {"fingerprint": "a", "at": 50.0}, {"fingerprint": "b", "at": 51.0},
        {"fingerprint": "a", "at": 100.0}, {"fingerprint": "b", "at": 101.0},
    ]
    kept = ct.dedupe_alerts(alerts, dedupe_window_sec=100.0)
    assert [(a["fingerprint"], a["at"]) for a in kept] == [
        ("a", 0.0), ("b", 1.0), ("a", 100.0), ("b", 101.0),
    ]


def test_dedupe_alerts_validation() -> None:
    ok = [{"fingerprint": "x", "at": 1.0}]
    for window in (-1.0, -0.001, float("nan"), float("inf"), True, "300"):
        with pytest.raises(ValueError):
            ct.dedupe_alerts(ok, dedupe_window_sec=window)  # type: ignore[arg-type]
    for bad in (None, "x", 42, {"fingerprint": "x", "at": 1.0}):
        with pytest.raises(ValueError):
            ct.dedupe_alerts(bad)  # type: ignore[arg-type]
    for alert in (["x"], [None], [{"at": 1.0}], [{"fingerprint": "", "at": 1.0}],
                  [{"fingerprint": "   ", "at": 1.0}], [{"fingerprint": 1, "at": 1.0}],
                  [{"fingerprint": "x", "at": True}], [{"fingerprint": "x", "at": float("nan")}],
                  [{"fingerprint": "x", "at": "1.0"}], [{"fingerprint": "x"}]):
        with pytest.raises(ValueError):
            ct.dedupe_alerts(alert)  # type: ignore[arg-type]
    assert ct.dedupe_alerts(ok, dedupe_window_sec=0) == ok


# -- alert inhibition -----------------------------------------------------------
def _inhibit_fixture() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    alerts = [
        {"fingerprint": "db_down", "labels": {"service": "db", "env": "prod"}, "severity": 3},
        {"fingerprint": "db_latency", "labels": {"service": "db", "env": "prod"}, "severity": 1},
        {"fingerprint": "api_err", "labels": {"service": "api", "env": "prod"}, "severity": 1},
        {"fingerprint": "db_low_conf", "labels": {"service": "db"}, "severity": 3},
        {"fingerprint": "db_equal", "labels": {"service": "db"}, "severity": 3},
    ]
    rules = [{"source": {"service": "db", "env": "prod"}, "target": {"service": "db"}}]
    return alerts, rules


def test_inhibit_alerts_basic_example() -> None:
    alerts, rules = _inhibit_fixture()
    alive = ct.inhibit_alerts(alerts, rules)
    assert alive == ["api_err", "db_down", "db_equal", "db_low_conf"]
    assert type(alive) is list
    assert ct.inhibit_alerts(alerts, []) == [
        "api_err", "db_down", "db_equal", "db_latency", "db_low_conf",
    ]


def test_inhibit_alerts_requires_strictly_higher_severity() -> None:
    alerts = [
        {"fingerprint": "low", "labels": {"svc": "a"}, "severity": 1},
        {"fingerprint": "high", "labels": {"svc": "a"}, "severity": 2},
    ]
    rules = [{"source": {"svc": "a"}, "target": {"svc": "a"}}]
    assert ct.inhibit_alerts(alerts, rules) == ["high"]
    same = [
        {"fingerprint": "one", "labels": {"svc": "a"}, "severity": 2},
        {"fingerprint": "two", "labels": {"svc": "a"}, "severity": 2},
    ]
    assert ct.inhibit_alerts(same, rules) == ["one", "two"]
    reversed_alerts = list(reversed(alerts))
    assert ct.inhibit_alerts(reversed_alerts, rules) == ["high"]


def test_inhibit_alerts_empty_selector_matches_any_labels() -> None:
    alerts = [
        {"fingerprint": "crit", "labels": {"service": "x"}, "severity": 5},
        {"fingerprint": "warn", "labels": {"service": "y"}, "severity": 2},
        {"fingerprint": "nope", "labels": {"service": "y"}, "severity": 6},
    ]
    rules = [{"source": {}, "target": {"service": "y"}}]
    assert ct.inhibit_alerts(alerts, rules) == ["crit", "nope"]
    rules_target_empty = [{"source": {"service": "x"}, "target": {}}]
    assert ct.inhibit_alerts(alerts, rules_target_empty) == ["crit", "nope"]


def test_inhibit_alerts_subset_label_matching() -> None:
    alerts = [
        {"fingerprint": "src", "labels": {"service": "db", "env": "prod", "region": "eu"},
         "severity": 4},
        {"fingerprint": "tgt", "labels": {"service": "db", "env": "prod", "region": "eu"},
         "severity": 2},
        {"fingerprint": "other_env", "labels": {"service": "db", "env": "dev"}, "severity": 1},
    ]
    rules = [{"source": {"service": "db", "env": "prod"}, "target": {"service": "db", "env": "prod"}}]
    assert ct.inhibit_alerts(alerts, rules) == ["other_env", "src"]


def test_inhibit_alerts_source_selector_must_match() -> None:
    alerts = [
        {"fingerprint": "hi", "labels": {"team": "other"}, "severity": 9},
        {"fingerprint": "low", "labels": {"team": "edge"}, "severity": 1},
    ]
    rules = [{"source": {"team": "core"}, "target": {"team": "edge"}}]
    assert ct.inhibit_alerts(alerts, rules) == ["hi", "low"]
    rules_unmatched_target = [{"source": {"team": "other"}, "target": {"team": "nobody"}}]
    assert ct.inhibit_alerts(alerts, rules_unmatched_target) == ["hi", "low"]


def test_inhibit_alerts_suppressed_source_cannot_inhibit() -> None:
    alerts = [
        {"fingerprint": "a", "labels": {"zone": "z1"}, "severity": 5},
        {"fingerprint": "b", "labels": {"zone": "z2"}, "severity": 3},
        {"fingerprint": "c", "labels": {"zone": "z3"}, "severity": 1},
    ]
    rules = [
        {"source": {"zone": "z1"}, "target": {"zone": "z2"}},
        {"source": {"zone": "z2"}, "target": {"zone": "z3"}},
    ]
    assert ct.inhibit_alerts(alerts, rules) == ["a", "c"]


def test_inhibit_alerts_multiple_rules_any_source() -> None:
    alerts = [
        {"fingerprint": "s1", "labels": {"team": "core"}, "severity": 5},
        {"fingerprint": "s2", "labels": {"team": "data"}, "severity": 4},
        {"fingerprint": "t1", "labels": {"team": "edge"}, "severity": 2},
        {"fingerprint": "t2", "labels": {"team": "edge"}, "severity": 1},
        {"fingerprint": "t3", "labels": {"team": "web"}, "severity": 3},
    ]
    rules = [
        {"source": {"team": "core"}, "target": {"team": "edge"}},
        {"source": {"team": "data"}, "target": {"team": "edge"}},
    ]
    assert ct.inhibit_alerts(alerts, rules) == ["s1", "s2", "t3"]


def test_inhibit_alerts_missing_labels_defaults_to_empty() -> None:
    alerts = [
        {"fingerprint": "s", "severity": 3},
        {"fingerprint": "t", "severity": 1, "labels": {"k": "v"}},
    ]
    assert ct.inhibit_alerts(alerts, [{"source": {}, "target": {"k": "v"}}]) == ["s"]
    assert ct.inhibit_alerts(alerts, [{"source": {"k": "v"}, "target": {}}]) == ["s", "t"]


def test_inhibit_alerts_does_not_mutate_input() -> None:
    alerts, rules = _inhibit_fixture()
    snapshot = json.loads(json.dumps(alerts))
    rules_snapshot = json.loads(json.dumps(rules))
    ct.inhibit_alerts(alerts, rules)
    assert alerts == snapshot and rules == rules_snapshot


def test_inhibit_alerts_validation() -> None:
    base = [{"fingerprint": "a", "severity": 1}]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, "not-a-list")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, None)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, 42)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, [{"source": {}}])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, [{"target": {}}])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, [{"source": [], "target": {}}])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(base, [["not", "dict"]])  # type: ignore[list-item]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(None, [])  # type: ignore[arg-type]
    dups = [
        {"fingerprint": "a", "severity": 3},
        {"fingerprint": "a", "severity": 1},
    ]
    with pytest.raises(ValueError):
        ct.inhibit_alerts(dups, [])
    for bad in (
        [{"fingerprint": "", "severity": 1}],
        [{"fingerprint": "   ", "severity": 1}],
        [{"fingerprint": 1, "severity": 1}],
        [{"severity": 1}],
        [{"fingerprint": "a"}],
        [{"fingerprint": "a", "severity": True}],
        [{"fingerprint": "a", "severity": 1.0}],
        [{"fingerprint": "a", "severity": "1"}],
        [{"fingerprint": "a", "severity": 1, "labels": []}],
        ["not-a-dict"],
    ):
        with pytest.raises(ValueError):
            ct.inhibit_alerts(bad, [])  # type: ignore[arg-type]


def test_inhibit_alerts_no_rules_returns_sorted_fingerprints() -> None:
    alerts = [
        {"fingerprint": "z", "severity": 1},
        {"fingerprint": "a", "severity": 9},
        {"fingerprint": "m", "labels": {}, "severity": 5},
    ]
    assert ct.inhibit_alerts(alerts, []) == ["a", "m", "z"]
    assert ct.inhibit_alerts(alerts, ()) == ["a", "m", "z"]


def test_math_sanity() -> None:
    assert math.floor(0.9999999999999999) == 0
    assert Decimal("0.99") < Decimal(1)
