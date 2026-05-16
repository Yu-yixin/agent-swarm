import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { createDayFromNaturalLanguage } from "@/lib/day-service";

const createRequestSchema = z.object({
  raw_input: z.string().min(1).optional(),
  natural_language_input: z.string().min(1).optional(),
});

export async function POST(request: NextRequest): Promise<NextResponse> {
  const body = createRequestSchema.parse(await request.json());
  const rawInput = body.raw_input ?? body.natural_language_input;

  if (!rawInput) {
    return NextResponse.json(
      { error: "raw_input or natural_language_input must be provided." },
      { status: 400 },
    );
  }

  const result = await createDayFromNaturalLanguage(rawInput);
  return NextResponse.json(result);
}
