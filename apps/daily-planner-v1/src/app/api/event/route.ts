import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { applyPlannerEvent, startTask, submitTaskFeedback } from "@/lib/day-service";
import { plannerEventSchema, taskStatusSchema } from "@/lib/schema";

const taskFeedbackRequestSchema = z.object({
  type: z.literal("task_feedback"),
  task_id: z.string(),
  payload: z.object({
    new_status: taskStatusSchema,
    actual_minutes: z.number().int().nonnegative().nullable().optional(),
    energy: z.number().int().min(1).max(5).nullable().optional(),
    anxiety: z.number().int().min(1).max(5).nullable().optional(),
    note: z.string().optional(),
  }),
});

const startTaskRequestSchema = z.object({
  type: z.literal("start_task"),
  task_id: z.string(),
});

export async function POST(request: NextRequest): Promise<NextResponse> {
  const body = await request.json();

  if (body.type === "task_feedback") {
    const parsed = taskFeedbackRequestSchema.parse(body);
    const result = await submitTaskFeedback({
      taskId: parsed.task_id,
      newStatus: parsed.payload.new_status,
      actualMinutes: parsed.payload.actual_minutes,
      energy: parsed.payload.energy,
      anxiety: parsed.payload.anxiety,
      note: parsed.payload.note,
    });
    return NextResponse.json(result);
  }

  if (body.type === "start_task") {
    const parsed = startTaskRequestSchema.parse(body);
    const result = await startTask(parsed.task_id);
    return NextResponse.json(result);
  }

  const result = await applyPlannerEvent(plannerEventSchema.parse(body));
  return NextResponse.json(result);
}
