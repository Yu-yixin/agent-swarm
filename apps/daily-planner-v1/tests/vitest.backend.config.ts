import path from "node:path";
import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

const testsDirectory = path.dirname(fileURLToPath(import.meta.url));
const appRoot = path.resolve(testsDirectory, "..");

export default defineConfig({
  resolve: {
    alias: {
      "@": path.join(appRoot, "src"),
    },
  },
  test: {
    environment: "node",
    globals: true,
    include: [
      "tests/state-machine.test.ts",
      "tests/planner.test.ts",
      "tests/storage.test.ts",
    ],
  },
});
