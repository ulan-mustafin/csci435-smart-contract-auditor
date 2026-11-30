import argparse
from collections.abc import Sequence
from pathlib import Path
import sys
from urllib.error import URLError

from smart_contract_auditor.analysis import parse_answers, slither_answers, summarise, write_summary
from smart_contract_auditor.baseline import load_baseline, run_baseline
from smart_contract_auditor.dataset import load_dataset
from smart_contract_auditor.experiment import ModelSetting, load_experiment, run_experiment
from smart_contract_auditor.llm_client import (
    AnthropicClient,
    GeminiClient,
    LLMClient,
    OpenRouterClient,
    load_env_file,
)

SLITHER_RESULTS = Path("results/raw/slither.jsonl")
SUMMARY_DIR = Path("results/summary")
DEFAULT_CONFIG = Path("experiments/main.json")


def create_client(setting: ModelSetting) -> LLMClient:
    if setting.provider == "anthropic":
        return AnthropicClient(
            setting.model, effort=setting.effort, thinking=setting.thinking,
            max_tokens=setting.max_tokens,
        )
    if setting.provider == "openrouter":
        return OpenRouterClient(model=setting.model)
    if setting.provider == "gemini":
        return GeminiClient(model=setting.model)
    raise ValueError(f"Unknown provider: {setting.provider}")


def _run(args: argparse.Namespace, root: Path) -> None:
    experiment = load_experiment(root / args.config)
    samples = load_dataset(root / experiment.labels, root)
    factory = None
    if not args.offline:
        load_env_file(root / ".env")
        factory = create_client
    run_experiment(experiment, samples, root, factory, workers=args.workers)


def _baseline(args: argparse.Namespace, root: Path) -> None:
    samples = load_dataset(root / args.labels, root)
    run_baseline(samples, root, root / args.out)


def _analyse(args: argparse.Namespace, root: Path) -> None:
    experiments = [load_experiment(root / config) for config in args.config or [DEFAULT_CONFIG]]
    if len({experiment.labels for experiment in experiments}) != 1:
        raise ValueError("All experiments in one analysis must use the same labels file")
    if len({model.label for experiment in experiments for model in experiment.models}) != sum(
        len(experiment.models) for experiment in experiments
    ):
        raise ValueError("Model labels must be unique across the experiments")
    samples = load_dataset(root / experiments[0].labels, root)
    records = [
        record for experiment in experiments
        for record in run_experiment(experiment, samples, root, None)
    ]
    slither_path = root / args.slither
    slither = slither_answers(load_baseline(slither_path)) if slither_path.exists() else None
    if slither is None:
        print(f"note: {args.slither} not found, Slither rows are left out")
    tables = summarise(samples, parse_answers(records), slither)
    write_summary(tables, root / args.out)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="smart-contract-auditor")
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repository root")
    commands = parser.add_subparsers(dest="command", required=True)

    run = commands.add_parser("run", help="ask the models (or reuse stored answers)")
    run.add_argument("--config", type=Path, default=Path("experiments/main.json"))
    run.add_argument("--offline", action="store_true", help="use only stored answers")
    run.add_argument("--workers", type=int, default=4, help="parallel API calls")
    run.set_defaults(handler=_run)

    baseline = commands.add_parser("baseline", help="run Slither on every contract")
    baseline.add_argument("--labels", type=Path, default=Path("data/raw/labels.json"))
    baseline.add_argument("--out", type=Path, default=SLITHER_RESULTS)
    baseline.set_defaults(handler=_baseline)

    analyse = commands.add_parser("analyse", help="write the summary CSV files")
    analyse.add_argument("--config", type=Path, action="append", help="repeat to combine experiments")
    analyse.add_argument("--slither", type=Path, default=SLITHER_RESULTS)
    analyse.add_argument("--out", type=Path, default=SUMMARY_DIR)
    analyse.set_defaults(handler=_analyse)

    args = parser.parse_args(argv)
    try:
        args.handler(args, args.root.resolve())
    except (OSError, ValueError, RuntimeError, KeyError, URLError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0
