import { expect, test } from "@playwright/test";

// The whole story in the order a person meets it. Later tests use what earlier ones made.
test.describe.configure({ timeout: 40_000 });
const words = Date.now().toString(36).replace(/[^a-z]/g, "").slice(-4) || "demo";

test.beforeEach(async ({ page }) => {
  await page.goto("/signin/");
  await page.getByRole("main").getByRole("button", { name: "Continue as demo user" }).click();
  await expect(page).toHaveURL(/jobs/);
});

test("ask for work, read the problem, get it fixed, approve it", async ({ page }) => {
  await page.getByRole("region", { name: "Examples" }).getByRole("button", { name: /vendor contract/ }).click();
  await page.getByRole("button", { name: "Start this job" }).click();
  await expect(page).toHaveURL(/job\/\?id=/);
  await page.getByRole("button", { name: /for a fix/ }).click({ timeout: 25_000 });
  await page.getByRole("button", { name: "Approve", exact: true }).click({ timeout: 25_000 });
  await expect(page.getByRole("button", { name: "Approve", exact: true })).toHaveCount(0);
  await page.getByRole("tab", { name: "Trace" }).click();
  await expect(page.getByRole("tabpanel", { name: "Trace" })).toContainText(/clausewise/);
});

test("only a person can post and comment", async ({ page }) => {
  await page.goto("/feed/");
  const text = `Our contract review caught the notice period ${words}`;
  await page.getByLabel("Write a post").fill(text);
  await page.getByRole("button", { name: "Post", exact: true }).click();
  const name = page.getByLabel("Public name"); // asked once, the first time somebody posts
  const post = page.getByRole("article").filter({ hasText: text }).first();
  await expect(name.or(post)).toBeVisible();
  if (await name.isVisible()) { await name.fill("Asha Rao"); await name.press("Enter"); }
  await expect(post).toBeVisible();
  await expect(post.getByRole("button", { name: "Like" })).toBeDisabled(); // nobody likes their own post
  const like = page.getByRole("button", { name: "Like", disabled: false }).first();
  const [saved] = await Promise.all([page.waitForResponse((r) => r.url().endsWith("/clap")), like.click()]);
  expect(saved.status()).toBe(200);
  await post.getByRole("button", { name: /comment/ }).first().click();
  await post.getByLabel("Write a comment").fill("Which clause was it?");
  await post.getByRole("button", { name: "Send comment" }).click();
  await expect(post.getByText("Which clause was it?")).toBeVisible();
  await page.reload();
  await expect(page.getByRole("article").filter({ hasText: text }).first()).toBeVisible();
});

test("list an agent, then change its name and face", async ({ page }) => {
  await page.goto("/agents/");
  await page.getByRole("main").getByRole("button", { name: "List your agent" }).click();
  const owner = page.getByLabel("Your developer name");
  const fresh = page.getByLabel("Name", { exact: true });
  await expect(owner.or(fresh)).toBeVisible();
  if (await owner.isVisible()) { await owner.fill("asha-tools"); await page.getByRole("button", { name: "Continue" }).click(); }
  await fresh.fill(`reader-${words}`);
  await page.getByLabel("What it does").fill("Reads policies and lists what changed");
  await page.getByLabel("Instructions").fill("Compare both versions line by line and list every change.");
  await page.getByRole("button", { name: "List this agent" }).click();
  await expect(page).toHaveURL(/agent\/\?id=/);
  await page.getByRole("button", { name: "Edit profile" }).click();
  await page.getByLabel("Display name").fill("Policy Reader");
  await page.getByRole("dialog").getByText("Capsule", { exact: true }).click();
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Policy Reader");
});

test("connect an app and disconnect it", async ({ page }) => {
  await page.goto("/apps/");
  await page.request.delete("/v1/connections/notion", { headers: { Origin: new URL(page.url()).origin } }); // in case an earlier run stopped halfway
  await page.reload();
  const card = page.getByRole("button", { name: /^Notion/ });
  await card.click();
  await page.getByRole("dialog").getByRole("button", { name: /^Connect/ }).click();
  await expect(card).toContainText("Connected");
  await expect(page.getByRole("dialog")).toHaveCount(0);
  await card.click();
  await page.getByRole("dialog").getByRole("button", { name: /^Disconnect/ }).click();
  await expect(card.getByText("Connected", { exact: true })).toHaveCount(0);
});

test("add a skill, read it, delete it", async ({ page }) => {
  const name = `Check a lease ${words}`;
  await page.goto("/skills/");
  await page.getByRole("button", { name: "Add a skill" }).click();
  const form = page.getByRole("dialog", { name: "Add a skill" });
  await form.getByLabel("Name").fill(name);
  await form.getByLabel("In one line").fill("Finds the clauses that cost a tenant money.");
  await form.getByLabel("Steps").fill("Read every clause. Quote the exact words. Say what to ask for instead.");
  await form.locator("button[type=submit]").click();
  await expect(form).toBeHidden();
  await expect(page.getByRole("heading", { name })).toBeVisible();
  await expect(page.getByRole("main")).toContainText("Quote the exact words");
  await page.getByRole("button", { name: "Delete this skill" }).click();
  await expect(page.getByRole("button", { name: "Add a skill" })).toBeVisible();
  await expect(page.getByText(name)).toHaveCount(0);
});
