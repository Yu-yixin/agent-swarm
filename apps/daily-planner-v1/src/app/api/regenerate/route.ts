import { NextRequest, NextResponse } from "next/server";
import { z } from "zod";

import { regenerateSchedule } from "@/lib/day-service";

const regenerateRequestSchema = z
  .object({
    note: z.string().optional(),
  })
  .optional();

export async function POST(request: NextRequest): Promise<NextResponse> {
  const body = regenerateRequestSchema.parse(await request.json().catch(() => undefined));
  const result = await regenerateSchedule(body?.note);
  return NextResponse.json(result);
}
