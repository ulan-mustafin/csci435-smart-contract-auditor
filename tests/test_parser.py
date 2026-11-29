import pytest

from smart_contract_auditor.parser import ParseError, extract_findings, normalise_type, parse_findings


def test_parse_synonyms_and_ignore_unrelated_findings() -> None:
    result = parse_findings(
        '{"vulnerabilities": [{"type": "underflow"}, {"type": "OVERFLOW"}, '
        '{"type": "access_control"}]}'
    )
    assert result == {"integer_overflow"}


@pytest.mark.parametrize(
    "name, expected",
    [
        ("reentrancy", "reentrancy"),
        ("Re-entrancy", "reentrancy"),
        ("cross-function reentrancy", "reentrancy"),
        ("integer overflow/underflow", "integer_overflow"),
        ("Integer_Underflow", "integer_overflow"),
        ("arithmetic", "integer_overflow"),
        ("denial of service", None),
    ],
)
def test_normalise_type(name: str, expected: str | None) -> None:
    assert normalise_type(name) == expected


def test_parse_answer_in_code_fence() -> None:
    response = '```json\n{"vulnerabilities": [{"type": "reentrancy"}]}\n```'
    assert parse_findings(response) == {"reentrancy"}


def test_reasoning_field_is_allowed() -> None:
    response = '{"reasoning": "call before update", "vulnerabilities": []}'
    assert parse_findings(response) == set()


@pytest.mark.parametrize(
    "response",
    [
        '{"vulnerabilities": "none"}',
        "[]",
        '{"vulnerabilities": [3]}',
        "",
        'Here is my answer: {"vulnerabilities": []}',
    ],
)
def test_parse_rejects_invalid_shapes(response: str) -> None:
    with pytest.raises(ParseError):
        parse_findings(response)


def test_extract_uses_last_json_object_after_prose() -> None:
    response = (
        "Analysis: withdraw updates state first.\n"
        '{"vulnerabilities": [{"type": "reentrancy"}]}\n'
        'Final answer: {"vulnerabilities": []}'
    )
    assert extract_findings(response) == set()
    with pytest.raises(ParseError):
        parse_findings(response)


def test_extract_ignores_code_braces_and_fails_without_json() -> None:
    assert extract_findings('function f() { x = 1; }\n{"vulnerabilities": [{"type": "arithmetic"}]}') == {"integer_overflow"}
    with pytest.raises(ParseError):
        extract_findings("No issues found in function f() { x = 1; }")
