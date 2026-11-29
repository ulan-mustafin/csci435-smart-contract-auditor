import csv
from pathlib import Path

import pytest

from smart_contract_auditor.analysis import (
    Answer,
    aggregate,
    agreement_rows,
    metrics_rows,
    parse_answers,
    slither_answers,
    summarise,
    twin_rows,
    version_rows,
    write_summary,
)
from smart_contract_auditor.dataset import Sample

SAMPLES = [
    Sample("bug.sol", "pragma solidity ^0.7.6;", {"reentrancy", "integer_overflow"}, origin="public",
           solc_version="0.7.6", pair_id="p", id="bug", secondary={"integer_overflow"}),
    Sample("fix.sol", "pragma solidity ^0.7.6;", set(), origin="public", solc_version="0.7.6",
           pair_id="p", id="fix"),
    Sample("old.sol", "x += 1;", {"integer_overflow"}, origin="local", solc_version="0.7.6",
           version_group="g", id="old"),
    Sample("new.sol", "x += 1;", set(), origin="local", solc_version="0.8.20", version_group="g", id="new"),
]


def answer(contract: str, found: set[str], run: int = 1, failed: bool = False) -> Answer:
    return Answer("M", "zero_shot", run, contract, frozenset(found), failed)


def test_parse_answers_marks_failures() -> None:
    records = [
        {"label": "M", "prompt": "p", "run": 1, "contract_id": "bug",
         "response": '{"vulnerabilities": [{"type": "reentrancy"}]}', "stop_reason": "end_turn"},
        {"label": "M", "prompt": "p", "run": 1, "contract_id": "fix", "response": "", "stop_reason": "refusal"},
        {"label": "M", "prompt": "p", "run": 1, "contract_id": "old",
         "response": 'Analysis first.\n{"vulnerabilities": [{"type": "overflow"}]}', "stop_reason": "end_turn"},
    ]
    parsed = parse_answers(records)
    assert parsed[0].found == {"reentrancy"}
    assert not parsed[0].parse_failed
    assert parsed[0].format_ok

    assert parsed[1].found == frozenset()
    assert parsed[1].parse_failed
    assert parsed[1].stop_reason == "refusal"

    assert parsed[2].found == {"integer_overflow"}
    assert not parsed[2].parse_failed
    assert not parsed[2].format_ok


def test_metrics_all_and_primary_labels() -> None:
    answers = [answer("bug", {"reentrancy"}), answer("fix", set()), answer("old", {"integer_overflow"}),
               answer("new", {"integer_overflow"})]
    rows = {(row["labels"], row["scope"]): row for row in metrics_rows(SAMPLES, answers)}

    assert rows[("all", "overall")]["recall"] == pytest.approx(2 / 3)
    assert rows[("primary", "overall")]["recall"] == 1.0
    assert rows[("all", "integer_overflow")]["false_alarm"] == 0.5
    assert rows[("all", "reentrancy")]["false_alarm"] == 0.0


def test_slither_is_scored_on_reentrancy_only() -> None:
    records = [{"contract_id": key, "success": True, "detectors": [["reentrancy-eth", "High", "Medium"]] if key == "bug" else []}
               for key in ("bug", "fix", "old", "new")]
    rows = metrics_rows(SAMPLES, slither_answers(records))

    assert {row["scope"] for row in rows} == {"overall", "reentrancy"}
    overall = next(row for row in rows if row["scope"] == "overall" and row["labels"] == "all")
    assert (overall["precision"], overall["recall"]) == (1.0, 1.0)


def test_twin_rows() -> None:
    rows = twin_rows(SAMPLES, [answer("bug", {"reentrancy"}), answer("fix", {"integer_overflow"})])
    row = next(row for row in rows if row["origin"] == "all")

    assert row["pairs"] == 1
    assert row["vulnerable_detected"] == 1.0
    assert row["safe_twin_flagged"] == 1.0
    assert row["pair_correct"] == 0.0
    assert row["twin_flagged_same_bug"] == 0.0
    assert not [r for r in rows if r["origin"] == "local"]


def test_version_rows() -> None:
    rows = version_rows(SAMPLES, [answer("old", {"integer_overflow"}), answer("new", set())])

    assert {row["variant"]: row["flagged"] for row in rows} == {"pre-0.8 vulnerable": 1.0, "0.8-checked safe": 0.0}


def test_agreement_and_aggregate() -> None:
    answers = [answer("bug", {"reentrancy"}, run=1), answer("bug", set(), run=2, failed=True)]
    assert agreement_rows(answers) == [
        {"model": "M", "prompt": "zero_shot", "runs": 2, "agreement": 0.0, "answers": 2,
         "parse_failures": 1, "format_violations": 0, "refusals": 0, "mean_output_tokens": 0.0}
    ]
    summary = aggregate([{"k": "a", "v": 0.2}, {"k": "a", "v": 0.6}], ("k",), ("v",))
    assert summary == [{"k": "a", "runs": 2, "v_mean": 0.4, "v_min": 0.2, "v_max": 0.6}]


def test_summary_files(tmp_path: Path) -> None:
    answers = [answer(sample.key, set(sample.vulnerabilities), run=run) for sample in SAMPLES for run in (1, 2)]
    write_summary(summarise(SAMPLES, answers), tmp_path, log=lambda _: None)

    with (tmp_path / "metrics.csv").open(encoding="utf-8") as stream:
        overall = [row for row in csv.DictReader(stream) if row["scope"] == "overall" and row["labels"] == "all"]
    assert overall[0]["recall_mean"] == "1.0000" and overall[0]["runs"] == "2"
    assert {path.name for path in tmp_path.iterdir()} >= {
        "per_response.csv", "metrics.csv", "twins.csv", "versions.csv", "origin.csv", "agreement.csv"
    }
