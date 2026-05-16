import type { DayState, EnergyLevel, PlannerTask } from "@/lib/schema";
import { minutesToTime, sortByTime, timeToMinutes } from "@/lib/utils";

type WindowSlot = {
  energy: EnergyLevel;
  start: number;
  end: number;
};

type OccupiedRange = {
  start: number;
  end: number;
};

function flattenWindows(state: DayState): WindowSlot[] {
  const slots: WindowSlot[] = [];
  for (const energy of ["high", "normal", "low"] as const) {
    for (const window of state.energy_template[energy]) {
      slots.push({
        energy,
        start: timeToMinutes(window.start),
        end: timeToMinutes(window.end),
      });
    }
  }
  return slots.sort((left, right) => left.start - right.start);
}

function preferredWindows(slots: WindowSlot[], energy: EnergyLevel): WindowSlot[] {
  const exact = slots.filter((slot) => slot.energy === energy);
  if (exact.length > 0) {
    return exact;
  }
  return slots;
}

function findStartInSlot(
  slot: WindowSlot,
  estimatedMinutes: number,
  minStart: number,
  occupied: OccupiedRange[],
): number | null {
  let candidate = Math.max(slot.start, minStart);
  const blockingRanges = occupied
    .filter((range) => range.end > slot.start && range.start < slot.end)
    .sort((left, right) => left.start - right.start);

  for (const range of blockingRanges) {
    if (candidate + estimatedMinutes <= range.start) {
      return candidate;
    }
    if (candidate < range.end) {
      candidate = range.end;
    }
  }

  if (candidate + estimatedMinutes <= slot.end) {
    return candidate;
  }

  return null;
}

function scheduleTask(
  task: PlannerTask,
  slots: WindowSlot[],
  cursor: number,
  occupied: OccupiedRange[],
): PlannerTask {
  const desired = preferredWindows(slots, task.energy_required);
  for (const slot of desired) {
    const start = findStartInSlot(slot, task.estimated_minutes, cursor, occupied);
    if (start !== null) {
      return {
        ...task,
        planned_start: minutesToTime(start),
        planned_end: minutesToTime(start + task.estimated_minutes),
      };
    }
  }

  for (const slot of slots) {
    const start = findStartInSlot(slot, task.estimated_minutes, cursor, occupied);
    if (start !== null) {
      return {
        ...task,
        planned_start: minutesToTime(start),
        planned_end: minutesToTime(start + task.estimated_minutes),
      };
    }
  }

  const fallbackStart = Math.max(cursor, slots.at(-1)?.end ?? 19 * 60);
  return {
    ...task,
    planned_start: minutesToTime(fallbackStart),
    planned_end: minutesToTime(fallbackStart + task.estimated_minutes),
  };
}

export function selectCurrentTaskId(tasks: PlannerTask[]): string | null {
  const doing = sortByTime(tasks).find((task) => task.status === "doing");
  if (doing) {
    return doing.id;
  }

  const active = sortByTime(tasks).find((task) =>
    ["pending", "rescheduled", "not_done"].includes(task.status),
  );
  if (active) {
    return active.id;
  }

  const blocked = sortByTime(tasks).find((task) => task.status === "blocked");
  return blocked?.id ?? null;
}

export function rescheduleDay(state: DayState): DayState {
  const slots = flattenWindows(state);
  let cursor = slots[0]?.start ?? 8 * 60;
  const completed = state.tasks.filter((task) => ["done", "skipped"].includes(task.status));
  const occupied: OccupiedRange[] = completed
    .filter((task) => task.planned_start && task.planned_end)
    .map((task) => ({
      start: timeToMinutes(task.planned_start ?? "00:00"),
      end: timeToMinutes(task.planned_end ?? "00:00"),
    }))
    .sort((left, right) => left.start - right.start);
  const active = state.tasks
    .filter((task) => !["done", "skipped"].includes(task.status))
    .sort((left, right) => {
      const priorityA = left.importance + left.urgency + (left.status === "blocked" ? -2 : 0);
      const priorityB = right.importance + right.urgency + (right.status === "blocked" ? -2 : 0);
      return priorityB - priorityA;
    });

  const scheduled = active.map((task) => {
    const nextTask = scheduleTask(task, slots, cursor, occupied);
    if (nextTask.planned_start && nextTask.planned_end) {
      occupied.push({
        start: timeToMinutes(nextTask.planned_start),
        end: timeToMinutes(nextTask.planned_end),
      });
      occupied.sort((left, right) => left.start - right.start);
    }
    cursor = timeToMinutes(nextTask.planned_end ?? nextTask.planned_start ?? minutesToTime(cursor));
    return nextTask;
  });

  const tasks = sortByTime([...completed, ...scheduled]);
  return {
    ...state,
    tasks,
    current_task_id: selectCurrentTaskId(tasks),
  };
}
