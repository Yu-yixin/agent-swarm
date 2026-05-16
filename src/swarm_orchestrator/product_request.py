from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Mapping

from .runtime.yamlish import YamlParseError, parse_yaml_mapping


class ProductRequestError(ValueError):
    """Raised when a product request document fails validation."""


@dataclass(frozen=True, slots=True)
class ProductRequestValidation:
    commands: tuple[str, ...]
    success_conditions: tuple[str, ...]
    failure_conditions: tuple[str, ...]

    def as_mapping(self) -> dict[str, Any]:
        return {
            "commands": list(self.commands),
            "success_conditions": list(self.success_conditions),
            "failure_conditions": list(self.failure_conditions),
        }


@dataclass(frozen=True, slots=True)
class ProductRequest:
    title: str
    goal: str
    user_story: tuple[str, ...]
    must_have: tuple[str, ...]
    out_of_scope: tuple[str, ...]
    constraints: tuple[str, ...]
    validation: ProductRequestValidation
    expected_artifacts: tuple[str, ...]

    @property
    def slug(self) -> str:
        words = re.findall(r"[a-z0-9]+", self.title.lower())
        if not words:
            return "planner-request"
        return "-".join(words[:8])

    def as_mapping(self) -> dict[str, Any]:
        return {
            "product_request": {
                "title": self.title,
                "goal": self.goal,
                "user_story": list(self.user_story),
                "must_have": list(self.must_have),
                "out_of_scope": list(self.out_of_scope),
                "constraints": list(self.constraints),
                "validation": self.validation.as_mapping(),
                "expected_artifacts": list(self.expected_artifacts),
            }
        }


def load_product_request(path: Path) -> ProductRequest:
    try:
        payload = parse_yaml_mapping(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ProductRequestError(f"Product request file not found: {path}") from exc
    except YamlParseError as exc:
        raise ProductRequestError(f"Invalid product request YAML in {path}: {exc}") from exc
    return parse_product_request(payload, source=str(path))


def parse_product_request(payload: Mapping[str, Any], *, source: str = "product_request") -> ProductRequest:
    root = _require_mapping(payload, "product_request", source)
    validation = _require_mapping(root, "validation", source)
    return ProductRequest(
        title=_require_non_empty_string(root, "title", source),
        goal=_require_non_empty_string(root, "goal", source),
        user_story=_require_string_list(root, "user_story", source),
        must_have=_require_string_list(root, "must_have", source),
        out_of_scope=_require_string_list(root, "out_of_scope", source),
        constraints=_require_string_list(root, "constraints", source),
        validation=ProductRequestValidation(
            commands=_require_string_list(validation, "commands", f"{source}.validation"),
            success_conditions=_require_string_list(validation, "success_conditions", f"{source}.validation"),
            failure_conditions=_require_string_list(validation, "failure_conditions", f"{source}.validation"),
        ),
        expected_artifacts=_require_string_list(root, "expected_artifacts", source),
    )


def _require_mapping(payload: Mapping[str, Any], key: str, source: str) -> Mapping[str, Any]:
    value = payload.get(key)
    if not isinstance(value, Mapping):
        raise ProductRequestError(f"{source} must contain a mapping at '{key}'.")
    return value


def _require_non_empty_string(payload: Mapping[str, Any], key: str, source: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ProductRequestError(f"{source}.{key} must be a non-empty string.")
    return value.strip()


def _require_string_list(payload: Mapping[str, Any], key: str, source: str) -> tuple[str, ...]:
    value = payload.get(key)
    if not isinstance(value, list) or not value:
        raise ProductRequestError(f"{source}.{key} must be a non-empty list of strings.")
    items: list[str] = []
    for index, item in enumerate(value):
        if not isinstance(item, str) or not item.strip():
            raise ProductRequestError(f"{source}.{key}[{index}] must be a non-empty string.")
        items.append(item.strip())
    return tuple(items)
