// PRITHVI FROZEN UI ACCEPTANCE (called by scripts/acceptance_full.py). Do NOT weaken checks.
// Required once:  npm i -D @axe-core/playwright   and   npx playwright install chromium
import { chromium } from "playwright";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const BASE = process.env.UI_URL ?? "http://127.0.0.1:5173";
const OUT = process.env.SHOT_DIR ?? path.resolve("../../docs/screenshots");
const RO = process.env.ROUTE_O ? JSON.parse(process.env.ROUTE_O) : null;
const RD = process.env.ROUTE_D ? JSON.parse(process.env.ROUTE_D) : null;
const results = [];
const add = (id, ok, detail = "") => results.push({ id, ok: !!ok, detail: String(detail) });
const sha = (b) => crypto.createHash("sha1").update(b).digest("hex");
const tid = (page, id) => page.locator(`[data-testid="${id}"]`);
fs.mkdirSync(OUT, { recursive: true });

async function idle(page) {
  await page.waitForFunction(() => { const m = window.__prithviMap; return m && m.loaded() && m.areTilesLoaded() && !m.isMoving(); }, null, { timeout: 30000 });
  await page.waitForTimeout(400);
}
async function mapShot(page) { return sha(await tid(page, "map-canvas").screenshot()); }

const browser = await chromium.launch();
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 } });
  const page = await ctx.newPage();
  await page.goto(BASE, { waitUntil: "networkidle" });
  await tid(page, "map-canvas").waitFor({ timeout: 30000 });
  await page.waitForFunction(() => window.__prithviMap, null, { timeout: 30000 });
  await idle(page);
  await page.screenshot({ path: path.join(OUT, "acceptance-desktop.png") });

  // U1 layout
  const insp = await tid(page, "inspector").boundingBox();
  const inner = await page.evaluate(() => document.querySelector('[data-testid="inspector-body"]')?.firstElementChild?.getBoundingClientRect().width ?? 0);
  const abs = await page.evaluate(() => ["inspector-body", "left-rail"].map((i) => document.querySelector(`[data-testid="${i}"]`)).filter(Boolean)
    .flatMap((r) => [...r.querySelectorAll("*")]).filter((n) => getComputedStyle(n).position === "absolute").length);
  const ov = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  add("U1_layout", insp && insp.width >= 320 && inner >= insp.width - 60 && abs === 0 && ov <= 1, `inspector=${insp?.width} inner=${inner} absolute_in_panels=${abs} overflowX=${ov}`);

  // U2 stat tiles
  const tiles = await tid(page, "stat-tile").allInnerTexts();
  const pe = await tid(page, "stat-tile").evaluateAll((els) => els.filter((e) => e.dataset.metric === "people_exposed").map((e) => parseInt(e.innerText.replace(/[^0-9]/g, ""), 10) || 0));
  add("U2_stats", tiles.length >= 4 && tiles.filter((t) => /\d/.test(t)).length >= 4 && pe.length > 0 && pe[0] > 0, `tiles=${tiles.length} people_exposed_tile=${pe}`);

  // U3 swipe + layer toggle + visibility at zoom 9/12/14
  try {
    const h = tid(page, "swipe-handle");
    await h.waitFor({ timeout: 10000 });
    const a = await mapShot(page);
    const bb = await h.boundingBox();
    await page.mouse.move(bb.x + bb.width / 2, bb.y + bb.height / 2);
    await page.mouse.down();
    await page.mouse.move(bb.x + bb.width / 2 + 220, bb.y + bb.height / 2, { steps: 12 });
    await page.mouse.up();
    await page.waitForTimeout(500);
    add("U3a_swipe", a !== (await mapShot(page)), "map pixels change when dragging swipe handle");
  } catch (e) { add("U3a_swipe", false, e.message); }
  try {
    const vis = [];
    for (const z of [9, 12, 14]) {
      await page.evaluate((zz) => window.__prithviMap.jumpTo({ zoom: zz }), z);
      await idle(page);
      const on = await mapShot(page);
      await tid(page, "layer-toggle-flood").click();
      await idle(page);
      const off = await mapShot(page);
      await tid(page, "layer-toggle-flood").click();
      await idle(page);
      vis.push(on !== off);
    }
    add("U3b_flood_visible_z9_12_14", vis.every(Boolean), JSON.stringify(vis));
  } catch (e) { add("U3b_flood_visible_z9_12_14", false, e.message); }

  // U4 command palette
  try {
    await page.keyboard.press("Meta+K");
    if (!(await tid(page, "cmdk").isVisible())) await page.keyboard.press("Control+K");
    await tid(page, "cmdk").waitFor({ timeout: 4000 });
    await page.keyboard.type("flood");
    const items = await tid(page, "cmdk-item").count();
    await page.keyboard.press("Enter");
    await page.waitForTimeout(400);
    add("U4_cmdk", items >= 1 && !(await tid(page, "cmdk").isVisible()), `items=${items}`);
  } catch (e) { add("U4_cmdk", false, e.message); }

  // U5 guided tour
  try {
    const c0 = await page.evaluate(() => window.__prithviMap.getCenter().toArray().join(","));
    await tid(page, "tour-start").click();
    const seen = new Set();
    for (let i = 0; i < 14; i++) { seen.add((await tid(page, "tour-step").first().innerText().catch(() => "")).trim()); await page.waitForTimeout(2500); }
    const c1 = await page.evaluate(() => window.__prithviMap.getCenter().toArray().join(","));
    add("U5_tour", seen.size >= 3 && c0 !== c1, `distinct_steps=${seen.size} map_moved=${c0 !== c1}`);
  } catch (e) { add("U5_tour", false, e.message); }

  // U6 click-to-route
  try {
    if (!RO || !RD) throw new Error("no route points from graph");
    await page.reload({ waitUntil: "networkidle" });
    await page.waitForFunction(() => window.__prithviMap, null, { timeout: 30000 });
    await idle(page);
    await tid(page, "tab-safepath").click();
    await page.evaluate(([o, d]) => window.__prithviMap.fitBounds([[Math.min(o.lon, d.lon), Math.min(o.lat, d.lat)], [Math.max(o.lon, d.lon), Math.max(o.lat, d.lat)]], { padding: 120, duration: 0 }), [RO, RD]);
    await idle(page);
    const box = await tid(page, "map-canvas").boundingBox();
    const clickAt = async (p) => { const px = await page.evaluate((q) => { const r = window.__prithviMap.project([q.lon, q.lat]); return [r.x, r.y]; }, p); await page.mouse.click(box.x + px[0], box.y + px[1]); };
    await tid(page, "pick-origin").click(); await clickAt(RO);
    await tid(page, "pick-destination").click(); await clickAt(RD);
    await page.waitForFunction(() => !!window.__prithviMap.getLayer("prithvi-route"), null, { timeout: 90000 });
    const rs = await tid(page, "risk-score").innerText();
    add("U6_route_ui", /\d/.test(rs), `risk-score="${rs}"`);
  } catch (e) { add("U6_route_ui", false, e.message); }

  // U7 accessibility (desktop + mobile) and mobile overflow
  const mctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  const mp = await mctx.newPage();
  await mp.goto(BASE, { waitUntil: "networkidle" });
  await mp.waitForTimeout(2500);
  await mp.screenshot({ path: path.join(OUT, "acceptance-mobile.png") });
  const mov = await mp.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  add("U1b_mobile_no_overflow", mov <= 1, `overflowX=${mov}`);
  try {
    const { default: AxeBuilder } = await import("@axe-core/playwright");
    let bad = 0;
    for (const p of [page, mp]) {
      const r = await new AxeBuilder({ page: p }).analyze();
      bad += r.violations.filter((v) => ["serious", "critical"].includes(v.impact)).length;
    }
    add("U7_axe", bad === 0, `serious_or_critical=${bad}`);
  } catch (e) { add("U7_axe", false, `install @axe-core/playwright: ${e.message}`); }
} catch (e) {
  add("U0_runtime", false, e.message);
} finally {
  await browser.close();
  console.log("RESULTS_JSON:" + JSON.stringify(results));
}
