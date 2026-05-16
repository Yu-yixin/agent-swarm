import { z } from "zod";

export const energyLevelSchema = z.enum(["low", "normal", "high"]);

export const taskStatusSchema = z.enum([
  "pending",
  "doing",
  "done",
  "blocked",
  "skipped",
  "not_done",
  "rescheduled",
]);

export const feedbackEntrySchema = z.object({
  created_at: z.string(),
  new_status: taskStatusSchema,
  actual_minutes: z.number().int().nonnegative().nullable(),
  energy: z.number().int().min(1).max(5).nullable(),
  anxiety: z.number().int().min(1).max(5).nullable(),
  note: z.string().default(""),
});

export const plannerTaskSchema = z.object({
  id: z.string(),
  title: z.string(),
  description: z.string(),
  type: z.string(),
  tags: z.array(z.string()),
  importance: z.number().int().min(1).max(5),
  urgency: z.number().int().min(1).max(5),
  estimated_minutes: z.number().int().positive(),
  energy_required: energyLevelSchema,
  status: taskStatusSchema,
  planned_start: z.string().nullable(),
  planned_end: z.string().nullable(),
  actual_minutes: z.number().int().nonnegative().nullable(),
  feedback_history: z.array(feedbackEntrySchema),
  ai_reason_hidden: z.string(),
});

export const eventPayloadSchema = z
  .object({
    raw_input: z.string().optional(),
    natural_language_input: z.string().optional(),
    new_status: taskStatusSchema.optional(),
    actual_minutes: z.number().int().nonnegative().nullable().optional(),
    energy: z.number().int().min(1).max(5).nullable().optional(),
    anxiety: z.number().int().min(1).max(5).nullable().optional(),
    note: z.string().optional(),
  })
  .passthrough();

export const plannerEventTypeSchema = z.enum([
  "create_day",
  "add_tasks_from_natural_language",
  "start_task",
  "task_feedback",
  "update_user_state",
  "regenerate_schedule",
]);

export const plannerEventSchema = z.object({
  id: z.string(),
  type: plannerEventTypeSchema,
  created_at: z.string(),
  task_id: z.string().nullable().optional(),
  payload: eventPayloadSchema.default({}),
});

export const timeWindowSchema = z.object({
  start: z.string(),
  end: z.string(),
});

export const dayStateSchema = z.object({
  version: z.string(),
  date: z.string(),
  day_status: z.enum(["draft", "active", "completed"]),
  energy_template: z.object({
    high: z.array(timeWindowSchema),
    low: z.array(timeWindowSchema),
    normal: z.array(timeWindowSchema),
  }),
  current_user_state: z.object({
    energy: z.number().int().min(1).max(5),
    anxiety: z.number().int().min(1).max(5),
    last_updated: z.string(),
  }),
  tasks: z.array(plannerTaskSchema),
  current_task_id: z.string().nullable(),
  events: z.array(plannerEventSchema),
});

export const plannerContractInputSchema = z.object({
  current_state: dayStateSchema,
  event: plannerEventSchema,
  instruction: z.string(),
});

export const plannerContractOutputSchema = z.object({
  updated_state: dayStateSchema,
  summary: z.object({
    changed_tasks: z.array(z.string()),
    current_task_id: z.string().nullable(),
    reason: z.string(),
  }),
});

export type EnergyLevel = z.infer<typeof energyLevelSchema>;
export type TaskStatus = z.infer<typeof taskStatusSchema>;
export type FeedbackEntry = z.infer<typeof feedbackEntrySchema>;
export type PlannerTask = z.infer<typeof plannerTaskSchema>;
export type PlannerEvent = z.infer<typeof plannerEventSchema>;
export type DayState = z.infer<typeof dayStateSchema>;
export type PlannerContractInput = z.infer<typeof plannerContractInputSchema>;
export type PlannerContractOutput = z.infer<typeof plannerContractOutputSchema>;
