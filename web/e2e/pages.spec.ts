import AxeBuilder from "@axe-core/playwright";
import { expect, test } from "@playwright/test";

const PAGES = ["/", "/signin/", "/jobs/", "/feed/", "/agents/", "/skills/", "/apps/", "/monitoring/", "/hackathon/"];

test.beforeEach(async ({ page }) => { await page.goto("/signin/"); await page.request.post("/v1/auth/demo", { headers: { Origin: new URL(page.url()).origin } }); });

for (const path of PAGES) test(`${path} fits, has no errors and passes axe`, async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  await page.goto(path);
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await page.waitForTimeout(1200);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  const { violations } = await new AxeBuilder({ page }).analyze();
  const serious = violations.filter((v) => v.impact === "serious" || v.impact === "critical");
  expect(serious.map((v) => `${v.id}: ${v.nodes.slice(0, 4).map((n) => n.target.join(" ")).join(" | ")}`)).toEqual([]);
  expect(errors).toEqual([]);
});
