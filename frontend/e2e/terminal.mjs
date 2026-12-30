// Drives the built app in a real browser. Needs a server in simulated mode; see scripts/e2e.sh.
import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { createRequire } from "node:module";
const { chromium } = createRequire(import.meta.url)("playwright");

const URL_ = process.env.E2E_URL ?? "http://127.0.0.1:8123", out = process.env.E2E_SHOTS ?? "test-results";
mkdirSync(out, { recursive: true });
const b = await chromium.launch();
const page = await b.newPage({ viewport: { width: 1600, height: 950 } });
page.setDefaultTimeout(20000);
const errors = [];
page.on("pageerror", (e) => errors.push(`page: ${e.message}`));
page.on("console", (m) => m.type() === "error" && !/40[13]/.test(m.text()) && errors.push(`console: ${m.text()}`));
page.on("response", (r) => r.status() >= 500 && errors.push(`${r.status()} ${r.url()}`));
const shot = (n) => page.screenshot({ path: `${out}/${n}.png` });
const pane = (i) => page.locator(".pane").nth(i);
// The x range a chart really drew. A price axis read as dates looks like a chart but is nonsense.
const xaxis = (label) => page.locator(`[aria-label="${label}"]`).evaluate((n) => ({ type: n._fullLayout.xaxis.type, range: n._fullLayout.xaxis.range }));
const linear = async (label, lo, hi) => { const a = await xaxis(label); assert.equal(a.type, "linear", `${label}: ${a.type} axis`); assert(a.range[0] >= lo && a.range[1] <= hi && a.range[1] > a.range[0], `${label}: ${a.range}`); };
const tab = (i, n) => pane(i).locator("nav").getByRole("button", { name: n, exact: true }).click();
const view = (n) => page.locator(".views").getByRole("button", { name: n }).click();
try {
  await page.goto(URL_);
  await page.getByLabel("Username").fill("ada");
  await page.getByLabel("Password").fill("wrong password here");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByText("Wrong username or password").waitFor();
  await page.getByLabel("Password").fill(process.env.E2E_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByText("SIMULATED DATA").waitFor();

  // Command bar: one company, every security, keyboard only
  await page.keyboard.press("/");
  await page.keyboard.type("reliance");
  await page.locator(".hit").nth(4).waitFor();
  const kinds = await page.locator(".hit .ac").allTextContents();
  for (const k of ["Equity", "Future", "Option", "Bond"]) assert(kinds.includes(k), `${k} missing from ${kinds}`);
  await shot("1-search");
  await page.keyboard.press("Enter");

  // Four windows fill in, and the price moves
  await page.locator(".px").waitFor();
  const p0 = await page.locator(".px").textContent();
  await page.waitForFunction((x) => document.querySelector(".px").textContent !== x, p0);
  await pane(0).locator(".js-plotly-plot .main-svg").first().waitFor();
  await pane(1).locator("article").first().waitFor();
  await pane(2).getByText("What makes up the score").waitFor();
  await pane(3).getByRole("button", { name: "Get recommendation" }).click();
  await pane(3).getByRole("heading", { name: "Evidence" }).waitFor();
  await page.waitForTimeout(1500);
  await shot("2-workspace");

  await tab(1, "Sentiment"); await pane(1).getByText("By age of news").waitFor();
  await tab(2, "Volatility"); await pane(2).getByText("How accurate it has been").waitFor();
  await page.waitForTimeout(800);
  await shot("3-sentiment-volatility");
  for (const t of ["Ratios", "Statements", "Peers", "Valuation"]) { if (t === "Ratios") await tab(2, "Fundamentals"); await pane(2).getByRole("button", { name: t, exact: true }).click(); }
  await pane(2).getByText("Cash flow value per share").waitFor();
  await pane(2).getByLabel("Enlarge Fundamentals").click();
  assert.equal(await page.locator(".pane:visible").count(), 1);
  await pane(2).getByLabel("Restore four windows").click();

  // Bond and option chain open their own terms
  for (const [k, text] of [["Bond", "Yield to maturity"], ["Option", "Put/call open interest"]]) {
    await page.keyboard.press("/"); await page.keyboard.type("reliance");
    await page.locator(".hit", { hasText: k === "Bond" ? "RIL" : "Option chain" }).first().click();
    await pane(0).getByText(text).waitFor();
    await shot(`4-${k.toLowerCase()}`);
  }

  await view("Portfolio");
  await page.getByRole("button", { name: "Build portfolio" }).click();
  await page.getByRole("button", { name: "Risk parity", exact: true }).waitFor({ timeout: 90000 }); // fits a volatility model for every share: about 25 s on two cores
  await page.waitForTimeout(800);
  await page.locator('[aria-label="Efficient frontier"] .main-svg').first().waitFor();
  await linear("Efficient frontier", 0, 1);
  await shot("5-portfolio");

  await view("Payoff");
  await page.getByRole("button", { name: "Iron condor" }).click();
  await page.getByRole("button", { name: "Calculate payoff" }).click();
  await page.getByText("Maximum loss").waitFor();
  await page.waitForTimeout(500);
  await linear("Profit or loss at expiry", 1000, 20000);
  await shot("6-payoff");

  await view("Training");
  if (process.env.E2E_WORKBOOK) {
    await page.locator('input[type="file"]').setInputFiles(process.env.E2E_WORKBOOK);
    await page.getByText("matches its option legs").waitFor();
    await page.getByRole("button", { name: "Train fundamentals" }).click();
    await page.getByText("Awaiting approval").waitFor();
    await page.getByRole("button", { name: "Approve" }).click();
    await page.getByText("cannot approve it").waitFor(); // the trainer may not approve their own model
    await shot("7-training");
  }
  await view("System"); await page.getByRole("cell", { name: "login" }).first().waitFor(); await shot("8-system");

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(800);
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 1), "page scrolls sideways on a phone");
  await shot("9-phone");
  assert.deepEqual(errors, []);
  console.log("e2e passed");
} catch (e) { await shot("failure").catch(() => {}); console.error("errors seen:", errors); throw e; } finally { await b.close(); }
