import { defineConfig, devices } from "@playwright/test";

/**
 * E2E for UF-1 (upload → process → review → decide → export).
 * Starts its own backend (port 8001, throwaway SQLite + storage) and frontend (port 3001).
 * Requires the golden DPR: `cd backend && uv run python ../eval/golden/build.py` (global-setup does it if missing).
 */
const API_PORT = 8001;
// a fresh database + storage per run (web servers start before global setup, so they can't be wiped there)
const RUN = process.env.E2E_RUN_ID ?? String(Date.now());
process.env.E2E_RUN_ID = RUN;
const WEB_PORT = 3001;

export default defineConfig({
  testDir: "./e2e",
  timeout: 240_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  globalSetup: "./e2e/global-setup.ts",
  use: {
    ...devices["Desktop Chrome"], // first, so the settings below override the preset
    baseURL: `http://localhost:${WEB_PORT}`,
    viewport: { width: 1440, height: 900 },
    trace: "retain-on-failure",
  },
  webServer: [
    {
      command: `uv run alembic upgrade head && uv run uvicorn app.main:app --port ${API_PORT}`,
      cwd: "../backend",
      url: `http://localhost:${API_PORT}/health`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { DATABASE_URL: `sqlite:///./data/e2e-${RUN}.db`, STORAGE_DIR: `./data/e2e-${RUN}-files`, PIPELINE_MODE: "inline" },
    },
    {
      command: `pnpm exec next dev -p ${WEB_PORT}`,
      url: `http://localhost:${WEB_PORT}/login`,
      reuseExistingServer: false,
      timeout: 180_000,
      env: { API_URL: `http://localhost:${API_PORT}` },
    },
  ],
});
