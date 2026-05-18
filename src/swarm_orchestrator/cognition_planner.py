from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date
import json
import math
import re
from pathlib import Path
from typing import Any, Iterable

from .runtime.yamlish import dump_yaml, parse_yaml_mapping


COGNITION_ROOT = Path("agent-swarm-cognition")
REPORTS_ROOT = Path("reports/cognition")
HARD_FORBIDDEN_NAMES = {
    "replay_execution_trace.yaml",
    "merge_gate.yaml",
    "supervisor_digest.yaml",
    "auto_merge_result.yaml",
}
RUNTIME_SOURCE_PREFIXES = ("src/",)
CONTRACT_SOURCE_PREFIXES = ("docs/runtime/",)
REPORT_SOURCE_PREFIXES = ("reports/runtime/",)
REPOSITORY_SOURCE_NAMES = {"README.md", "GOVERNANCE.md"}
MD_LINK_PATTERN = re.compile(r"\[[^\]]*\]\(([^)#]+\.md)(?::\d+)?\)")
CODE_SPAN_PATTERN = re.compile(r"`([^`\n]+)`")
PATH_PATTERN = re.compile(
    r"(?<![\w/.-])"
    r"("
    r"src/[A-Za-z0-9_./-]+"
    r"|docs/runtime/[A-Za-z0-9_./-]+"
    r"|reports/runtime/[A-Za-z0-9_./-]+"
    r"|README\.md"
    r"|GOVERNANCE\.md"
    r"|[A-Za-z0-9_.-]+\.ya?ml"
    r")"
)
FIRST_HEADING_PATTERN = re.compile(r"^#\s+(.+)$", re.MULTILINE)
YAML_INVENTORIES = (
    REPORTS_ROOT / "missing_note_inventory.yaml",
    REPORTS_ROOT / "non_graph_source_inventory.yaml",
)
GRAPH_SCOPE_DIRS = {
    "00-baseline": "baseline",
    "01-runtime-entities": "entity",
    "02-execution-flows": "flow",
    "03-governance-invariants": "invariant",
    "04-state-artifacts": "artifact",
    "05-change-impact": "impact",
    "GOVERNANCE": "governance",
    "REVIEWS": "review",
}
PRIORITY_LEVELS = (
    (0.75, "P0"),
    (0.55, "P1"),
    (0.25, "P2"),
    (-math.inf, "P3"),
)


@dataclass(frozen=True, slots=True)
class CandidateRecord:
    name: str
    referenced_by: tuple[str, ...]
    source_locations: tuple[str, ...]
    inferred_category: str
    existing_note: bool
    graph_eligible: bool
    confidence: str

    def as_mapping(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "referenced_by": list(self.referenced_by),
            "source_locations": list(self.source_locations),
            "inferred_category": self.inferred_category,
            "existing_note": self.existing_note,
            "graph_eligible": self.graph_eligible,
            "confidence": self.confidence,
        }


def build_candidate_concepts(repo_root: Path) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    note_index = _build_note_index(repo_root)
    candidates: dict[str, dict[str, Any]] = {}
    reference_edges: list[dict[str, str]] = []

    for markdown_path in _scan_markdown_targets(repo_root):
        title = _title_for_note(markdown_path)
        relative_path = markdown_path.relative_to(repo_root).as_posix()
        note_exists = title in note_index
        if title:
            _upsert_candidate(
                candidates,
                name=title,
                referenced_by=[],
                source_locations=[relative_path],
                inferred_category=_category_for_markdown_path(markdown_path.relative_to(repo_root)),
                existing_note=note_exists,
                graph_eligible=note_exists,
                confidence="high" if note_exists else "medium",
            )

        text = markdown_path.read_text(encoding="utf-8")

        for target_path in _extract_internal_note_targets(text):
            target_rel = _normalize_internal_target(repo_root, target_path)
            if target_rel is None:
                continue
            target_name = Path(target_rel).stem
            _upsert_candidate(
                candidates,
                name=target_name,
                referenced_by=[title] if title else [],
                source_locations=[relative_path],
                inferred_category=_category_for_note_name(target_name, note_index),
                existing_note=target_name in note_index,
                graph_eligible=target_name in note_index,
                confidence="high" if target_name in note_index else "medium",
            )
            reference_edges.append(
                {
                    "from": title or relative_path,
                    "to": target_name,
                    "reference_type": "internal_note_link",
                }
            )

        for source_ref in _extract_source_references(text):
            inferred_category = _category_for_source_reference(source_ref)
            _upsert_candidate(
                candidates,
                name=source_ref,
                referenced_by=[title] if title else [],
                source_locations=[relative_path],
                inferred_category=inferred_category,
                existing_note=False,
                graph_eligible=False,
                confidence="low",
            )
            reference_edges.append(
                {
                    "from": title or relative_path,
                    "to": source_ref,
                    "reference_type": "plain_source_reference",
                }
            )

    inventory_paths = [repo_root / path for path in YAML_INVENTORIES]
    for inventory_path in inventory_paths:
        if not inventory_path.exists():
            continue
        payload = _parse_inventory_mapping(inventory_path.read_text(encoding="utf-8"))
        for entry in payload.get("entries", []):
            if not isinstance(entry, dict):
                continue
            name = str(entry.get("target", "")).strip()
            if not name:
                continue
            referenced_by = [str(item) for item in entry.get("referenced_by", []) if isinstance(item, str)]
            inferred_category = str(entry.get("category") or entry.get("inferred_category") or "unknown")
            graph_eligible = bool(entry.get("graph_eligible"))
            note_exists = bool(entry.get("note_exists") or name in note_index)
            confidence = "high" if inferred_category not in {"unknown", ""} else "medium"
            _upsert_candidate(
                candidates,
                name=name,
                referenced_by=referenced_by,
                source_locations=[inventory_path.relative_to(repo_root).as_posix()],
                inferred_category=inferred_category,
                existing_note=note_exists,
                graph_eligible=graph_eligible,
                confidence=confidence,
            )
            reference_edges.append(
                {
                    "from": inventory_path.stem,
                    "to": name,
                    "reference_type": "inventory_entry",
                }
            )

    candidate_records = [
        CandidateRecord(
            name=name,
            referenced_by=tuple(sorted(set(_as_strings(entry["referenced_by"])))),
            source_locations=tuple(sorted(set(_as_strings(entry["source_locations"])))),
            inferred_category=str(entry["inferred_category"]),
            existing_note=bool(entry["existing_note"]),
            graph_eligible=bool(entry["graph_eligible"]),
            confidence=_merge_confidence(_as_strings(entry["confidence"])),
        )
        for name, entry in sorted(candidates.items())
    ]

    snapshot = {
        "generated_on": date.today().isoformat(),
        "note_count": len(note_index),
        "candidate_count": len(candidate_records),
        "graph_eligible_count": sum(1 for record in candidate_records if record.graph_eligible),
        "plain_source_reference_count": sum(
            1 for record in candidate_records if _is_plain_source_reference(record.name, record.inferred_category)
        ),
        "nodes": [
            {
                "name": record.name,
                "kind": "existing_note" if record.existing_note else "candidate",
                "graph_eligible": record.graph_eligible,
                "inferred_category": record.inferred_category,
            }
            for record in candidate_records
        ],
        "edges": reference_edges,
    }

    return {
        "project": {
            "name": "automatic-cognition-note-planner-v1",
            "generated_on": date.today().isoformat(),
        },
        "scan_targets": [
            "agent-swarm-cognition/current-system-structure",
            "agent-swarm-cognition/GOVERNANCE",
            "agent-swarm-cognition/NOTE_CONTRACTS.md",
            "agent-swarm-cognition/ONTOLOGY.md",
            "reports/cognition/missing_note_inventory.yaml",
            "reports/cognition/non_graph_source_inventory.yaml",
        ],
        "summary": {
            "candidate_count": len(candidate_records),
            "existing_note_count": sum(1 for record in candidate_records if record.existing_note),
            "non_concept_count": sum(
                1 for record in candidate_records if _is_plain_source_reference(record.name, record.inferred_category)
            ),
        },
        "candidates": [record.as_mapping() for record in candidate_records],
        "reference_graph_snapshot": snapshot,
    }


def classify_graph_eligibility(repo_root: Path) -> dict[str, Any]:
    candidate_payload = build_candidate_concepts(repo_root)
    entries: list[dict[str, Any]] = []
    stats = Counter()

    for candidate in candidate_payload["candidates"]:
        name = str(candidate["name"])
        referenced_by = [str(item) for item in candidate["referenced_by"]]
        inferred_category = str(candidate["inferred_category"])
        existing_note = bool(candidate["existing_note"])
        confidence = str(candidate["confidence"])
        classification, reason = _classify_candidate(
            name=name,
            referenced_by=referenced_by,
            inferred_category=inferred_category,
            existing_note=existing_note,
            confidence=confidence,
        )
        stats[classification] += 1
        entries.append(
            {
                **candidate,
                "classification": classification,
                "reason": reason,
            }
        )

    return {
        "project": {
            "name": "automatic-cognition-note-planner-v1",
            "generated_on": date.today().isoformat(),
        },
        "hard_forbidden": [
            "src/*",
            "reports/runtime/*",
            "replay_execution_trace.yaml",
            "merge_gate.yaml",
            "supervisor_digest.yaml",
        ],
        "summary": {
            "candidate_count": len(entries),
            "create_note_count": stats["create_note"],
            "plain_source_reference_count": stats["plain_source_reference"],
            "ignore_count": stats["ignore"],
            "needs_human_review_count": stats["needs_human_review"],
            "deterministic_rules": True,
        },
        "entries": entries,
        "verification": {
            "no_runtime_source_classified_create_note": not any(
                entry["classification"] == "create_note"
                and _is_plain_source_reference(str(entry["name"]), str(entry["inferred_category"]))
                for entry in entries
            ),
            "all_existing_governance_notes_preserved": all(
                entry["classification"] == "create_note"
                for entry in entries
                if entry["existing_note"] and "GOVERNANCE/" in " ".join(entry["source_locations"])
            ),
            "classification_is_deterministic": True,
        },
    }


def score_note_priority(repo_root: Path) -> dict[str, Any]:
    classification_payload = classify_graph_eligibility(repo_root)
    entries = classification_payload["entries"]
    create_entries = [entry for entry in entries if entry["classification"] == "create_note"]
    max_refs = max((len(entry["referenced_by"]) for entry in create_entries), default=1)
    max_locations = max((len(entry["source_locations"]) for entry in create_entries), default=1)

    scored_entries: list[dict[str, Any]] = []
    for entry in entries:
        referenced_by_score = _normalized_count(len(entry["referenced_by"]), max_refs)
        governance_importance = _governance_importance(entry)
        graph_centrality = _normalized_count(len(entry["source_locations"]), max_locations)
        unresolved_impact = 1.0 if entry["classification"] == "create_note" and not entry["existing_note"] else 0.0
        ambiguity_penalty = _ambiguity_penalty(entry)
        raw_score = round(
            (referenced_by_score * 0.30)
            + (governance_importance * 0.30)
            + (graph_centrality * 0.20)
            + (unresolved_impact * 0.10)
            - (ambiguity_penalty * 0.10),
            4,
        )
        score = raw_score if entry["classification"] == "create_note" else -1.0
        scored_entries.append(
            {
                **entry,
                "score_components": {
                    "referenced_by_count": round(referenced_by_score, 4),
                    "governance_importance": round(governance_importance, 4),
                    "graph_centrality": round(graph_centrality, 4),
                    "unresolved_impact": round(unresolved_impact, 4),
                    "ambiguity_penalty": round(ambiguity_penalty, 4),
                },
                "priority_score": round(score, 4),
                "priority_level": _priority_level_for_score(score),
            }
        )

    scored_entries.sort(key=lambda entry: (-entry["priority_score"], entry["name"]))
    return {
        "project": {
            "name": "automatic-cognition-note-planner-v1",
            "generated_on": date.today().isoformat(),
        },
        "formula": {
            "referenced_by_count": 0.30,
            "governance_importance": 0.30,
            "graph_centrality": 0.20,
            "unresolved_impact": 0.10,
            "ambiguity_penalty": -0.10,
        },
        "entries": scored_entries,
        "verification": {
            "priorities_generated": bool(scored_entries),
            "runtime_sources_have_negative_score": all(
                entry["priority_score"] < 0
                for entry in scored_entries
                if _is_plain_source_reference(str(entry["name"]), str(entry["inferred_category"]))
            ),
            "governance_core_ranked_high": any(
                entry["priority_level"] in {"P0", "P1"}
                and "治理" in "".join(entry["referenced_by"] + entry["source_locations"])
                for entry in scored_entries
                if entry["classification"] == "create_note"
            ),
        },
    }


def plan_note_batches(repo_root: Path) -> dict[str, Any]:
    score_payload = score_note_priority(repo_root)
    scored_entries = score_payload["entries"]
    eligible_entries = [
        entry
        for entry in scored_entries
        if entry["classification"] == "create_note" and not entry["existing_note"] and entry["priority_score"] >= 0
    ]
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for entry in eligible_entries:
        grouped[_semantic_domain(entry)].append(entry)

    batches: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    for domain in sorted(grouped):
        domain_entries = sorted(grouped[domain], key=lambda entry: (-entry["priority_score"], entry["name"]))
        while domain_entries:
            chunk = domain_entries[:5]
            domain_entries = domain_entries[5:]
            batch_id = f"batch-{len(batches) + 1:02d}"
            batches.append(
                {
                    "id": batch_id,
                    "semantic_domain": domain,
                    "governance_validator_required": True,
                    "notes": [entry["name"] for entry in chunk],
                    "priority_levels": [entry["priority_level"] for entry in chunk],
                    "validation_commands": [
                        "python scripts/extract_cognition_candidates.py",
                        "python scripts/classify_graph_eligibility.py",
                        "python scripts/score_note_priority.py",
                        "python scripts/plan_note_batches.py",
                        "agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh",
                    ],
                }
            )

    for entry in scored_entries:
        if entry["existing_note"]:
            excluded.append({"name": entry["name"], "reason": "note_already_exists"})
        elif entry["classification"] != "create_note":
            excluded.append({"name": entry["name"], "reason": entry["classification"]})
        elif entry["priority_score"] < 0:
            excluded.append({"name": entry["name"], "reason": "negative_priority_score"})

    return {
        "project": {
            "name": "automatic-cognition-note-planner-v1",
            "generated_on": date.today().isoformat(),
        },
        "constraints": {
            "max_notes_per_batch": 5,
            "semantic_domain_mixing": "forbidden",
            "runtime_boundary_crossing": "forbidden",
            "governance_validator_required": True,
        },
        "batches": batches,
        "excluded": excluded,
        "verification": {
            "batches_generated": bool(batches),
            "no_batch_exceeds_limit": all(len(batch["notes"]) <= 5 for batch in batches),
            "runtime_source_not_selected": all(
                not _is_plain_source_reference(str(entry["name"]), str(entry["inferred_category"]))
                for batch in batches
                for entry in eligible_entries
                if entry["name"] in batch["notes"]
            ),
        },
    }


def write_candidate_outputs(repo_root: Path) -> tuple[Path, Path]:
    payload = build_candidate_concepts(repo_root)
    reports_root = (repo_root / REPORTS_ROOT).resolve()
    reports_root.mkdir(parents=True, exist_ok=True)
    yaml_path = reports_root / "candidate_concepts.yaml"
    snapshot_path = reports_root / "reference_graph_snapshot.json"
    yaml_payload = dict(payload)
    snapshot = yaml_payload.pop("reference_graph_snapshot")
    yaml_path.write_text(dump_yaml(yaml_payload), encoding="utf-8")
    snapshot_path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return yaml_path, snapshot_path


def write_classification_output(repo_root: Path) -> Path:
    payload = classify_graph_eligibility(repo_root)
    reports_root = (repo_root / REPORTS_ROOT).resolve()
    reports_root.mkdir(parents=True, exist_ok=True)
    output_path = reports_root / "graph_eligibility_report.yaml"
    output_path.write_text(dump_yaml(payload), encoding="utf-8")
    return output_path


def write_priority_output(repo_root: Path) -> Path:
    payload = score_note_priority(repo_root)
    reports_root = (repo_root / REPORTS_ROOT).resolve()
    reports_root.mkdir(parents=True, exist_ok=True)
    output_path = reports_root / "note_priority_scores.yaml"
    output_path.write_text(dump_yaml(payload), encoding="utf-8")
    return output_path


def write_batch_output(repo_root: Path) -> Path:
    payload = plan_note_batches(repo_root)
    reports_root = (repo_root / REPORTS_ROOT).resolve()
    reports_root.mkdir(parents=True, exist_ok=True)
    output_path = reports_root / "auto_note_plan.yaml"
    output_path.write_text(dump_yaml(payload), encoding="utf-8")
    return output_path


def _scan_markdown_targets(repo_root: Path) -> list[Path]:
    targets = [
        repo_root / COGNITION_ROOT / "current-system-structure",
        repo_root / COGNITION_ROOT / "GOVERNANCE",
        repo_root / COGNITION_ROOT / "REVIEWS",
        repo_root / COGNITION_ROOT / "NOTE_CONTRACTS.md",
        repo_root / COGNITION_ROOT / "ONTOLOGY.md",
        repo_root / COGNITION_ROOT / "CURRENT_BASELINE.md",
        repo_root / "docs/governance/cognition_note_authoring_contract.md",
    ]
    markdown_paths: list[Path] = []
    for target in targets:
        if target.is_file():
            markdown_paths.append(target)
            continue
        if target.is_dir():
            markdown_paths.extend(path for path in sorted(target.rglob("*.md")) if "_templates" not in path.parts)
    return markdown_paths


def _parse_inventory_mapping(text: str) -> dict[str, Any]:
    normalized_lines: list[str] = []
    for line in text.splitlines():
        match = re.match(r"^(\s*)-\s+([^:\s][^:]*?):\s*(.*)$", line)
        if match:
            indent, key, value = match.groups()
            normalized_lines.append(f"{indent}-")
            normalized_lines.append(f"{indent}  {key}: {value}".rstrip())
            continue
        normalized_lines.append(line)
    return parse_yaml_mapping("\n".join(normalized_lines))


def _build_note_index(repo_root: Path) -> dict[str, str]:
    note_index: dict[str, str] = {}
    root = repo_root / COGNITION_ROOT
    if not root.exists():
        return note_index
    for path in root.rglob("*.md"):
        if "_templates" in path.parts:
            continue
        note_index[path.stem] = path.relative_to(repo_root).as_posix()
    return note_index


def _title_for_note(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    match = FIRST_HEADING_PATTERN.search(text)
    return match.group(1).strip() if match else path.stem


def _extract_internal_note_targets(text: str) -> list[str]:
    return [match.group(1) for match in MD_LINK_PATTERN.finditer(text)]


def _normalize_internal_target(repo_root: Path, target: str) -> str | None:
    marker = "/agent-swarm-cognition/"
    if marker not in target:
        return None
    normalized = target.split(marker, 1)[1]
    candidate = Path("agent-swarm-cognition") / normalized
    full_path = repo_root / candidate
    if not full_path.exists():
        return None
    return candidate.as_posix()


def _extract_source_references(text: str) -> list[str]:
    found = []
    for chunk in CODE_SPAN_PATTERN.findall(text):
        if _looks_like_source_reference(chunk):
            found.append(chunk.strip())
    for match in PATH_PATTERN.finditer(text):
        candidate = match.group(1).strip()
        if _looks_like_source_reference(candidate):
            found.append(candidate)
    return sorted(set(found))


def _looks_like_source_reference(value: str) -> bool:
    return (
        value.startswith(RUNTIME_SOURCE_PREFIXES)
        or value.startswith(CONTRACT_SOURCE_PREFIXES)
        or value.startswith(REPORT_SOURCE_PREFIXES)
        or value in REPOSITORY_SOURCE_NAMES
        or value in HARD_FORBIDDEN_NAMES
        or value.endswith(".yaml")
    )


def _category_for_markdown_path(path: Path) -> str:
    parts = path.parts
    for part in parts:
        if part in GRAPH_SCOPE_DIRS:
            return GRAPH_SCOPE_DIRS[part]
    return "cognition_document"


def _category_for_note_name(name: str, note_index: dict[str, str]) -> str:
    relative_path = note_index.get(name)
    if not relative_path:
        return "candidate_concept"
    return _category_for_markdown_path(Path(relative_path))


def _category_for_source_reference(source_ref: str) -> str:
    if source_ref.startswith(RUNTIME_SOURCE_PREFIXES):
        return "runtime_source_reference"
    if source_ref.startswith(CONTRACT_SOURCE_PREFIXES):
        return "contract_reference"
    if source_ref.startswith(REPORT_SOURCE_PREFIXES):
        return "release_artifact"
    if source_ref in REPOSITORY_SOURCE_NAMES:
        return "repository_release_pointer"
    if source_ref.endswith(".yaml"):
        return "runtime_artifact_path"
    return "plain_source_reference"


def _upsert_candidate(
    candidates: dict[str, dict[str, Any]],
    *,
    name: str,
    referenced_by: Iterable[str],
    source_locations: Iterable[str],
    inferred_category: str,
    existing_note: bool,
    graph_eligible: bool,
    confidence: str,
) -> None:
    bucket = candidates.setdefault(
        name,
        {
            "referenced_by": [],
            "source_locations": [],
            "inferred_category": inferred_category,
            "existing_note": existing_note,
            "graph_eligible": graph_eligible,
            "confidence": [],
        },
    )
    bucket["referenced_by"].extend(item for item in referenced_by if item)
    bucket["source_locations"].extend(item for item in source_locations if item)
    bucket["existing_note"] = bool(bucket["existing_note"] or existing_note)
    bucket["graph_eligible"] = bool(bucket["graph_eligible"] or graph_eligible)
    if bucket["inferred_category"] in {"candidate_concept", "unknown", "cognition_document"}:
        bucket["inferred_category"] = inferred_category
    bucket["confidence"].append(confidence)


def _merge_confidence(values: Iterable[str]) -> str:
    ranked = {"high": 3, "medium": 2, "low": 1}
    best = "low"
    for value in values:
        if ranked.get(value, 0) > ranked[best]:
            best = value
    return best


def _as_strings(values: Iterable[Any]) -> list[str]:
    return [str(value) for value in values if str(value).strip()]


def _classify_candidate(
    *,
    name: str,
    referenced_by: list[str],
    inferred_category: str,
    existing_note: bool,
    confidence: str,
) -> tuple[str, str]:
    if _is_plain_source_reference(name, inferred_category):
        return "plain_source_reference", "Matches runtime/contract/report source guards and must remain non-graph."
    if name in HARD_FORBIDDEN_NAMES:
        return "plain_source_reference", "Hard-forbidden runtime artifact cannot be upgraded into a cognition note."
    if existing_note and inferred_category in {"governance", "entity", "flow", "invariant", "artifact", "impact", "baseline"}:
        return "create_note", "Existing graph-visible cognition note is preserved as an allowed graph node."
    if inferred_category in {"governance_concept", "runtime_cognition_abstraction", "architecture_cognition", "canonical_workflow_cognition"}:
        return "create_note", "Inventory marks this as a stable long-term cognition concept with graph value."
    if inferred_category in {"excluded_planner_abstraction", "covered_by_existing_note"}:
        return "ignore", "This target is explicitly excluded or already covered by an existing note."
    if inferred_category in {"review", "cognition_document"}:
        return "ignore", "Review and contract documents are inputs to planning, not candidate graph subjects."
    if confidence == "high" and len(referenced_by) >= 2 and inferred_category not in {"candidate_concept", "unknown"}:
        return "create_note", "High-confidence recurring concept with reusable architectural or governance value."
    if confidence == "low" and len(referenced_by) <= 1:
        return "ignore", "Low-information transient reference does not justify a stable cognition note."
    return "needs_human_review", "The concept boundary is not stable enough for automatic note creation."


def _is_plain_source_reference(name: str, inferred_category: str) -> bool:
    return inferred_category in {
        "runtime_source_reference",
        "contract_reference",
        "release_artifact",
        "repository_release_pointer",
        "runtime_artifact_path",
        "plain_source_reference",
    } or _looks_like_source_reference(name)


def _normalized_count(count: int, max_count: int) -> float:
    if max_count <= 0:
        return 0.0
    return count / max_count


def _governance_importance(entry: dict[str, Any]) -> float:
    inferred_category = str(entry["inferred_category"])
    name = str(entry["name"])
    if inferred_category in {"governance", "invariant", "governance_concept"}:
        return 1.0
    if inferred_category in {"entity", "runtime_cognition_abstraction", "architecture_cognition"}:
        return 0.8
    if inferred_category in {"artifact", "canonical_workflow_cognition"}:
        return 0.7
    if inferred_category in {"flow", "impact", "baseline"}:
        return 0.6
    if "不变量" in name:
        return 0.9
    return 0.4


def _ambiguity_penalty(entry: dict[str, Any]) -> float:
    confidence = str(entry["confidence"])
    if entry["classification"] == "needs_human_review":
        return 1.0
    if confidence == "low":
        return 0.8
    if confidence == "medium":
        return 0.4
    return 0.0


def _priority_level_for_score(score: float) -> str:
    for threshold, label in PRIORITY_LEVELS:
        if score >= threshold:
            return label
    return "P3"


def _semantic_domain(entry: dict[str, Any]) -> str:
    inferred_category = str(entry["inferred_category"])
    if inferred_category in {"governance", "invariant", "governance_concept"}:
        return "governance"
    if inferred_category in {"entity", "runtime_cognition_abstraction", "architecture_cognition"}:
        return "runtime-entities"
    if inferred_category in {"flow", "canonical_workflow_cognition"}:
        return "execution-flows"
    if inferred_category in {"artifact"}:
        return "state-artifacts"
    if inferred_category in {"impact"}:
        return "change-impact"
    return "misc"
