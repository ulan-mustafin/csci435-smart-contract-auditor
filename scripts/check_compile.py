import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smart_contract_auditor.dataset import load_dataset  # noqa: E402


def main() -> int:
    samples = load_dataset(ROOT / "data/raw/labels.json", ROOT)
    versions = sorted({sample.solc_version for sample in samples if sample.solc_version})
    solc_select = shutil.which("solc-select")
    solc = shutil.which("solc")
    if not solc_select or not solc:
        print("solc-select is not installed; run: pip install -r requirements.txt", file=sys.stderr)
        return 1
    subprocess.run([solc_select, "install", *versions], check=True, capture_output=True)

    failures = 0
    for sample in samples:
        env = {**os.environ, "SOLC_VERSION": sample.solc_version or ""}
        result = subprocess.run(
            [solc, "--bin", str(ROOT / sample.contract)],
            capture_output=True, text=True, env=env,
        )
        status = "ok" if result.returncode == 0 else "FAILED"
        print(f"{status:6} solc {sample.solc_version}  {sample.contract}")
        if result.returncode != 0:
            failures += 1
            print(result.stderr.strip(), file=sys.stderr)
    print(f"{len(samples) - failures}/{len(samples)} contracts compile")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
