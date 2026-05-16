import type { TaskStatus } from "@/lib/schema";

const transitions: Record<TaskStatus, TaskStatus[]> = {
  pending: ["doing", "skipped", "rescheduled"],
  doing: ["done", "blocked", "not_done", "skipped"],
  blocked: ["pending", "rescheduled", "skipped", "done"],
  not_done: ["pending", "rescheduled", "skipped", "done"],
  rescheduled: ["pending", "doing", "skipped"],
  skipped: ["pending", "rescheduled"],
  done: [],
};

export function canTransition(from: TaskStatus, to: TaskStatus): boolean {
  return transitions[from].includes(to);
}

export function allowedTransitionsFor(status: TaskStatus): TaskStatus[] {
  return transitions[status];
}
