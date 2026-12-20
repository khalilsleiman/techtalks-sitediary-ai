// Run against the local production build. The browser intercepts all API calls.
const assert = require("node:assert/strict");
const { test } = require("node:test");
const { chromium } = require("playwright-core");

const crews = ["North", "South"].map((name) => ({
  user_id: name, full_name: name + " Crew", email: name.toLowerCase() + "@example.com",
}));

async function fixture(t, timezoneId, statuses) {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage({ timezoneId });
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => {
    if (/same key|unique .*key|duplicate.*key/i.test(m.text())) errors.push(m.text());
  });
  const defects = statuses.map((status, i) => ({
    id: String(i + 1), reference_code: "SDA-DEF-" + (i + 1), project_id: "p", area_id: "a",
    created_at: "2026-01-01", description: "Inspection " + i, status, version: 1,
  }));
  const assignments = new Map();
  const calls = { options: 0, writes: [] };
  await page.route("http://localhost:8000/**", async (route) => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": "http://localhost:3000",
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token",
      "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ headers, json, status });
    if (path === "/auth/me") return reply({ id: "u", full_name: "Engineer", is_active: true });
    if (path === "/projects") return reply([{ id: "p", name: "Site", role: "engineer", status: "active", created_at: "2026-01-01" }]);
    if (path === "/projects/p/areas") return reply([{ id: "a", building: "East", active: true }]);
    if (path === "/projects/p/defects") return reply(defects);
    if (path === "/projects/p/contractors") {
      calls.options++;
      return reply(crews);
    }
    const item = defects.find((d) => path.includes("/defects/" + d.id + "/"));
    if (!item) return reply({}, 404);
    if (path.endsWith("/photos")) {
      return reply(Array.from({ length: Number(item.id) }, (_, i) => ({
        id: "photo" + i, defect_id: item.id, uploaded_at: "2026-01-01",
      })));
    }
    if (path.includes("/photos/")) return route.fulfill({
      headers, contentType: "image/png",
      body: Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64"),
    });
    if (req.method() === "GET" && path.endsWith("/assignment")) {
      return reply(assignments.get(item.id) ?? {
        contractor_name: "North Crew", assigned_at: "2026-01-01T00:00:00Z", due_date: "2026-01-03",
      });
    }
    if (req.method() !== "POST") return reply({}, 404);
    const body = req.postDataJSON();
    if (body.expected_version !== item.version) return reply({}, 409);
    if (path.endsWith("/approval")) {
      item.status = "Approved";
    } else if (path.endsWith("/assignment")) {
      calls.writes.push({ body, headers: req.headers() });
      item.status = "Assigned";
      assignments.set(item.id, {
        contractor_name: body.contractor_id + " Crew",
        assigned_at: "2026-01-01T00:00:00Z", due_date: body.due_date,
      });
    } else return reply({}, 404);
    item.version++;
    return reply({ data: { ...item, ...body, defect_id: item.id } });
  });
  const register = page.locator("section[aria-labelledby=defect-register]");
  return { page, calls, errors, row: (i) => register.locator("li > details").nth(i) };
}

const button = (row, name) => row.getByRole("button", { name, exact: true });
const open = (row) => row.locator("summary").first().click();

async function evidence(row, count, draft = false) {
  await row.locator("img").nth(count - 1).waitFor();
  assert.equal(await row.getByText("Inspection photographs", { exact: true }).count(), 1);
  assert.equal(await row.locator("img").count(), count);
  assert.equal(await row.locator("img").evaluateAll((nodes) => new Set(nodes.map(n => n.src)).size), count);
  for (const name of ["AI observations (optional)", "Review for approval", "Edit Draft"]) {
    assert.equal(await row.getByText(name, { exact: true }).count(), draft ? 1 : 0);
  }
}

test("approval and handover keep the exact evidence and replace draft controls", async (t) => {
  const { page, row, calls, errors } = await fixture(t, "Asia/Beirut", ["Draft", "Draft"]);
  await page.goto("http://localhost:3000/projects/p");
  const first = row(0);
  const second = row(1);
  for (const [item, count] of [[first, 1], [second, 2]]) {
    await open(item);
    await evidence(item, count, true);
    assert.equal(await button(item, "Assign").count(), 0);
  }
  assert.equal(calls.options, 0);
  for (const [item, count] of [[first, 1], [second, 2]]) {
    await button(item, "Review for approval").click();
    await item.getByRole("checkbox").check();
    await button(item, "Approve defect").click();
    await button(item, "Assign").waitFor();
    await evidence(item, count);
  }
  await first.locator("select").selectOption("North");
  await second.locator("select").selectOption("North");
  assert.equal(calls.options, 1);
  for (const [crew, date, action] of [["North", "2099-02-01", "Assign"], ["South", "2099-03-02", "Reassign"]]) {
    await first.locator("select").selectOption(crew);
    await first.locator("input[type=date]").fill(date);
    await button(first, action).click();
    await first.getByText(crew + " Crew", { exact: true }).waitFor();
    await first.getByText(date, { exact: true }).waitFor();
    await evidence(first, 1);
    await evidence(second, 2);
  }
  assert.equal(calls.options, 1);
  assert.deepEqual(calls.writes.map(w => w.body.expected_version), [2, 3]);
  for (const w of calls.writes) {
    assert.ok(w.headers["idempotency-key"]);
    assert.equal(w.headers["x-csrf-token"], "test-only");
  }
  await open(first);
  await first.locator("img").waitFor({ state: "detached" });
  await open(first);
  await evidence(first, 1);
  await page.reload();
  await open(first);
  const panel = first.getByRole("region", { name: "Current assignment" });
  await panel.getByText("South Crew").waitFor();
  assert.equal(await panel.getByText("North Crew").count(), 0);
  await panel.getByText("2099-03-02").waitFor();
  await evidence(first, 1);
  assert.deepEqual(errors, []);
});

for (const zone of ["Asia/Beirut", "America/Los_Angeles"]) {
  test("UTC date boundaries and eligible forms in " + zone, async (t) => {
    const { page, row, calls, errors } = await fixture(t, zone, ["Approved", "Rejected", "Repair submitted", "Closed"]);
    await page.clock.install({ time: new Date("2026-12-20T23:57:00Z") });
    await page.goto("http://localhost:3000/projects/p");
    for (const i of [2, 3]) {
      await open(row(i));
      await evidence(row(i), i + 1);
      assert.equal(await row(i).locator("form").count(), 0);
    }
    assert.equal(calls.options, 0);
    await open(row(1));
    await button(row(1), "Reassign").waitFor();
    await evidence(row(1), 2);
    await open(row(0));
    const input = row(0).locator("input[type=date]");
    await row(0).locator("select").selectOption("North");
    assert.equal(await input.getAttribute("min"), "2026-12-20");
    await input.fill("2026-12-20");
    assert.ok(await input.evaluate(n => n.checkValidity()));
    await page.clock.fastForward(4 * 60 * 1000);
    assert.equal(await input.getAttribute("min"), "2026-12-21");
    assert.ok(await input.evaluate(n => n.validity.rangeUnderflow));
    await button(row(0), "Assign").click();
    assert.equal(calls.writes.length, 0);
    await input.fill("2026-12-21");
    await button(row(0), "Assign").click();
    await row(0).getByText("2026-12-21", { exact: true }).waitFor();
    assert.equal(calls.writes[0].body.due_date, "2026-12-21");
    assert.deepEqual(errors, []);
  });
}
