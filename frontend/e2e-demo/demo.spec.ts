import { copyFileSync, mkdirSync } from "node:fs";
import path from "node:path";

import { expect, test, type Page } from "@playwright/test";

/** Scripted product walkthrough, recorded as the demo backup video (follows DEMO.md). */
const GOLDEN = path.resolve(__dirname, "../../eval/golden/out/defected");
const FILES = ["vol1_main_report.pdf", "vol2_annexures.pdf", "vol3_drawings.pdf", "boq.xlsx"].map((f) => path.join(GOLDEN, f));

async function pause(page: Page, ms = 1800) {
  await page.waitForTimeout(ms);
}

test("ChainNCheck demo walkthrough", async ({ page }, info) => {
  // 1. sign in (fresh install: first account is admin)
  await page.goto("/");
  await page.getByRole("button", { name: "Create one" }).click();
  await page.getByLabel("Name").fill("Demo Reviewer");
  await page.getByLabel("Email").fill("demo.reviewer@example.com");
  await page.getByLabel("Password").fill("demo-local-pass-2026");
  await page.getByRole("button", { name: "Create account" }).click();

  // 2. new project + upload the DPR package
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByLabel("Project name").fill("Four-laning of Devgarh - Kanakpur section, NH-1099");
  await page.getByLabel("NH number").fill("NH-1099");
  await page.getByRole("button", { name: "Create project" }).click();
  await page.getByLabel("Choose DPR files").setInputFiles(FILES);
  await expect(page.getByRole("cell", { name: "boq.xlsx" })).toBeVisible();
  await pause(page);

  // 3. processing: parsing, OCR, extraction, 46 checks
  await page.getByRole("button", { name: "Start review" }).click();
  await expect(page.getByRole("tab", { name: "overview" })).toBeVisible({ timeout: 240_000 });
  await pause(page, 3500);

  // 4. overview: readiness, completeness, chainage strip
  await page.getByText("GADs for listed structures (39/40)").scrollIntoViewIfNeeded();
  await pause(page, 2500);
  await page.mouse.wheel(0, -2000);
  const pin = page.getByRole("button", { name: /^GEOM-02 critical at km 38\+400/ });
  await pin.hover();
  await pause(page, 2500);
  await pin.click();

  // 5. finding with evidence: curve radius below minimum, highlighted on the page
  await pause(page, 4000);
  await page.keyboard.press("a");
  await pause(page, 2500);

  // 6. cross-volume consistency: project length differs between volumes
  await page.getByLabel("Search findings").fill("CONS-01");
  await page.keyboard.press("Escape");
  await pause(page, 4000);
  await page.getByRole("tab", { name: /boq\.xlsx/ }).first().click();
  await pause(page, 3000);

  // 7. BOQ arithmetic: the cell in its sheet
  await page.getByLabel("Search findings").fill("COST-01");
  await page.keyboard.press("Escape");
  await pause(page, 4000);
  await page.getByLabel("Search findings").fill("");

  // 8. ask the DPR
  await page.getByRole("tab", { name: "ask" }).click();
  await page.getByLabel("Question about the DPR").fill("What is the total project cost?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("cost.tpc_cr")).toBeVisible();
  await pause(page, 4000);

  // 9. export the comment matrix
  await page.getByRole("tab", { name: "findings" }).click();
  await page.getByRole("button", { name: "Comment matrix" }).click();
  await pause(page, 2500);
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "PDF" }).click()]);
  expect(download.suggestedFilename()).toMatch(/\.pdf$/);
  await pause(page, 1500);

  // keep a stable copy of the recording
  await page.close();
  const video = page.video();
  if (video) {
    const out = path.resolve(__dirname, "../demo-video");
    mkdirSync(out, { recursive: true });
    copyFileSync(await video.path(), path.join(out, "chainncheck-demo.webm"));
    info.annotations.push({ type: "video", description: path.join(out, "chainncheck-demo.webm") });
  }
});
