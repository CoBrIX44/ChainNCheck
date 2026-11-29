import { defineConfig, devices } from "@playwright/test";

import base from "./playwright.config";

/**
 * Backup demo recording (T-505): runs e2e-demo/demo.spec.ts slowly with video on.
 *   pnpm demo:record   ->  demo-video/chainncheck-demo.webm
 * Uses the same throwaway servers as the e2e test (API :8001, web :3001).
 */
export default defineConfig({
  ...base,
  testDir: "./e2e-demo",
  timeout: 600_000,
  use: {
    ...devices["Desktop Chrome"],
    baseURL: base.use?.baseURL,
    viewport: { width: 1440, height: 900 },
    video: { mode: "on", size: { width: 1440, height: 900 } },
    launchOptions: { slowMo: 250 },
  },
  outputDir: "./test-results-demo",
  webServer: (Array.isArray(base.webServer) ? base.webServer : []).map((w) =>
    w.command.includes("next dev") ? { ...w, env: { ...w.env, HIDE_DEV_INDICATOR: "1" } } : w),
});
