// Run against a local Next.js build. All API requests are intercepted in the browser.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

test("AI review retries safely, renders plain text and reloads a stale draft", async (t) => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(10000);

  const api = "http://localhost:8000";
  const project = { id: "p", name: "Test project", role: "engineer", status: "active", created_at: "2026-01-01" };
  const area = { id: "a", building: "East", active: true };
  const draft = {
    id: "d", project_id: "p", area_id: "a", reference_code: "SDA-DEF-000001",
    description: "Initial", status: "Draft", version: 1, created_at: "2026-01-01",
  };
  const photo = { id: "one", defect_id: "d", uploaded_at: "2026-01-01" };
  const latest = { ...draft, area_id: "b", description: "Moved to West", version: 2 };
  const writes = [];
  const observations = "<strong>Check the joint</strong> " + "a".repeat(300);
  let latestAvailable = false;
  let reloads = 0;
  const keys = [];

  await page.route(api + "/**", async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": "http://localhost:3000",
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token",
      "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ status, headers, json });
    if (path === "/auth/me") return reply({ id: "u", full_name: "Test Engineer", is_active: true });
    if (path === "/projects") return reply([project]);
    if (path === "/projects/p/areas") {
      return reply(latestAvailable ? [area, { ...area, id: "b", building: "West" }] : [area]);
    }
    if (path === "/projects/p/defects") return reply([draft]);
    if (path === "/defects/d/history") return reply([]);
    if (path === "/projects/p/defects/d/photos") {
      return reply(latestAvailable ? [photo, { ...photo, id: "two" }] : [photo]);
    }
    if (path.startsWith("/defects/d/photos/")) {
      return route.fulfill({
        headers, contentType: "image/png",
        body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64"),
      });
    }
    if (path === "/projects/p/defects/d") {
      if (!reloads++) return reply({ detail: "Temporary failure" }, 503);
      return reply(latest);
    }
    if (path === "/projects/p/defects/d/suggestions") {
      keys.push(request.headers()["x-request-id"]);
      if (keys.length === 1) return route.abort();
      return reply({ id: "review", observations, suggested_category: "Finish", draft_description: "Proposal" });
    }
    if (path === "/projects/p/defects/d/suggestions/review") {
      writes.push(request.postDataJSON());
      latestAvailable = true;
      return reply({ detail: "The draft changed." }, 409);
    }
    return reply({}, 404);
  });

  await page.goto("http://localhost:3000/projects/p");
  const register = page.locator("section[aria-labelledby=defect-register]");
  const button = (name) => register.getByRole("button", { name, exact: true });
  await register.locator("summary").first().click();
  await register.getByText("AI observations (optional)").click();
  const generate = button("Generate observations");
  await generate.click();
  await register.getByText(/Could not reach the server/).waitFor();
  await generate.evaluate((node) => {
    node.click();
    node.click();
  });
  await register.getByText(observations, { exact: true }).waitFor();
  assert.equal(await register.locator("strong").count(), 0);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  assert.ok(keys[0]);
  assert.deepEqual(keys, [keys[0], keys[0]]);
  const accept = button("Accept and save draft text");
  const text = register.getByLabel("Suggested draft description");
  await text.fill(" ");
  assert.ok(await accept.isDisabled());
  await text.fill("  Inspected on site  ");
  await accept.click();
  const reload = button("Reload latest defect");
  await reload.waitFor();
  assert.ok(await accept.isDisabled());
  assert.deepEqual(writes, [{ decision: "accepted", description: "Inspected on site" }]);
  await reload.click();
  await register.getByRole("alert").waitFor();
  assert.equal(await text.inputValue(), "  Inspected on site  ");
  assert.ok(await accept.isDisabled());
  await reload.click();
  await register.getByText("Moved to West", { exact: true }).waitFor();
  await register.getByText(/West ·/).waitFor();
  await register.getByAltText(/photograph 2/).waitFor();
  assert.equal(await register.locator("img").count(), 2);
  assert.equal(await text.count(), 0);
  assert.equal(await register.getByText(/draft description saved/).count(), 0);
  assert.ok(await button("Edit Draft").isEnabled());
  assert.ok(await button("Review for approval").isEnabled());
});
