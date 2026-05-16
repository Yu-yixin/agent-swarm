import { existsSync, promises as fs } from "node:fs";
import path from "node:path";

import { createBaseDay } from "@/lib/default-day";
import type { DayState } from "@/lib/schema";
import { dayStateSchema } from "@/lib/schema";

export type StoragePaths = {
  dataDir: string;
  backupsDir: string;
  currentDayPath: string;
};

function resolveDataDir(baseDir: string): string {
  const configured = process.env.PLANNER_DATA_DIR;
  if (configured) {
    return configured;
  }

  const directDataDir = path.join(baseDir, "data");
  const nestedDataDir = path.join(baseDir, "apps", "daily-planner-v1", "data");

  if (existsSync(path.join(directDataDir, "current_day.example.json")) || existsSync(directDataDir)) {
    return directDataDir;
  }

  if (existsSync(path.join(nestedDataDir, "current_day.example.json"))) {
    return nestedDataDir;
  }

  return directDataDir;
}

export function resolveStoragePaths(baseDir = process.cwd()): StoragePaths {
  const dataDir = resolveDataDir(baseDir);
  return {
    dataDir,
    backupsDir: path.join(dataDir, "backups"),
    currentDayPath: path.join(dataDir, "current_day.json"),
  };
}

async function ensureDirs(paths: StoragePaths): Promise<void> {
  await fs.mkdir(paths.dataDir, { recursive: true });
  await fs.mkdir(paths.backupsDir, { recursive: true });
}

export async function ensureCurrentDay(paths = resolveStoragePaths()): Promise<DayState> {
  await ensureDirs(paths);
  try {
    return await readCurrentDay(paths);
  } catch {
    const examplePath = path.join(paths.dataDir, "current_day.example.json");
    let seeded = createBaseDay();

    try {
      const rawExample = await fs.readFile(examplePath, "utf8");
      seeded = dayStateSchema.parse(JSON.parse(rawExample));
    } catch {
      seeded = createBaseDay();
    }

    await writeCurrentDay(seeded, paths);
    return seeded;
  }
}

export async function readCurrentDay(paths = resolveStoragePaths()): Promise<DayState> {
  const raw = await fs.readFile(paths.currentDayPath, "utf8");
  return dayStateSchema.parse(JSON.parse(raw));
}

export async function writeCurrentDay(state: DayState, paths = resolveStoragePaths()): Promise<void> {
  const parsed = dayStateSchema.parse(state);
  await ensureDirs(paths);

  const tempPath = `${paths.currentDayPath}.tmp`;
  const backupPath = path.join(paths.backupsDir, `current_day.${Date.now()}.json`);
  const serialized = JSON.stringify(parsed, null, 2);
  JSON.parse(serialized);

  try {
    await fs.copyFile(paths.currentDayPath, backupPath);
  } catch {
    // No existing file yet, so there is nothing to back up.
  }

  try {
    await fs.writeFile(tempPath, serialized, "utf8");
    const roundTrip = JSON.parse(await fs.readFile(tempPath, "utf8"));
    dayStateSchema.parse(roundTrip);
    await fs.rename(tempPath, paths.currentDayPath);
  } finally {
    await fs.rm(tempPath, { force: true });
  }
}
