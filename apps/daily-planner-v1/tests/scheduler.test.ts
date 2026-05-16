import { describe, expect, it } from "vitest";

import { createBaseDay } from "@/lib/default-day";
import { rescheduleDay } from "@/lib/scheduler";

describe("scheduler", () => {
  it("does not overlap pending work onto a completed time block", () => {
    const state = createBaseDay(new Date("2026-05-16T09:00:00+01:00"));
    state.tasks = [
      {
        id: "task_done",
        title: "Completed focus task",
        description: "Already finished.",
        type: "coding",
        tags: ["coding", "high_energy"],
        importance: 4,
        urgency: 3,
        estimated_minutes: 60,
        energy_required: "high",
        status: "done",
        planned_start: "09:00",
        planned_end: "10:00",
        actual_minutes: 50,
        feedback_history: [],
        ai_reason_hidden: "Finished earlier.",
      },
      {
        id: "task_pending",
        title: "Debug event route",
        description: "Needs 90 focused minutes.",
        type: "coding",
        tags: ["coding", "high_energy"],
        importance: 4,
        urgency: 3,
        estimated_minutes: 90,
        energy_required: "high",
        status: "pending",
        planned_start: null,
        planned_end: null,
        actual_minutes: null,
        feedback_history: [],
        ai_reason_hidden: "Should use the next viable high-energy slot.",
      },
    ];

    const updated = rescheduleDay(state);
    const pendingTask = updated.tasks.find((task) => task.id === "task_pending");

    expect(pendingTask?.planned_start).toBe("15:00");
    expect(updated.current_task_id).toBe("task_pending");
  });
});
