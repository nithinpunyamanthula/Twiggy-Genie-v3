// Runs against a local test instance. Stores no credentials or invitation links in reports.
import { chromium } from "../runtime/checks/node_modules/playwright/index.mjs";
import { strict as assert } from "node:assert";
import { randomUUID } from "node:crypto";
const base = process.argv[2] || "http://127.0.0.1:8001";
assert.equal(new URL(base).hostname, "127.0.0.1");
const browser = await chromium.launch({ channel: "chrome", headless: true });
const errors = [];
async function open(width, height, url = base) {
  const p = await browser.newPage({
    viewport: { width, height },
    colorScheme: "light",
  });
  p.setDefaultTimeout(9500);
  p.on("pageerror", (e) => errors.push(e.name));
  await p.goto(url);
  await p.locator(".welcome").waitFor();
  await p.evaluate(() => document.fonts.ready);
  assert(
    await p.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  );
  return p;
}
const button = (p, name) => p.getByRole("button", { name, exact: true });
const click = async (p, name) => button(p, name).first().click();
const close = (p) => click(p, "Close");
const input = async (p, text) => {
  const f = p.getByLabel("Message Genie");
  await f.fill(text);
  await f.press("Enter");
  await p
    .locator("article:last-child .bubble")
    .filter({ hasText: text })
    .waitFor();
};
try {
  const p = await open(1366, 768);
  await p.screenshot({ path: "runtime/desktop.png" });
  await click(p, "Account");
  await click(p, "New here? Create an account");
  const email = randomUUID() + "@example.test",
    password = randomUUID();
  const sign = async (label) => {
    await p.getByLabel("Email").fill(email);
    await p.getByLabel("Password").fill(password);
    await Promise.all([p.waitForEvent("load"), click(p, label)]);
    await p.locator(".welcome").waitFor();
  };
  await sign("Create account");
  await click(p, "Account");
  await Promise.all([p.waitForEvent("load"), click(p, "Sign out")]);
  await click(p, "Account");
  await sign("Sign in");
  console.log("PASS registration, logout, login");
  await click(p, "Edit");
  await p.getByLabel("Delivery city").selectOption("Bengaluru");
  await click(p, "Peanut");
  await p.getByLabel("Order limit").fill("900");
  await click(p, "Save preferences");
  await click(p, "Spicy under ₹300");
  await p.locator(".match").first().waitFor();
  await p.locator(".traces summary").first().click();
  assert(await p.getByText("search_restaurants", { exact: true }).count());
  await p.locator(".traces summary").first().click();
  await p.locator(".dish-card button").first().click();
  await p.locator(".approvals").waitFor();
  await p.screenshot({ path: "runtime/review.png" });
  await p.locator(".approvals .primary").click();
  await p.locator(".order-card").waitFor();
  await click(p, "Cancel order");
  await p
    .locator("article:last-child .order-card")
    .getByText("Cancelled", { exact: true })
    .waitFor();
  await click(p, "Orders");
  await p.locator("dialog").getByText("Cancelled", { exact: true }).waitFor();
  await close(p);
  console.log(
    "PASS saved profile, recommendations, trace, approval, cancellation and history",
  );
  await click(p, "New chat");
  await p.locator(".welcome").waitFor();
  await p.locator(".new:enabled").waitFor();
  await input(p, "add D0001");
  await p.locator(".approvals").waitFor();
  await click(p, "Start a group order");
  await click(p, "Create group link");
  const link = await p.getByLabel("Invite link").inputValue();
  await close(p);
  const guest = await open(375, 812, link);
  await guest.locator("dialog .dish-card button").first().click();
  await guest.getByText(/to the group cart/).waitFor();
  await p.getByText("Cart changed. Review again").waitFor();
  await click(p, "Manage group link");
  await click(p, "End group access");
  await click(p, "Clear");
  await p.locator(".empty").waitFor();
  console.log(
    "PASS separate guest contribution, preview invalidation, revocation, clear",
  );
  const phone = await open(390, 844);
  await click(phone, "Dark mode");
  await phone.reload();
  await button(phone, "Light mode").waitFor();
  await phone.screenshot({ path: "runtime/mobile-dark.png" });
  await click(phone, "Explore");
  await click(phone, "Restaurants");
  await phone.locator(".venue").first().click();
  await phone.locator(".dish-card").first().waitFor();
  await phone.locator("details.filters summary").click();
  await phone.getByLabel("Max price").fill("450");
  await phone.locator(".dish-card button").first().click();
  await phone.locator(".approvals").waitFor();
  await click(phone, "Your cart");
  await phone.locator("dialog .cart-line").waitFor();
  await close(phone);
  await click(phone, "Voice language and examples");
  await phone.getByLabel("Dictation language").selectOption("te-IN");
  await close(phone);
  console.log(
    "PASS mobile theme persistence, restaurant selection, filter, add, cart and language settings",
  );
  const small = await open(320, 640);
  await click(small, "Meal for two");
  await small.getByText(/Add both ·/).waitFor();
  await small.getByText(/Add both ·/).click();
  await small.locator(".approvals").waitFor();
  assert.equal(await small.locator(".review .dish-copy").count(), 2);
  assert(
    await small.evaluate(
      () => document.documentElement.scrollWidth <= window.innerWidth,
    ),
  );
  console.log("PASS small screen combo and two-item review");
  assert.deepEqual(errors, []);
  console.log("No uncaught page errors. Chromium", browser.version());
} finally {
  await browser.close();
}
