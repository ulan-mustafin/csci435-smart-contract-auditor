import json
from pathlib import Path
import time

import pytest

from smart_contract_auditor.dataset import Sample
from smart_contract_auditor.experiment import (
    Experiment,
    ModelSetting,
    load_experiment,
    plan_jobs,
    run_experiment,
)
from smart_contract_auditor.llm_client import Completion

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = [
    Sample("a.sol", "contract A {} // hint", {"reentrancy"}, id="a"),
    Sample("b.sol", "contract B {}", set(), id="b"),
]
SETTING = ModelSetting("Fake", "fake", "fake-model")


def experiment(runs: int = 2) -> Experiment:
    return Experiment("test", Path("labels.json"), ("p1", "p2"), runs, (SETTING,))


@pytest.fixture
def prompts_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "prompts"
    directory.mkdir()
    (directory / "p1.txt").write_text("First {code}", encoding="utf-8")
    (directory / "p2.txt").write_text("Second {code}", encoding="utf-8")
    return directory


class FakeClient:
    def __init__(self) -> None:
        self.prompts: list[str] = []

    def complete(self, prompt: str) -> Completion:
        self.prompts.append(prompt)
        return Completion('{"vulnerabilities": []}', {"stop_reason": "end_turn"})


def test_repository_config_loads() -> None:
    config = load_experiment(ROOT / "experiments/main.json")

    assert config.prompts == ("zero_shot", "definitions", "few_shot", "step_by_step")
    assert config.runs == 3
    assert {model.model for model in config.models} >= {"claude-sonnet-5-5"}


def test_plan_covers_the_matrix_and_strips_comments(prompts_dir: Path) -> None:
    jobs = plan_jobs(experiment(), SAMPLES, prompts_dir)

    assert len(jobs) == 2 * 2 * 2
    assert jobs[0].prompt == "First contract A {}        "
    assert all("hint" not in job.prompt for job in jobs)


def test_answers_are_stored_and_reused(tmp_path: Path, prompts_dir: Path) -> None:
    client = FakeClient()
    records = run_experiment(experiment(), SAMPLES, tmp_path, lambda setting: client, prompts_dir, log=lambda _: None)

    assert len(records) == len(client.prompts) == 8
    assert records[0]["contract_id"] == "a" and records[0]["prompt"] == "p1"
    assert records[0]["stop_reason"] == "end_turn"
    assert records[0]["setting"] == "fake/fake-model/effort=high/thinking=off"

    again = run_experiment(experiment(), SAMPLES, tmp_path, None, prompts_dir, log=lambda _: None)
    assert again == records
    assert len(client.prompts) == 8


def test_offline_run_fails_when_answers_are_missing(tmp_path: Path, prompts_dir: Path) -> None:
    with pytest.raises(RuntimeError, match="missing"):
        run_experiment(experiment(), SAMPLES, tmp_path, None, prompts_dir, log=lambda _: None)


def test_extra_run_only_asks_for_new_answers(tmp_path: Path, prompts_dir: Path) -> None:
    client = FakeClient()
    run_experiment(experiment(runs=1), SAMPLES, tmp_path, lambda setting: client, prompts_dir, log=lambda _: None)
    run_experiment(experiment(runs=2), SAMPLES, tmp_path, lambda setting: client, prompts_dir, log=lambda _: None)

    assert len(client.prompts) == 8


def test_failed_calls_are_reported_and_others_kept(tmp_path: Path, prompts_dir: Path) -> None:
    class FlakyClient(FakeClient):
        def complete(self, prompt: str) -> Completion:
            if "contract B" in prompt:
                raise RuntimeError("overloaded")
            return super().complete(prompt)

    with pytest.raises(RuntimeError, match="4 calls failed"):
        run_experiment(experiment(), SAMPLES, tmp_path, lambda setting: FlakyClient(), prompts_dir, log=lambda _: None)
    stored = (tmp_path / "results/raw/test.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(stored) == 4
    assert all(json.loads(line)["contract_id"] == "a" for line in stored)


def test_config_rejects_bad_values(tmp_path: Path) -> None:
    config = {"name": "bad name!", "labels": "l.json", "prompts": ["p"], "runs": 1,
              "models": [{"label": "M", "provider": "fake", "model": "m"}]}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(config), encoding="utf-8")
    with pytest.raises(ValueError):
        load_experiment(path)


def test_max_tokens_is_part_of_the_key_only_when_not_default() -> None:
    assert SETTING.key == "fake/fake-model/effort=high/thinking=off"
    longer = ModelSetting("Fake", "fake", "fake-model", thinking="adaptive", max_tokens=64000)
    assert longer.key == "fake/fake-model/effort=high/thinking=adaptive/max_tokens=64000"


def test_unexpected_error_stops_the_run_and_cancels_remaining_calls(tmp_path: Path, prompts_dir: Path) -> None:
    calls: list[str] = []

    class BrokenClient:
        def complete(self, prompt: str) -> Completion:
            calls.append(prompt)
            time.sleep(0.02)
            raise AttributeError("bug while reading the answer")

    with pytest.raises(AttributeError):
        run_experiment(experiment(runs=50), SAMPLES, tmp_path, lambda setting: BrokenClient(), prompts_dir,
                       workers=1, log=lambda _: None)
    assert len(calls) < 10


def test_repeated_failures_without_any_answer_stop_the_run(tmp_path: Path, prompts_dir: Path) -> None:
    calls: list[str] = []

    class FailingClient:
        def complete(self, prompt: str) -> Completion:
            calls.append(prompt)
            time.sleep(0.02)
            raise RuntimeError("rate limited")

    with pytest.raises(RuntimeError, match="Stopped after 3 failed calls"):
        run_experiment(experiment(runs=50), SAMPLES, tmp_path, lambda setting: FailingClient(), prompts_dir,
                       workers=1, log=lambda _: None, max_failures_before_first_answer=3)
    assert len(calls) < 10
