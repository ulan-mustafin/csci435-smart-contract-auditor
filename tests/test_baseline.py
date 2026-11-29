import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from smart_contract_auditor import baseline
from smart_contract_auditor.baseline import baseline_findings, load_baseline, run_slither
from smart_contract_auditor.dataset import Sample

SAMPLE = Sample("contracts/a.sol", "", {"reentrancy"}, solc_version="0.8.20", id="a")


def fake_slither(stdout: str, calls: list):
    def run(command, **options):
        calls.append((command, options["env"]["SOLC_VERSION"]))
        return SimpleNamespace(stdout=stdout, stderr="compile error", returncode=255)
    return run


def test_run_slither_records_detectors(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    output = {"success": True, "error": None, "results": {"detectors": [
        {"check": "reentrancy-eth", "impact": "High", "confidence": "Medium"},
        {"check": "solc-version", "impact": "Informational", "confidence": "High"},
    ]}}
    calls: list = []
    monkeypatch.setattr(subprocess, "run", fake_slither(json.dumps(output), calls))

    record = run_slither(SAMPLE, tmp_path, "slither")

    assert calls[0][1] == "0.8.20"
    assert record["success"] is True and record["contract_id"] == "a"
    assert baseline_findings(record) == {"reentrancy"}


def test_failed_compilation_is_recorded(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(subprocess, "run", fake_slither("not json", []))

    record = run_slither(SAMPLE, tmp_path, "slither")

    assert record["success"] is False and "compile error" in record["error"]
    assert baseline_findings(record) == set()


@pytest.mark.parametrize("check", ["reentrancy-benign", "reentrancy-events", "reentrancy-unlimited-gas"])
def test_informational_reentrancy_detectors_are_not_counted(check: str) -> None:
    assert baseline_findings({"detectors": [[check, "Low", "Medium"]]}) == set()


def test_repository_slither_results_cover_the_dataset() -> None:
    root = Path(__file__).resolve().parents[1]
    path = root / "results/raw/slither.jsonl"
    if not path.exists():
        pytest.skip("Slither results not generated yet")
    labels = json.loads((root / "data/raw/labels.json").read_text(encoding="utf-8"))
    records = load_baseline(path)
    assert {record["contract_id"] for record in records} == {entry["id"] for entry in labels}
    assert all(record["success"] or record["detectors"] == [] for record in records)
    assert baseline.SLITHER_TYPES == {"reentrancy"}
