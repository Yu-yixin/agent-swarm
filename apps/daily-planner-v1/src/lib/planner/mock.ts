import { createBaseDay } from "@/lib/default-day";
import type { DayState, FeedbackEntry, PlannerContractInput, PlannerContractOutput, PlannerEvent, PlannerTask } from "@/lib/schema";
import { canTransition } from "@/lib/state-machine";
import { dayStateSchema, plannerContractOutputSchema } from "@/lib/schema";
import { rescheduleDay, selectCurrentTaskId } from "@/lib/scheduler";
import {
  buildId,
  extractEstimatedMinutes,
  formatLocalIso,
  inferEnergyFromText,
  inferTypeFromText,
  slugify,
  splitNaturalLanguageTasks,
} from "@/lib/utils";

function nextTaskSequence(tasks: PlannerTask[]): number {
  return tasks.reduce((highest, task) => {
    const match = task.id.match(/^task_(\d+)/);
    if (!match) {
      return highest;
    }

    return Math.max(highest, Number(match[1]));
  }, 0);
}

function ensureEventPresent(state: DayState, event: PlannerEvent): DayState {
  const alreadyPresent = state.events.some((existing) => existing.id === event.id);
  if (alreadyPresent) {
    return state;
  }
  return {
    ...state,
    events: [...state.events, event],
  };
}

function createTaskFromText(text: string, sequence: number): PlannerTask {
  const energy = inferEnergyFromText(text);
  const taskType = inferTypeFromText(text);
  const title = text.replace(/\s+/g, " ").trim();
  return {
    id: `task_${String(sequence).padStart(3, "0")}_${slugify(title)}`,
    title: title.length > 72 ? `${title.slice(0, 69)}...` : title,
    description: `Parsed from natural language input: ${title}`,
    type: taskType,
    tags: [taskType, `${energy}_energy`],
    importance: energy === "high" ? 4 : 3,
    urgency: /today|urgent|asap|before/i.test(text) ? 5 : 3,
    estimated_minutes: extractEstimatedMinutes(text),
    energy_required: energy,
    status: "pending",
    planned_start: null,
    planned_end: null,
    actual_minutes: null,
    feedback_history: [],
    ai_reason_hidden:
      energy === "high"
        ? "Placed into a focus-heavy slot because the task wording suggests deep work."
        : "Placed into a lighter slot to keep the day balanced around energy demand.",
  };
}

function applyNaturalLanguageTasks(state: DayState, event: PlannerEvent): DayState {
  const rawInput = event.payload.raw_input ?? event.payload.natural_language_input ?? "";
  const chunks = splitNaturalLanguageTasks(rawInput);
  const firstSequence = nextTaskSequence(state.tasks) + 1;
  const tasks = chunks.map((chunk, index) => createTaskFromText(chunk, firstSequence + index));
  const seeded = {
    ...state,
    tasks: [...state.tasks, ...tasks],
  };
  return rescheduleDay(seeded);
}

function updateTaskFeedback(task: PlannerTask, event: PlannerEvent): PlannerTask {
  const nextStatus = event.payload.new_status;
  const canReachDirectly = nextStatus ? canTransition(task.status, nextStatus) : false;
  const canReachViaDoing =
    nextStatus !== undefined &&
    canTransition(task.status, "doing") &&
    canTransition("doing", nextStatus);

  if (!nextStatus || (!canReachDirectly && !canReachViaDoing)) {
    return task;
  }

  const entry: FeedbackEntry = {
    created_at: event.created_at,
    new_status: nextStatus,
    actual_minutes: event.payload.actual_minutes ?? null,
    energy: event.payload.energy ?? null,
    anxiety: event.payload.anxiety ?? null,
    note: event.payload.note ?? "",
  };

  return {
    ...task,
    status: nextStatus,
    actual_minutes: event.payload.actual_minutes ?? task.actual_minutes,
    feedback_history: [...task.feedback_history, entry],
  };
}

function applyTaskFeedback(state: DayState, event: PlannerEvent): DayState {
  const tasks = state.tasks.map((task) => {
    if (task.id !== event.task_id) {
      return task;
    }
    return updateTaskFeedback(task, event);
  });

  return rescheduleDay({
    ...state,
    tasks,
    current_user_state: {
      energy: event.payload.energy ?? state.current_user_state.energy,
      anxiety: event.payload.anxiety ?? state.current_user_state.anxiety,
      last_updated: event.created_at,
    },
  });
}

function applyStartTask(state: DayState, event: PlannerEvent): DayState {
  const tasks: PlannerTask[] = state.tasks.map((task) => {
    if (task.id !== event.task_id) {
      return task;
    }
    if (!canTransition(task.status, "doing")) {
      return task;
    }
    return {
      ...task,
      status: "doing",
    };
  });

  return {
    ...state,
    tasks,
    current_task_id: event.task_id ?? selectCurrentTaskId(tasks),
  };
}

function applyUserState(state: DayState, event: PlannerEvent): DayState {
  return {
    ...state,
    current_user_state: {
      energy: event.payload.energy ?? state.current_user_state.energy,
      anxiety: event.payload.anxiety ?? state.current_user_state.anxiety,
      last_updated: event.created_at,
    },
  };
}

export function runMockPlanner(input: PlannerContractInput): PlannerContractOutput {
  let state = dayStateSchema.parse(ensureEventPresent(input.current_state, input.event));

  switch (input.event.type) {
    case "create_day":
      state = createBaseDay(new Date(input.event.created_at));
      state = ensureEventPresent(state, input.event);
      break;
    case "add_tasks_from_natural_language":
      state = applyNaturalLanguageTasks(state, input.event);
      break;
    case "start_task":
      state = applyStartTask(state, input.event);
      break;
    case "task_feedback":
      state = applyTaskFeedback(state, input.event);
      break;
    case "update_user_state":
      state = applyUserState(state, input.event);
      break;
    case "regenerate_schedule":
      state = rescheduleDay(state);
      break;
    default:
      break;
  }

  const changedTasks =
    input.event.task_id === null || input.event.task_id === undefined
      ? state.tasks.map((task) => task.id)
      : [input.event.task_id];

  return plannerContractOutputSchema.parse({
    updated_state: state,
    summary: {
      changed_tasks: changedTasks,
      current_task_id: state.current_task_id,
      reason:
        input.event.type === "task_feedback"
          ? "Feedback updated the schedule and selected the best remaining next task."
          : "Tasks were parsed or rescheduled using the local planner fallback.",
    },
  });
}

export function buildPlannerInput(
  currentState: DayState,
  event: PlannerEvent,
  instruction = "Update the planner state. Preserve history. Return valid JSON only.",
): PlannerContractInput {
  return {
    current_state: currentState,
    event,
    instruction,
  };
}

export function createEvent(event: Omit<PlannerEvent, "id" | "created_at">): PlannerEvent {
  return {
    ...event,
    id: buildId("event"),
    created_at: formatLocalIso(),
  };
}
