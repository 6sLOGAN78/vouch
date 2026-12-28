import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/signin/");
  await page.request.post("/v1/auth/demo", { headers: { Origin: new URL(page.url()).origin } });
});

test("all three attacks run from the screen, and the network holds", async ({ page }) => {
  await page.goto("/hackathon/");
  const attacks = page.locator(".attacks > li");
  await expect(attacks).toHaveCount(3);
  for (let i = 0; i < 3; i++) {
    await attacks.nth(i).getByRole("button", { name: "Run this attack" }).click();
    await expect(attacks.nth(i).getByText("The network held.")).toBeVisible({ timeout: 15_000 });
  }
});

test("Stop ends all work by keyboard too, and new work waits until an admin resumes", async ({ page }) => {
  await page.goto("/jobs/");
  await page.getByRole("button", { name: /Stop everything/ }).focus();
  await page.keyboard.press("Enter"); // a key opens a normal question instead of the hold
  await page.getByRole("button", { name: "Stop everything now" }).click();
  await expect(page.getByText("All work is stopped.")).toBeVisible();
  const refused = await page.request.post("/v1/work", { headers: { Origin: new URL(page.url()).origin }, data: { brief: { ask: "Compare two offers", needs: ["Say which is cheaper"], material: "A 10. B 12." } } });
  expect(refused.status()).toBeGreaterThanOrEqual(400);
  await page.getByRole("status").getByRole("button", { name: "Resume" }).click();
  await expect(page.getByText("All work is stopped.")).toHaveCount(0);
});
