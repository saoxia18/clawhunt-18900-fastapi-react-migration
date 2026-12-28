import { chromium, expect, request } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const root = path.resolve(process.cwd());
const evidence = path.join(root, "evidence");
fs.mkdirSync(path.join(evidence, "screenshots"), { recursive: true });
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 }, deviceScaleFactor: 1, acceptDownloads: true });
await context.tracing.start({ screenshots: true, snapshots: true, sources: true });
const page = await context.newPage();
const api = await request.newContext({ baseURL: "http://127.0.0.1:8000" });

try {
  await page.goto("http://127.0.0.1:5173", { waitUntil: "networkidle" });
  await expect(page).toHaveTitle(/报表迁移工作台/);
  await expect(page.getByRole("heading", { name: "报表迁移工作台", level: 1 })).toBeVisible();
  await expect(page.locator("tbody").first()).toContainText("3,334");
  await expect(page.locator(".record-count").first()).toHaveText("3,334 笔订单");

  await page.getByRole("button", { name: "导出报表", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("导出任务进行中");
  await expect(page.locator("#export-progress")).toBeVisible();
  await page.screenshot({ path: path.join(evidence, "screenshots", "desktop-export-running.png"), fullPage: true });
  await expect(page.getByRole("status")).toContainText("导出完成：3,334 行", { timeout: 15000 });
  await expect(page.locator(".job-status.succeeded").first()).toHaveText("succeeded");

  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "下载 CSV" }).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toMatch(/^report-.*\.csv$/);
  const downloaded = path.join(evidence, "downloaded-sales-report.csv");
  await download.saveAs(downloaded);
  const lines = fs.readFileSync(downloaded, "utf8").trim().split(/\r?\n/);
  expect(lines).toHaveLength(3335);
  expect(lines[0]).toContain("order_no,department,amount_cents");
  expect(lines.slice(1).every((line) => line.split(",")[1] === "sales")).toBe(true);
  await page.screenshot({ path: path.join(evidence, "screenshots", "desktop-export-complete.png"), fullPage: true });

  await page.getByLabel("演示角色").selectOption("admin");
  await page.getByLabel("数据范围").selectOption("all");
  await page.getByRole("button", { name: "应用查询范围" }).click();
  await expect(page.locator(".record-count").first()).toHaveText("10,000 笔订单");
  await expect(page.locator("tbody").first().locator("tr")).toHaveCount(3);
  await expect(page.locator("tbody").nth(1)).toContainText(/legacy-\d{4}\.csv/);

  await page.setViewportSize({ width: 390, height: 844 });
  await expect(page.locator("h1")).toBeVisible();
  const widths = await page.evaluate(() => ({ document: document.documentElement.scrollWidth, viewport: window.innerWidth }));
  expect(widths.document).toBeLessThanOrEqual(widths.viewport);
  await expect(page.locator("#export-progress")).toBeVisible();
  await page.getByRole("button", { name: "导出报表", exact: true }).click();
  await expect(page.getByRole("status")).toContainText("导出完成：10,000 行", { timeout: 15000 });
  await page.screenshot({ path: path.join(evidence, "screenshots", "mobile-390.png"), fullPage: true });

  const migrated = await api.get("/api/exports", { headers: { Authorization: "Bearer admin-token" } });
  expect(migrated.ok()).toBe(true);
  const history = await migrated.json();
  expect(history.items.filter((item) => item.legacy_id !== null).length).toBeGreaterThanOrEqual(250);
  await context.tracing.stop({ path: path.join(evidence, "browser-trace.zip") });
  fs.writeFileSync(path.join(evidence, "browser-results.json"), JSON.stringify({ status: "PASS", viewports: ["1440x1000", "390x844"], checks: ["summary-filter", "async-status", "real-csv-download", "permission-scope", "migrated-history", "mobile-overflow"], screenshots: 3, downloadedSalesRows: lines.length - 1 }, null, 2));
  console.log("BROWSER: PASS");
} catch (error) {
  await page.screenshot({ path: path.join(evidence, "screenshots", "browser-failure.png"), fullPage: true }).catch(() => {});
  await context.tracing.stop({ path: path.join(evidence, "browser-failure-trace.zip") }).catch(() => {});
  throw error;
} finally {
  await api.dispose();
  await browser.close();
}
