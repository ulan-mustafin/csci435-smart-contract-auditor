import json
from pathlib import Path

from smart_contract_auditor.cache import ResponseStore, prompt_hash


def record(setting: str = "anthropic/m", run: int = 1, prompt: str = "p", response: str = "a") -> dict:
    return {"setting": setting, "run": run, "prompt_sha256": prompt_hash(prompt), "response": response}


def test_store_appends_and_reloads(tmp_path: Path) -> None:
    path = tmp_path / "raw" / "main.jsonl"
    store = ResponseStore(path)
    store.add(record())

    reloaded = ResponseStore(path)

    assert len(reloaded) == 1
    assert reloaded.get("anthropic/m", 1, prompt_hash("p"))["response"] == "a"
    assert json.loads(path.read_text(encoding="utf-8"))["setting"] == "anthropic/m"


def test_setting_run_and_prompt_are_all_part_of_the_key(tmp_path: Path) -> None:
    store = ResponseStore(tmp_path / "main.jsonl")
    store.add(record())

    assert store.get("anthropic/other", 1, prompt_hash("p")) is None
    assert store.get("anthropic/m", 2, prompt_hash("p")) is None
    assert store.get("anthropic/m", 1, prompt_hash("changed")) is None


def test_prompt_hash_is_sha256() -> None:
    assert prompt_hash("abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
