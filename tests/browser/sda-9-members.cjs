// Run against a local production build. The browser intercepts every API call.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

test("member management confirms changes and refreshes revoked rights", async (t) => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(8000);
  const project = { id: "p", name: "Training site", created_at: "2026-01-01", role: "engineer", status: "active" };
  const me = { user_id: "u", full_name: "Test Engineer", role: "engineer", version: 1, active: true };
  const members = [me];
  const writes = [];
  await page.route("http://localhost:8000/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": "http://localhost:3000",
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token",
      "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ status, headers, json });
    if (path === "/auth/me") return reply({ id: "u", full_name: me.full_name, is_active: true });
    if (path === "/projects") return reply([project]);
    if (path === "/projects/p/areas" || path === "/projects/p/defects") return reply([]);
    if (!path.startsWith("/projects/p/members")) return reply({}, 404);
    if (project.role !== "engineer") return reply({ detail: "Access denied" }, 403);
    if (req.method() === "GET") return reply(members);
    const data = req.postDataJSON();
    writes.push({ data, headers: req.headers(), path, method: req.method() });
    if (req.method() === "POST") {
      members.push({ user_id: "c", full_name: "Demo Contractor", active: true, role: data.role, version: 1 });
      return reply(members[1], 201);
    }
    members[1] = { ...members[1], role: data.role, version: 2 };
    return reply(members[1]);
  });

  await page.goto("http://localhost:3000/projects/p");
  const button = (name) => page.getByRole("button", { name, exact: true });
  await button("View members").click();
  await button("Add member").click();
  await page.getByLabel("Existing account email").fill("crew@example.com");
  await button("Confirm membership").click();
  await button("Change role").click();
  await button("Cancel").click();
  assert.equal(writes.length, 1);
  await button("Change role").click();
  await button("Confirm role change").click();
  await page.getByText(/now has the engineer role/).waitFor();
  await button("Deactivate").waitFor();
  assert.deepEqual(writes[0].data, { email: "crew@example.com", role: "contractor" });
  assert.equal(writes[1].method, "PATCH");
  assert.equal(writes[1].path, "/projects/p/members/c");
  assert.deepEqual(writes[1].data, { role: "engineer", expected_version: 1 });
  for (const { headers } of writes) {
    assert.equal(headers["x-csrf-token"], "test-only");
    assert.ok(headers["x-request-id"]);
  }
  assert.notEqual(writes[0].headers["x-request-id"], writes[1].headers["x-request-id"]);
  project.role = "contractor";
  await button("Refresh list").click();
  await page.getByText(/read-only access to site areas/).waitFor();
  assert.equal(await page.getByText("Project members").count(), 0);
  assert.equal(await button("Register defect").count(), 0);
});
