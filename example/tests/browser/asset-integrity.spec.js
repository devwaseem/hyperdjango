import { createHash } from "node:crypto";
import { expect, test } from "@playwright/test";

const entry = "import './chunk.js'; window.entryExecuted = true;";
const chunk = "window.chunkExecuted = true;";
const digest = (bytes) => `sha384-${createHash("sha384").update(bytes).digest("base64")}`;
const origin = "https://assets.example";
const integrity = { [`${origin}/entry.js`]: digest(entry), [`${origin}/chunk.js`]: digest(chunk) };

async function fixture(page, { corrupt = null, cors = true, map = true, moduleSuffix = "" } = {}) {
  await page.route(`${origin}/**`, async (route) => {
    const name = new URL(route.request().url()).pathname;
    const body = name === "/entry.js" ? entry : chunk;
    await route.fulfill({
      contentType: "text/javascript",
      headers: { "Access-Control-Allow-Origin": cors ? "*" : "https://unapproved.example" },
      body: name === corrupt ? `${body} window.alteredExecuted = true;` : body,
    });
  });
  await page.route("**/integrity-fixture/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/load/")) {
      return route.fulfill({
        contentType: "text/event-stream",
        body: `event: load_js\ndata: ${JSON.stringify({ src: `${origin}/entry.js${moduleSuffix}`, integrity: integrity[`${origin}/entry.js`] })}\n\nevent: end\ndata: {}\n\n`,
      });
    }
    const identity = url.pathname.endsWith("/next/") ? "next-release" : "initial-release";
    await route.fulfill({
      contentType: "text/html",
      headers: { "Content-Security-Policy": `default-src 'none'; script-src 'nonce-fixture' ${origin}; connect-src 'self'; base-uri 'none'` },
      body: `<!doctype html><html><head><title>Integrity</title>
        ${map ? `<script type="importmap" data-hyper-integrity="${identity}" nonce="fixture">${JSON.stringify({ integrity })}</script>` : ""}
        <script nonce="fixture" src="/static/hyperdjango/hyper.js"></script>
        </head><body><main id="content">${identity}</main>
        <input id="draft" value="initial">
        <a href="/integrity-fixture/next/" hyper-nav hyper-target="body">Next release</a></body></html>`,
    });
  });
  await page.goto("/integrity-fixture/start/");
  await expect.poll(() => page.evaluate(() => typeof window.Hyper)).toBe("object");
}

async function load(page) {
  await page.evaluate(async () => {
    try {
      await window.Hyper.runAction({ action: "load", url: "/integrity-fixture/load/", method: "GET", retry: false });
    } catch (_) {
      // Execution state, not the transport's error representation, is the assertion.
    }
  });
}

test("dynamic action modules execute with trusted integrity and CORS", async ({ page }) => {
  await fixture(page);
  await load(page);
  expect(await page.evaluate(() => [window.entryExecuted, window.chunkExecuted])).toEqual([true, true]);
});

for (const map of [true, false]) {
  test(`altered action entry is rejected with import map ${map ? "enabled" : "absent"}`, async ({ page }) => {
    await fixture(page, { corrupt: "/entry.js", map });
    await load(page);
    expect(await page.evaluate(() => [window.entryExecuted ?? false, window.alteredExecuted ?? false])).toEqual([false, false]);
  });
}

test("native import-map integrity rejects an altered imported chunk", async ({ page }) => {
  await fixture(page, { corrupt: "/chunk.js" });
  await load(page);
  expect(await page.evaluate(() => [window.entryExecuted ?? false, window.chunkExecuted ?? false, window.alteredExecuted ?? false])).toEqual([false, false, false]);
});

test("cross-origin integrity does not bypass an unapproved CORS origin", async ({ page }) => {
  await fixture(page, { cors: false });
  await load(page);
  expect(await page.evaluate(() => window.entryExecuted ?? false)).toBe(false);
});

test("a requested GET crossing releases creates a new document rather than merging maps", async ({ page }) => {
  await fixture(page);
  await page.evaluate(() => { window.oldDocumentMarker = true; });
  await page.getByRole("link", { name: "Next release" }).click();
  await expect(page.locator("#content")).toHaveText("next-release");
  expect(await page.evaluate(() => window.oldDocumentMarker ?? false)).toBe(false);
  expect(await page.locator('script[type="importmap"]').count()).toBe(1);
});

test("query-bearing action modules retain their pinned integrity", async ({ page }) => {
  await fixture(page, { moduleSuffix: "?version=1#module" });
  await load(page);
  expect(await page.evaluate(() => [window.entryExecuted, window.chunkExecuted])).toEqual([true, true]);
});

test("a failed enhanced GET preserves the document and unrelated draft", async ({ page }) => {
  await fixture(page);
  await page.route("**/integrity-fixture/failure/", (route) => route.fulfill({
    status: 503,
    contentType: "text/html",
    body: "<!doctype html><html><head><title>Unavailable</title></head><body>Try later</body></html>",
  }));
  await page.locator("#draft").fill("unsaved draft");
  await page.evaluate(async () => {
    window.originalDocument = true;
    try {
      await window.Hyper.visit({ url: "/integrity-fixture/failure/", target: "#content", push: false });
    } catch (_) {
      // The failed request must not unload the existing document.
    }
  });
  await expect(page.locator("#draft")).toHaveValue("unsaved draft");
  expect(await page.evaluate(() => window.originalDocument)).toBe(true);
  expect(new URL(page.url()).pathname).toBe("/integrity-fixture/start/");
});
