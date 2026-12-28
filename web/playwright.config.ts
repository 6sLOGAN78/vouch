import { defineConfig, devices } from "@playwright/test";

/** Runs against a demo that is already up: `uv run vouch demo --fresh`. Set VOUCH_URL when it is not on port 8000. */
export default defineConfig({
  testDir: "e2e",
  timeout: 45_000,
  workers: 1, // every test signs in as the same demo person
  reporter: "list",
  use: { baseURL: process.env.VOUCH_URL ?? "http://localhost:8000", channel: "chrome", actionTimeout: 10_000, screenshot: "only-on-failure" },
  projects: [
    { name: "desktop", use: { viewport: { width: 1440, height: 900 } } },
    { name: "phone", use: { ...devices["Pixel 7"], viewport: { width: 375, height: 812 } }, testMatch: /pages/ },
  ],
});
