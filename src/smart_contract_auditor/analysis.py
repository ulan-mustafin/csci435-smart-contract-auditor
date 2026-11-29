from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
import csv
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import Any

from smart_contract_auditor.baseline import SLITHER_TYPES, baseline_findings
from smart_contract_auditor.dataset import Sample, solidity_band
from smart_contract_auditor.metrics import (
    calculate_metrics,
    calculate_metrics_by_type,
    false_alarm_rate,
    run_agreement,
)
from smart_contract_auditor.parser import ParseError, extract_findings, parse_findings

TYPES = ("reentrancy", "integer_overflow")
SLITHER = "Slither"
Row = dict[str, Any]


@dataclass(frozen=True)
class Answer:
    model: str
    prompt: str
    run: int
    contract_id: str
    found: frozenset[str]
    parse_failed: bool
    stop_reason: str | None = None
    format_ok: bool = True
    output_tokens: int = 0


def parse_answers(records: Iterable[dict[str, Any]]) -> list[Answer]:
    answers: list[Answer] = []
    for record in records:
        text = record["response"]
        try:
            found = frozenset(extract_findings(text))
            failed = False
        except ParseError:
            found = frozenset()
            failed = True

        try:
            parse_findings(text)
            format_ok = True
        except ParseError:
            format_ok = False

        answers.append(
            Answer(
                model=record["label"],
                prompt=record["prompt"],
                run=record["run"],
                contract_id=record["contract_id"],
                found=found,
                parse_failed=failed,
                stop_reason=record.get("stop_reason"),
                format_ok=format_ok,
                output_tokens=record.get("output_tokens", 0),
            )
        )
    return answers


def slither_answers(records: Iterable[dict[str, Any]]) -> list[Answer]:
    return [
        Answer(SLITHER, "-", 1, record["contract_id"], frozenset(baseline_findings(record)),
               not record["success"])
        for record in records
    ]


def _groups(answers: Iterable[Answer]) -> dict[tuple[str, str, int], dict[str, Answer]]:
    groups: dict[tuple[str, str, int], dict[str, Answer]] = defaultdict(dict)
    for answer in answers:
        groups[(answer.model, answer.prompt, answer.run)][answer.contract_id] = answer
    return groups


def _types_for(model: str) -> tuple[str, ...]:
    return tuple(sorted(SLITHER_TYPES)) if model == SLITHER else TYPES


def per_response_rows(samples: Sequence[Sample], answers: Iterable[Answer]) -> list[Row]:
    by_id = {sample.key: sample for sample in samples}
    rows = []
    for answer in answers:
        sample = by_id[answer.contract_id]
        rows.append({
            "model": answer.model, "prompt": answer.prompt, "run": answer.run,
            "contract_id": answer.contract_id, "origin": sample.origin,
            "solidity": solidity_band(sample),
            "expected": ";".join(sorted(sample.vulnerabilities)),
            "found": ";".join(sorted(answer.found)),
            "parse_failed": answer.parse_failed, "format_ok": answer.format_ok,
            "stop_reason": answer.stop_reason or "",
        })
    return rows


def metrics_rows(samples: Sequence[Sample], answers: Iterable[Answer]) -> list[Row]:
    rows = []
    for (model, prompt, run), group in sorted(_groups(answers).items()):
        types = _types_for(model)
        present = [s for s in samples if s.key in group]
        expected = {s.key: s.vulnerabilities & set(types) for s in present}
        safe = {s.key: s.vulnerabilities for s in present}
        found = {key: set(group[key].found) & set(types) for key in expected}
        secondary = {(s.key, label) for s in present for label in s.secondary}
        for labels, ignore in (("all", set()), ("primary", secondary)):
            scopes = {"overall": calculate_metrics(expected, found, ignore)}
            scopes.update(calculate_metrics_by_type(expected, found, types, ignore))
            for scope, metric in scopes.items():
                alarm_types = types if scope == "overall" else (scope,)
                rows.append({
                    "model": model, "prompt": prompt, "run": run, "labels": labels, "scope": scope,
                    "tp": metric.true_positives, "fp": metric.false_positives,
                    "fn": metric.false_negatives, "precision": metric.precision,
                    "recall": metric.recall, "f1": metric.f1,
                    "false_alarm": false_alarm_rate(safe, found, alarm_types),
                    "parse_failures": sum(answer.parse_failed for answer in group.values()),
                    "format_violations": sum(not answer.format_ok for answer in group.values()),
                })
    return rows


def twin_rows(samples: Sequence[Sample], answers: Iterable[Answer]) -> list[Row]:
    pairs: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        if sample.pair_id:
            pairs[sample.pair_id].append(sample)

    rows: list[Row] = []
    for (model, prompt, run), group in sorted(_groups(answers).items()):
        types = set(_types_for(model))
        for origin in ("all", "public", "local"):
            detected = 0
            flagged = 0
            same = 0
            correct = 0
            total = 0

            for members in pairs.values():
                vulnerable = next(s for s in members if s.vulnerabilities)
                safe = next(s for s in members if not s.vulnerabilities)
                wanted = (vulnerable.vulnerabilities - vulnerable.secondary) & types
                if not wanted or (origin != "all" and vulnerable.origin != origin):
                    continue
                if vulnerable.key not in group or safe.key not in group:
                    continue

                hit = wanted <= group[vulnerable.key].found
                alarm = bool(group[safe.key].found & types)
                total += 1
                detected += int(hit)
                flagged += int(alarm)
                same += int(bool(group[safe.key].found & wanted))
                correct += int(hit and not alarm)

            if total:
                rows.append({
                    "model": model,
                    "prompt": prompt,
                    "run": run,
                    "origin": origin,
                    "pairs": total,
                    "vulnerable_detected": detected / total,
                    "safe_twin_flagged": flagged / total,
                    "twin_flagged_same_bug": same / total,
                    "pair_correct": correct / total,
                })
    return rows


def version_rows(samples: Sequence[Sample], answers: Iterable[Answer]) -> list[Row]:
    variants: dict[str, list[Sample]] = defaultdict(list)
    for sample in samples:
        if sample.version_group:
            state = "vulnerable" if "integer_overflow" in sample.vulnerabilities else "safe"
            variants[f"{solidity_band(sample)} {state}"].append(sample)
    rows = []
    for (model, prompt, run), group in sorted(_groups(answers).items()):
        if "integer_overflow" not in _types_for(model):
            continue
        for variant, members in sorted(variants.items()):
            present = [s for s in members if s.key in group]
            if present:
                flagged = sum("integer_overflow" in group[s.key].found for s in present)
                rows.append({
                    "model": model, "prompt": prompt, "run": run, "variant": variant,
                    "contracts": len(present), "flagged": flagged / len(present),
                })
    return rows


def origin_rows(samples: Sequence[Sample], answers: Iterable[Answer]) -> list[Row]:
    rows = []
    for (model, prompt, run), group in sorted(_groups(answers).items()):
        types = set(_types_for(model))
        for origin in ("public", "local"):
            part = [s for s in samples if s.origin == origin and s.key in group]
            expected = {s.key: s.vulnerabilities & types for s in part}
            found = {s.key: set(group[s.key].found) & types for s in part}
            metric = calculate_metrics(expected, found)
            rows.append({
                "model": model, "prompt": prompt, "run": run, "origin": origin,
                "vulnerable": sum(bool(labels) for labels in expected.values()),
                "safe": sum(not s.vulnerabilities for s in part),
                "recall": metric.recall, "precision": metric.precision,
                "false_alarm": false_alarm_rate({s.key: s.vulnerabilities for s in part}, found),
            })
    return rows


def agreement_rows(answers: Iterable[Answer]) -> list[Row]:
    runs: dict[tuple[str, str], dict[int, dict[str, set[str]]]] = defaultdict(dict)
    failures: dict[tuple[str, str], int] = defaultdict(int)
    violations: dict[tuple[str, str], int] = defaultdict(int)
    refusals: dict[tuple[str, str], int] = defaultdict(int)
    tokens: dict[tuple[str, str], int] = defaultdict(int)
    for answer in answers:
        tokens[(answer.model, answer.prompt)] += answer.output_tokens
        runs[(answer.model, answer.prompt)].setdefault(answer.run, {})[answer.contract_id] = set(answer.found)
        failures[(answer.model, answer.prompt)] += answer.parse_failed
        violations[(answer.model, answer.prompt)] += not answer.format_ok
        refusals[(answer.model, answer.prompt)] += answer.stop_reason == "refusal"
    return [
        {
            "model": model, "prompt": prompt, "runs": len(per_run),
            "agreement": run_agreement(list(per_run.values())),
            "answers": sum(len(run) for run in per_run.values()),
            "parse_failures": failures[(model, prompt)],
            "format_violations": violations[(model, prompt)],
            "refusals": refusals[(model, prompt)],
            "mean_output_tokens": tokens[(model, prompt)] / sum(len(run) for run in per_run.values()),
        }
        for (model, prompt), per_run in sorted(runs.items())
    ]


def aggregate(rows: Iterable[Row], keys: Sequence[str], values: Sequence[str]) -> list[Row]:
    groups: dict[tuple, list[Row]] = defaultdict(list)
    for row in rows:
        groups[tuple(row[key] for key in keys)].append(row)
    result = []
    for group_key, members in groups.items():
        row: Row = dict(zip(keys, group_key))
        row["runs"] = len(members)
        for value in values:
            numbers = [member[value] for member in members]
            row[f"{value}_mean"] = mean(numbers)
            row[f"{value}_min"] = min(numbers)
            row[f"{value}_max"] = max(numbers)
        result.append(row)
    return result


def summarise(
    samples: Sequence[Sample], answers: list[Answer], slither: list[Answer] | None = None
) -> dict[str, list[Row]]:
    tools = answers + (slither or [])
    metric_rows = metrics_rows(samples, tools)
    twins = twin_rows(samples, tools)
    origins = origin_rows(samples, tools)
    versions = version_rows(samples, answers)
    return {
        "per_response": per_response_rows(samples, tools),
        "metrics_by_run": metric_rows,
        "metrics": aggregate(
            metric_rows, ("model", "prompt", "labels", "scope"),
            ("precision", "recall", "f1", "false_alarm", "parse_failures", "format_violations"),
        ),
        "twins": aggregate(
            twins, ("model", "prompt", "origin"),
            ("vulnerable_detected", "safe_twin_flagged", "twin_flagged_same_bug", "pair_correct"),
        ),
        "versions": aggregate(versions, ("model", "prompt", "variant"), ("flagged",)),
        "origin": aggregate(origins, ("model", "prompt", "origin"), ("recall", "precision", "false_alarm")),
        "agreement": agreement_rows(answers),
    }


def write_csv(path: Path, rows: list[Row]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for row in rows:
        fields.extend(key for key in row if key not in fields)
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _format(value) for key, value in row.items()})


def _format(value: Any) -> Any:
    return f"{value:.4f}" if isinstance(value, float) else value


def write_summary(tables: dict[str, list[Row]], out_dir: Path, log: Callable[[str], None] = print) -> None:
    for name, rows in tables.items():
        write_csv(out_dir / f"{name}.csv", rows)
        log(f"wrote {out_dir / f'{name}.csv'} ({len(rows)} rows)")
