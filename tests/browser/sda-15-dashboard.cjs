// Serve a production build at localhost:3000 using NEXT_PUBLIC_API_URL=http://localhost:8000.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

test("assignment filters, retry, timeline and loss of access", async (t) => {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || "msedge" });
  t.after(() => browser.close());
  const page = await browser.newPage({ viewport: { width: 390, height: 844 } });
  page.setDefaultTimeout(8000);
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (/same key|unique .*key/i.test(message.text())) errors.push(message.text());
  });
  const records = ["Rejected", "Closed"].map((status, i) => ({
    defect_id: String(i), reference_code: "DEF-" + i, description: "Crack " + i,
    project: { id: String(i), name: i ? "Tower" : "Annex" }, area: { label: "Roof" },
    assigned_at: "2026-12-01T12:00:00Z", due_date: "2026-12-20", status,
    needs_action: !i, action_label: i ? "Verified" : "Needs resubmission",
  }));
  let listCalls = 0;
  let detailCalls = 0;
  let revoked = false;
  await page.route("http://localhost:8000/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": "http://localhost:3000",
      "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token",
      "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ headers, json, status });
    if (path === "/auth/me") return reply({ id: "u", full_name: "Crew", is_active: true });
    if (path === "/me/assigned-defects") {
      if (++listCalls === 1) return reply({ detail: "Temporary failure" }, 503);
      return reply(revoked ? [] : records);
    }
    if (path === "/me/assigned-defects/0") {
      detailCalls++;
      if (revoked) return reply({}, 404);
      return reply({ ...records[0], contractor_id: "u", assignment_id: "a", version: 3, history: [{
        sequence_no: 5, previous_status: "Repair submitted", new_status: "Rejected",
        actor_name: "Engineer", changed_at: "2026-12-10T12:00:00Z", attempt_no: 1,
        rejection_reason: "Seal the gap",
      }] });
    }
    if (path.endsWith("/photos")) return reply([]);
    return reply({}, 404);
  });
  await page.goto("http://localhost:3000/assignments");
  await page.getByRole("button", { name: "Retry" }).click();
  await page.getByRole("combobox").selectOption("0");
  await page.getByRole("button", { name: /Closed 0/ }).click();
  await page.getByText("No defects in this view.").waitFor();
  await page.getByRole("button", { name: /Needs action 1/ }).click();
  assert.equal(listCalls, 2);
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  await page.getByRole("link", { name: /DEF-0/ }).press("Enter");
  await page.getByText("Reason: Seal the gap").waitFor();
  assert.equal(await page.locator("article ol li").count(), 1);
  assert.equal(detailCalls, 1);
  assert.equal(await page.getByRole("button", { name: /PDF|Approve|Reassign/ }).count(), 0);
  revoked = true;
  await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
  await page.getByText("Record unavailable").waitFor();
  assert.equal(await page.getByText(/Seal the gap/).count(), 0);
  await page.getByRole("link", { name: /Back to my assignments/ }).click();
  await page.getByText(/No defects are assigned/).waitFor();
  assert.deepEqual(errors, []);
});
