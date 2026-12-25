import assert from "node:assert/strict";
import test from "node:test";
import { AsyncLocalStorage } from "node:async_hooks";

// Next installs this global during server bootstrap. Node's test runner does not.
globalThis.AsyncLocalStorage ??= AsyncLocalStorage;
const { default: routing } = await import("next/experimental/testing/server.js");

const render = "https://staging-api.example.com";
let revision = 0;

// The API helper and Next config both read the environment at module load.
async function config(base, target) {
  process.env.NEXT_PUBLIC_API_URL = base;
  process.env.VERCEL = "1";
  if (target === undefined) delete process.env.RENDER_API_URL;
  else process.env.RENDER_API_URL = target;
  const { default: nextConfig } = await import(`../next.config.ts?case=${++revision}`);
  const { apiUrl } = await import(`../src/lib/api.ts?case=${revision}`);
  const route = (path) => routing.unstable_getResponseFromNextConfig({
    nextConfig,
    url: `https://staging.example.com${path}`,
  });
  return { apiUrl, route };
}

test("staging strips one prefix and keeps UI routes local", async () => {
  const { apiUrl, route } = await config("/api", render + "/");
  for (const path of ["/auth/me", "/defects/d/photos/p?retry=1", "/defects/d/report.pdf"]) {
    assert.equal(apiUrl(path), "/api" + path);
    const response = await route(apiUrl(path));
    assert.equal(routing.getRedirectUrl(response), null);
    assert.equal(routing.getRewrittenUrl(response), render + path);
    assert.match(response.headers.get("Cache-Control"), /no-store/);
  }
  for (const path of ["/login", "/projects/p", "/assignments/d", "/apiary"]) {
    assert.equal(routing.isRewrite(await route(path)), false);
  }
});

test("direct builds do not install the proxy", async () => {
  for (const base of ["http://localhost:8000", render]) {
    const { apiUrl, route } = await config(base + "/", render);
    assert.equal(apiUrl("/auth/me"), base + "/auth/me");
    assert.equal(routing.isRewrite(await route("/api/auth/me")), false);
  }
});

test("hosted proxy requires an HTTPS origin without a second API prefix", async () => {
  for (const target of [undefined, "http://localhost:8000", render + "/api", render + "?x=1"]) {
    await assert.rejects(config("/api", target), /RENDER_API_URL/);
  }
});
