from smart_contract_auditor.metrics import (
    calculate_metrics,
    calculate_metrics_by_type,
    false_alarm_rate,
    run_agreement,
)


def test_calculate_metrics_for_partial_findings() -> None:
    expected = {
        "reentrancy.sol": {"reentrancy"},
        "overflow.sol": {"integer_overflow"},
    }
    findings = {
        "reentrancy.sol": {"reentrancy", "integer_overflow"},
    }

    result = calculate_metrics(expected, findings)

    assert result.true_positives == 1
    assert result.false_positives == 1
    assert result.false_negatives == 1
    assert result.precision == 0.5
    assert result.recall == 0.5


def test_calculate_metrics_for_no_findings() -> None:
    result = calculate_metrics({"reentrancy.sol": {"reentrancy"}}, {})

    assert result.precision == 0.0
    assert result.recall == 0.0


def test_calculate_metrics_by_type() -> None:
    expected = {
        "reentrancy.sol": {"reentrancy"},
        "overflow.sol": {"integer_overflow"},
        "safe.sol": set(),
    }
    findings = {
        "reentrancy.sol": {"reentrancy"},
        "safe.sol": {"integer_overflow"},
    }

    result = calculate_metrics_by_type(expected, findings, ["reentrancy", "integer_overflow"])

    assert result["reentrancy"].precision == 1.0
    assert result["reentrancy"].recall == 1.0
    assert result["integer_overflow"].true_positives == 0
    assert result["integer_overflow"].false_positives == 1
    assert result["integer_overflow"].false_negatives == 1


def test_ignored_pairs_count_neither_way() -> None:
    expected = {"a.sol": {"reentrancy", "integer_overflow"}}
    findings = {"a.sol": {"reentrancy"}}

    strict = calculate_metrics(expected, findings)
    lenient = calculate_metrics(expected, findings, ignore={("a.sol", "integer_overflow")})

    assert (strict.recall, lenient.recall) == (0.5, 1.0)


def test_f1() -> None:
    result = calculate_metrics({"a.sol": {"reentrancy"}, "b.sol": {"reentrancy"}}, {"a.sol": {"reentrancy"}})
    assert result.f1 == 2 * 1.0 * 0.5 / 1.5


def test_false_alarm_rate_counts_safe_contracts_only() -> None:
    expected = {"bug.sol": {"reentrancy"}, "safe1.sol": set(), "safe2.sol": set()}
    findings = {"bug.sol": {"reentrancy"}, "safe1.sol": {"integer_overflow"}}

    assert false_alarm_rate(expected, findings) == 0.5
    assert false_alarm_rate(expected, findings, types={"reentrancy"}) == 0.0
    assert false_alarm_rate({"bug.sol": {"reentrancy"}}, findings) == 0.0


def test_run_agreement() -> None:
    run1 = {"a.sol": {"reentrancy"}, "b.sol": set()}
    run2 = {"a.sol": {"reentrancy"}, "b.sol": {"integer_overflow"}}

    assert run_agreement([run1, run1]) == 1.0
    assert run_agreement([run1, run2]) == 0.5
    assert run_agreement([]) == 0.0
