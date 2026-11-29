import re

_COMMENT_OR_STRING = re.compile(
    r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'|//[^\n]*|/\*[\s\S]*?\*/'
)


def clean_source(source_code: str) -> str:
    def replace_match(match: re.Match[str]) -> str:
        text = match.group()
        if text.startswith(('"', "'")):
            return text
        return "".join("\n" if ch == "\n" else " " for ch in text)

    return _COMMENT_OR_STRING.sub(replace_match, source_code)
