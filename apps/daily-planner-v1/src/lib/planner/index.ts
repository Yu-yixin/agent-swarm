import type { PlannerContractInput, PlannerContractOutput } from "@/lib/schema";
import { runMockPlanner } from "@/lib/planner/mock";
import { runOpenAiPlanner } from "@/lib/planner/openai";

export async function runPlanner(input: PlannerContractInput): Promise<PlannerContractOutput> {
  if (process.env.OPENAI_API_KEY) {
    try {
      return await runOpenAiPlanner(input);
    } catch {
      // Keep local-first behavior intact when the remote planner is unavailable.
    }
  }

  return runMockPlanner(input);
}
