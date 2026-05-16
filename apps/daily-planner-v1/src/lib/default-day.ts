import type { DayState, PlannerEvent } from "@/lib/schema";
import { buildId, formatLocalIso, todayDateString } from "@/lib/utils";

export function createBaseDay(now = new Date()): DayState {
  return {
    version: "0.1.0",
    date: todayDateString(now),
    day_status: "active",
    energy_template: {
      high: [
        { start: "09:00", end: "11:20" },
        { start: "15:00", end: "18:00" },
      ],
      low: [{ start: "12:00", end: "14:00" }],
      normal: [
        { start: "08:00", end: "09:00" },
        { start: "11:20", end: "12:00" },
        { start: "14:00", end: "15:00" },
        { start: "18:00", end: "22:00" },
      ],
    },
    current_user_state: {
      energy: 3,
      anxiety: 2,
      last_updated: formatLocalIso(now),
    },
    tasks: [],
    current_task_id: null,
    events: [],
  };
}

export function createDayEvents(rawInput: string, now = new Date()): PlannerEvent[] {
  return [
    {
      id: buildId("event"),
      type: "create_day",
      created_at: formatLocalIso(now),
      payload: {
        note: "Create a new day from natural language input.",
      },
      task_id: null,
    },
    {
      id: buildId("event"),
      type: "add_tasks_from_natural_language",
      created_at: formatLocalIso(now),
      payload: {
        raw_input: rawInput,
      },
      task_id: null,
    },
  ];
}
