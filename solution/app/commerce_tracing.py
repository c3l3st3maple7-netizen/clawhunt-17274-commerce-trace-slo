"""Reference solution for Harbor task #17274.

电商交易链路追踪与告警可观测性：W3C traceparent、Span 树与关键路径、
SLO 错误预算、确定性采样与告警去重抑制。

Pure in-memory data structures, Python 3.12 standard library only, no network,
no clock and no random source.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from typing import Any

BURN_FAST: float = 14.4
BURN_SLOW: float = 1.0
TWO_POW_32 = 1 << 32

_VERSION_RE = re.compile(r"[0-9a-f]{2}")
_TRACE_RE = re.compile(r"[0-9a-f]{32}")
_SPAN_RE = re.compile(r"[0-9a-f]{16}")
ZERO_TRACE = "0" * 32
ZERO_SPAN = "0" * 16


class TracingError(Exception):
    """Base exception for the tracing observability module."""


class InvalidTraceparent(TracingError):
    """Raised when a traceparent header or one of its fields is malformed."""

    def __init__(self, reason: str) -> None:
        self.reason = reason
        super().__init__(f"invalid traceparent: {reason}")


class InvalidSpan(TracingError):
    pass


class DuplicateSpan(TracingError):
    pass


class EmptyTrace(TracingError):
    pass


class MultipleRoots(TracingError):
    pass


class OrphanSpan(TracingError):
    pass


class CycleDetected(TracingError):
    pass


@dataclass(frozen=True)
class Trace:
    root_id: str
    spans: dict[str, dict[str, Any]]
    duration_ms: float


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_finite_number(value: Any) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return math.isfinite(float(value))


def _is_lower_hex(value: Any, pattern: re.Pattern[str]) -> bool:
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _to_float(value: Any) -> float:
    return float(value)


def _validate_fields(version: Any, trace_id: Any, parent_id: Any, flags: Any) -> None:
    if not _is_lower_hex(version, _VERSION_RE) or version == "ff":
        raise InvalidTraceparent("invalid_version")
    if not _is_lower_hex(trace_id, _TRACE_RE) or trace_id == ZERO_TRACE:
        raise InvalidTraceparent("invalid_trace_id")
    if not _is_lower_hex(parent_id, _SPAN_RE) or parent_id == ZERO_SPAN:
        raise InvalidTraceparent("invalid_parent_id")
    if not _is_lower_hex(flags, _VERSION_RE):
        raise InvalidTraceparent("invalid_flags")


def parse_traceparent(header: str) -> dict[str, Any]:
    if not isinstance(header, str):
        raise InvalidTraceparent("not_str")
    if header == "":
        raise InvalidTraceparent("empty")
    if any(ch.isspace() for ch in header):
        raise InvalidTraceparent("whitespace")
    parts = header.split("-")
    if len(parts) < 4:
        raise InvalidTraceparent("too_few_parts")
    version, trace_id, parent_id, flags = parts[0], parts[1], parts[2], parts[3]
    _validate_fields(version, trace_id, parent_id, flags)
    if version == "00" and len(parts) != 4:
        raise InvalidTraceparent("version_00_extra_fields")
    if len(parts) > 4 and any(part == "" for part in parts[4:]):
        raise InvalidTraceparent("empty_extension")
    return {
        "version": version,
        "trace_id": trace_id,
        "parent_id": parent_id,
        "flags": flags,
        "sampled": (int(flags, 16) & 0x01) == 0x01,
    }


def format_traceparent(version: str, trace_id: str, parent_id: str, flags: str) -> str:
    _validate_fields(version, trace_id, parent_id, flags)
    return f"{version}-{trace_id}-{parent_id}-{flags}"


def child_traceparent(header: str, new_span_id: str, sampled: bool | None = None) -> str:
    parsed = parse_traceparent(header)
    if not _is_lower_hex(new_span_id, _SPAN_RE) or new_span_id == ZERO_SPAN:
        raise InvalidTraceparent("invalid_span_id")
    if sampled is not None and not isinstance(sampled, bool):
        raise InvalidTraceparent("invalid_sampled")
    flags = parsed["flags"]
    if sampled is not None:
        bits = int(flags, 16)
        if sampled:
            bits |= 0x01
        else:
            bits &= ~0x01
        flags = f"{bits:02x}"
    return f"{parsed['version']}-{parsed['trace_id']}-{new_span_id}-{flags}"


def _span_duration(span: dict[str, Any]) -> float:
    return float(span["end_ms"]) - float(span["start_ms"])


def _cycle_members(by_id: dict[str, dict[str, Any]]) -> set[str]:
    members: set[str] = set()
    for start in sorted(by_id):
        seen: set[str] = set()
        cur: str | None = start
        while cur is not None and cur not in seen:
            seen.add(cur)
            cur = by_id[cur]["parent_id"]
        if cur is not None:
            node: str = cur
            while node not in members:
                members.add(node)
                parent: str | None = by_id[node]["parent_id"]
                if parent is None or parent == cur:
                    break
                node = parent
    return members


def build_trace(spans: list[dict[str, Any]]) -> Trace:
    if not isinstance(spans, (list, tuple)):
        raise InvalidSpan("spans must be a list or tuple")
    if len(spans) == 0:
        raise EmptyTrace("spans must not be empty")
    normalized: list[dict[str, Any]] = []
    for raw in spans:
        if not isinstance(raw, dict):
            raise InvalidSpan("each span must be a dict")
        span_id = raw.get("span_id")
        if not isinstance(span_id, str) or span_id.strip() == "":
            raise InvalidSpan("span_id must be a non-empty string")
        start_ms = raw.get("start_ms")
        end_ms = raw.get("end_ms")
        if not _is_finite_number(start_ms) or not _is_finite_number(end_ms):
            raise InvalidSpan(f"span {span_id} has invalid timestamps")
        start_f, end_f = _to_float(start_ms), _to_float(end_ms)
        if end_f < start_f:
            raise InvalidSpan(f"span {span_id} end_ms < start_ms")
        parent_id = raw.get("parent_id")
        if parent_id is not None and (not isinstance(parent_id, str) or parent_id.strip() == ""):
            raise InvalidSpan(f"span {span_id} has invalid parent_id")
        span = dict(raw)
        span["span_id"] = span_id
        span["parent_id"] = parent_id
        span["start_ms"] = start_f
        span["end_ms"] = end_f
        normalized.append(span)
    by_id: dict[str, dict[str, Any]] = {}
    for span in normalized:
        span_id = span["span_id"]
        if span_id in by_id:
            raise DuplicateSpan(span_id)
        by_id[span_id] = span
    for span in by_id.values():
        parent_id = span["parent_id"]
        if parent_id is not None and parent_id not in by_id:
            raise OrphanSpan(str(parent_id))
    roots = [span_id for span_id, span in by_id.items() if span["parent_id"] is None]
    if len(roots) > 1:
        raise MultipleRoots(", ".join(sorted(roots)))
    cycle_members = _cycle_members(by_id)
    if cycle_members:
        raise CycleDetected(min(cycle_members))
    if not roots:
        raise CycleDetected(min(by_id))
    root = by_id[roots[0]]
    return Trace(root_id=roots[0], spans=by_id, duration_ms=_span_duration(root))


def _children_map(trace: Trace) -> dict[str, list[str]]:
    children: dict[str, list[str]] = {span_id: [] for span_id in trace.spans}
    for span_id, span in trace.spans.items():
        parent_id = span["parent_id"]
        if parent_id is not None:
            children[str(parent_id)].append(span_id)
    return children


def critical_path(spans: list[dict[str, Any]]) -> list[str]:
    trace = build_trace(spans)
    children = _children_map(trace)
    path = [trace.root_id]
    current = trace.root_id
    while children[current]:
        current = min(children[current], key=lambda c: (-_span_duration(trace.spans[c]), c))
        path.append(current)
    return path


def self_time_by_span(spans: list[dict[str, Any]]) -> dict[str, float]:
    trace = build_trace(spans)
    children = _children_map(trace)
    out: dict[str, float] = {}
    for span_id, span in trace.spans.items():
        child_total = sum(_span_duration(trace.spans[c]) for c in children[span_id])
        out[span_id] = max(0.0, _span_duration(span) - child_total)
    return out


def slo_report(total_events: int, bad_events: int, target: float = 0.99) -> dict[str, Any]:
    if not _is_int(total_events) or not _is_int(bad_events):
        raise ValueError("event counts must be integers")
    if total_events < 0 or bad_events < 0 or bad_events > total_events:
        raise ValueError("invalid event counts")
    if not _is_finite_number(target):
        raise ValueError("target must be a finite number")
    target_dec = Decimal(str(target))
    if not (Decimal(0) < target_dec < Decimal(1)):
        raise ValueError("target must be in (0, 1)")
    if total_events == 0:
        return {
            "total_events": 0,
            "bad_events": 0,
            "error_budget": 0.0,
            "allowed_bad": 0,
            "budget_consumed_pct": 0.0,
            "burn_rate": 0.0,
            "within_budget": True,
        }
    tolerance = Decimal(1) - target_dec
    budget_dec = Decimal(total_events) * tolerance
    allowed_bad = int(budget_dec.to_integral_value(rounding=ROUND_FLOOR))
    burn_dec = (Decimal(bad_events) / Decimal(total_events)) / tolerance
    consumed_dec = Decimal(bad_events) / budget_dec * Decimal(100)
    return {
        "total_events": total_events,
        "bad_events": bad_events,
        "error_budget": float(budget_dec),
        "allowed_bad": allowed_bad,
        "budget_consumed_pct": float(consumed_dec),
        "burn_rate": float(burn_dec),
        "within_budget": bad_events <= allowed_bad,
    }


def burn_alerts(burn_rate: float, fast: float = BURN_FAST, slow: float = BURN_SLOW) -> list[str]:
    if not _is_finite_number(burn_rate) or not _is_finite_number(fast) or not _is_finite_number(slow):
        raise ValueError("burn_rate, fast and slow must be finite numbers")
    if burn_rate < 0 or fast <= 0 or slow <= 0 or fast < slow:
        raise ValueError("invalid burn-rate thresholds")
    if burn_rate >= fast:
        return ["page"]
    if burn_rate >= slow:
        return ["ticket"]
    return []


def should_sample(trace_id: str, rate: float = 0.1, error: bool = False,
                  keep_errors: bool = True) -> bool:
    if not _is_lower_hex(trace_id, _TRACE_RE):
        raise ValueError("trace_id must be 32 lowercase hex characters")
    if not _is_finite_number(rate) or not (0.0 <= rate <= 1.0):
        raise ValueError("rate must be in [0, 1]")
    if error and keep_errors:
        return True
    value = int(trace_id[-8:], 16)
    return value / TWO_POW_32 < rate


def dedupe_alerts(alerts: list[dict[str, Any]],
                  dedupe_window_sec: float = 300.0) -> list[dict[str, Any]]:
    if not isinstance(alerts, (list, tuple)):
        raise ValueError("alerts must be a list or tuple")
    if not _is_finite_number(dedupe_window_sec) or dedupe_window_sec < 0:
        raise ValueError("dedupe_window_sec must be a non-negative finite number")
    validated: list[tuple[float, str, dict[str, Any]]] = []
    for alert in alerts:
        if not isinstance(alert, dict):
            raise ValueError("each alert must be a dict")
        fingerprint = alert.get("fingerprint")
        if not isinstance(fingerprint, str) or fingerprint.strip() == "":
            raise ValueError("alert fingerprint must be a non-empty string")
        at = alert.get("at")
        if not _is_finite_number(at):
            raise ValueError("alert at must be a finite number")
        validated.append((_to_float(at), fingerprint, alert))
    validated.sort(key=lambda item: (item[0], item[1]))
    kept: list[dict[str, Any]] = []
    last_kept: dict[str, float] = {}
    for at, fingerprint, alert in validated:
        previous = last_kept.get(fingerprint)
        if previous is not None and at - previous < dedupe_window_sec:
            continue
        kept.append(alert)
        last_kept[fingerprint] = at
    return kept


def _matches(labels: dict[str, Any], selector: dict[str, Any]) -> bool:
    return all(key in labels and labels[key] == value for key, value in selector.items())


def _validate_alerts(alerts: Any) -> list[dict[str, Any]]:
    if not isinstance(alerts, (list, tuple)):
        raise ValueError("alerts must be a list or tuple")
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for alert in alerts:
        if not isinstance(alert, dict):
            raise ValueError("each alert must be a dict")
        fingerprint = alert.get("fingerprint")
        if not isinstance(fingerprint, str) or fingerprint.strip() == "":
            raise ValueError("alert fingerprint must be a non-empty string")
        if fingerprint in seen:
            raise ValueError(f"duplicate fingerprint: {fingerprint}")
        seen.add(fingerprint)
        if not isinstance(alert.get("labels", {}), dict):
            raise ValueError("alert labels must be a dict")
        if not _is_int(alert.get("severity")):
            raise ValueError("alert severity must be an integer")
        out.append(alert)
    return out


def _validate_rules(rules: Any) -> list[dict[str, Any]]:
    if not isinstance(rules, (list, tuple)):
        raise ValueError("rules must be a list or tuple")
    out: list[dict[str, Any]] = []
    for rule in rules:
        if not isinstance(rule, dict):
            raise ValueError("each rule must be a dict")
        if not isinstance(rule.get("source"), dict) or not isinstance(rule.get("target"), dict):
            raise ValueError("rule source and target must be dicts")
        out.append(rule)
    return out


def inhibit_alerts(alerts: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[str]:
    validated = _validate_alerts(alerts)
    valid_rules = _validate_rules(rules)
    alive: dict[str, dict[str, Any]] = {str(a["fingerprint"]): a for a in validated}
    changed = True
    while changed:
        changed = False
        for target_fp in sorted(alive):
            target = alive[target_fp]
            target_labels = target.get("labels", {})
            target_severity = target["severity"]
            inhibited = any(
                source_fp != target_fp
                and source["severity"] > target_severity
                and any(
                    _matches(source.get("labels", {}), rule["source"])
                    and _matches(target_labels, rule["target"])
                    for rule in valid_rules
                )
                for source_fp, source in alive.items()
            )
            if inhibited:
                del alive[target_fp]
                changed = True
                break
    return sorted(alive)
