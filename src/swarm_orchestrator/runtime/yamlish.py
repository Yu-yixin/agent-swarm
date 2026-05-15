from __future__ import annotations

import json
from typing import Any


class YamlParseError(ValueError):
    pass


def dump_yaml(value: Any, *, indent: int = 0) -> str:
    return _dump_yaml(value, indent=indent) + "\n"


def parse_yaml(text: str) -> Any:
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    if not lines:
        return {}
    parser = _YamlParser(lines)
    value = parser.parse_block(0)
    if not parser.done():
        raise YamlParseError(f"Unexpected trailing YAML content at line {parser.line_number}.")
    return value


def parse_yaml_mapping(text: str) -> dict[str, Any]:
    value = parse_yaml(text)
    if not isinstance(value, dict):
        raise YamlParseError("Expected a YAML mapping at the document root.")
    return value


def _dump_yaml(value: Any, *, indent: int) -> str:
    prefix = " " * indent
    if isinstance(value, dict):
        if not value:
            return prefix + "{}"
        lines: list[str] = []
        for key, item in value.items():
            if not isinstance(key, str) or key == "":
                raise TypeError("YAML mapping keys must be non-empty strings.")
            if _is_scalar(item):
                lines.append(f"{prefix}{key}: {_scalar_yaml(item)}")
            elif isinstance(item, list) and not item:
                lines.append(f"{prefix}{key}: []")
            elif isinstance(item, dict) and not item:
                lines.append(f"{prefix}{key}: {{}}")
            else:
                lines.append(f"{prefix}{key}:")
                lines.append(_dump_yaml(item, indent=indent + 2))
        return "\n".join(lines)
    if isinstance(value, list):
        if not value:
            return prefix + "[]"
        lines = []
        for item in value:
            if _is_scalar(item):
                lines.append(f"{prefix}- {_scalar_yaml(item)}")
            else:
                lines.append(f"{prefix}-")
                lines.append(_dump_yaml(item, indent=indent + 2))
        return "\n".join(lines)
    return prefix + _scalar_yaml(value)


def _is_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (bool, int, float, str))


def _scalar_yaml(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if text == "" or any(char in text for char in (":", "#", "\n", "'", '"')):
        return json.dumps(text)
    return text


class _YamlParser:
    def __init__(self, lines: list[str]) -> None:
        self._lines = lines
        self._index = 0

    @property
    def line_number(self) -> int:
        return self._index + 1

    def done(self) -> bool:
        return self._index >= len(self._lines)

    def parse_block(self, indent: int) -> Any:
        if self.done():
            return {}
        line = self._lines[self._index]
        current_indent = _leading_spaces(line)
        if current_indent < indent:
            raise YamlParseError(f"Unexpected dedent at line {self.line_number}.")
        if line[current_indent:].startswith("-"):
            return self._parse_list(indent)
        return self._parse_mapping(indent)

    def _parse_mapping(self, indent: int) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        while not self.done():
            line = self._lines[self._index]
            current_indent = _leading_spaces(line)
            if current_indent < indent:
                break
            if current_indent != indent:
                raise YamlParseError(f"Unexpected indentation at line {self.line_number}.")
            content = line[indent:]
            if content.startswith("-"):
                break
            if ":" not in content:
                raise YamlParseError(f"Invalid YAML mapping entry at line {self.line_number}.")
            key, raw_value = content.split(":", 1)
            key = key.strip()
            raw_value = raw_value.strip()
            if key == "":
                raise YamlParseError(f"YAML key must not be empty at line {self.line_number}.")
            self._index += 1
            if raw_value == "":
                if self.done() or _leading_spaces(self._lines[self._index]) <= indent:
                    raise YamlParseError(f"Missing nested block for key {key!r} at line {self.line_number}.")
                payload[key] = self.parse_block(indent + 2)
                continue
            if raw_value == "[]":
                payload[key] = []
                continue
            if raw_value == "{}":
                payload[key] = {}
                continue
            payload[key] = _parse_scalar(raw_value)
        return payload

    def _parse_list(self, indent: int) -> list[Any]:
        items: list[Any] = []
        while not self.done():
            line = self._lines[self._index]
            current_indent = _leading_spaces(line)
            if current_indent < indent:
                break
            if current_indent != indent:
                raise YamlParseError(f"Unexpected indentation at line {self.line_number}.")
            content = line[indent:]
            if not content.startswith("-"):
                break
            after_dash = content[1:].strip()
            self._index += 1
            if after_dash == "":
                if self.done() or _leading_spaces(self._lines[self._index]) <= indent:
                    raise YamlParseError(f"Missing nested block for list item at line {self.line_number}.")
                items.append(self.parse_block(indent + 2))
                continue
            items.append(_parse_scalar(after_dash))
        return items


def _leading_spaces(text: str) -> int:
    return len(text) - len(text.lstrip(" "))


def _parse_scalar(text: str) -> Any:
    if text == "null":
        return None
    if text == "true":
        return True
    if text == "false":
        return False
    if text.startswith('"') and text.endswith('"'):
        return json.loads(text)
    if text.startswith("'") and text.endswith("'"):
        return text[1:-1]
    try:
        return int(text)
    except ValueError:
        pass
    try:
        return float(text)
    except ValueError:
        pass
    return text
