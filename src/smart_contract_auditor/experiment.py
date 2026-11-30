from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from smart_contract_auditor.cache import ResponseStore, prompt_hash
from smart_contract_auditor.dataset import Sample
from smart_contract_auditor.llm_client import Completion, LLMClient
from smart_contract_auditor.preprocess import clean_source
from smart_contract_auditor.prompts import build_prompt, load_prompt


@dataclass(frozen=True)
class ModelSetting:
    label: str
    provider: str
    model: str
    effort: str = "high"
    thinking: str = "off"
    max_tokens: int = 4096

    @property
    def key(self) -> str:
        key = f"{self.provider}/{self.model}/effort={self.effort}/thinking={self.thinking}"
        return key if self.max_tokens == 4096 else f"{key}/max_tokens={self.max_tokens}"


@dataclass(frozen=True)
class Experiment:
    name: str
    labels: Path
    prompts: tuple[str, ...]
    runs: int
    models: tuple[ModelSetting, ...]
    contracts: tuple[str, ...] = ()

    @property
    def raw_path(self) -> Path:
        return Path("results") / "raw" / f"{self.name}.jsonl"


@dataclass(frozen=True)
class Job:
    setting: ModelSetting
    prompt_name: str
    run: int
    sample: Sample
    prompt: str

    @property
    def prompt_sha256(self) -> str:
        return prompt_hash(self.prompt)


def load_experiment(path: Path) -> Experiment:
    config = json.loads(path.read_text(encoding="utf-8"))
    default_max_tokens = config.get("max_tokens", 4096)

    models: list[ModelSetting] = []
    for raw_model in config["models"]:
        params = dict(raw_model)
        max_tokens = params.pop("max_tokens", default_max_tokens)
        models.append(ModelSetting(max_tokens=max_tokens, **params))

    experiment = Experiment(
        name=config["name"],
        labels=Path(config["labels"]),
        prompts=tuple(config["prompts"]),
        runs=int(config["runs"]),
        models=tuple(models),
        contracts=tuple(config.get("contracts", ())),
    )
    if not experiment.name.replace("_", "").replace("-", "").isalnum():
        raise ValueError("Experiment name must be letters, digits, '-' or '_'")
    if experiment.runs < 1 or not experiment.prompts or not experiment.models:
        raise ValueError("An experiment needs at least one run, prompt and model")
    if len({model.label for model in models}) != len(models):
        raise ValueError("Model labels must be unique")
    return experiment


def plan_jobs(experiment: Experiment, samples: list[Sample], prompts_dir: Path) -> list[Job]:
    if experiment.contracts:
        unknown = set(experiment.contracts) - {sample.key for sample in samples}
        if unknown:
            raise ValueError(f"Unknown contract ids in experiment: {sorted(unknown)}")
        samples = [sample for sample in samples if sample.key in experiment.contracts]

    templates = {name: load_prompt(name, prompts_dir) for name in experiment.prompts}
    cleaned = {sample.key: clean_source(sample.source_code) for sample in samples}

    jobs: list[Job] = []
    for setting in experiment.models:
        for name in experiment.prompts:
            for run in range(1, experiment.runs + 1):
                for sample in samples:
                    prompt = build_prompt(templates[name], cleaned[sample.key])
                    jobs.append(Job(setting, name, run, sample, prompt))
    return jobs


def _record(experiment: Experiment, job: Job, completion: Completion) -> dict[str, Any]:
    setting = job.setting
    return {
        "experiment": experiment.name,
        "setting": setting.key,
        "label": setting.label,
        "provider": setting.provider,
        "model": setting.model,
        "effort": setting.effort,
        "thinking": setting.thinking,
        "max_tokens": setting.max_tokens,
        "prompt": job.prompt_name,
        "prompt_sha256": job.prompt_sha256,
        "run": job.run,
        "contract_id": job.sample.key,
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "response": completion.text,
        **completion.metadata,
    }


def _ask(client: LLMClient, prompt: str) -> Completion:
    complete = getattr(client, "complete", None)
    return complete(prompt) if complete else Completion(client.ask(prompt))


def run_experiment(
    experiment: Experiment,
    samples: list[Sample],
    root: Path,
    client_factory: Callable[[ModelSetting], LLMClient] | None,
    prompts_dir: Path | None = None,
    workers: int = 4,
    log: Callable[[str], None] = print,
    max_failures_before_first_answer: int = 10,
) -> list[dict[str, Any]]:
    store = ResponseStore(root / experiment.raw_path)
    jobs = plan_jobs(experiment, samples, prompts_dir or root / "prompts")
    missing = [
        job for job in jobs
        if store.get(job.setting.key, job.run, job.prompt_sha256) is None
    ]
    log(f"{experiment.name}: {len(jobs)} calls, {len(jobs) - len(missing)} stored, {len(missing)} to ask")
    if missing and client_factory is None:
        raise RuntimeError(
            f"{len(missing)} answers are missing from {experiment.raw_path}; "
            "run without --offline to request them"
        )

    if missing:
        clients = {setting.key: client_factory(setting) for setting in experiment.models}
        failures: list[str] = []
        stored = 0
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = {
                pool.submit(_ask, clients[job.setting.key], job.prompt): job for job in missing
            }
            for done, future in enumerate(as_completed(futures), start=1):
                job = futures[future]
                try:
                    store.add(_record(experiment, job, future.result()))
                    stored += 1
                except (RuntimeError, OSError) as error:
                    failures.append(f"{job.setting.label} {job.prompt_name} run {job.run} {job.sample.key}: {error}")
                except Exception:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise
                if not stored and len(failures) >= max_failures_before_first_answer:
                    pool.shutdown(wait=False, cancel_futures=True)
                    raise RuntimeError(f"Stopped after {len(failures)} failed calls and no answers: {failures[0]}")
                if done % 25 == 0 or done == len(missing):
                    log(f"  {done}/{len(missing)} answered, {len(failures)} failed")
        if failures:
            raise RuntimeError(f"{len(failures)} calls failed, for example: {failures[0]}")

    return [store.get(job.setting.key, job.run, job.prompt_sha256) for job in jobs]
