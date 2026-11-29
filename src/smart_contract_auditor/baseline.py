from collections.abc import Callable
import json
import os
from pathlib import Path
import shutil
import subprocess
from typing import Any

from smart_contract_auditor.dataset import Sample

SLITHER_DETECTORS = {
    "reentrancy-eth": "reentrancy",
    "reentrancy-no-eth": "reentrancy",
}
SLITHER_TYPES = frozenset({"reentrancy"})


def slither_version(slither: str = "slither") -> str:
    result = subprocess.run([slither, "--version"], capture_output=True, text=True, check=True)
    return result.stdout.strip()


def run_slither(sample: Sample, root: Path, slither: str = "slither") -> dict[str, Any]:
    env = {**os.environ, "SOLC_VERSION": sample.solc_version or ""}
    result = subprocess.run(
        [slither, str(root / sample.contract), "--json", "-"],
        capture_output=True, text=True, env=env, cwd=root,
    )
    record: dict[str, Any] = {
        "tool": "slither",
        "contract_id": sample.key,
        "solc_version": sample.solc_version,
    }
    try:
        output = json.loads(result.stdout)
    except json.JSONDecodeError:
        output = {"success": False, "error": result.stderr.strip()[-500:]}
    record["success"] = bool(output.get("success"))
    record["error"] = output.get("error")
    detectors = (output.get("results") or {}).get("detectors", [])
    record["detectors"] = sorted(
        {(hit["check"], hit["impact"], hit["confidence"]) for hit in detectors}
    )
    return record


def run_baseline(
    samples: list[Sample], root: Path, out_path: Path, log: Callable[[str], None] = print
) -> list[dict[str, Any]]:
    slither = shutil.which("slither")
    if slither is None:
        raise RuntimeError("Slither is not installed; run: pip install -r requirements.txt")
    version = slither_version(slither)
    records = []
    for sample in samples:
        record = {**run_slither(sample, root, slither), "slither_version": version}
        records.append(record)
        log(f"{'ok' if record['success'] else 'FAILED':6} {sample.key}: {[d[0] for d in record['detectors']]}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, sort_keys=True) + "\n")
    return records


def load_baseline(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def baseline_findings(record: dict[str, Any]) -> set[str]:
    return {
        SLITHER_DETECTORS[check]
        for check, _impact, _confidence in record["detectors"]
        if check in SLITHER_DETECTORS
    }
