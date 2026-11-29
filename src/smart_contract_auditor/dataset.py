from collections import Counter
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

VULNERABILITY_TYPES = frozenset({"reentrancy", "integer_overflow"})
ORIGINS = frozenset({"local", "public"})
_VERSION = re.compile(r"\d+\.\d+\.\d+")


@dataclass(frozen=True)
class Sample:
    contract: str
    source_code: str
    vulnerabilities: set[str]
    origin: str | None = None
    solc_version: str | None = None
    pair_id: str | None = None
    id: str = ""
    secondary: set[str] = field(default_factory=set)
    version_group: str | None = None
    source: str | None = None
    license: str | None = None

    @property
    def key(self) -> str:
        return self.id or self.contract


def _optional_text(entry: dict, name: str, contract: str) -> str | None:
    value = entry.get(name)
    if value is not None and (not isinstance(value, str) or not value):
        raise ValueError(f"Invalid {name} for {contract}: {value!r}")
    return value


def load_dataset(labels_path: Path, root: Path) -> list[Sample]:
    labels = json.loads(labels_path.read_text(encoding="utf-8"))
    if not isinstance(labels, list):
        raise ValueError("Labels must be a list of contracts")

    samples: list[Sample] = []
    seen: set[str] = set()
    seen_ids: set[str] = set()
    for entry in labels:
        if not isinstance(entry, dict):
            raise ValueError("Each label must be an object")
        contract = entry.get("contract")
        vulnerabilities = entry.get("vulnerabilities")
        if not isinstance(contract, str) or not contract or contract in seen:
            raise ValueError(f"Invalid or duplicate contract: {contract!r}")
        if not isinstance(vulnerabilities, list) or any(
            not isinstance(label, str) or label not in VULNERABILITY_TYPES
            for label in vulnerabilities
        ):
            raise ValueError(f"Invalid vulnerabilities for {contract}")
        secondary = entry.get("secondary", [])
        if not isinstance(secondary, list) or not set(secondary) <= set(vulnerabilities):
            raise ValueError(f"secondary must be a subset of vulnerabilities for {contract}")
        sample_id = entry.get("id", "")
        if not isinstance(sample_id, str) or (sample_id and sample_id in seen_ids):
            raise ValueError(f"Invalid or duplicate id for {contract}: {sample_id!r}")
        origin = entry.get("origin")
        solc_version = entry.get("solc_version")
        if origin is not None and origin not in ORIGINS:
            raise ValueError(f"Invalid origin for {contract}: {origin!r}")
        if solc_version is not None and (
            not isinstance(solc_version, str) or not _VERSION.fullmatch(solc_version)
        ):
            raise ValueError(f"Invalid solc_version for {contract}: {solc_version!r}")
        path = (root / contract).resolve()
        if not path.is_relative_to(root.resolve()) or not path.is_file():
            raise ValueError(f"Missing or invalid contract file: {contract}")
        samples.append(
            Sample(
                contract=contract,
                source_code=path.read_text(encoding="utf-8"),
                vulnerabilities=set(vulnerabilities),
                origin=origin,
                solc_version=solc_version,
                pair_id=_optional_text(entry, "pair_id", contract),
                id=sample_id,
                secondary=set(secondary),
                version_group=_optional_text(entry, "version_group", contract),
                source=_optional_text(entry, "source", contract),
                license=_optional_text(entry, "license", contract),
            )
        )
        seen.add(contract)
        seen_ids.add(sample_id)

    pair_sizes = Counter(sample.pair_id for sample in samples if sample.pair_id)
    unmatched = sorted(pair_id for pair_id, size in pair_sizes.items() if size != 2)
    if unmatched:
        raise ValueError(f"Each pair_id must be used by exactly two contracts: {unmatched}")
    return samples


def solidity_band(sample: Sample) -> str:
    if not sample.solc_version:
        return "unknown"
    major, minor, _ = (int(part) for part in sample.solc_version.split("."))
    if (major, minor) < (0, 8):
        return "pre-0.8"
    if re.search(r"\bunchecked\s*\{", sample.source_code):
        return "0.8-unchecked"
    return "0.8-checked"
