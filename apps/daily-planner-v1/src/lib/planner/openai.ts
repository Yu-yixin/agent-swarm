import type { PlannerContractInput, PlannerContractOutput } from "@/lib/schema";
import { plannerContractOutputSchema } from "@/lib/schema";

type ChatCompletionChoice = {
  message?: {
    content?: string | null;
  };
};

type ChatCompletionResponse = {
  choices?: ChatCompletionChoice[];
};

function stripCodeFence(raw: string): string {
  return raw.replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/, "").trim();
}

export async function runOpenAiPlanner(input: PlannerContractInput): Promise<PlannerContractOutput> {
  const apiKey = process.env.OPENAI_API_KEY;
  if (!apiKey) {
    throw new Error("OPENAI_API_KEY is not configured.");
  }

  const baseUrl = process.env.OPENAI_BASE_URL ?? "https://api.openai.com/v1";
  const model = process.env.OPENAI_MODEL ?? "gpt-4.1-mini";
  const response = await fetch(`${baseUrl.replace(/\/$/, "")}/chat/completions`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${apiKey}`,
    },
    body: JSON.stringify({
      model,
      temperature: 0.2,
      response_format: {
        type: "json_object",
      },
      messages: [
        {
          role: "system",
          content:
            "You are a local-first daily planner runtime. Return valid JSON only and preserve task IDs, feedback history, and event history.",
        },
        {
          role: "user",
          content: JSON.stringify(input),
        },
      ],
    }),
  });

  if (!response.ok) {
    throw new Error(`Planner call failed with status ${response.status}.`);
  }

  const payload = (await response.json()) as ChatCompletionResponse;
  const raw = payload.choices?.[0]?.message?.content;
  if (!raw) {
    throw new Error("Planner response did not include message content.");
  }

  return plannerContractOutputSchema.parse(JSON.parse(stripCodeFence(raw)));
}
