import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from smart_contract_auditor import cli  # noqa: E402


def step(title: str) -> None:
    print(f"\n== {title}", flush=True)


def script(name: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / name)], check=True, cwd=ROOT)


def main() -> int:
    parser = argparse.ArgumentParser(description="Regenerate every number, figure and table from the stored results.")
    parser.add_argument("--rerun-slither", action="store_true")
    parser.add_argument("--check-compile", action="store_true")
    args = parser.parse_args()
    root = ["--root", str(ROOT)]

    if args.check_compile:
        step("Compile every contract with its declared solc version")
        script("check_compile.py")
    step("Check that every LLM answer is stored (offline)")
    for config in ("experiments/pilot.json", "experiments/main.json", "experiments/thinking.json"):
        if cli.main(root + ["run", "--config", config, "--offline"]) != 0:
            return 1
    if args.rerun_slither:
        step("Run Slither")
        if cli.main(root + ["baseline"]) != 0:
            return 1
    step("Write results/summary/*.csv")
    if cli.main(root + ["analyse", "--config", "experiments/main.json", "--config", "experiments/thinking.json"]) != 0:
        return 1
    step("Draw figures/*")
    script("make_figures.py")
    step("Write tables/*.tex")
    script("make_tables.py")
    print("\nDone. Compare with the committed files using: git status")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
