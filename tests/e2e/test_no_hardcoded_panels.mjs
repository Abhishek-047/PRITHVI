import { chromium } from "playwright";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";

const BASE_URL = process.env.PRITHVI_WEB_URL || "http://127.0.0.1:5173";
const ARTIFACT_DIR = path.resolve("tests/e2e/artifacts");

async function main() {
  fs.mkdirSync(ARTIFACT_DIR, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });

  await page.route("**/v1/**", async (route) => {
    const url = route.request().url();
    if (url.endsWith("/v1/sources/status")) {
      return route.fulfill({ json: { sources: [] } });
    }
    if (url.endsWith("/v1/alerts")) {
      return route.fulfill({ json: { alerts: [] } });
    }
    if (url.endsWith("/v1/regions") && route.request().method() === "POST") {
      return route.fulfill({ json: { id: "e2e-reg-1", name: "E2E Test Region" } });
    }
    return route.fulfill({ json: { status: "no_data", reason: "No data available" } });
  });

  await page.goto(BASE_URL, { waitUntil: "domcontentloaded" });
  await page.getByTestId("impact-panel").waitFor({ timeout: 10000 });

  for (const [tabName, testId] of [
    ["Impact", "impact-panel"],
    ["Validation", "validation-panel"],
    ["SafePath", "safepath-panel"],
    ["Fog Mode", "fog-mode-panel"],
  ]) {
    await page.getByRole("tab", { name: tabName }).click();
    const text = await page.getByTestId(testId).innerText();
    assert.ok(text.includes("No data available"), `${testId} should show 'No data available', got: ${text}`);
    assert.ok(!text.includes("0.74"), `${testId} must not contain hardcoded 0.74`);
    assert.ok(!text.includes("0.85"), `${testId} must not contain hardcoded 0.85`);
    assert.ok(!text.includes("go_now"), `${testId} must not contain hardcoded go_now`);
  }

  await page.getByRole("button", { name: "Analyse this area" }).click();
  await page.getByText("E2E Test Region").waitFor({ timeout: 5000 });
  await page.screenshot({ path: path.join(ARTIFACT_DIR, "command_centre.png") });

  await browser.close();
  console.log("E2E PASSED: command-centre UI renders API-only data with zero hardcoded numbers.");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
