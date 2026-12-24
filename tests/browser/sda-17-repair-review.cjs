// Run the production frontend on localhost:3000 with API origin localhost:8000.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");

const png = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=", "base64");
const files = ["joint.png", "sill.png"].map(name => ({ name, mimeType: "image/png", buffer: png }));
const notes = "Sealed the joint";
const origin = "http://localhost:3000";

test("mobile repair lifecycle, review retries and stale engineer recovery", async t => {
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
  const attempts = [];
  const reviews = [];
  let user = "crew";
  let release;
  const waitForDecision = new Promise(resolve => { release = resolve; });
  await page.route("http://localhost:8000/**", async route => {
    const req = route.request();
    const path = new URL(req.url()).pathname;
    const headers = {
      "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Credentials": "true",
      "Access-Control-Expose-Headers": "X-CSRF-Token", "X-CSRF-Token": "test-only",
    };
    const reply = (json, status = 200) => route.fulfill({ headers, json, status });
    if (path === "/auth/me") return reply({ id: user, full_name: user, is_active: true });
    if (path === "/me/assigned-defects/d" || path === "/projects/p/defects/d") return reply(defect);
    if (path === "/projects") return reply([{ id: "p", name: "Annex", role: "engineer", status: "active", created_at: "2026-11-30" }]);
    if (path === "/projects/p/defects") return reply([defect]);
    if (path.endsWith("/repair-submissions") && req.method() === "POST") {
      const number = attempts.length + 1;
      attempts.push({
        submission_id: "s" + number, attempt_no: number, decision: null, submitted_at: "2026-12-20",
        notes: number === 1 ? notes : "Repaired sill", photo_ids: ["1", "2"],
      });
      Object.assign(defect, { version: defect.version + 1, status: "Repair submitted", needs_action: false });
      return reply({ data: defect }, 201);
    }
    if (path.endsWith("/repair-submissions")) return reply(attempts);
    if (path.includes("/photos/")) return route.fulfill({ headers, contentType: "image/png", body: png });
    if (path.endsWith("/review") && req.method() === "PUT") {
      const body = req.postDataJSON();
      reviews.push({ path, body, key: req.headers()["idempotency-key"], csrf: req.headers()["x-csrf-token"] });
      if (reviews.length === 1) return route.abort();
      if (reviews.length === 2) {
        defect.version++;
        return reply({ detail: "Stale review" }, 409);
      }
      if (reviews.length === 3) await waitForDecision;
      const rejected = body.decision === "Rejected";
      Object.assign(attempts.at(-1), body);
      Object.assign(defect, {
        version: defect.version + 1, status: rejected ? "Rejected" : "Closed",
        needs_action: rejected, action_label: rejected ? "Needs resubmission" : "Verified",
      });
      return reply({ data: defect });
    }
    return reply([]);
  });

  const button = name => page.getByRole("button", { name, exact: true });
  const reason = page.getByLabel(/Rejection reason/);
  const reject = button("Reject repair");
  const verify = button("Verify and close");

  async function submit(text) {
    user = "crew";
    await page.goto(origin + "/assignments/d");
    await page.locator("#repair-photos").setInputFiles(files);
    await page.locator("#repair-notes").fill(text);
    await button("Submit repair").click();
    await page.getByText("Repair submitted successfully.").waitFor();
    user = "engineer";
    await page.goto(origin + "/projects/p");
    await page.locator("summary").filter({ hasText: "Repair submitted" }).click();
    await page.getByText(text, { exact: true }).waitFor();
    await verify.waitFor();
    const images = page.locator('img[alt^="Repair photograph"]');
    assert.equal(await images.count(), 2 * attempts.length);
    await images.evaluateAll(items => Promise.all(items.map(image => image.decode())));
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }

  await submit(notes);
  await reason.fill("  ");
  assert.ok(await reject.isDisabled());
  await reason.fill("  Seal the gap  ");
  await reject.click();
  await page.getByText(/Review not confirmed/).waitFor();
  await reject.click();
  await page.getByText("Stale review").waitFor();
  assert.equal(await verify.count(), 0);
  assert.ok(reviews[0].key);
  assert.deepEqual(reviews[0], reviews[1]);
  await button("Reload latest defect").click();
  await page.getByText("DEF-1 reloaded. Current status: Repair submitted.").waitFor();
  await reason.fill("  Seal the gap  ");
  assert.equal(reviews.length, 2);
  await reject.evaluate(el => { el.click(); el.click(); });
  await page.getByText("Saving review…").waitFor();
  assert.ok(await verify.isDisabled());
  release();
  await page.getByText("Rejection reason: Seal the gap").waitFor();
  assert.equal(reviews.length, 3);
  assert.notEqual(reviews[1].key, reviews[2].key);
  assert.deepEqual(reviews[2].body, { expected_version: 5, decision: "Rejected", rejection_reason: "Seal the gap" });

  await submit("Repaired sill");
  assert.equal(await verify.count(), 1);
  await verify.click();
  await page.locator("summary").filter({ hasText: "Closed" }).waitFor();
  await page.getByText(/Attempt 2 .*Verified/).waitFor();
  await page.getByText("Rejection reason: Seal the gap").waitFor();
  assert.equal(await verify.count(), 0);
  assert.equal(reviews.length, 4);
  assert.ok(reviews.every(review => review.csrf === "test-only"));
  assert.equal(reviews[3].path, "/defects/d/repair-submissions/s2/review");
  assert.deepEqual(reviews[3].body, { expected_version: 7, decision: "Verified" });
});
