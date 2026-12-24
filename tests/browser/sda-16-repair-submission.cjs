// Run the production frontend on localhost:3000 with API origin localhost:8000.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64");
const files = ["joint.png", "sill.png"].map(name => ({ name, mimeType: "image/png", buffer: png }));
const notes = "Sealed the joint";
const origin = "http://localhost:3000";

async function fixture(t) {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(8000);
  const defect = {
    id: "d", defect_id: "d", assignment_id: "a", contractor_id: "crew", reference_code: "DEF-1",
    description: "Cracked sill", project: { id: "p", name: "Annex" }, area: { label: "Roof" },
    due_date: "2027-01-01", assigned_at: "2026-12-01", created_at: "2026-11-30",
    version: 3, status: "Assigned", needs_action: true, action_label: "Needs repair", history: [],
  };
  const state = { page, defect, writes: [], responses: [], read: 200, user: "crew" };
  await page.route("http://localhost:8000/**", async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token", "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ headers, json, status });
    if (path === "/auth/me") return reply({ id: state.user, full_name: state.user, is_active: true });
    if (path === "/me/assigned-defects/d") {
      await state.delay;
      return state.read === 200 ? reply(defect) : reply({ detail: "Unavailable" }, state.read);
    }
    if (path.endsWith("/repair-submissions") && req.method() === "POST") {
      state.writes.push({ key: req.headers()["idempotency-key"], body: req.postDataBuffer().toString() });
      const status = state.responses.shift();
      if (status === 0) return route.abort();
      if (status) return reply({ detail: "Reload required" }, status);
      Object.assign(defect, { version: defect.version + 1, needs_action: false, status: "Repair submitted", action_label: "Awaiting review" });
      return reply({ data: defect }, 201);
    }
    if (path === "/projects") return reply([{ id: "p", name: "Annex", role: "engineer", status: "active", created_at: "2026-11-30" }]);
    if (path === "/projects/p/defects") return reply([defect]);
    if (path.endsWith("/repair-submissions")) return reply([{
      submission_id: "s", attempt_no: 1, submitted_at: "2026-12-20", notes, photo_ids: ["1", "2"],
    }]);
    if (path.includes("/repair-submissions/s/photos/")) return route.fulfill({ headers, contentType: "image/png", body: png });
    return reply([]);
  });
  state.submit = page.getByRole("button", { name: "Submit repair", exact: true });
  state.fill = async () => {
    await page.locator("#repair-photos").setInputFiles(files);
    await page.locator("#repair-notes").fill(notes);
  };
  state.refresh = async () => {
    const read = page.waitForResponse(r => r.url().endsWith("/me/assigned-defects/d"));
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await read;
    await page.getByText("Loading latest defect…").waitFor({ state: "hidden" });
  };
  return state;
}

test("mobile draft survives revalidation, uncertain retry and conflict until explicit submission", async t => {
  const state = await fixture(t);
  const { page, writes, submit } = state;
  state.read = 503;
  await page.goto(origin + "/assignments/d");
  const retry = page.getByRole("button", { name: "Retry" });
  await retry.waitFor();
  state.read = 200;
  await retry.click();
  await state.fill();
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await state.refresh();
  await page.getByText("joint.png").waitFor();
  assert.equal(await page.locator("#repair-notes").inputValue(), notes);
  state.read = 503;
  await state.refresh();
  await retry.waitFor();
  state.read = 200;
  await retry.click();
  await page.getByText("joint.png").waitFor();
  state.responses.push(0, 409);
  await submit.click();
  await page.getByText(/Submission not confirmed/).waitFor();
  await submit.click();
  const reload = page.getByRole("button", { name: "Reload latest defect" });
  await reload.waitFor();
  assert.ok(writes[0].key);
  assert.equal(writes[0].key, writes[1].key);
  assert.ok(await submit.isDisabled());
  state.defect.version++;
  let resume;
  state.delay = new Promise(resolve => { resume = resolve; });
  await reload.click();
  await page.getByText("Loading latest defect…").waitFor();
  assert.ok(await page.locator("#repair-notes").isHidden());
  assert.ok(await page.locator("form[aria-label='Submit repair'] button").last().isDisabled());
  resume();
  await page.getByText("sill.png").waitFor();
  assert.equal(writes.length, 2);
  assert.equal(await page.locator("#repair-notes").inputValue(), notes);
  await submit.click();
  await page.getByText("Repair submitted successfully.").waitFor();
  await page.getByText("Ready for Inspection").waitFor();
  assert.equal(writes.length, 3);
  assert.notEqual(writes[1].key, writes[2].key);
  assert.match(writes[2].body, /expected_version"\r\n\r\n4/);
  for (const value of [notes, "joint.png", "sill.png"]) assert.ok(writes[2].body.includes(value));

  state.user = "engineer";
  await page.goto(origin + "/projects/p");
  await page.locator("summary").filter({ hasText: "Repair submitted" }).click();
  await page.getByText(notes).waitFor();
  const images = page.locator('img[alt^="Repair photograph"]');
  await images.nth(1).waitFor();
  await images.evaluateAll(items => Promise.all(items.map(image => image.decode())));
});

test("rejection permits another attempt, handover and revocation discard drafts", async t => {
  const state = await fixture(t);
  const { page, defect } = state;
  defect.status = "Rejected";
  await page.goto(origin + "/assignments/d");
  await state.fill();
  defect.needs_action = false;
  await state.refresh();
  assert.equal(await page.locator("#repair-notes").count(), 0);
  defect.needs_action = true;
  await state.refresh();
  await state.fill();
  defect.assignment_id = "replacement";
  await state.refresh();
  assert.equal(await page.locator("#repair-notes").inputValue(), "");
  assert.equal(await page.getByText("sill.png").count(), 0);
  await state.fill();
  defect.contractor_id = "another-user";
  await state.refresh();
  await page.getByText("Record unavailable").waitFor();
  assert.equal(await page.locator("#repair-notes").count(), 0);
  defect.contractor_id = "crew";
  await state.refresh();
  await state.fill();
  state.read = 404;
  await state.refresh();
  await page.getByText("Record unavailable").waitFor();
  assert.equal(await page.locator("#repair-notes").count(), 0);
  assert.equal(await page.getByText("joint.png").count(), 0);
  state.read = 200;
  await state.refresh();
  await state.fill();
  await state.submit.click();
  await page.getByText("Repair submitted successfully.").waitFor();
  assert.equal(state.writes.length, 1);
});


test("changing notes or photographs after an uncertain result creates a fresh key", async t => {
  const state = await fixture(t);
  const { page, submit, writes } = state;
  await page.goto(origin + "/assignments/d");
  await state.fill();
  state.responses.push(503, 503);
  await submit.click();
  await page.getByText("Reload required").waitFor();
  await page.locator("#repair-notes").fill("Replaced seal");
  await submit.click();
  await page.getByText("Reload required").waitFor();
  await page.getByRole("button", { name: "Remove" }).first().click();
  await submit.click();
  await page.getByText("Repair submitted successfully.").waitFor();
  assert.equal(new Set(writes.map(write => write.key)).size, 3);
  assert.equal(writes.length, 3);
});
