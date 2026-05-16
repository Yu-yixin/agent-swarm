import { NextResponse } from "next/server";

import { getDayState } from "@/lib/day-service";

export async function GET(): Promise<NextResponse> {
  const state = await getDayState();
  return NextResponse.json(state);
}
