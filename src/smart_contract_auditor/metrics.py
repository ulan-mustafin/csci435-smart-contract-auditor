from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Metrics:
    true_positives: int
    false_positives: int
    false_negatives: int
    precision: float
    recall: float

    @property
    def f1(self) -> float:
        total = self.precision + self.recall
        return 2 * self.precision * self.recall / total if total else 0.0


def calculate_metrics(
    expected: Mapping[str, set[str]],
    findings: Mapping[str, set[str]],
    ignore: Collection[tuple[str, str]] = (),
) -> Metrics:
    ignored = set(ignore)
    expected_pairs = {
        (contract, vulnerability)
        for contract, vulnerabilities in expected.items()
        for vulnerability in vulnerabilities
    } - ignored
    finding_pairs = {
        (contract, vulnerability)
        for contract, vulnerabilities in findings.items()
        for vulnerability in vulnerabilities
    } - ignored

    true_positives = len(expected_pairs & finding_pairs)
    false_positives = len(finding_pairs - expected_pairs)
    false_negatives = len(expected_pairs - finding_pairs)
    precision = true_positives / (true_positives + false_positives) if finding_pairs else 0.0
    recall = true_positives / (true_positives + false_negatives) if expected_pairs else 0.0

    return Metrics(
        true_positives=true_positives,
        false_positives=false_positives,
        false_negatives=false_negatives,
        precision=precision,
        recall=recall,
    )


def calculate_metrics_by_type(
    expected: Mapping[str, set[str]],
    findings: Mapping[str, set[str]],
    vulnerability_types: Iterable[str],
    ignore: Collection[tuple[str, str]] = (),
) -> dict[str, Metrics]:
    return {
        vulnerability: calculate_metrics(
            {contract: labels & {vulnerability} for contract, labels in expected.items()},
            {contract: labels & {vulnerability} for contract, labels in findings.items()},
            ignore,
        )
        for vulnerability in vulnerability_types
    }


def false_alarm_rate(
    expected: Mapping[str, set[str]],
    findings: Mapping[str, set[str]],
    types: Collection[str] | None = None,
) -> float:
    safe = [contract for contract, labels in expected.items() if not labels]
    if not safe:
        return 0.0
    alarms = sum(
        bool(findings.get(contract, set()) & set(types)) if types is not None
        else bool(findings.get(contract, set()))
        for contract in safe
    )
    return alarms / len(safe)


def run_agreement(runs: Sequence[Mapping[str, set[str]]]) -> float:
    if not runs:
        return 0.0
    contracts = set().union(*(run.keys() for run in runs))
    if not contracts:
        return 0.0
    same = sum(
        len({frozenset(run.get(contract, set())) for run in runs}) == 1 for contract in contracts
    )
    return same / len(contracts)
