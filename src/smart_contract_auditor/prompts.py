from pathlib import Path

CODE_PLACEHOLDER = "{code}"


def load_prompt(name: str, prompts_dir: Path) -> str:
    if not name or Path(name).name != name or name in {".", ".."}:
        raise ValueError("Prompt name must be a simple filename")
    return (prompts_dir / f"{name}.txt").read_text(encoding="utf-8")


def build_prompt(template: str, source_code: str) -> str:
    if CODE_PLACEHOLDER not in template:
        raise ValueError(f"Prompt template must contain {CODE_PLACEHOLDER}")
    # plain replace instead of .format() because templates have raw JSON braces
    return template.replace(CODE_PLACEHOLDER, source_code)
