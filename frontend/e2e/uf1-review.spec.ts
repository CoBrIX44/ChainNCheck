import path from "node:path";

import { expect, test } from "@playwright/test";

/** UF-1 (USER_FLOWS.md): first-pass review of a new DPR, end to end in the browser. */
const GOLDEN = path.resolve(__dirname, "../../eval/golden/out/defected");
const FILES = ["vol1_main_report.pdf", "vol2_annexures.pdf", "vol3_drawings.pdf", "boq.xlsx"].map((f) =>
  path.join(GOLDEN, f),
);

test("reviewer uploads a DPR, reviews findings with evidence, decides and exports", async ({ page }) => {
  // --- sign up (first user on the fresh e2e DB) -------------------------------------------------
  await page.goto("/");
  await expect(page).toHaveURL(/\/login/);
  await page.getByRole("button", { name: "Create one" }).click();
  await page.getByLabel("Name").fill("E2E Reviewer");
  await page.getByLabel("Email").fill("e2e.reviewer@example.com");
  await page.getByLabel("Password").fill("e2e-local-pass-2026");
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page.getByRole("heading", { name: "DPR reviews" })).toBeVisible();

  // --- create project + upload through the real file input --------------------------------------
  await page.getByRole("button", { name: "New project" }).click();
  await page.getByLabel("Project name").fill("E2E golden DPR");
  await page.getByLabel("NH number").fill("NH-1099");
  await page.getByRole("button", { name: "Create project" }).click();
  await expect(page.getByRole("heading", { name: "DPR package" })).toBeVisible();
  await page.getByLabel("Choose DPR files").setInputFiles(FILES);
  for (const f of ["vol1_main_report.pdf", "boq.xlsx"]) await expect(page.getByRole("cell", { name: f })).toBeVisible();

  // --- process and land in the review workspace ---------------------------------------------------
  await page.getByRole("button", { name: "Start review" }).click();
  await expect(page.getByRole("heading", { name: "Reviewing the package…" })).toBeVisible();
  await expect(page.getByRole("tab", { name: "findings" })).toBeVisible({ timeout: 180_000 });

  // --- overview: readiness, completeness, chainage strip; a pin opens its finding -----------------
  await expect(page.getByText("Return to consultant")).toBeVisible();
  await expect(page.getByText("GADs for listed structures (39/40)")).toBeVisible();
  await page.getByRole("button", { name: /^GEOM-02 critical at km 38\+400/ }).click();
  await expect(page.getByRole("region", { name: "Finding detail" }).getByText("GEOM-02", { exact: true })).toBeVisible();

  // --- ask the DPR (no LLM configured: cited passages + facts) ------------------------------------
  await page.getByRole("tab", { name: "ask" }).click();
  await page.getByLabel("Question about the DPR").fill("What is the total project cost?");
  await page.getByRole("button", { name: "Ask", exact: true }).click();
  await expect(page.getByText("project.tpc_cr")).toBeVisible();
  await expect(page.getByText("cost.tpc_cr")).toBeVisible();
  await page.getByRole("tab", { name: "findings" }).click();

  const list = page.getByRole("listbox", { name: "Findings list" });
  await expect(list.getByRole("option").first()).toBeVisible();
  // all 20 planted defect classes surface; spot-check a few rules
  for (const rule of ["GEOM-02", "CONS-01", "PAVE-01", "COST-01"]) {
    await expect(list.getByText(rule, { exact: true }).first()).toBeVisible();
  }

  // --- evidence: page image with a highlight box for the selected finding -------------------------
  const detail = page.getByRole("region", { name: "Finding detail" });
  await expect(detail.getByRole("img", { name: /^Page \d+$/ })).toBeVisible();
  await expect(detail.locator(".border-primary.bg-primary\\/25")).toHaveCount(1);

  // --- keyboard accept + undo toast ---------------------------------------------------------------
  // the selected finding (here GEOM-02, opened from its strip pin) is the one "a" accepts
  const selectedRule = await list.locator('[role="option"][aria-selected="true"] .font-mono').first().textContent();
  expect(selectedRule).toBe("GEOM-02");
  await page.keyboard.press("a");
  await expect(page.getByRole("status").filter({ hasText: `${selectedRule} accepted` })).toBeVisible();

  // --- BOQ evidence shows the cell in its sheet, then reject with a reason -----------------------
  await page.getByLabel("Search findings").fill("COST-01");
  await page.keyboard.press("Escape");
  await expect(detail.getByText("Sheet Bill 4, cell F5")).toBeVisible();
  await page.keyboard.press("r");
  await page.keyboard.type("Corrected in revised BOQ");
  await page.keyboard.press("Enter");
  await expect(page.getByRole("status").filter({ hasText: "COST-01 rejected" })).toBeVisible();

  // --- fact correction re-runs checks (paved shoulder 1.0 -> 1.5 resolves GEOM-05) ---------------
  await page.getByLabel("Search findings").fill("");
  await page.getByRole("tab", { name: "facts" }).click();
  await page.getByLabel("Fact group").selectOption("design.");
  await page.getByRole("button", { name: "Correct design.paved_shoulder_w" }).click();
  await page.getByLabel("New value for design.paved_shoulder_w").fill("1.5");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Fact corrected" })).toBeVisible();
  await page.getByRole("tab", { name: "findings" }).click();
  await expect(list.getByText("GEOM-05", { exact: true })).toHaveCount(0);

  // --- export the comment matrix ------------------------------------------------------------------
  await page.getByRole("button", { name: "Comment matrix" }).click();
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByRole("link", { name: "Excel" }).click()]);
  expect(download.suggestedFilename()).toMatch(/^comment_matrix_.*\.xlsx$/);
});
