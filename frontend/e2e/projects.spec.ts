import { test, expect, type Page } from "@playwright/test";

async function login(page: Page, name: string) {
  await page.goto("/projects");
  await page.getByLabel("Email").fill(name + "@example.test");
  const password = process.env.DEMO_PASSWORD;
  if (!password)
    throw new Error("Set DEMO_PASSWORD for the synthetic test accounts");
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await expect(
    page.getByRole("heading", { name: "Projects", exact: true }),
  ).toBeVisible();
}

test("eligible engineer creates a project and area; both survive reload", async ({
  page,
}) => {
  await login(page, "engineer1");
  await page.getByRole("button", { name: "Create project" }).click();
  const name = "Beirut inspection " + Date.now();
  await page.getByLabel("Project name").fill(name);
  await page.getByRole("button", { name: "Save project" }).click();
  await expect(page.getByRole("heading", { name, exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Add site area" }).click();
  await page.getByLabel("Building").fill("West wing");
  await page.getByLabel("Floor").fill("2");
  await page.getByLabel("Room").fill("201");
  await page.getByRole("button", { name: "Save area" }).click();
  await expect(
    page.getByText("West wing / 2 / 201", { exact: true }),
  ).toBeVisible();
  await page.reload();
  await page.getByRole("button", { name, exact: true }).click();
  await expect(
    page.getByText("West wing / 2 / 201", { exact: true }),
  ).toBeVisible();
});

test("active engineers manage their project areas, contractors can view them", async ({
  page,
}) => {
  await login(page, "engineer2");
  await expect(
    page.getByRole("heading", { name: "Test Project A" }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: "Create project" }),
  ).toHaveCount(0);
  await page.getByRole("button", { name: "Add site area" }).click();
  const building = "Service entrance " + Date.now();
  await page.getByLabel("Building").fill(building);
  await page.getByRole("button", { name: "Save area" }).click();
  await expect(page.getByText(building, { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();
  await login(page, "contractor1");
  await expect(page.getByText(building, { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add site area" })).toHaveCount(
    0,
  );
  await expect(
    page.getByRole("button", { name: "Create project" }),
  ).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Test Project B" }),
  ).toHaveCount(0);
});
