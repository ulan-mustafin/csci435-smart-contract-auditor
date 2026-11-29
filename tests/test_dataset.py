from collections import Counter
import json
from pathlib import Path
import re

import pytest

from smart_contract_auditor.dataset import Sample, load_dataset, solidity_band
from smart_contract_auditor.preprocess import clean_source

ROOT = Path(__file__).resolve().parents[1]

HINT_WORDS = re.compile(r"reentr|overflow|underflow|vulnerab|safe|secure|exploit|attack|bug", re.I)


def repository_samples() -> list[Sample]:
    return load_dataset(ROOT / "data/raw/labels.json", ROOT)


def test_repository_dataset_size_and_balance() -> None:
    samples = repository_samples()
    counts = Counter(label for sample in samples for label in sample.vulnerabilities)

    assert len(samples) == 50
    assert sum(not sample.vulnerabilities for sample in samples) >= 15
    assert counts["reentrancy"] >= 10 and counts["integer_overflow"] >= 10
    assert {sample.origin for sample in samples} == {"local", "public"}
    assert all(sample.id and sample.source and sample.license for sample in samples)


def test_solc_version_satisfies_pragma() -> None:
    for sample in repository_samples():
        pragma = re.search(r"pragma solidity\s+(\^?)(\d+)\.(\d+)\.(\d+)", sample.source_code)
        assert pragma, sample.contract
        caret, major, minor, patch = pragma.group(1), *map(int, pragma.groups()[1:])
        declared = tuple(map(int, sample.solc_version.split(".")))
        if caret:
            assert declared[:2] == (major, minor) and declared[2] >= patch, sample.contract
        else:
            assert declared == (major, minor, patch), sample.contract


def test_pairs_have_one_vulnerable_and_one_safe_member() -> None:
    pairs: dict[str, list[Sample]] = {}
    for sample in repository_samples():
        if sample.pair_id:
            pairs.setdefault(sample.pair_id, []).append(sample)
    assert len(pairs) >= 15
    for pair in pairs.values():
        assert sorted(bool(sample.vulnerabilities) for sample in pair) == [False, True]


def test_version_groups_cover_every_solidity_band() -> None:
    groups: dict[str, set[str]] = {}
    for sample in repository_samples():
        if sample.version_group:
            groups.setdefault(sample.version_group, set()).add(solidity_band(sample))
    assert len(groups) >= 3
    assert all(bands == {"pre-0.8", "0.8-checked", "0.8-unchecked"} for bands in groups.values())


def test_contract_names_do_not_give_the_answer_away() -> None:
    for sample in repository_samples():
        names = re.findall(r"\b(?:contract|library|interface)\s+(\w+)", clean_source(sample.source_code))
        leaking = [name for name in names if HINT_WORDS.search(name) and name != "SafeMath"]
        assert not leaking, (sample.contract, leaking)


def test_solidity_band() -> None:
    def band(version: str, code: str = "") -> str:
        return solidity_band(Sample("c.sol", code, set(), solc_version=version))

    assert band("0.4.25") == "pre-0.8"
    assert band("0.8.20", "x += 1;") == "0.8-checked"
    assert band("0.8.20", "unchecked { x += 1; }") == "0.8-unchecked"
    assert solidity_band(Sample("c.sol", "", set())) == "unknown"


def test_metadata_fields_are_optional(tmp_path: Path) -> None:
    (tmp_path / "contract.sol").write_text("contract Example {}", encoding="utf-8")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([{"contract": "contract.sol", "vulnerabilities": []}]), encoding="utf-8")

    sample = load_dataset(labels, tmp_path)[0]

    assert (sample.origin, sample.solc_version, sample.pair_id, sample.version_group) == (None,) * 4
    assert sample.key == "contract.sol" and sample.secondary == set()


@pytest.mark.parametrize(
    "entries",
    [
        [{"contract": "contract.sol", "vulnerabilities": ["unknown"]}],
        [{"contract": "missing.sol", "vulnerabilities": []}],
        [{"contract": "../outside.sol", "vulnerabilities": []}],
        [{"contract": "contract.sol", "vulnerabilities": []}] * 2,
        [{"contract": "contract.sol", "vulnerabilities": [], "origin": "github"}],
        [{"contract": "contract.sol", "vulnerabilities": [], "solc_version": "^0.8"}],
        [{"contract": "contract.sol", "vulnerabilities": [], "pair_id": "lonely"}],
        [{"contract": "contract.sol", "vulnerabilities": [], "secondary": ["reentrancy"]}],
        [{"contract": "contract.sol", "vulnerabilities": [], "version_group": ""}],
    ],
)
def test_reject_invalid_labels(tmp_path: Path, entries: list[dict]) -> None:
    (tmp_path / "contract.sol").write_text("contract Example {}", encoding="utf-8")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps(entries), encoding="utf-8")

    with pytest.raises(ValueError):
        load_dataset(labels, tmp_path)


def test_reject_duplicate_ids(tmp_path: Path) -> None:
    for name in ("a.sol", "b.sol"):
        (tmp_path / name).write_text("contract Example {}", encoding="utf-8")
    labels = tmp_path / "labels.json"
    labels.write_text(json.dumps([
        {"id": "same", "contract": "a.sol", "vulnerabilities": []},
        {"id": "same", "contract": "b.sol", "vulnerabilities": []},
    ]), encoding="utf-8")

    with pytest.raises(ValueError):
        load_dataset(labels, tmp_path)
