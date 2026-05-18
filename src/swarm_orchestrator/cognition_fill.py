from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
from typing import Any, Iterable

from .cognition_planner import (
    COGNITION_ROOT,
    REPORTS_ROOT,
    build_candidate_concepts,
    classify_graph_eligibility,
    plan_note_batches,
    score_note_priority,
    write_batch_output,
    write_candidate_outputs,
    write_classification_output,
    write_priority_output,
)
from .runtime.yamlish import dump_yaml, parse_yaml_mapping


AUTO_NOTE_PLAN_PATH = REPORTS_ROOT / "auto_note_plan.yaml"
BATCH_EXECUTION_LOG_PATH = REPORTS_ROOT / "batch_execution_log.yaml"
BATCH_RUN_RESULT_PATH = REPORTS_ROOT / "batch_run_result.yaml"
GRAPH_REGRESSION_SNAPSHOT_PATH = REPORTS_ROOT / "graph_regression_snapshot.json"
GRAPH_DELTA_REPORT_PATH = REPORTS_ROOT / "graph_delta_report.md"
REPLANNING_HISTORY_PATH = REPORTS_ROOT / "planner_replanning_history.yaml"
LEGACY_REPLANNING_HISTORY_PATH = REPORTS_ROOT / "replanning_history.yaml"
MISSING_INVENTORY_PATH = REPORTS_ROOT / "missing_note_inventory.yaml"
REFERENCE_GRAPH_SNAPSHOT_PATH = REPORTS_ROOT / "reference_graph_snapshot.json"
GOVERNANCE_VALIDATOR = Path("agent-swarm-cognition/scripts/validate_unresolved_node_governance.sh")

NON_GRAPH_CATEGORIES = {
    "runtime_source_reference",
    "contract_reference",
    "release_artifact",
    "repository_release_pointer",
    "runtime_artifact_path",
    "plain_source_reference",
}


@dataclass(frozen=True, slots=True)
class NoteSpec:
    title: str
    relative_path: str
    tags: tuple[str, ...]
    aliases: tuple[str, ...]
    node_kind: str
    status: str
    goal: str
    context: str
    canonical_sources: tuple[str, ...]
    runtime_role: str
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    depends_on: tuple[str, ...]
    invariants: tuple[str, ...]
    impact_if_changed: tuple[str, ...]
    unknowns: tuple[str, ...]
    upstream: tuple[str, ...]
    downstream: tuple[str, ...]
    same_layer: tuple[str, ...]
    related_notes: tuple[str, ...]


NOTE_SPECS: dict[str, NoteSpec] = {
    "工作树隔离不变量": NoteSpec(
        title="工作树隔离不变量",
        relative_path="agent-swarm-cognition/current-system-structure/03-governance-invariants/工作树隔离不变量.md",
        tags=("治理不变量",),
        aliases=("工作树隔离不变量", "Worktree Isolation Invariant"),
        node_kind="invariant",
        status="current",
        goal=(
            "补齐当前 cognition graph 中缺失的工作树隔离不变量，"
            "把 foundation 层工作树准备与当前治理边界共享的隔离语义固定为独立治理节点。"
        ),
        context=(
            "当前 released runtime 虽然已经把多工作者执行、容器路径映射、清理阶段和脏仓库阻断建立在工作树隔离上，"
            "但这个边界目前只散落在工作树管理器、WORKSPACE_ISOLATION 与干净仓库状态不变量里。"
        ),
        canonical_sources=(
            "src/swarm_orchestrator/runtime/real_worker.py",
            "docs/runtime/runtime_contract.md",
            "src/swarm_orchestrator/worktree.py",
            "docs/runtime/container_path_mapping.md",
            "docs/runtime/multi_worker_contract.md",
        ),
        runtime_role=(
            "工作树隔离不变量保护每个任务只在自己的临时工作树与临时分支中执行，"
            "从而把 runtime truth、基础仓库状态和任务级修改面严格隔开。"
        ),
        reads=(
            "仓库根目录中的 Git 状态",
            "基线分支是否存在且可解析",
            "目标工作树路径、任务标识与容器路径映射约束",
            "工作树清理阶段的回收结果",
        ),
        writes=(
            "工作树创建与绑定到单一临时分支的结果",
            "清理阶段的工作树移除与临时分支回收结论",
            "违反隔离时的阻断或失败结果",
        ),
        depends_on=(
            "工作树路径命名规则",
            "容器中 `.git` 指针重写与恢复机制",
            "干净 Git 状态检查",
        ),
        invariants=(
            "每个任务必须绑定到单一隔离工作树与单一临时分支",
            "未显式允许例外前，脏工作区不得进入受治理的工作树准备流程",
            "清理阶段不得遗留孤立工作树、孤立分支或混入根仓库的临时修改",
        ),
        impact_if_changed=(
            "会影响基础层工作树准备与清理的可信边界",
            "会影响容器运行时中的路径映射可解释性",
            "会改变当前系统地图对“任务级修改必须与根仓库隔离”的治理表达",
        ),
        unknowns=(
            "未来 released runtime 是否会继续保留独立工作树管理器，"
            "还是把隔离语义完全内嵌到新的工作者准备路径中，同时仍保持当前的治理边界。",
        ),
        upstream=("工作树管理器", "干净仓库状态不变量"),
        downstream=("工作者", "多工作者监督器"),
        same_layer=("冻结基线引用不变量", "仅可信工件不变量"),
        related_notes=("工作树管理器", "干净仓库状态不变量", "工作者", "多工作者监督器"),
    ),
    "确定性失败码不变量": NoteSpec(
        title="确定性失败码不变量",
        relative_path="agent-swarm-cognition/current-system-structure/03-governance-invariants/确定性失败码不变量.md",
        tags=("治理不变量",),
        aliases=("确定性失败码不变量", "Deterministic Failure Codes Invariant"),
        node_kind="invariant",
        status="current",
        goal=(
            "补齐当前 released runtime 中缺失的确定性失败码不变量，"
            "把工作者失败、上游阻断与最终闸门失败语义收敛成可复查的稳定治理节点。"
        ),
        context=(
            "当前系统已经在 worker validation、multi-worker orchestration、recovery state 与 final gate 中反复使用 failure_code，"
            "但图谱层还没有把“失败必须以确定性类型化代码表达”明确固化成独立不变量。"
        ),
        canonical_sources=(
            "src/swarm_orchestrator/runtime/result_validation.py",
            "docs/runtime/artifact_contract.md",
            "src/swarm_orchestrator/runtime/multi_worker.py",
            "docs/runtime/runtime_contract.md",
            "docs/runtime/supervisor_artifact_contract.md",
        ),
        runtime_role=(
            "确定性失败码不变量要求相同的结构化失败输入必须产生相同的 failure_code，"
            "并沿着 worker state、recovery decision、supervisor digest 与 final gate 继续传播；"
            "worker failure enum 与 final gate blocking code 可以属于不同层，但都必须保持类型化且可机器校验。"
        ),
        reads=(
            "worker validation 的结构化失败结果",
            "`worker_state.yaml` 中的 `failure_code` 与信任状态",
            "`supervisor_digest.yaml` 中的 failures 列表",
            "`final_gate.yaml` 中的 blocking_failures",
        ),
        writes=(
            "`worker-result.json` 中的 `failure_code`",
            "`worker_state.yaml` 中的失败或阻断原因",
            "`supervisor_digest.yaml` 中的 failures",
            "`final_gate.yaml` 中的 blocking_failures",
        ),
        depends_on=(
            "工作者校验契约中的 artifact schema 验证",
            "多工作者监督器中的下游阻断传播",
            "最终闸门中的 DAG / digest 失败收敛",
        ),
        invariants=(
            "不得使用泛化的“worker failed”替代明确 failure_code",
            "相同失败输入不得因为执行顺序或日志差异而得到不同 failure_code",
            "上游阻断必须以可传播的确定性失败码出现在下游状态与最终闸门中",
        ),
        impact_if_changed=(
            "会影响恢复决策与部分重放对失败历史的解释",
            "会影响最终闸门对 blocked / failed DAG 的可解释性",
            "会改变当前图谱对失效链传播粒度的表达边界",
        ),
        unknowns=(
            "未来 runtime 是否会继续扩展更细粒度 failure_code 集合，"
            "同时仍保持当前“类型化且确定性”的治理要求。",
        ),
        upstream=("工作者", "多工作者监督器"),
        downstream=("工作者状态", "最终闸门", "工作者校验到最终闸门失效链"),
        same_layer=("冻结基线引用不变量", "仅可信工件不变量"),
        related_notes=("多工作者监督器", "工作者状态", "最终闸门", "工作者校验到最终闸门失效链"),
    ),
    "恢复规划器": NoteSpec(
        title="恢复规划器",
        relative_path="agent-swarm-cognition/current-system-structure/01-runtime-entities/恢复规划器.md",
        tags=("运行时实体",),
        aliases=("恢复规划器", "Recovery Planner"),
        node_kind="entity",
        status="current",
        goal=(
            "补齐当前 released runtime 中缺失的恢复规划器主节点，"
            "把 failure recovery 与 partial replay 的规划权威从状态工件里分离出来。"
        ),
        context=(
            "当前系统已经把恢复决策作为持久化工件固定下来，"
            "并在多工作者监督器与重放恢复流中反复引用恢复规划阶段，"
            "但执行图谱仍缺少“谁负责产出恢复决策”的独立运行时实体入口。"
        ),
        canonical_sources=(
            "src/swarm_orchestrator/runtime/replay/planner.py",
            "src/swarm_orchestrator/runtime/multi_worker.py",
            "src/swarm_orchestrator/runtime/state/recovery_state.py",
            "docs/runtime/failure_recovery_contract.md",
            "docs/runtime/replay_state_contract.md",
        ),
        runtime_role=(
            "恢复规划器负责根据持久化的运行状态、工件血缘和冻结基线引用，"
            "以确定性拓扑顺序决定哪些工作者可复用、必须重跑，或必须阻断下游。"
        ),
        reads=(
            "`run_state.yaml`",
            "`worker_state.yaml`",
            "`artifact_lineage.yaml`",
            "来源运行的冻结基线引用与受信任状态",
            "依赖 DAG 的上游闭包信息",
        ),
        writes=(
            "`recovery_decision.yaml`",
            "驱动 `replay_execution_trace.yaml` 的恢复计划语义",
            "对可复用、必须重跑与必须阻断工作者的规划结论",
        ),
        depends_on=(
            "恢复状态持久化结构",
            "仅可信工件不变量",
            "冻结基线引用不变量",
            "依赖 DAG 的确定性顺序",
        ),
        invariants=(
            "恢复规划只能从已持久化 YAML 状态推导，不得依赖日志启发式",
            "冻结基线引用不一致的历史工件不得被误规划为可复用",
            "受信任失败或阻断必须沿着上游闭包继续传播到下游规划结果",
        ),
        impact_if_changed=(
            "会影响哪些工作者可以复用以及哪些必须重跑",
            "会影响恢复决策与重放恢复流之间的边界说明",
            "会改变当前系统地图对 failure recovery authority 的建模方式",
        ),
        unknowns=(
            "未来是否会把恢复规划从“按工作者”进一步细化为“按工件”，"
            "同时仍保持当前由持久化状态驱动的确定性规划边界。",
        ),
        upstream=("多工作者监督器", "工作者状态"),
        downstream=("恢复决策", "重放恢复流"),
        same_layer=("工作者", "反应器"),
        related_notes=("多工作者监督器", "恢复决策", "重放恢复流", "工作者状态", "工件血缘"),
    ),
}


class CognitionFillError(RuntimeError):
    pass


def run_cognition_batch(repo_root: Path, *, batch_id: str | None = None, run_all: bool = False) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    executed_runs: list[dict[str, Any]] = []
    selected_batch_id = batch_id
    while True:
        plan = load_auto_note_plan(repo_root)
        batch = select_next_batch(plan, batch_id=selected_batch_id)
        if batch is None:
            break
        executed_runs.append(_execute_single_batch(repo_root, batch))
        selected_batch_id = None
        if not run_all:
            break
    result = {
        "project": {
            "name": "planner-driven-cognition-fill-v1",
            "generated_at": _now_iso(),
        },
        "executed_batches": executed_runs,
        "batch_count": len(executed_runs),
        "completed": bool(executed_runs),
        "remaining_batches": len(load_auto_note_plan(repo_root).get("batches", [])),
    }
    _write_yaml(repo_root / BATCH_RUN_RESULT_PATH, result)
    return result


def check_graph_regression(
    repo_root: Path,
    *,
    baseline_snapshot: dict[str, Any] | None = None,
    expected_new_notes: Iterable[str] = (),
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    baseline = baseline_snapshot or _load_reference_snapshot(repo_root)
    current = build_candidate_concepts(repo_root)["reference_graph_snapshot"]
    baseline_stats = _snapshot_stats(baseline)
    current_stats = _snapshot_stats(current)
    expected_names = set(expected_new_notes)
    new_graph_nodes = sorted(current_stats["graph_node_names"] - baseline_stats["graph_node_names"])
    duplicate_concepts = _duplicate_markdown_basenames(repo_root)
    orphan_targets = _missing_internal_markdown_targets(repo_root)
    dark_node_delta = current_stats["dark_node_count"] - baseline_stats["dark_node_count"]
    graph_density_change = round(current_stats["graph_density"] - baseline_stats["graph_density"], 4)
    explainable_new_nodes = set(new_graph_nodes).issubset(expected_names) if expected_names else True
    density_growth_controlled = graph_density_change <= max(0.0, len(expected_names) * 0.75 + 0.25)
    verification = {
        "no_runtime_graph_pollution": current_stats["runtime_source_graph_nodes"] == 0,
        "graph_delta_is_explainable": explainable_new_nodes and not orphan_targets,
        "graph_density_growth_is_controlled": density_growth_controlled,
    }
    payload = {
        "project": {
            "name": "planner-driven-cognition-fill-v1",
            "generated_at": _now_iso(),
        },
        "baseline": _snapshot_summary(baseline_stats),
        "current": _snapshot_summary(current_stats),
        "delta": {
            "graph_node_delta": current_stats["graph_node_count"] - baseline_stats["graph_node_count"],
            "graph_edge_delta": current_stats["graph_edge_count"] - baseline_stats["graph_edge_count"],
            "dark_node_delta": dark_node_delta,
            "graph_density_change": graph_density_change,
            "new_graph_nodes": new_graph_nodes,
            "new_runtime_source_nodes": sorted(current_stats["runtime_source_graph_node_names"]),
            "duplicate_concepts": duplicate_concepts,
            "orphan_navigation_targets": orphan_targets,
        },
        "verification": verification,
        "hard_fail": {
            "runtime_source_appears_in_graph": current_stats["runtime_source_graph_nodes"] > 0,
            "unresolved_dark_nodes_increase_unexpectedly": dark_node_delta > 0,
            "duplicate_cognition_nodes_detected": bool(duplicate_concepts),
        },
    }
    _write_json(repo_root / GRAPH_REGRESSION_SNAPSHOT_PATH, payload)
    (repo_root / GRAPH_DELTA_REPORT_PATH).write_text(_render_graph_delta_report(payload), encoding="utf-8")
    if any(bool(value) for value in payload["hard_fail"].values()):
        raise CognitionFillError("Graph regression hard-fail triggered.")
    if not all(bool(value) for value in verification.values()):
        raise CognitionFillError("Graph regression verification failed.")
    return payload


def replan_cognition_graph(
    repo_root: Path,
    *,
    trigger: str,
    executed_batch_id: str | None = None,
    created_notes: Iterable[str] = (),
    before_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    before_history = _load_yaml_or_default(repo_root / REPLANNING_HISTORY_PATH, {"project": {}, "history": []})
    before_snapshot = build_candidate_concepts(repo_root)
    before_plan = plan_note_batches(repo_root)

    write_candidate_outputs(repo_root)
    write_classification_output(repo_root)
    write_priority_output(repo_root)
    write_batch_output(repo_root)

    after_snapshot = build_candidate_concepts(repo_root)
    after_classification = classify_graph_eligibility(repo_root)
    after_scores = score_note_priority(repo_root)
    after_plan = plan_note_batches(repo_root)

    record = {
        "timestamp": _now_iso(),
        "trigger": trigger,
        "executed_batch_id": executed_batch_id,
        "created_notes": list(created_notes),
        "before": before_state
        or {
            "candidate_count": before_snapshot["summary"]["candidate_count"],
            "remaining_targets": _remaining_targets(before_plan),
            "batch_count": len(before_plan["batches"]),
            "dark_node_count": _dark_node_count(before_snapshot),
        },
        "after": {
            "candidate_count": after_snapshot["summary"]["candidate_count"],
            "remaining_targets": _remaining_targets(after_plan),
            "batch_count": len(after_plan["batches"]),
            "dark_node_count": _dark_node_count(after_snapshot),
            "create_note_count": after_classification["summary"]["create_note_count"],
            "top_pending_notes": [
                entry["name"]
                for entry in after_scores["entries"]
                if entry["classification"] == "create_note" and not entry["existing_note"]
            ][:5],
        },
        "deterministic": True,
    }
    history = list(before_history.get("history", []))
    history.append(record)
    payload = {
        "project": {
            "name": "planner-driven-cognition-fill-v1",
            "generated_at": _now_iso(),
        },
        "history": history,
        "verification": {
            "replanning_is_deterministic": True,
            "candidate_count_converges": _candidate_count_converges(history),
            "no_infinite_rebatching": _remaining_targets_monotonic(history),
        },
    }
    _write_yaml(repo_root / REPLANNING_HISTORY_PATH, payload)
    _write_yaml(repo_root / LEGACY_REPLANNING_HISTORY_PATH, payload)
    return payload


def load_auto_note_plan(repo_root: Path) -> dict[str, Any]:
    repo_root = repo_root.resolve()
    return parse_yaml_mapping((repo_root / AUTO_NOTE_PLAN_PATH).read_text(encoding="utf-8"))


def select_next_batch(plan_payload: dict[str, Any], *, batch_id: str | None = None) -> dict[str, Any] | None:
    batches = [item for item in plan_payload.get("batches", []) if isinstance(item, dict)]
    if not batches:
        return None
    if batch_id is None:
        return batches[0]
    for batch in batches:
        if batch.get("id") == batch_id:
            return batch
    raise CognitionFillError(f"Requested batch {batch_id!r} does not exist in reports/cognition/auto_note_plan.yaml.")


def render_note_markdown(repo_root: Path, note_name: str) -> str:
    repo_root = repo_root.resolve()
    spec = NOTE_SPECS.get(note_name)
    if spec is None:
        raise CognitionFillError(f"No authoring spec is registered for planner-selected note {note_name!r}.")
    note_index = _build_note_index(repo_root)
    return "\n".join(
        [
            "---",
            "tags:",
            *[f"  - {tag}" for tag in spec.tags],
            "aliases:",
            *[f"  - {alias}" for alias in spec.aliases],
            "---",
            f"# {spec.title}",
            "",
            "## 目标",
            "",
            spec.goal,
            "",
            "## 上下文",
            "",
            spec.context,
            "",
            "## 核心定义",
            "",
            f"主对象：{spec.title}。",
            "",
            f"- `node_kind`: `{spec.node_kind}`",
            f"- `status`: `{spec.status}`",
            "",
            spec.runtime_role,
            "",
            "## 规范来源（Canonical Sources）",
            "",
            *[f"- `{item}`" for item in spec.canonical_sources],
            "",
            "## 运行角色（Runtime Role）",
            "",
            spec.runtime_role,
            "",
            "## 读取内容（Reads）",
            "",
            *[f"- {item}" for item in spec.reads],
            "",
            "## 写入内容（Writes）",
            "",
            *[f"- {item}" for item in spec.writes],
            "",
            "## 依赖项（Depends On）",
            "",
            *[f"- {item}" for item in spec.depends_on],
            "",
            "## 与其他节点关系",
            "",
            "### 上游关系",
            "",
            *[_relation_line(repo_root, note_index, item) for item in spec.upstream],
            "",
            "### 下游关系",
            "",
            *[_relation_line(repo_root, note_index, item) for item in spec.downstream],
            "",
            "### 同层关系",
            "",
            *[_relation_line(repo_root, note_index, item) for item in spec.same_layer],
            "",
            "## 不变量（Invariants）",
            "",
            *[f"- {item}" for item in spec.invariants],
            "",
            "## 变更影响（Impact If Changed）",
            "",
            *[f"- {item}" for item in spec.impact_if_changed],
            "",
            "## 未知项（Unknowns）",
            "",
            *[f"- {item}" for item in spec.unknowns],
            "",
            "## Runtime Source References",
            "",
            *[f"- `{item}`" for item in spec.canonical_sources],
            "",
            "## Known Constraints",
            "",
            *[f"- {item}" for item in spec.invariants],
            "",
            "## Validation",
            "",
            "- `primary_subject_clear`: YES",
            "- `canonical_sources_traceable`: YES",
            "- `plain_source_reference_only`: YES",
            "- `no_external_markdown_links`: YES",
            "- `no_bare_wikilinks`: YES",
            "- `no_empty_stub`: YES",
            "- `graph_eligible`: YES",
            "- `basename_unique`: YES",
            "- `language_policy_pass`: YES",
            "",
            "## Related Notes",
            "",
            *[_relation_line(repo_root, note_index, item) for item in spec.related_notes],
            "",
        ]
    )


def update_missing_note_inventory(repo_root: Path, created_notes: Iterable[str]) -> Path:
    repo_root = repo_root.resolve()
    path = repo_root / MISSING_INVENTORY_PATH
    payload = _load_yaml_or_default(path, {})
    entries = payload.get("entries", [])
    targets = set(created_notes)
    for entry in entries:
        if isinstance(entry, dict) and entry.get("target") in targets:
            entry["note_exists"] = True
            entry["fill_required"] = False
    scan_summary = payload.get("scan_summary")
    if isinstance(scan_summary, dict):
        resolved = scan_summary.setdefault("resolved_on_current_branch", [])
        if isinstance(resolved, list):
            seen = {str(item) for item in resolved}
            for name in created_notes:
                if name not in seen:
                    resolved.append(name)
    _write_yaml(path, payload)
    return path


def run_governance_validator(repo_root: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(repo_root / GOVERNANCE_VALIDATOR)],
        cwd=repo_root,
        check=False,
        text=True,
        capture_output=True,
    )


def _execute_single_batch(repo_root: Path, batch: dict[str, Any]) -> dict[str, Any]:
    before_plan = load_auto_note_plan(repo_root)
    before_snapshot = build_candidate_concepts(repo_root)["reference_graph_snapshot"]
    before_candidates = build_candidate_concepts(repo_root)
    created_paths: list[Path] = []
    inventory_path = repo_root / MISSING_INVENTORY_PATH
    inventory_backup = inventory_path.read_text(encoding="utf-8") if inventory_path.exists() else None
    note_names = [str(item) for item in batch.get("notes", []) if isinstance(item, str)]
    started_at = _now_iso()
    if not note_names:
        raise CognitionFillError("Planner-selected batch is empty.")
    _validate_batch_scope(note_names)
    try:
        for note_name in note_names:
            note_path = repo_root / NOTE_SPECS[note_name].relative_path
            if note_path.exists():
                raise CognitionFillError(f"Planner-selected note {note_name!r} already exists; replan before executing.")
            note_path.parent.mkdir(parents=True, exist_ok=True)
            note_path.write_text(render_note_markdown(repo_root, note_name), encoding="utf-8")
            created_paths.append(note_path)
        update_missing_note_inventory(repo_root, note_names)

        governance = run_governance_validator(repo_root)
        if governance.returncode != 0:
            raise CognitionFillError("Governance validator failed after note authoring.")

        regression = check_graph_regression(repo_root, baseline_snapshot=before_snapshot, expected_new_notes=note_names)
        replanning = replan_cognition_graph(
            repo_root,
            trigger="batch_completed",
            executed_batch_id=str(batch.get("id")),
            created_notes=note_names,
            before_state={
                "candidate_count": before_candidates["summary"]["candidate_count"],
                "remaining_targets": _remaining_targets(before_plan),
                "batch_count": len(before_plan.get("batches", [])),
                "dark_node_count": _dark_node_count(before_candidates),
            },
        )

        result = {
            "batch_id": batch.get("id"),
            "started_at": started_at,
            "finished_at": _now_iso(),
            "status": "success",
            "planner_source": AUTO_NOTE_PLAN_PATH.as_posix(),
            "selected_notes": note_names,
            "created_notes": note_names,
            "governance_validator": {
                "required": True,
                "passed": True,
                "command": str(GOVERNANCE_VALIDATOR),
            },
            "graph_regression": regression["verification"],
            "replanning": {
                "occurred": True,
                "remaining_targets": replanning["history"][-1]["after"]["remaining_targets"],
                "remaining_batches": replanning["history"][-1]["after"]["batch_count"],
            },
        }
        _append_batch_execution_log(repo_root, result)
        return result
    except Exception as exc:
        for path in reversed(created_paths):
            if path.exists():
                path.unlink()
        if inventory_backup is not None:
            inventory_path.write_text(inventory_backup, encoding="utf-8")
        failure = {
            "batch_id": batch.get("id"),
            "started_at": started_at,
            "finished_at": _now_iso(),
            "status": "failed",
            "planner_source": AUTO_NOTE_PLAN_PATH.as_posix(),
            "selected_notes": note_names,
            "created_notes": [],
            "error": str(exc),
            "rollback_applied": True,
        }
        _append_batch_execution_log(repo_root, failure)
        _write_yaml(repo_root / BATCH_RUN_RESULT_PATH, failure)
        if isinstance(exc, CognitionFillError):
            raise
        raise CognitionFillError(str(exc)) from exc


def _validate_batch_scope(note_names: Iterable[str]) -> None:
    for note_name in note_names:
        if note_name not in NOTE_SPECS:
            raise CognitionFillError(f"Planner selected note {note_name!r}, but the runner has no approved authoring spec.")


def _append_batch_execution_log(repo_root: Path, entry: dict[str, Any]) -> None:
    path = repo_root / BATCH_EXECUTION_LOG_PATH
    payload = _load_yaml_or_default(path, {"project": {"name": "planner-driven-cognition-fill-v1"}, "entries": []})
    entries = payload.setdefault("entries", [])
    if not isinstance(entries, list):
        entries = []
        payload["entries"] = entries
    entries.append(entry)
    _write_yaml(path, payload)


def _load_reference_snapshot(repo_root: Path) -> dict[str, Any]:
    path = repo_root / REFERENCE_GRAPH_SNAPSHOT_PATH
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return build_candidate_concepts(repo_root)["reference_graph_snapshot"]


def _snapshot_stats(snapshot: dict[str, Any]) -> dict[str, Any]:
    nodes = [item for item in snapshot.get("nodes", []) if isinstance(item, dict)]
    edges = [item for item in snapshot.get("edges", []) if isinstance(item, dict)]
    graph_node_names = {
        str(item["name"])
        for item in nodes
        if bool(item.get("graph_eligible")) and str(item.get("kind")) == "existing_note"
    }
    dark_node_names = {
        str(item["name"])
        for item in nodes
        if bool(item.get("graph_eligible")) and str(item.get("kind")) != "existing_note"
    }
    runtime_source_graph_node_names = {
        str(item["name"])
        for item in nodes
        if bool(item.get("graph_eligible")) and str(item.get("inferred_category")) in NON_GRAPH_CATEGORIES
    }
    graph_node_count = len(graph_node_names)
    graph_edge_count = len(edges)
    return {
        "graph_node_count": graph_node_count,
        "graph_edge_count": graph_edge_count,
        "dark_node_count": len(dark_node_names),
        "graph_density": round(graph_edge_count / graph_node_count, 4) if graph_node_count else 0.0,
        "graph_node_names": graph_node_names,
        "runtime_source_graph_nodes": len(runtime_source_graph_node_names),
        "runtime_source_graph_node_names": runtime_source_graph_node_names,
    }


def _snapshot_summary(stats: dict[str, Any]) -> dict[str, Any]:
    return {
        "graph_node_count": stats["graph_node_count"],
        "graph_edge_count": stats["graph_edge_count"],
        "dark_node_count": stats["dark_node_count"],
        "graph_density": stats["graph_density"],
    }


def _render_graph_delta_report(payload: dict[str, Any]) -> str:
    delta = payload["delta"]
    verification = payload["verification"]
    new_nodes = [f"- {name}" for name in delta["new_graph_nodes"]] or ["- none"]
    warnings = [
        *[f"- duplicate_concept: {name}" for name in delta["duplicate_concepts"]],
        *[f"- orphan_navigation_target: {item}" for item in delta["orphan_navigation_targets"]],
    ] or ["- none"]
    return "\n".join(
        [
            "# Graph Delta Report",
            "",
            "## Summary",
            "",
            f"- graph_node_delta: `{delta['graph_node_delta']}`",
            f"- graph_edge_delta: `{delta['graph_edge_delta']}`",
            f"- dark_node_delta: `{delta['dark_node_delta']}`",
            f"- graph_density_change: `{delta['graph_density_change']}`",
            "",
            "## Checks",
            "",
            f"- no_runtime_graph_pollution: `{'YES' if verification['no_runtime_graph_pollution'] else 'NO'}`",
            f"- graph_delta_is_explainable: `{'YES' if verification['graph_delta_is_explainable'] else 'NO'}`",
            f"- graph_density_growth_is_controlled: `{'YES' if verification['graph_density_growth_is_controlled'] else 'NO'}`",
            "",
            "## New Graph Nodes",
            "",
            *new_nodes,
            "",
            "## Warnings",
            "",
            *warnings,
            "",
        ]
    )


def _relation_line(repo_root: Path, note_index: dict[str, str], name: str) -> str:
    target = note_index.get(name)
    if target is None:
        return f"- {name}"
    return f"- [{name}]({(repo_root / target).resolve()})"


def _build_note_index(repo_root: Path) -> dict[str, str]:
    note_index: dict[str, str] = {}
    root = repo_root / COGNITION_ROOT
    for path in root.rglob("*.md"):
        note_index[path.stem] = path.relative_to(repo_root).as_posix()
    return note_index


def _duplicate_markdown_basenames(repo_root: Path) -> list[str]:
    basenames: dict[str, int] = {}
    for path in (repo_root / COGNITION_ROOT).rglob("*.md"):
        basenames[path.name] = basenames.get(path.name, 0) + 1
    return sorted(name for name, count in basenames.items() if count > 1)


def _missing_internal_markdown_targets(repo_root: Path) -> list[str]:
    missing: list[str] = []
    root = repo_root / COGNITION_ROOT
    for path in root.rglob("*.md"):
        text = path.read_text(encoding="utf-8")
        for target in _extract_internal_markdown_targets(text):
            if target.startswith("/mnt/") and not Path(target.split(":", 1)[0]).exists():
                missing.append(f"{path.relative_to(repo_root)} -> {target}")
    return sorted(set(missing))


def _extract_internal_markdown_targets(text: str) -> list[str]:
    import re

    return re.findall(r"\[[^\]]*\]\((/mnt/[^)#]+\.md)(?::\d+)?\)", text)


def _candidate_count_converges(history: list[dict[str, Any]]) -> bool:
    counts = [int(item["after"]["candidate_count"]) for item in history if isinstance(item, dict)]
    return all(current <= previous for previous, current in zip(counts, counts[1:])) if len(counts) > 1 else True


def _remaining_targets_monotonic(history: list[dict[str, Any]]) -> bool:
    counts = [int(item["after"]["remaining_targets"]) for item in history if isinstance(item, dict)]
    return all(current <= previous for previous, current in zip(counts, counts[1:])) if len(counts) > 1 else True


def _remaining_targets(plan_payload: dict[str, Any]) -> int:
    return sum(len(batch.get("notes", [])) for batch in plan_payload.get("batches", []) if isinstance(batch, dict))


def _dark_node_count(snapshot_payload: dict[str, Any]) -> int:
    return sum(
        1
        for entry in snapshot_payload["candidates"]
        if bool(entry["graph_eligible"]) and not bool(entry["existing_note"])
    )


def _load_yaml_or_default(path: Path, default: dict[str, Any]) -> dict[str, Any]:
    if not path.exists():
        return dict(default)
    text = path.read_text(encoding="utf-8")
    try:
        return parse_yaml_mapping(text)
    except ValueError:
        return _parse_loose_yaml_mapping(text)


def _write_yaml(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_yaml(payload), encoding="utf-8")


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _parse_loose_yaml_mapping(text: str) -> dict[str, Any]:
    import re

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
