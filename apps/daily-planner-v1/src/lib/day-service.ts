import { createBaseDay, createDayEvents } from "@/lib/default-day";
import { runPlanner } from "@/lib/planner";
import { buildPlannerInput, createEvent } from "@/lib/planner/mock";
import type { DayState, PlannerContractOutput, PlannerEvent, TaskStatus } from "@/lib/schema";
import { plannerEventSchema } from "@/lib/schema";
import { ensureCurrentDay, readCurrentDay, writeCurrentDay } from "@/lib/storage";

export async function getDayState(): Promise<DayState> {
  return ensureCurrentDay();
}

export async function createDayFromNaturalLanguage(rawInput: string): Promise<PlannerContractOutput> {
  const baseDay = createBaseDay();
  const dayEvents = createDayEvents(rawInput);
  const [createDayEvent, addTasksEvent] = dayEvents;
  baseDay.events = [createDayEvent];
  const result = await runPlanner(buildPlannerInput(baseDay, addTasksEvent));
  await writeCurrentDay(result.updated_state);
  return result;
}

export async function submitTaskFeedback(params: {
  taskId: string;
  newStatus: TaskStatus;
  actualMinutes?: number | null;
  energy?: number | null;
  anxiety?: number | null;
  note?: string;
}): Promise<PlannerContractOutput> {
  const currentState = await readCurrentDay();
  const event = createEvent({
    type: "task_feedback",
    task_id: params.taskId,
    payload: {
      new_status: params.newStatus,
      actual_minutes: params.actualMinutes ?? null,
      energy: params.energy ?? null,
      anxiety: params.anxiety ?? null,
      note: params.note ?? "",
    },
  });

  const result = await runPlanner(buildPlannerInput(currentState, event));
  await writeCurrentDay(result.updated_state);
  return result;
}

export async function startTask(taskId: string): Promise<PlannerContractOutput> {
  const currentState = await readCurrentDay();
  const event = createEvent({
    type: "start_task",
    task_id: taskId,
    payload: {},
  });
  const result = await runPlanner(buildPlannerInput(currentState, event));
  await writeCurrentDay(result.updated_state);
  return result;
}

export async function regenerateSchedule(note?: string): Promise<PlannerContractOutput> {
  const currentState = await readCurrentDay();
  const event = createEvent({
    type: "regenerate_schedule",
    task_id: null,
    payload: {
      note: note ?? "User requested a manual refresh of remaining tasks.",
    },
  });
  const result = await runPlanner(buildPlannerInput(currentState, event));
  await writeCurrentDay(result.updated_state);
  return result;
}

export async function applyPlannerEvent(event: PlannerEvent): Promise<PlannerContractOutput> {
  const parsedEvent = plannerEventSchema.parse(event);
  const currentState = await readCurrentDay();
  const result = await runPlanner(buildPlannerInput(currentState, parsedEvent));
  await writeCurrentDay(result.updated_state);
  return result;
}
