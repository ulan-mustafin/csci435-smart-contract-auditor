import hashlib
import json
from pathlib import Path
import threading
from typing import Any


def prompt_hash(prompt: str) -> str:
    return hashlib.sha256(prompt.encode("utf-8")).hexdigest()


class ResponseStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._records: dict[tuple[str, int, str], dict[str, Any]] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    record = json.loads(line)
                    self._records[self._key(record)] = record

    @staticmethod
    def _key(record: dict[str, Any]) -> tuple[str, int, str]:
        return record["setting"], record["run"], record["prompt_sha256"]

    def get(self, setting: str, run: int, prompt_sha256: str) -> dict[str, Any] | None:
        return self._records.get((setting, run, prompt_sha256))

    def add(self, record: dict[str, Any]) -> None:
        line = json.dumps(record, ensure_ascii=False, sort_keys=True)
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8", newline="\n") as stream:
                stream.write(line + "\n")
            self._records[self._key(record)] = record

    def __len__(self) -> int:
        return len(self._records)
