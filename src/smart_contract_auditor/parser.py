import json
import re

from smart_contract_auditor.dataset import VULNERABILITY_TYPES

_FENCE = re.compile(r"^```[a-zA-Z]*\s*\n(.*?)\n?```$", re.DOTALL)


class ParseError(ValueError):
    pass


def normalise_type(name: str) -> str | None:
    label = name.strip().lower().replace("-", "_").replace(" ", "_")
    if label in VULNERABILITY_TYPES:
        return label
    if "reentr" in label.replace("_", ""):
        return "reentrancy"
    if "overflow" in label or "underflow" in label or label == "arithmetic":
        return "integer_overflow"
    return None


def _findings_from(data: object) -> set[str]:
    if not isinstance(data, dict) or not isinstance(data.get("vulnerabilities"), list):
        raise ParseError("Expected an object with a vulnerabilities list")

    findings: set[str] = set()
    for entry in data["vulnerabilities"]:
        if not isinstance(entry, dict) or not isinstance(entry.get("type"), str):
            raise ParseError("Each vulnerability must have a string type")
        label = normalise_type(entry["type"])
        if label:
            findings.add(label)
    return findings


def parse_findings(response_text: str) -> set[str]:
    if not isinstance(response_text, str):
        raise ParseError("Response is not text")

    text = response_text.strip()
    fenced = _FENCE.match(text)
    if fenced:
        text = fenced.group(1)

    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ParseError("Response is not valid JSON") from error
    return _findings_from(data)


def extract_findings(response_text: str) -> set[str]:
    try:
        return parse_findings(response_text)
    except ParseError:
        pass

    # models sometimes put notes before the JSON, so take the last valid object
    decoder = json.JSONDecoder()
    last: set[str] | None = None
    for idx, ch in enumerate(response_text):
        if ch != "{":
            continue
        try:
            data, _ = decoder.raw_decode(response_text, idx)
            last = _findings_from(data)
        except (json.JSONDecodeError, ParseError):
            continue

    if last is None:
        raise ParseError("No JSON object with a vulnerabilities list")
    return last
