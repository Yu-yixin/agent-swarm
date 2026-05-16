import type { EnergyLevel } from "@/lib/schema";

export function slugify(value: string): string {
  return value
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 32);
}

export function buildId(prefix: string, index?: number): string {
  const suffix = index === undefined ? Date.now().toString(36) : `${Date.now().toString(36)}_${index}`;
  return `${prefix}_${suffix}`;
}

export function formatLocalIso(date = new Date()): string {
  const tzOffsetMinutes = -date.getTimezoneOffset();
  const sign = tzOffsetMinutes >= 0 ? "+" : "-";
  const abs = Math.abs(tzOffsetMinutes);
  const hours = String(Math.floor(abs / 60)).padStart(2, "0");
  const minutes = String(abs % 60).padStart(2, "0");
  const yyyy = date.getFullYear();
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  const hh = String(date.getHours()).padStart(2, "0");
  const mi = String(date.getMinutes()).padStart(2, "0");
  const ss = String(date.getSeconds()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}T${hh}:${mi}:${ss}${sign}${hours}:${minutes}`;
}

export function todayDateString(date = new Date()): string {
  const yyyy = date.getFullYear();
  const mm = String(date.getMonth() + 1).padStart(2, "0");
  const dd = String(date.getDate()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd}`;
}

export function timeToMinutes(value: string): number {
  const [hours, minutes] = value.split(":").map(Number);
  return hours * 60 + minutes;
}

export function minutesToTime(minutes: number): string {
  const hh = String(Math.floor(minutes / 60)).padStart(2, "0");
  const mm = String(minutes % 60).padStart(2, "0");
  return `${hh}:${mm}`;
}

export function inferEnergyFromText(text: string): EnergyLevel {
  const normalized = text.toLowerCase();
  if (/(research|write|design|debug|architecture|coding|deep)/.test(normalized)) {
    return "high";
  }
  if (/(email|admin|errand|rest|review|cleanup|reply|meeting notes)/.test(normalized)) {
    return "low";
  }
  return "normal";
}

export function inferTypeFromText(text: string): string {
  const normalized = text.toLowerCase();
  if (/(code|build|debug|refactor|api|schema|test)/.test(normalized)) {
    return "coding";
  }
  if (/(write|draft|spec|doc)/.test(normalized)) {
    return "writing";
  }
  if (/(email|reply|admin|organize|calendar)/.test(normalized)) {
    return "admin";
  }
  return "general";
}

export function extractEstimatedMinutes(text: string): number {
  const hourMatch = text.match(/(\d+)\s*(h|hr|hour|hours)/i);
  if (hourMatch) {
    return Number(hourMatch[1]) * 60;
  }
  const minuteMatch = text.match(/(\d+)\s*(m|min|mins|minute|minutes)/i);
  if (minuteMatch) {
    return Number(minuteMatch[1]);
  }
  return 45;
}

export function splitNaturalLanguageTasks(input: string): string[] {
  return input
    .split(/\n|;|•|·/)
    .map((chunk) => chunk.replace(/^\s*[-*0-9.)]+\s*/, "").trim())
    .filter(Boolean);
}

export function sortByTime<T extends { planned_start: string | null }>(items: T[]): T[] {
  return [...items].sort((left, right) => {
    const a = left.planned_start ?? "99:99";
    const b = right.planned_start ?? "99:99";
    return a.localeCompare(b);
  });
}
