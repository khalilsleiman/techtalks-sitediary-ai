// Run against a local Next.js build. All API requests are intercepted in the browser.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

test("a stale draft reloads new areas and photos before the next save", async (t) => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage();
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
      return reply(writes.length ? [area, { ...area, id: "b", building: "West" }] : [area]);
    }
    if (path === "/projects/p/defects") return reply([draft]);
    if (path === "/projects/p/defects/d/photos") {
      return reply(writes.length ? [photo, { ...photo, id: "two" }] : [photo]);
    }
    if (path.startsWith("/defects/d/photos/")) {
      return route.fulfill({
        headers, contentType: "image/png",
        body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64"),
      });
    }
    if (path === "/projects/p/defects/d") {
      if (request.method() === "GET") return reply(latest);
      writes.push(request.postDataJSON());
      if (writes.length === 1) {
        return reply({ detail: "The defect changed. Reload its details before editing." }, 409);
      }
      return reply({ ...latest, description: writes[1].description, version: 3 });
    }
    return reply({}, 404);
  });

  await page.goto("http://localhost:3000/projects/p");
  const register = page.locator("section[aria-labelledby=defect-register]");
  const button = (name) => register.getByRole("button", { name, exact: true });
  const description = register.locator("textarea");
  await register.locator("summary").click();
  await register.locator("img").first().waitFor();
  await button("Edit Draft").click();
  await description.fill("Unsaved correction");
  await button("Save Draft").click();
  await button("Reload latest draft").waitFor();
  assert.equal(await button("Save Draft").isDisabled(), true);
  assert.equal(await description.inputValue(), "Unsaved correction");
  await button("Reload latest draft").click();
  await register.locator("img").nth(1).waitFor();
  assert.equal(await description.inputValue(), latest.description);
  assert.equal(await register.locator("#defect-site-area").inputValue(), latest.area_id);
  await description.fill("Reviewed");
  await button("Save Draft").click();
  await button("Edit Draft").waitFor();
  assert.deepEqual(writes, [
    { expected_version: 1, description: "Unsaved correction" },
    { expected_version: 2, description: "Reviewed" },
  ]);
});
