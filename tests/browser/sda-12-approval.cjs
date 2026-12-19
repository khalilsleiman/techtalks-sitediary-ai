// Run against a local Next.js build. All API requests are intercepted in the browser.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

test("approval reload replaces old evidence, requires confirmation and submits once", async (t) => {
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
    if (path === "/projects/p/defects/d") return reply(latest);
    if (path === "/defects/d/approval") {
      writes.push(request.postDataJSON());
      keys.push(request.headers()["idempotency-key"]);
      if (writes.length === 1) {
        return reply({ detail: "The draft changed. Reload it before approving." }, 409);
      }
      return reply({ success: true, data: {
        defect_id: draft.id, description: writes[1].description, category: writes[1].category,
        status: "Approved", version: 3,
      } });
    }
    return reply({}, 404);
  });

  await page.goto("http://localhost:3000/projects/p");
  const register = page.locator("section[aria-labelledby=defect-register]");
  const button = (name) => register.getByRole("button", { name, exact: true });
  const approve = button("Approve defect");
  const description = register.locator("textarea");
  const confirm = register.getByRole("checkbox");
  await register.locator("summary").click();
  await register.locator("img").first().waitFor();
  await button("Review for approval").click();
  assert.ok(await approve.isDisabled());
  await confirm.check();
  await description.fill("Reviewed");
  assert.ok(await approve.isDisabled());
  await confirm.check();
  await approve.click();
  await button("Reload latest defect").waitFor();
  assert.ok(await approve.isDisabled());
  await button("Reload latest defect").click();
  await register.getByText(/West ·/).waitFor();
  await register.getByAltText(/photograph 2/).waitFor();
  assert.equal(await register.locator("img").count(), 2);
  assert.equal(await description.inputValue(), latest.description);
  assert.equal(await confirm.isChecked(), false);
  await confirm.check();
  await approve.evaluate((button) => {
    button.click();
    button.click();
  });
  await register.getByText(/· Approved/).waitFor();
  assert.equal(await button("Edit Draft").count(), 0);
  assert.equal(await button("Review for approval").count(), 0);
  assert.deepEqual(writes, [
    { expected_version: 1, description: "Reviewed", category: null },
    { expected_version: 2, description: latest.description, category: null },
  ]);
  assert.ok(keys[0] && keys[1] && keys[0] !== keys[1]);
});
