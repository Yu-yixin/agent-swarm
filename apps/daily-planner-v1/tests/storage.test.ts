// @vitest-environment node

import { promises as fs } from "node:fs";
import os from "node:os";
import path from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import { createBaseDay } from "@/lib/default-day";
import { readCurrentDay, resolveStoragePaths, writeCurrentDay } from "@/lib/storage";

const tempDirs: string[] = [];

afterEach(async () => {
  while (tempDirs.length > 0) {
    const dir = tempDirs.pop();
    if (dir) {
      await fs.rm(dir, { recursive: true, force: true });
    }
  }
});

describe("storage", () => {
  it("writes current_day.json and can read it back", async () => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "planner-storage-"));
    tempDirs.push(dir);
    const paths = resolveStoragePaths(dir);
    const state = createBaseDay(new Date("2026-05-16T09:00:00+01:00"));

    await writeCurrentDay(state, paths);
    const readBack = await readCurrentDay(paths);

    expect(readBack.date).toBe("2026-05-16");
  });

  it("creates a backup before overwrite", async () => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "planner-storage-"));
    tempDirs.push(dir);
    const paths = resolveStoragePaths(dir);
    const first = createBaseDay(new Date("2026-05-16T09:00:00+01:00"));
    const second = createBaseDay(new Date("2026-05-16T12:00:00+01:00"));

    await writeCurrentDay(first, paths);
    await writeCurrentDay(second, paths);

    const backups = await fs.readdir(paths.backupsDir);
    expect(backups.length).toBe(1);
    expect(backups[0]).toMatch(/^current_day\./);
  });

  it("rejects invalid JSON shape", async () => {
    const dir = await fs.mkdtemp(path.join(os.tmpdir(), "planner-storage-"));
    tempDirs.push(dir);
    const paths = resolveStoragePaths(dir);

    await expect(
      writeCurrentDay(
        {
          invalid: true,
        } as never,
        paths,
      ),
    ).rejects.toThrow();
  });
});
