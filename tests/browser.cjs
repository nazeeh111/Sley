// The running local server provides both the workbench and worker API.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const { chromium } = require("playwright-core");
const axe = require("axe-core");

async function inspect(browser, width) {
  const page = await browser.newPage({
    viewport: { width, height: 900 }, reducedMotion: "reduce",
  });
  page.setDefaultTimeout(15_000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  const response = await page.goto("http://127.0.0.1:4476/");
  assert.equal(response.status(), 200);
  assert.equal(await response.text(), fs.readFileSync("sley/static/index.html", "utf8"));
  await page.locator("#project-file").setInputFiles("sley/examples/change-aware.sley.json");
  await page.getByText(/Loaded 3 ends and 11 picks/).waitFor();
  await page.getByText("Minimize changes to an existing setup", { exact: true }).press("Enter");
  const boxes = await page.locator("#existing-grid input").evaluateAll((items) =>
    items.map((node) => [node.offsetWidth, node.offsetHeight]));
  assert.equal(boxes.length, 9);
  assert.ok(boxes.every(([w, h]) => w >= 24 && h >= 24), JSON.stringify(boxes));
  await page.getByRole("button", { name: "Minimize changes", exact: true }).press("Enter");
  await page.getByText("Optimal", { exact: true }).waitFor();
  await page.getByRole("link", { name: "Review connection changes" }).press("Enter");
  await page.locator("#changes-title:focus").waitFor();
  assert.deepEqual(await page.locator("#change-rows tr").evaluateAll((rows) =>
    rows.map((row) => [...row.cells].map((cell) => cell.textContent))),
  [["1", "None", "1"], ["2", "2", "None"], ["3", "None", "2"]]);
  assert.equal(await page.locator("#export").isEnabled(), true);
  await page.screenshot({ path: `work/screens/${width}-changes.png`, fullPage: true });
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth), width);
  await page.evaluate(axe.source);
  const violations = await page.evaluate(async () => {
    const result = await window.axe.run({ runOnly: {
      type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"],
    } });
    return result.violations.map((v) => [v.id, v.nodes.map((n) => n.target)]);
  });
  assert.deepEqual(violations, []);
  await page.getByRole("checkbox", { name: "Existing pedal 1 raises shaft 1" }).press("Space");
  assert.equal(await page.locator("#changes").isVisible(), false);
  assert.equal(await page.locator("#export").isEnabled(), false);
  assert.deepEqual(errors, []);
  await page.close();
  console.log(`Verified ${width}px project import, solver, keyboard and stale export prevention`);
}

(async () => {
  fs.mkdirSync("work/screens", { recursive: true });
  const browser = await chromium.launch({ channel: "chrome" });
  try {
    for (const width of [320, 390, 768, 1440]) await inspect(browser, width);
  } finally {
    await browser.close();
  }
})().catch((error) => { console.error(error); process.exitCode = 1; });
