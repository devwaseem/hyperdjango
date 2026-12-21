import { writeFile } from "node:fs/promises";
import { expect, test } from "@playwright/test";

const documentNonce = "document-nonce";
const responseNonce = "response-nonce";
const policy = (nonce) => `default-src 'none'; script-src 'nonce-${nonce}'; style-src 'nonce-${nonce}'; connect-src 'self' http://localhost:8765; base-uri 'none'`;

// Chromium 151 reports style-src-elem while DOMParser parses a detached document,
// before styles are rebased and inserted. Assert actual style application below,
// and retain every report rather than presenting these as violation-free runs.
test.afterEach(async ({ page, browser }, testInfo) => {
  const violations = await page.evaluate(() => window.cspViolations ?? []);
  const reportPath = testInfo.outputPath("csp-reports.json");
  await writeFile(reportPath, JSON.stringify({ browser: browser.version(), violations }));
  await testInfo.attach("csp-reports-unfiltered", {
    path: reportPath,
    contentType: "application/json",
  });
});

function responseHTML({ untrusted = false } = {}) {
  return `<!doctype html><html><head><title>Nonce destination</title>
    <style nonce="${responseNonce}">#content { color: rgb(1, 2, 3); }</style>
    <script nonce="${responseNonce}">window.headExecutions = (window.headExecutions || 0) + 1;</script>
    </head><body><div id="content">Destination</div>
    <style nonce="${responseNonce}">#content { padding-top: 17px; }</style>
    <script nonce="${responseNonce}">document.querySelector('#content').dataset.executed = 'yes';</script>
    ${untrusted ? `<script>window.unmarkedExecuted = true;</script><script nonce="wrong-nonce">window.unmatchedExecuted = true;</script>` : ""}
    </body></html>`;
}

async function serveFixture(page, { responsePolicy = policy(responseNonce), untrusted = false, reportOnly = false } = {}) {
  await page.addInitScript(() => {
    window.cspViolations = [];
    addEventListener("securitypolicyviolation", (event) => {
      window.cspViolations.push(event.effectiveDirective);
    });
  });
  await page.route("**/csp-fixture/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/start/")) {
      return route.fulfill({
        contentType: "text/html",
        headers: { "Content-Security-Policy": policy(documentNonce) },
        body: `<!doctype html><html><head><title>Nonce start</title>
          <script nonce="${documentNonce}" src="/static/hyperdjango/hyper.js"></script>
          </head><body><div id="content">Original</div>
          <a id="next" href="/csp-fixture/next/" hyper-nav hyper-target="body" hyper-swap="inner" hyper-strategy="replace">Next</a>
          <form id="post" action="/csp-fixture/next/" method="post" hyper-nav hyper-target="body" hyper-swap="inner" hyper-strategy="replace"><button>Submit</button></form>
          </body></html>`,
      });
    }
    if (url.pathname.endsWith("/module/")) {
      return route.fulfill({ contentType: "text/event-stream", body: `event: load_js\ndata: {"src":"/csp-fixture/entry.js"}\n\nevent: end\ndata: {}\n\n` });
    }
    if (url.pathname.endsWith("/entry.js")) {
      return route.fulfill({ contentType: "text/javascript", body: "window.moduleExecutions = (window.moduleExecutions || 0) + 1;" });
    }
    const headers = { "Access-Control-Allow-Origin": "http://127.0.0.1:8765" };
    if (responsePolicy) headers[reportOnly ? "Content-Security-Policy-Report-Only" : "Content-Security-Policy"] = responsePolicy;
    if (url.pathname.endsWith("/fragment/")) {
      return route.fulfill({
        contentType: "text/html", headers,
        body: `<!doctype html><html><head><title>Selected fragment</title></head><body>
          <section id="selection"><span id="fragment-label">Selected content</span>
          <style nonce="${responseNonce}">#content { padding-top: 17px; }</style>
          <script nonce="${responseNonce}">window.fragmentExecuted = true;</script>
          </section></body></html>`,
      });
    }
    const html = responseHTML({ untrusted });
    if (url.pathname.endsWith("/json/")) {
      return route.fulfill({ contentType: "application/json", headers, body: JSON.stringify({ html, target: "body", swap: "inner", strategy: "replace", js: "/csp-fixture/entry.js" }) });
    }
    if (url.pathname.endsWith("/stream/")) {
      return route.fulfill({ contentType: "text/event-stream", headers, body: `event: patch_html\ndata: ${JSON.stringify({ content: html, target: "body", swap: "inner", strategy: "replace" })}\n\nevent: end\ndata: {}\n\n` });
    }
    return route.fulfill({ contentType: "text/html", headers, body: html });
  });
  await page.goto("/csp-fixture/start/");
  await expect.poll(() => page.evaluate(() => typeof window.Hyper)).toBe("object");
}

for (const transport of ["navigation", "form", "json", "stream", "upload-stream"]) {
  test(`preserves document nonce for ${transport} response scripts and styles`, async ({ page }) => {
    await serveFixture(page);
    if (transport === "navigation") {
      await page.locator("#next").click();
    } else if (transport === "form") {
      await page.locator("#post button").click();
    } else {
      await page.evaluate(async (transport) => {
        const upload = transport === "upload-stream";
        await window.Hyper.runAction({
          action: "swap",
          url: transport === "json" ? "/csp-fixture/json/" : "/csp-fixture/stream/",
          method: upload ? "POST" : "GET",
          body: upload ? new FormData() : undefined,
          onUploadProgress: upload ? () => {} : undefined,
          retry: false,
        });
      }, transport);
    }
    await expect(page.locator("#content")).toHaveAttribute("data-executed", "yes");
    await expect(page.locator("#content")).toHaveCSS("color", "rgb(1, 2, 3)");
    await expect(page.locator("#content")).toHaveCSS("padding-top", "17px");
    expect(await page.evaluate(() => window.headExecutions)).toBe(1);
    expect(await page.evaluate(() => window.cspViolations.filter((directive) => directive.startsWith("script-src")))).toEqual([]);
    if (transport === "json") {
      expect(await page.evaluate(() => window.moduleExecutions)).toBe(1);
    }
  });
}

test("does not authorize unmarked or unmatched response scripts", async ({ page }) => {
  await serveFixture(page, { untrusted: true });
  await page.locator("#next").click();
  await expect(page.locator("#content")).toHaveAttribute("data-executed", "yes");
  expect(await page.evaluate(() => [window.unmarkedExecuted ?? false, window.unmatchedExecuted ?? false])).toEqual([false, false]);
  await expect.poll(() => page.evaluate(() => window.cspViolations)).toContain("script-src-elem");
});

for (const [name, options] of [
  ["absent policy", { responsePolicy: "" }],
  ["report-only policy", { reportOnly: true }],
  ["element directive override", { responsePolicy: `${policy(responseNonce)}; script-src-elem 'none'` }],
  ["second enforcing policy", { responsePolicy: `${policy(responseNonce)}, script-src 'none'` }],
  ["duplicate element directive", { responsePolicy: `${policy(responseNonce)}; script-src-elem 'none'; script-src-elem 'nonce-${responseNonce}'` }],
]) {
  test(`does not reauthorize response scripts with ${name}`, async ({ page }) => {
    await serveFixture(page, options);
    await page.locator("#next").click();
    await expect(page.locator("#content")).toHaveText("Destination");
    await expect.poll(() => page.evaluate(() => window.cspViolations)).toContain("script-src-elem");
    expect(await page.locator("#content").getAttribute("data-executed")).toBeNull();
    expect(await page.evaluate(() => window.headExecutions ?? 0)).toBe(0);
  });
}

test("does not trust cross-origin response nonces", async ({ page }) => {
  await serveFixture(page);
  await page.evaluate(() => window.Hyper.visit({ url: "http://localhost:8765/csp-fixture/next/", target: "body", swap: "inner", strategy: "replace", push: false }));
  await expect(page.locator("#content")).toHaveText("Destination");
  await expect.poll(() => page.evaluate(() => window.cspViolations)).toContain("script-src-elem");
  expect(await page.locator("#content").getAttribute("data-executed")).toBeNull();
});

test("keeps the original nonce for module loading after nonce-bearing DOM is replaced", async ({ page }) => {
  await serveFixture(page);
  await page.evaluate(async () => {
    for (const script of document.querySelectorAll("script[nonce]")) script.remove();
    const data = document.createElement("script");
    data.type = "application/json";
    data.nonce = "untrusted-replacement";
    document.head.prepend(data);
    const options = { action: "load", url: "/csp-fixture/module/", method: "GET", retry: false };
    await window.Hyper.runAction(options);
    await window.Hyper.runAction(options);
  });
  expect(await page.evaluate(() => window.moduleExecutions)).toBe(1);
  expect(await page.evaluate(() => window.cspViolations)).toEqual([]);
});

test("uses default-src nonce authorization while respecting unrelated policies", async ({ page }) => {
  await serveFixture(page, { responsePolicy: `default-src 'nonce-${responseNonce}', frame-ancestors 'none'` });
  await page.locator("#next").click();
  await expect(page.locator("#content")).toHaveAttribute("data-executed", "yes");
  await expect(page.locator("#content")).toHaveCSS("padding-top", "17px");
  expect(await page.evaluate(() => window.cspViolations.filter((directive) => directive.startsWith("script-src")))).toEqual([]);
});

test("rebases selected-fragment styles without activating its body scripts", async ({ page }) => {
  await serveFixture(page);
  await page.evaluate(() => window.Hyper.visit({ url: "/csp-fixture/fragment/", target: "#content", select: "#selection", swap: "inner", strategy: "replace", push: false }));
  await expect(page.locator("#fragment-label")).toHaveText("Selected content");
  expect(await page.evaluate(() => window.fragmentExecuted ?? false)).toBe(false);
  await expect(page.locator("#content")).toHaveCSS("padding-top", "17px");
  expect(await page.evaluate(() => window.cspViolations.filter((directive) => directive.startsWith("script-src")))).toEqual([]);
});
