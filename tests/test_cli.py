import json
from pathlib import Path
import subprocess
import sys

import pytest

from smart_contract_auditor import cli
from smart_contract_auditor.llm_client import Completion


def create_inputs(root: Path) -> None:
    (root / "contract.sol").write_text("contract A {}", encoding="utf-8")
    (root / "labels.json").write_text(
        json.dumps([{"id": "a", "contract": "contract.sol", "vulnerabilities": ["reentrancy"]}]),
        encoding="utf-8",
    )
    (root / "prompts").mkdir()
    (root / "prompts/zero_shot.txt").write_text("{code}", encoding="utf-8")
    (root / "config.json").write_text(json.dumps({
        "name": "test", "labels": "labels.json", "prompts": ["zero_shot"], "runs": 2,
        "models": [{"label": "Fake", "provider": "anthropic", "model": "claude-haiku-5-5"}],
    }), encoding="utf-8")


class FakeClient:
    calls: list[str] = []

    def complete(self, prompt: str) -> Completion:
        FakeClient.calls.append(prompt)
        return Completion('{"vulnerabilities": [{"type": "reentrancy"}]}', {"stop_reason": "end_turn"})


def arguments(root: Path, *command: str) -> list[str]:
    return ["--root", str(root), *command, "--config", "config.json"]


def test_run_then_analyse_offline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_inputs(tmp_path)
    FakeClient.calls = []
    monkeypatch.setattr(cli, "create_client", lambda setting: FakeClient())

    assert cli.main(arguments(tmp_path, "run")) == 0
    assert len(FakeClient.calls) == 2

    monkeypatch.setattr(cli, "create_client", lambda setting: pytest.fail("API called offline"))
    assert cli.main(arguments(tmp_path, "run") + ["--offline"]) == 0
    assert cli.main(arguments(tmp_path, "analyse")) == 0
    metrics = (tmp_path / "results/summary/metrics.csv").read_text(encoding="utf-8")
    assert "Fake,zero_shot,all,overall,2,1.0000" in metrics


def test_offline_run_without_answers_fails(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    create_inputs(tmp_path)

    assert cli.main(arguments(tmp_path, "run") + ["--offline"]) == 1
    assert "missing" in capsys.readouterr().err


def test_missing_key_is_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture) -> None:
    create_inputs(tmp_path)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    assert cli.main(arguments(tmp_path, "run")) == 1
    assert "ANTHROPIC_API_KEY" in capsys.readouterr().err


def test_unknown_provider() -> None:
    from smart_contract_auditor.experiment import ModelSetting

    with pytest.raises(ValueError):
        cli.create_client(ModelSetting("X", "unknown", "m"))


def test_command_is_required() -> None:
    with pytest.raises(SystemExit) as error:
        cli.main([])
    assert error.value.code == 2


@pytest.mark.parametrize("entrypoint", [["-m", "smart_contract_auditor"], ["main.py"]])
def test_entrypoint_help(entrypoint: list[str]) -> None:
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, *entrypoint, "--help"], cwd=root, capture_output=True, text=True)
    assert result.returncode == 0
    assert "analyse" in result.stdout


def test_analyse_combines_experiments(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_inputs(tmp_path)
    second = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    second["name"] = "second"
    second["models"][0]["label"] = "Other"
    (tmp_path / "second.json").write_text(json.dumps(second), encoding="utf-8")
    monkeypatch.setattr(cli, "create_client", lambda setting: FakeClient())
    assert cli.main(arguments(tmp_path, "run")) == 0
    assert cli.main(["--root", str(tmp_path), "run", "--config", "second.json"]) == 0

    assert cli.main(arguments(tmp_path, "analyse") + ["--config", "second.json"]) == 0
    agreement = (tmp_path / "results/summary/agreement.csv").read_text(encoding="utf-8")
    assert "Fake,zero_shot" in agreement and "Other,zero_shot" in agreement


def test_analyse_rejects_duplicate_model_labels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    create_inputs(tmp_path)
    monkeypatch.setattr(cli, "create_client", lambda setting: FakeClient())
    assert cli.main(arguments(tmp_path, "run")) == 0
    assert cli.main(arguments(tmp_path, "analyse") + ["--config", "config.json"]) == 1
