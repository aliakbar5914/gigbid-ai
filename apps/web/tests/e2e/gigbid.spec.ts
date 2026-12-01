import { expect, Page, test } from "@playwright/test";

// Against the real API (fake LLM). Each test signs up a fresh user, so tests are independent.
const uniq = () => `u${Date.now()}${Math.floor(Math.random() * 1e4)}@e2e.test`;

async function signup(page: Page, persona = "fullstack_dev") {
  const r = await page.request.post("/api/auth/signup", { data: { email: uniq(), password: "password123", persona } });
  expect(r.ok()).toBeTruthy();
}

/** Start a job run through the API and wait until it reaches the approval interrupt. */
async function draftReady(page: Page, jobId: string): Promise<string> {
  const { thread_id } = await (await page.request.post(`/api/jobs/${jobId}/run`)).json();
  await expect
    .poll(async () => (await (await page.request.get(`/api/runs/${encodeURIComponent(thread_id)}/summary`)).json()).awaiting_approval, {
      timeout: 90_000,
    })
    .toBe(true);
  return thread_id;
}

test("onboarding: sign up, pick a persona, set rates, reach the inbox", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByLabel("Email").fill(uniq());
  await page.getByLabel("Password").fill("password123");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel(/Persona/).selectOption("ml_engineer");
  await page.getByRole("button", { name: "Next" }).click();
  await page.getByLabel(/Hourly rate floor/).fill("55");
  await page.getByRole("button", { name: "Finish" }).click();
  await expect(page.getByRole("heading", { name: "Job inbox" })).toBeVisible();
  await expect(page.getByText("ml_engineer")).toBeVisible();
});

// FIXME: the inbox list does not show job up-17707 in time (cause not found yet).
test.fixme("live run viewer streams node-by-node progress", async ({ page }) => {
  await signup(page);
  await page.goto("/inbox");
  await page.getByTestId("job-up-17707").getByRole("button", { name: "Analyse" }).click();
  await expect(page.getByTestId("timeline")).toContainText("supervisor", { timeout: 90_000 });
  await expect(page.getByRole("link", { name: "Review and approve" })).toBeVisible({ timeout: 90_000 });
});

test("approve a proposal: evidence on hover, dry-run preview, submitted once", async ({ page }) => {
  await signup(page);
  const tid = await draftReady(page, "up-17707");
  await page.goto(`/studio/${encodeURIComponent(tid)}`);
  await expect(page.getByTestId("dry-run")).toContainText("Connects");
  await page.getByTestId("claim").first().focus();
  await expect(page.getByRole("tooltip").first()).toBeVisible();
  await page.reload(); // a refresh never loses the pending approval
  await page.getByRole("button", { name: "Approve and send" }).click();
  await expect(page.getByTestId("result")).toContainText("Approved: status submitted");
});

test("reject with a reason (button disabled without one)", async ({ page }) => {
  await signup(page);
  const tid = await draftReady(page, "syn-03");
  await page.goto(`/studio/${encodeURIComponent(tid)}`);
  const reject = page.getByRole("button", { name: "Reject" });
  await expect(reject).toBeDisabled();
  await page.getByLabel("Reject reason").fill("price too low");
  await reject.click();
  await expect(page.getByTestId("result")).toContainText("Rejected: status rejected");
});

test("edit a draft: re-checked by compliance and back for approval", async ({ page }) => {
  await signup(page);
  const tid = await draftReady(page, "up-17707");
  await page.goto(`/studio/${encodeURIComponent(tid)}`);
  await page.getByRole("button", { name: "Edit", exact: true }).click();
  const text =
    "You need digital downloads delivered the moment an order is paid. I built and shipped exactly this as an " +
    "embedded Shopify app with signed, expiring links. I would start by mapping your products and file sizes, " +
    "then ship a first version in week one. Which file types do you sell today?";
  await page.getByLabel(/Edit draft/).fill(text);
  await page.getByRole("button", { name: "Save edit" }).click();
  await expect(page.getByTestId("result")).toContainText("Edited", { timeout: 60_000 }); // compliance re-check runs first
  await expect(page.getByTestId("result")).toContainText("waiting for your approval again");
});

test("degraded-mode banner when the marketplace is unavailable", async ({ page }) => {
  await signup(page);
  await page.route("**/api/health", (r) =>
    r.fulfill({ json: { api: "ok", marketplace: "unavailable", queued_jobs: 2, llm_backend: "fake", profile: "open" } }),
  );
  await page.goto("/inbox");
  await expect(page.getByTestId("degraded-banner")).toContainText("2 queued");
});
