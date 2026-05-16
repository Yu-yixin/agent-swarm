import { describe, expect, it } from "vitest";

import { createBaseDay } from "@/lib/default-day";
import { buildPlannerInput, runMockPlanner } from "@/lib/planner/mock";
import { createEvent } from "@/lib/planner/mock";
import { dayStateSchema } from "@/lib/schema";

describe("mock planner contract", () => {
  it("creates valid JSON state from natural language input", () => {
    const state = createBaseDay(new Date("2026-05-16T09:00:00+01:00"));
    const createEventPayload = createEvent({
      type: "add_tasks_from_natural_language",
      task_id: null,
      payload: {
        raw_input: "Write planner schema 60m\nReply to stakeholder emails 30m",
      },
    });

    const result = runMockPlanner(buildPlannerInput(state, createEventPayload));
    const parsed = dayStateSchema.parse(result.updated_state);

    expect(parsed.tasks).toHaveLength(2);
    expect(parsed.current_task_id).toBe(parsed.tasks[0]?.id ?? null);
    expect(new Set(parsed.tasks.map((task) => task.id)).size).toBe(parsed.tasks.length);
    expect(parsed.tasks[0]?.planned_start).not.toBeNull();
  });

  it("preserves task IDs and feedback history after feedback", () => {
    const state = createBaseDay(new Date("2026-05-16T09:00:00+01:00"));
    const created = runMockPlanner(
      buildPlannerInput(
        state,
        createEvent({
          type: "add_tasks_from_natural_language",
          task_id: null,
          payload: {
            raw_input: "Write planner schema 60m\nDebug event route 90m",
          },
        }),
      ),
    );

    const taskId = created.updated_state.tasks.find((task) => task.title.includes("Write planner schema"))?.id;
    expect(taskId).toBeTruthy();

    const feedbackResult = runMockPlanner(
      buildPlannerInput(
        created.updated_state,
        createEvent({
          type: "task_feedback",
          task_id: taskId,
          payload: {
            new_status: "blocked",
            actual_minutes: 40,
            energy: 2,
            anxiety: 4,
            note: "Got stuck on response parsing.",
          },
        }),
      ),
    );

    const doneTask = feedbackResult.updated_state.tasks.find((task) => task.id === taskId);
    const nextTask = feedbackResult.updated_state.tasks.find((task) => task.status === "pending");

    expect(doneTask?.id).toBe(taskId);
    expect(doneTask?.feedback_history).toHaveLength(1);
    expect(feedbackResult.updated_state.current_task_id).toBe(nextTask?.id);
  });
});
