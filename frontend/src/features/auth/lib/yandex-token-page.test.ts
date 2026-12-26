import { createHash } from "node:crypto";

import { describe, expect, it } from "vitest";

import { tokenCall, tokenPage, tokenPagePolicy } from "./yandex-token-page";

/**
 * Страница, принимающая токен Яндекс ID: исполняется только SDK с
 * `yastatic.net` и одна строка вызова, разрешённая по отпечатку.
 */
describe("страница токена Яндекса", () => {
  const call = tokenCall("https://shakhbanov.org");

  it("передаёт токен только на origin сайта", () => {
    expect(call).toBe('window.YaSendSuggestToken("https://shakhbanov.org", {});');
  });

  it("разрешает ровно тот вызов, что стоит на странице", () => {
    const digest = createHash("sha256").update(call).digest("base64");
    expect(tokenPagePolicy(call)).toContain(`'sha256-${digest}'`);
    expect(tokenPage(call)).toContain(`<script>${call}</script>`);
  });

  it("закрыта от индекса и от встраивания", () => {
    const policy = tokenPagePolicy(call);
    expect(policy).toContain("default-src 'none'");
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).not.toContain("unsafe-inline");
    expect(tokenPage(call)).toContain('content="noindex, nofollow"');
  });
});
